from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class SeatsChanged:
    event_id: int


@dataclass(frozen=True)
class EventRescheduled:
    event_id: int
    starts_at: datetime
    ends_at: datetime


@dataclass(frozen=True)
class EventCancelled:
    event_id: int


DomainEvent = SeatsChanged | EventRescheduled | EventCancelled
