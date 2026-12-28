import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from starlette.testclient import TestClient

# Отдельная база на прогон, в том числе при параллельном запуске.
url = make_url(
    os.environ.get("DATABASE_URL", "postgresql+psycopg://webois:webois@localhost:5433/webois_test")
)
if not (url.database or "").endswith("_test"):
    raise RuntimeError("Для тестов укажите DATABASE_URL с суффиксом _test")
TEST_DB = url.set(database=f"webois_{uuid4().hex}_test")
os.environ["DATABASE_URL"] = TEST_DB.render_as_string(hide_password=False)

from app.db import engine, get_session
from app.main import app
from app.models import Club, Event, Registration, Room, User
from app.security import hash_password
from app.uow import UnitOfWork

assert engine.url == TEST_DB, "API должен использовать временную тестовую базу"

PASSWORD = "test-password-123"
PASSWORD_HASH = hash_password(PASSWORD)


@pytest.fixture(scope="session")
def database():
    server = create_engine(TEST_DB.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with server.connect() as conn:
        conn.exec_driver_sql(f'CREATE DATABASE "{TEST_DB.database}"')
        try:
            # Не заменяем обработчики pytest и приложения через fileConfig.
            config = Config()
            config.set_main_option("script_location", "migrations")
            command.upgrade(config, "head")
            yield
        finally:
            engine.dispose()
            conn.exec_driver_sql(f'DROP DATABASE "{TEST_DB.database}"')
    server.dispose()


@pytest.fixture
def session(database):
    connection = engine.connect()
    transaction = connection.begin()
    db = Session(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False)
    yield db
    db.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def uow(session):
    return UnitOfWork(session)


@pytest.fixture
def client_for(session):
    app.dependency_overrides[get_session] = lambda: session

    def make(user: User | None = None) -> TestClient:
        client = TestClient(app, base_url="https://testserver")
        if user is not None:
            response = client.post("/api/auth/login", json={"email": user.email, "password": PASSWORD})
            assert response.status_code == 201, response.text
        return client

    yield make
    app.dependency_overrides.clear()


@pytest.fixture
def world(session):
    def person(name: str, role: str = "student") -> User:
        return User(
            email=f"{name}@test.local", full_name=name.title(), role=role, password_hash=PASSWORD_HASH
        )

    it, chess = Club(name="IT", slug="it"), Club(name="Шахматы", slug="chess")
    small, big = (
        Room(name="Малая", building="А", capacity=2),
        Room(name="Большая", building="А", capacity=100),
    )
    people = {
        "admin": person("admin", "admin"),
        "irina": person("irina", "organizer"),
        "gleb": person("gleb", "organizer"),
        "anna": person("anna"),
        "boris": person("boris"),
        "vera": person("vera"),
    }
    people["irina"].clubs = [it]
    people["gleb"].clubs = [chess]
    session.add_all([it, chess, small, big, *people.values()])
    session.flush()
    return {"it": it, "chess": chess, "small": small, "big": big, **people}


def in_days(days: int, hour: int) -> datetime:
    tomsk = timezone(timedelta(hours=7))
    day = datetime.now(tomsk).date() + timedelta(days=days)
    return datetime(day.year, day.month, day.day, hour, tzinfo=tomsk)


@pytest.fixture
def make_event(session, world):
    def make(**fields) -> Event:
        values = {
            "club": world["it"],
            "room": world["small"],
            "author": world["irina"],
            "title": "Лекция",
            "starts_at": in_days(1, 18),
            "ends_at": in_days(1, 20),
            "capacity": 2,
            "status": "published",
        } | fields
        event = Event(**values)
        session.add(event)
        session.flush()
        return event

    return make


@pytest.fixture
def add_registration(session):
    def add(event, user, status="active"):
        row = Registration(event=event, user=user, status=status)
        session.add(row)
        session.flush()
        return row

    return add
