from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta, timezone
from typing import TYPE_CHECKING, Any

from app.domain_events import EventCancelled, EventRescheduled, SeatsChanged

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


def notify_full(event: SeatsChanged, uow: UnitOfWork) -> None:
    meeting = uow.events.get(event.event_id)
    if meeting.status != "published" or uow.registrations.count_active(event.event_id) != meeting.capacity:
        return
    if not uow.outbox.claim_full_notice(event.event_id):
        return
    for user in meeting.club.organizers:
        if user.role == "organizer":
            uow.outbox.add(
                kind="event_full",
                recipient=user.email,
                subject=f"Мест не осталось: {meeting.title}",
                body=f"Все места на мероприятие «{meeting.title}» заняты.",
            )


# Обновление мест для SSE уже отправляет триггер PostgreSQL из практики 8.
HANDLERS: dict[type, list[Callable[[Any, UnitOfWork], None]]] = {
    SeatsChanged: [notify_full],
    EventRescheduled: [notify_participants_about_new_time],
    EventCancelled: [notify_cancelled],
}
