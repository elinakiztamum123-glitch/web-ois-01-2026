from contextlib import contextmanager
from collections.abc import Iterator

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import violated_constraint
from app.errors import Conflict
from app.repositories import CatalogRepository, EventRepository, RegistrationRepository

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

    def flush(self) -> None:
        with self._constraints():
            self.session.flush()

    def commit(self) -> None:
        with self._constraints():
            self.session.commit()

    @contextmanager
    def _constraints(self) -> Iterator[None]:
        try:
            yield
        except IntegrityError as exc:
            self.session.rollback()
            message = CONSTRAINT_MESSAGES.get(violated_constraint(exc))
            if message is None:
                raise
            raise Conflict(message) from exc