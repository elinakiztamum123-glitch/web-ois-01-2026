from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta, timezone
from typing import TYPE_CHECKING, Any

from app.domain_events import EventCancelled, EventRescheduled

if TYPE_CHECKING:
    from app.uow import UnitOfWork

TOMSK = timezone(timedelta(hours=7))

def notify_participants_about_new_time(event: EventRescheduled, uow: UnitOfWork) -> None:
    meeting = uow.events.get(event.event_id)
    start, end = event.starts_at.astimezone(TOMSK), event.ends_at.astimezone(TOMSK)
    for _, user in uow.registrations.participants(event.event_id):
        uow.outbox.add(
            kind="event_rescheduled",
            recipient=user.email,
            subject=f"Мероприятие перенесено: {meeting.title}",
            body=(
                f"{user.full_name}, мероприятие «{meeting.title}» пройдёт {start:%d.%m %H:%M}–{end:%H:%M}, "
                f"аудитория «{meeting.room.name}». Если не получается прийти — отмените запись, "
                "место достанется другому."
            ),
        )


def notify_cancelled(event: EventCancelled, uow: UnitOfWork) -> None:
    meeting = uow.events.get(event.event_id)
    for _, user in uow.registrations.participants(event.event_id):
        uow.outbox.add(
            kind="event_cancelled",
            recipient=user.email,
            subject=f"Мероприятие отменено: {meeting.title}",
            body=f"Мероприятие «{meeting.title}» отменено. Приходить не нужно.",
        )


# Обновление мест для SSE уже отправляет триггер PostgreSQL из практики 8.
HANDLERS: dict[type, list[Callable[[Any, UnitOfWork], None]]] = {
    EventRescheduled: [notify_participants_about_new_time],
    EventCancelled: [notify_cancelled],
}
