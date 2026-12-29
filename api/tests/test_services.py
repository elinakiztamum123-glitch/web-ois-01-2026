from datetime import timedelta

import pytest
from fastapi import HTTPException

from app.errors import Conflict, NotFound
from app.models import Event
from app.uow import UnitOfWork
from app.services.events import EventService
from app.services.registrations import RegistrationService
from tests.conftest import in_days


@pytest.fixture
def events(session):
    def at(moment):
        return EventService(UnitOfWork(session), now=lambda: moment)

    return at


@pytest.mark.parametrize("minutes", [-1, 0, 1])
def test_publish_br11(events, make_event, minutes):
    event = make_event(status="pending")
    service = events(event.starts_at + timedelta(minutes=minutes))
    if minutes < 0:
        service.moderate(event.id, "published")
        assert event.status == "published"
    else:
        with pytest.raises(Conflict, match="уже началось"):
            service.moderate(event.id, "published")
        assert event.status == "pending"


def test_reject(events, make_event):
    event = make_event(status="pending", reject_reason="Нет описания")
    events(event.starts_at).moderate(event.id, "rejected")
    assert event.status == "rejected"


def test_repeat_publish(events, make_event):
    event = make_event(status="pending")
    service = events(event.starts_at - timedelta(minutes=1))
    service.moderate(event.id, "published")
    with pytest.raises(Conflict):
        service.moderate(event.id, "published")
    assert event.status == "published"


def test_moderation_invalid_target_and_missing(events, make_event):
    event = make_event(status="pending")
    service = events(event.starts_at - timedelta(minutes=1))
    with pytest.raises(Conflict):
        service.moderate(event.id, "cancelled")
    assert event.status == "pending"
    with pytest.raises(NotFound):
        service.moderate(-1, "published")


@pytest.mark.parametrize("minutes", [-1, 0, 1])
def test_register_br4(session, world, make_event, minutes):
    event = make_event()
    service = RegistrationService(UnitOfWork(session), now=lambda: event.starts_at + timedelta(minutes=minutes))
    if minutes < 0:
        assert service.register(world["anna"], event.id).status == "active"
    else:
        with pytest.raises(Conflict, match="уже началось"):
            service.register(world["anna"], event.id)


@pytest.mark.parametrize("minutes", [-1, 0, 1])
def test_cancel_br5(session, world, make_event, add_registration, minutes):
    event = make_event()
    row = add_registration(event, world["anna"])
    service = RegistrationService(UnitOfWork(session), now=lambda: event.starts_at + timedelta(minutes=minutes))
    if minutes < 0:
        service.cancel(world["anna"], event.id)
        assert row.status == "cancelled"
    else:
        with pytest.raises(Conflict, match="уже началось"):
            service.cancel(world["anna"], event.id)
        assert row.status == "active"


def fields(world, **changes) -> dict:
    return {
        "club_id": world["it"].id, "room_id": world["small"].id, "title": "Семинар", "description": "",
        "starts_at": in_days(2, 18), "ends_at": in_days(2, 20), "capacity": 2,
    } | changes


def test_room_capacity(uow, world):
    with pytest.raises(Conflict, match="вмещает 2 человек"):
        EventService(uow).check_rules(fields(world, capacity=3))


def test_room_overlap(uow, world, make_event):
    make_event(title="Занято", starts_at=in_days(2, 19), ends_at=in_days(2, 21))
    with pytest.raises(Conflict, match="занята: Занято"):
        EventService(uow).check_rules(fields(world))


def test_event_does_not_overlap_itself(uow, world, make_event):
    event = make_event(starts_at=in_days(2, 18), ends_at=in_days(2, 20))
    EventService(uow).check_rules(fields(world), event_id=event.id)  # без ошибки


def test_foreign_club_is_forbidden(uow, world):
    with pytest.raises(HTTPException) as error:
        EventService(uow).create(world["gleb"], fields(world))
    assert error.value.status_code == 403
    assert "не организатор клуба «IT»" in error.value.detail


def test_hidden_event_is_not_found(uow, world, make_event):
    event = make_event(status="pending")
    with pytest.raises(NotFound):
        EventService(uow).get_visible(world["anna"], event.id)
    assert EventService(uow).get_visible(world["irina"], event.id).id == event.id


def test_register_twice(uow, world, make_event):
    event = make_event()
    service = RegistrationService(uow)
    service.register(world["anna"], event.id)
    with pytest.raises(Conflict, match="уже записаны"):
        service.register(world["anna"], event.id)


def test_constraint_becomes_conflict(uow, world, make_event):
    make_event(starts_at=in_days(2, 19), ends_at=in_days(2, 21))
    uow.events.add(Event(**fields(world), author=world["irina"]))  # мимо check_rules
    with pytest.raises(Conflict, match="только что заняли"):
        uow.commit()
