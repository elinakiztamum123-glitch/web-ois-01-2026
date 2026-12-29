from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.errors import Conflict
from app.services.events import EventService
from tests.fakes import FakeCatalogRepository, FakeEventRepository


@pytest.fixture(params=["fake", "postgres"])
def rules(request):
    start = datetime.now(timezone.utc) + timedelta(days=2)
    end = start + timedelta(hours=2)
    if request.param == "fake":
        club = SimpleNamespace(id=1)
        room = SimpleNamespace(id=1, capacity=2, name="Малая")
        event = SimpleNamespace(
            id=1, room_id=room.id, starts_at=start, ends_at=end, status="published", title="Лекция"
        )
        service = EventService(SimpleNamespace(
            catalog=FakeCatalogRepository([club], [room]), events=FakeEventRepository([event])
        ))
    else:
        from app.deps import get_event_service

        event = request.getfixturevalue("make_event")(starts_at=start, ends_at=end)
        club, room = event.club, event.room
        service = get_event_service(request.getfixturevalue("session"))
    data = dict(club_id=club.id, room_id=room.id, capacity=2, starts_at=end, ends_at=end + timedelta(hours=1))
    return service, data


def test_check_rules_br6(rules):
    service, data = rules
    with pytest.raises(Conflict, match="вмещает"):
        service.check_rules(data | {"capacity": 3})


def test_check_rules_br1(rules):
    service, data = rules
    assert service.check_rules(data).id == data["club_id"]
    with pytest.raises(Conflict, match="занята"):
        service.check_rules(data | {"starts_at": data["starts_at"] - timedelta(minutes=1)})
