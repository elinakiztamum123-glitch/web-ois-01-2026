from contextlib import contextmanager
from collections.abc import Iterator

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import violated_constraint
from app.domain_events import DomainEvent
from app.errors import Conflict
from app.handlers import HANDLERS
from app.repositories import CatalogRepository, EventRepository, RegistrationRepository, OutboxRepository

CONSTRAINT_MESSAGES = {
    "events_room_no_overlap": "Аудиторию только что заняли на это время",
    "registrations_one_active": "Вы уже записаны на это мероприятие",
}

class UnitOfWork:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.catalog = CatalogRepository(session)
        self.events = EventRepository(session)
        self.registrations = RegistrationRepository(session)
        self.outbox = OutboxRepository(session)
        self.recorded: list[DomainEvent] = []
        self.dispatched: list[DomainEvent] = []

    def record(self, event: DomainEvent) -> None:
        self.recorded.append(event)

    def commit(self) -> None:
        with self._constraints():
            self.session.flush()
            self.dispatch()
            self.session.commit()

    def dispatch(self) -> None:
        while self.recorded:
            event = self.recorded.pop(0)
            for handler in HANDLERS.get(type(event), []):
                handler(event, self)
            self.dispatched.append(event)

    @contextmanager
    def _constraints(self) -> Iterator[None]:
        try:
            yield
        except IntegrityError as exc:
            self.session.rollback()
            self.recorded.clear()
            message = CONSTRAINT_MESSAGES.get(violated_constraint(exc))
            if message is None:
                raise
            raise Conflict(message) from exc