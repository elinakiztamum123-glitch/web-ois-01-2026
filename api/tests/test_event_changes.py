from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.models import Event, Registration
from tests.conftest import in_days


def test_patch_room_overlap(client_for, world, make_event):
    event = make_event()
    make_event(title="Семинар", starts_at=in_days(1, 20), ends_at=in_days(1, 22))
    response = client_for(world["irina"]).patch(
        f"/api/events/{event.id}", json={"ends_at": in_days(1, 21).isoformat()}
    )
    assert response.status_code == 409
    assert "Семинар" in response.json()["detail"]


def test_patch_capacity(client_for, world, make_event):
    event = make_event()
    response = client_for(world["irina"]).patch(f"/api/events/{event.id}", json={"capacity": 3})
    assert response.status_code == 409
    assert "вмещает 2" in response.json()["detail"]


@pytest.mark.parametrize("delta", [0, -1])
def test_patch_time_order(client_for, world, make_event, delta):
    event = make_event()
    end = event.starts_at + timedelta(hours=delta)
    response = client_for(world["irina"]).patch(f"/api/events/{event.id}", json={"ends_at": end.isoformat()})
    assert response.status_code == 422
    assert "позже" in response.text


@pytest.mark.parametrize("who", ["gleb", "anna"])
def test_patch_forbidden(client_for, world, make_event, session, who):
    event = make_event()
    response = client_for(world[who]).patch(f"/api/events/{event.id}", json={"title": "Новая тема"})
    assert response.status_code == 403
    session.refresh(event)
    assert event.title == "Лекция"


def test_patch_overlaps_itself(client_for, world, make_event, session):
    event = make_event()
    start, end = event.starts_at + timedelta(hours=1), event.ends_at + timedelta(hours=1)
    response = client_for(world["irina"]).patch(
        f"/api/events/{event.id}", json={"starts_at": start.isoformat(), "ends_at": end.isoformat()}
    )
    assert response.status_code == 200
    assert datetime.fromisoformat(response.json()["starts_at"]) == start
    session.refresh(event)
    assert (event.starts_at, event.ends_at) == (start, end)


@pytest.mark.parametrize("who", ["gleb", "anna"])
def test_delete_forbidden(client_for, world, make_event, session, who):
    event_id = make_event().id
    assert client_for(world[who]).delete(f"/api/events/{event_id}").status_code == 403
    assert session.scalar(select(Event.id).where(Event.id == event_id)) == event_id


def test_delete_own_cascades(client_for, world, make_event, session, add_registration):
    event = make_event()
    add_registration(event, world["anna"])
    add_registration(event, world["boris"], "cancelled")
    query = select(Registration.id).where(Registration.event_id == event.id)
    assert len(session.scalars(query).all()) == 2
    assert client_for(world["irina"]).delete(f"/api/events/{event.id}").status_code == 204
    assert session.scalar(select(Event.id).where(Event.id == event.id)) is None
    assert session.scalars(query).all() == []
