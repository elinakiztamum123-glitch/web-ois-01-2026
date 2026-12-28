import threading

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.db import SessionLocal
from app.main import app
from app.models import Club, Event, Room, User
from tests.conftest import PASSWORD, PASSWORD_HASH, in_days

STUDENTS = 8


@pytest.mark.slow
def test_last_seat_goes_to_exactly_one(database):
    with SessionLocal() as db:
        club, room = Club(name="Гонка", slug="race"), Room(name="Гонка", building="Б", capacity=10)
        author = User(
            email="race-org@test.local", full_name="Орг", role="organizer", password_hash=PASSWORD_HASH
        )
        students = [
            User(email=f"race{i}@test.local", full_name=f"Студент {i}", password_hash=PASSWORD_HASH)
            for i in range(STUDENTS)
        ]
        event = Event(
            club=club,
            room=room,
            author=author,
            title="Последнее место",
            capacity=1,
            starts_at=in_days(1, 18),
            ends_at=in_days(1, 20),
            status="published",
        )
        db.add_all([event, *students])
        db.commit()
        event_id, emails = event.id, [s.email for s in students]

    try:
        clients = []
        for email in emails:
            client = TestClient(app, base_url="https://testserver")
            assert (
                client.post("/api/auth/login", json={"email": email, "password": PASSWORD}).status_code == 201
            )
            clients.append(client)

        start = threading.Barrier(STUDENTS)
        codes: list[int] = []

        def attempt(client: TestClient) -> None:
            start.wait()
            codes.append(client.post(f"/api/events/{event_id}/registrations").status_code)

        threads = [threading.Thread(target=attempt, args=(c,)) for c in clients]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert sorted(codes) == [201] + [409] * (STUDENTS - 1)
    finally:
        with SessionLocal() as db:
            db.execute(delete(Event).where(Event.id == event_id))
            db.execute(delete(User).where(User.email.like("race%@test.local")))
            db.execute(delete(Club).where(Club.slug == "race"))
            db.execute(delete(Room).where(Room.name == "Гонка"))
            db.commit()
