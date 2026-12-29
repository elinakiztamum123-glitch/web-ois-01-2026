import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.admin import EventAdmin
from app.domain_events import EventRescheduled, SeatsChanged
from app.errors import Conflict
from app.models import Event, OutboxMessage, Registration
from app.services.events import EventService
from tests.conftest import in_days


def letters(session, kind):
    return session.scalars(select(OutboxMessage).where(OutboxMessage.kind == kind)).all()


@pytest.mark.parametrize(
    "who, code", [(None, 401), ("anna", 403), ("gleb", 403), ("admin", 204), ("irina", 204)]
)
def test_cancel_rights(client_for, make_event, world, session, who, code):
    event = make_event(status="pending")
    client = client_for(world[who] if who else None)
    assert client.post(f"/api/events/{event.id}/cancel").status_code == code
    session.refresh(event)
    assert event.status == ("cancelled" if code == 204 else "pending")


def test_cancel_once_and_release_room(client_for, world, make_event, session, add_registration):
    event = make_event()
    add_registration(event, world["anna"])
    add_registration(event, world["boris"], "cancelled")
    client = client_for(world["irina"])
    url = f"/api/events/{event.id}/cancel"
    assert client.post(url).status_code == 204
    assert client.post(url).status_code == 409
    assert [m.recipient for m in letters(session, "event_cancelled")] == [world["anna"].email]
    response = client.post(
        "/api/events",
        json={
            "title": "Другая лекция",
            "club_id": event.club_id,
            "room_id": event.room_id,
            "starts_at": event.starts_at.isoformat(),
            "ends_at": event.ends_at.isoformat(),
            "capacity": 2,
        },
    )
    assert response.status_code == 201, response.text


@pytest.mark.parametrize("state,day", [("rejected", 1), ("published", -1)])
def test_cannot_cancel(client_for, world, make_event, session, state, day):
    event = make_event(status=state, starts_at=in_days(day, 18), ends_at=in_days(day, 20))
    assert client_for(world["admin"]).post(f"/api/events/{event.id}/cancel").status_code == 409
    session.refresh(event)
    assert event.status == state


def test_rescheduled_api_and_admin(client_for, world, make_event, session, add_registration):
    event = make_event()
    add_registration(event, world["anna"])
    add_registration(event, world["boris"], "cancelled")
    client = client_for(world["irina"])
    url = f"/api/events/{event.id}"
    assert client.patch(url, json={"title": "Новое название"}).status_code == 200
    assert not letters(session, "event_rescheduled")
    assert client.patch(url, json={"starts_at": in_days(1, 19).isoformat()}).status_code == 200
    assert len(letters(session, "event_rescheduled")) == 1
    changes = {"ends_at": event.ends_at + timedelta(hours=1)}
    asyncio.run(EventAdmin().on_model_change(changes, event, False, None))
    event.ends_at = changes["ends_at"]
    session.commit()
    messages = letters(session, "event_rescheduled")
    assert len(messages) == 2
    assert all(m.recipient == world["anna"].email and event.title in m.subject for m in messages)
    assert any("21:00" in m.body for m in messages)


def test_last_seat_only_once(client_for, world, make_event, session):
    event = make_event()
    url = f"/api/events/{event.id}/registrations"
    anna = client_for(world["anna"])
    assert anna.post(url).status_code == 201
    assert not letters(session, "event_full")
    assert client_for(world["boris"]).post(url).status_code == 201
    messages = letters(session, "event_full")
    assert [(m.recipient, m.subject) for m in messages] == [
        (world["irina"].email, f"Мест не осталось: {event.title}")
    ]
    assert anna.delete(url + "/me").status_code == 204
    assert anna.post(url).status_code == 201
    assert len(letters(session, "event_full")) == 1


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
