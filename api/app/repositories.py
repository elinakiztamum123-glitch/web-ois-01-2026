from datetime import datetime

from sqlalchemy import select, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from app.models import Club, Room, Registration, Event, User, OutboxMessage, FullNotice

FOR_READ = (
    selectinload(Event.club),
    selectinload(Event.room),
)
ACTIVE = ("pending", "published")

class CatalogRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def club(self, club_id: int) -> Club | None:
        return self.session.get(Club, club_id)

    def room(self, room_id: int) -> Room | None:
        return self.session.get(Room, room_id)

class EventRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, event_id: int, *, lock: bool = False) -> Event | None:
        return self.session.get(Event, event_id, with_for_update=lock)

    def get_for_read(self, event_id: int) -> Event | None:
        return self.session.get(Event, event_id, options=FOR_READ, populate_existing=True)

    def find_overlapping(self, room_id: int, starts_at: datetime, ends_at: datetime, exclude_id: int | None = None) -> Event | None:
        query = select(Event).where(
            Event.room_id == room_id,
            Event.status.in_(ACTIVE),
            Event.starts_at < ends_at,
            Event.ends_at > starts_at,
        )
        if exclude_id is not None:
            query = query.where(Event.id != exclude_id)
        return self.session.scalars(query.limit(1)).first()

    def published_page(
            self,
            *,
            club_id: int | None,
            room_id: int | None,
            q: str | None,
            starts_from: datetime | None,
            starts_before: datetime | None,
            offset: int,
            limit: int
    ) -> tuple[list[Event], int]:
        query = select(Event).where(Event.status == "published")
        if club_id is not None:
            query = query.where(Event.club_id == club_id)
        if room_id is not None:
            query = query.where(Event.room_id == room_id)
        if q is not None:
            query = query.where(Event.title.icontains(q, autoescape=True))
        if starts_from is not None:
            query = query.where(Event.starts_at >= starts_from)
        if starts_before is not None:
            query = query.where(Event.starts_at < starts_before)

        total = self.session.scalar(select(func.count()).select_from(query.subquery()))
        items = self.session.scalars(
            query.options(*FOR_READ).order_by(Event.starts_at, Event.id).offset(offset).limit(limit)
        ).all()
        return list(items), total

    def add(self, event: Event) -> None:
        self.session.add(event)

    def delete(self, event: Event) -> None:
        self.session.delete(event)

class RegistrationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def _active(self, event_id: int):
        return select(func.count()).select_from(Registration).where(
            Registration.event_id == event_id, Registration.status == "active"
        )

    def count_active(self, event_id: int) -> int:
        return self.session.scalar(self._active(event_id))

    def is_registered(self, event_id: int, user_id: int) -> bool:
        return bool(self.session.scalar(self._active(event_id).where(Registration.user_id == user_id)))

    def find_active(self, event_id: int, user_id: int) -> Registration | None:
        return self.session.scalars(
            select(Registration).where(
                Registration.event_id == event_id,
                Registration.user_id == user_id,
                Registration.status == "active",
                )
        ).first()

    def participants(self, event_id: int) -> list[tuple[Registration, User]]:
        rows = self.session.execute(
            select(Registration, User)
            .join(User, User.id == Registration.user_id)
            .where(Registration.event_id == event_id, Registration.status == "active")
            .order_by(Registration.created_at, Registration.id)
        ).all()
        return [(registration, user) for registration, user in rows]

    def of_user(self, user_id: int) -> list[tuple[int, Event]]:
        rows = self.session.execute(
            select(Registration.id, Event)
            .join(Event, Event.id == Registration.event_id)
            .where(Registration.user_id == user_id, Registration.status == "active")
            .options(selectinload(Event.club), selectinload(Event.room))
            .order_by(Event.starts_at, Event.id)
        ).all()
        return [(registration_id, event) for registration_id, event in rows]

    def add(self, registration: Registration) -> None:
        self.session.add(registration)

class OutboxRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, *, kind: str, recipient: str, subject: str, body: str) -> None:
        self.session.add(OutboxMessage(kind=kind, recipient=recipient, subject=subject, body=body))

    def claim_full_notice(self, event_id: int) -> bool:
        return self.session.scalar(
            insert(FullNotice)
            .values(event_id=event_id)
            .on_conflict_do_nothing()
            .returning(FullNotice.event_id)
        ) is not None

    def take_pending(self, limit: int, max_attempts: int, *, skip_locked=True) -> list[OutboxMessage]:
        return list(
            self.session.scalars(
                select(OutboxMessage)
                .where(OutboxMessage.sent_at.is_(None), OutboxMessage.attempts < max_attempts)
                .order_by(OutboxMessage.id)
                .limit(limit)
                .with_for_update(skip_locked=skip_locked)
            )
        )