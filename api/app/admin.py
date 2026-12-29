from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from sqladmin import Admin, ModelView, action
from sqladmin.audit import AuditBackend, AuditEntry
from sqladmin.flash import Flash
from fastapi.encoders import jsonable_encoder
from sqladmin.authentication import AuthenticationBackend, get_current_user_id
from sqlalchemy import event as orm_event, select
from sqlalchemy.orm import object_session
from starlette.requests import Request
from starlette.responses import RedirectResponse
from wtforms import SelectField

from app.auth import authenticate_login
from app.deps import get_event_service
from app.domain_events import EventCancelled, EventRescheduled
from app.uow import UnitOfWork
from app.errors import Conflict, NotFound
from app.db import SessionLocal, engine
from app.models import AuditLog, AuthSession, Club, Event, Registration, Room, User
from app.settings import settings
from app.security import SESSION_TTL, new_session_token, token_digest

SECRET_KEY = settings.secret_key

TOMSK = timezone(timedelta(hours=7))
STATUSES = [
    ("pending", "на модерации"),
    ("published", "опубликовано"),
    ("rejected", "отклонено"),
    ("cancelled", "отменено"),
]
ROLES = [("student", "студент"), ("organizer", "организатор"), ("admin", "администратор")]

class DatabaseAuditBackend(AuditBackend):
    @staticmethod
    def row(entry: AuditEntry, request: Request) -> AuditLog:
        return AuditLog(created_at=entry.timestamp, user_id=get_current_user_id(request),
                        action=entry.action, identity=entry.identity, object_id=entry.pk,
                        changes=jsonable_encoder(entry.changes or {}))

    async def log(self, entry: AuditEntry, request: Request) -> None:
        with SessionLocal.begin() as session:
            session.add(self.row(entry, request))


class AdminAuth(AuthenticationBackend):
    async def login(self, request: Request) -> bool:
        form = await request.form()
        email = str(form.get("username", "")).strip().lower()
        password = str(form.get("password", ""))
        with SessionLocal() as session:
            user = authenticate_login(session, email, password, admin_only=True)
            if user is None:
                return False
            token = new_session_token()
            session.add(
                AuthSession(
                    token_hash=token_digest(token),
                    user=user,
                    expires_at=datetime.now(timezone.utc) + SESSION_TTL,
                )
            )
            session.commit()
            request.session.update({"token": token, "user_id": user.id})
        return True

    async def logout(self, request: Request) -> bool:
        token = request.session.get("token", "")
        with SessionLocal() as session:
            auth = session.scalars(
                select(AuthSession).where(AuthSession.token_hash == token_digest(token))
            ).first()
            if auth is not None:
                session.delete(auth)
                session.commit()
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        token = request.session.get("token")
        if not token:
            return False
        with SessionLocal() as session:
            auth = session.scalars(
                select(AuthSession).where(
                    AuthSession.token_hash == token_digest(token),
                    AuthSession.expires_at > datetime.now(timezone.utc),
                    )
            ).first()
            if auth is None or not auth.user.is_active or auth.user.role != "admin":
                return False
            request.state.admin_user_id = auth.user_id
            return True

    async def get_user_id(self, request: Request) -> int:
        return request.state.admin_user_id


