import logging

from app.security import SESSION_COOKIE
from tests.conftest import in_days


def test_login_same_error(client_for, world, caplog):
    client = client_for()
    emails = [world["anna"].email, "missing@test.local"]
    password = "wrong-password-not-for-logs"
    responses = [client.post("/api/auth/login", json={"email": e, "password": password}) for e in emails]
    assert [r.status_code for r in responses] == [401, 401]
    assert responses[0].json() == responses[1].json()
    assert [
        r.email for r in caplog.records if r.name == "app.auth" and r.levelno == logging.WARNING
    ] == emails
    assert password not in caplog.text


def test_logout_revokes_session(client_for, world):
    client = client_for(world["anna"])
    token = client.cookies[SESSION_COOKIE]
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/logout").status_code == 204
    assert SESSION_COOKIE not in client.cookies
    assert client.get("/api/auth/me").status_code == 401
    client.cookies.set(SESSION_COOKIE, token)
    assert client.get("/api/auth/me").status_code == 401


def test_my_active_registrations_in_time_order(client_for, world, make_event, add_registration):
    late, early, cancelled, other = [
        make_event(starts_at=in_days(day, 18), ends_at=in_days(day, 20)) for day in (4, 1, 2, 3)
    ]
    last = add_registration(late, world["anna"])
    first = add_registration(early, world["anna"])
    add_registration(cancelled, world["anna"], "cancelled")
    add_registration(other, world["boris"])
    response = client_for(world["anna"]).get("/api/me/registrations")
    assert response.status_code == 200
    assert [(r["event_id"], r["registration_id"]) for r in response.json()] == [
        (early.id, first.id),
        (late.id, last.id),
    ]
