import pytest
from sqlalchemy import select

from app.domain_events import EventRescheduled, SeatsChanged
from app.errors import Conflict
from app.models import Event, OutboxMessage, Registration
from app.services.events import EventService
from tests.conftest import in_days


def letters(session, kind):
    return session.scalars(select(OutboxMessage).where(OutboxMessage.kind == kind)).all()


def test_new_capacity_changes_seats(uow, world, make_event):
    event = make_event(capacity=1)
    EventService(uow).update(world["irina"], event.id, {"capacity": 2})
    assert SeatsChanged(event.id) in uow.dispatched


def test_same_values_change_nothing(uow, world, make_event):
    event = make_event()
    EventService(uow).update(world["irina"], event.id, {"starts_at": event.starts_at, "capacity": event.capacity})
    assert uow.dispatched == []


def test_reschedule_notifies_active_participants(client_for, session, world, make_event):
    event = make_event(capacity=2)
    session.add_all([
        Registration(event_id=event.id, user_id=world["anna"].id),
        Registration(event_id=event.id, user_id=world["boris"].id, status="cancelled"),
    ])
    session.flush()
    new_start, new_end = in_days(3, 10), in_days(3, 12)
    response = client_for(world["irina"]).patch(
        f"/api/events/{event.id}", json={"starts_at": new_start.isoformat(), "ends_at": new_end.isoformat()}
    )
    assert response.status_code == 200, response.text
    [message] = letters(session, "event_rescheduled")
    assert message.recipient == "anna@test.local"
    assert f"{new_start:%d.%m} 10:00–12:00" in message.body
    assert message.sent_at is None  # записано в очередь, ещё не отправлено


def test_rolled_back_change_queues_nothing(uow, session, world, make_event):
    event = make_event(starts_at=in_days(2, 18), ends_at=in_days(2, 20))
    session.add(Registration(event_id=event.id, user_id=world["anna"].id))
    session.flush()
    uow.events.add(Event(club=world["it"], room=world["small"], author=world["irina"], title="Мешает",
                         starts_at=in_days(2, 19), ends_at=in_days(2, 21), capacity=1))
    uow.record(EventRescheduled(event.id, event.starts_at, event.ends_at))
    with pytest.raises(Conflict):
        uow.commit()
    assert letters(session, "event_rescheduled") == []
    assert uow.dispatched == []