class EventAdmin(ModelView, model=Event):
    name = "Мероприятие"
    name_plural = "Мероприятия"
    icon = "fa-solid fa-calendar"
    column_list = [Event.id, Event.title, Event.club, Event.room, Event.starts_at, Event.status]
    column_searchable_list = [Event.title]
    column_sortable_list = [Event.id, Event.starts_at, Event.status]
    column_default_sort = [(Event.starts_at, False)]
    form_excluded_columns = [Event.created_at, Event.free_seats]
    form_overrides = {"status": SelectField}
    form_args = {
        "status": {"choices": STATUSES},
        "starts_at": {"display_timezone": TOMSK},
        "ends_at": {"display_timezone": TOMSK},
    }
    column_formatters = {
        Event.starts_at: lambda event, _: event.starts_at.astimezone(TOMSK).strftime("%d.%m.%Y %H:%M"),
    }
    column_labels = {
        Event.title: "Название",
        Event.club: "Клуб",
        Event.room: "Аудитория",
        Event.starts_at: "Начало",
        Event.ends_at: "Окончание",
        Event.status: "Статус",
        Event.reject_reason: "Причина отклонения",
    }

    async def on_model_change(self, data, model, is_created, request):
        if data.get("status") == "rejected" and not (data.get("reject_reason") or "").strip():
            message = "Укажите причину отклонения"
            Flash.error(request, message)
            raise ValueError(message)

        if is_created:
            return

        # SQLAdmin сам применяет поля формы и фиксирует свою сессию.
        before = model.status, model.starts_at, model.ends_at

        @orm_event.listens_for(object_session(model), "before_commit", once=True)
        def record_changes(session):
            uow = UnitOfWork(session)
            if model.status == "cancelled" and before[0] != model.status:
                uow.record(EventCancelled(model.id))
            elif (model.starts_at, model.ends_at) != before[1:]:
                uow.record(EventRescheduled(model.id, model.starts_at, model.ends_at))
            uow.dispatch()

    async def _set_status(self, request: Request, new_status: str) -> RedirectResponse:
        pks = [pk for pk in request.query_params.get("pks", "").split(",") if pk]
        with SessionLocal() as session:
            service = get_event_service(session)
            for pk in pks:
                try:
                    with session.begin_nested():
                        event = service.moderate(int(pk), new_status)
                        if new_status == "rejected" and not (event.reject_reason or "").strip():
                            raise Conflict(f"Укажите причину отклонения для «{event.title}»")
                except (Conflict, NotFound) as exc:
                    Flash.error(request, f"Мероприятие №{pk}. {exc}")
                    continue
                entry = AuditEntry(action=new_status, identity=self.identity, pk=pk,
                                   changes={"status": {"old": "pending", "new": new_status}})
                session.add(DatabaseAuditBackend.row(entry, request))
            session.commit()
        return RedirectResponse(request.url_for("admin:list", identity=self.identity), status_code=302)

    @action(name="publish", label="Опубликовать", confirmation_message="Опубликовать выбранные мероприятия?")
    async def publish(self, request: Request) -> RedirectResponse:
        return await self._set_status(request, "published")

    @action(name="reject", label="Отклонить", confirmation_message="Отклонить выбранные мероприятия?")
    async def reject(self, request: Request) -> RedirectResponse:
        return await self._set_status(request, "rejected")


class ClubAdmin(ModelView, model=Club):
    name = "Клуб"
    name_plural = "Клубы"
    icon = "fa-solid fa-users"
    column_list = [Club.id, Club.name, Club.slug, Club.organizers]
    column_searchable_list = [Club.name]


class RoomAdmin(ModelView, model=Room):
    name = "Аудитория"
    name_plural = "Аудитории"
    icon = "fa-solid fa-door-open"
    column_list = [Room.id, Room.name, Room.building, Room.capacity]


class UserAdmin(ModelView, model=User):
    name = "Пользователь"
    name_plural = "Пользователи"
    icon = "fa-solid fa-user"
    can_create = False
    can_delete = False
    column_list = [User.id, User.email, User.full_name, User.role, User.is_active]
    column_searchable_list = [User.email, User.full_name]
    column_details_exclude_list = [User.password_hash]
    form_columns = [User.full_name, User.role, User.is_active, User.clubs]
    form_overrides = {"role": SelectField}
    form_args = {"role": {"choices": ROLES}}


class RegistrationAdmin(ModelView, model=Registration):
    name = "Запись"
    name_plural = "Записи"
    icon = "fa-solid fa-ticket"
    can_create = False
    can_edit = False
    column_list = [Registration.id, Registration.event, Registration.user, Registration.status, Registration.created_at]


class AuditLogAdmin(ModelView, model=AuditLog):
    name = "Запись журнала"
    name_plural = "Журнал"
    can_create = False
    can_edit = False
    can_delete = False
    column_list = [AuditLog.created_at, AuditLog.user_id, AuditLog.action, AuditLog.identity,
                   AuditLog.object_id, AuditLog.changes]
    column_default_sort = [(AuditLog.created_at, True), (AuditLog.id, True)]


def setup_admin(app: FastAPI) -> Admin:
    admin = Admin(
        app,
        engine,
        title="WEB-ОИС: администрирование",
        authentication_backend=AdminAuth(secret_key=SECRET_KEY, session_cookie="admin_session", path="/admin"),
        audit_backend=DatabaseAuditBackend(),
    )
    for view in (EventAdmin, ClubAdmin, RoomAdmin, UserAdmin, RegistrationAdmin, AuditLogAdmin):
        admin.add_view(view)
    return admin
