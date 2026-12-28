import logging

from app.auth import ensure_can_manage
from app.domain_events import SeatsChanged
from app.errors import Conflict, NotFound
from app.services.events import utc_now
from app.models import Registration, User
from app.uow import UnitOfWork

logger = logging.getLogger("app.registrations")

class RegistrationService:
    def __init__(self, uow: UnitOfWork, now=utc_now) -> None:
        self.uow = uow
        self.now = now

    def register(self, user: User, event_id: int) -> Registration:
        user_id = user.id

        def rejection(reason: str, detail: str, error=Conflict):
            logger.warning(
                "Отказ в записи event_id=%s user_id=%s reason=%s",
                event_id,
                user_id,
                reason,
                extra={
                    "action": "register_rejected",
                    "event_id": event_id,
                    "user_id": user_id,
                    "reason": reason,
                },
            )
            return error(detail)

        event = self.uow.events.get(event_id, lock=True)
        if event is None:
            raise rejection("not_found", "Мероприятие не найдено", NotFound)

        if event.status != "published":
            raise rejection("not_published", "Запись открыта только на опубликованные мероприятия")
        if event.starts_at <= self.now():
            raise rejection("started", "Мероприятие уже началось")

        if self.uow.registrations.is_registered(event_id, user_id):
            raise rejection("already_registered", "Вы уже записаны на это мероприятие")
        if self.uow.registrations.count_active(event_id) >= event.capacity:
            raise rejection("full", "Свободных мест нет")

        registration = Registration(event_id=event_id, user_id=user.id)
        self.uow.registrations.add(registration)
        self.uow.record(SeatsChanged(event_id))
        self.uow.commit()
        logger.info("Запись: мероприятие %s, пользователь %s", event_id, user.id,
                    extra={"action": "register", "event_id": event_id, "user_id": user.id})
        return registration

    def cancel(self, user: User, event_id: int) -> None:
        event = self.uow.events.get(event_id, lock=True)
        registration = self.uow.registrations.find_active(event_id, user.id)
        if event is None or registration is None:
            raise NotFound("Вы не записаны на это мероприятие")
        if event.starts_at <= self.now():
            raise Conflict("Мероприятие уже началось — отменить запись нельзя")
        registration.status = "cancelled"
        self.uow.record(SeatsChanged(event_id))
        self.uow.commit()
        logger.info("Отмена записи: мероприятие %s, пользователь %s", event_id, user.id,
                    extra={"action": "cancel", "event_id": event_id, "user_id": user.id})

    def participants(self, user: User, event_id: int) -> list[dict]:
        event = self.uow.events.get(event_id)
        if event is None:
            raise NotFound("Мероприятие не найдено")
        ensure_can_manage(user, event.club)
        return [
            {"user_id": u.id, "full_name": u.full_name, "email": u.email, "created_at": r.created_at}
            for r, u in self.uow.registrations.participants(event_id)
        ]

    def of_user(self, user: User) -> list[dict]:
        return [
            {
                "registration_id": registration_id,
                "event_id": event.id,
                "title": event.title,
                "starts_at": event.starts_at,
                "ends_at": event.ends_at,
                "club": event.club,
                "room": event.room,
            }
            for registration_id, event in self.uow.registrations.of_user(user.id)
        ]