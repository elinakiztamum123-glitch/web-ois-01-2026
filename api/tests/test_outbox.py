from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import OutboxMessage
from app.outbox import MAX_ATTEMPTS, cleanup, deliver_pending

URL = "/api/admin/outbox-stats"


@pytest.mark.parametrize("who,code", [(None, 401), ("anna", 403), ("irina", 403)])
def test_stats_restricted(client_for, world, who, code):
    assert client_for(world[who] if who else None).get(URL).status_code == code


def test_stats_and_cleanup(session, client_for, world):
    client = client_for(world["admin"])
    assert client.get(URL).json() == {"pending": 0, "exhausted": 0, "oldest_unsent_age_seconds": None}
    now = datetime.now(timezone.utc)
    old = now - timedelta(days=40)
    for name, created, sent, attempts in [
        ("waiting", now, None, 1),
        ("exhausted", old, None, MAX_ATTEMPTS),
        ("recent", old, now, 2),
        ("delivered", old, old, 1),
    ]:
        session.add(
            OutboxMessage(
                kind="test",
                recipient="a@example.com",
                subject=name,
                body="test",
                created_at=created,
                sent_at=sent,
                attempts=attempts,
            )
        )
    session.commit()
    assert cleanup(session) == 1
    assert set(session.scalars(select(OutboxMessage.subject))) == {"waiting", "exhausted", "recent"}
    response = client.get(URL)
    assert response.status_code == 200
    data = response.json()
    assert data["pending"] == data["exhausted"] == 1
    assert 40 * 86400 <= data["oldest_unsent_age_seconds"] < 40 * 86400 + 60


class MemoryNotifier:
    def __init__(self, fail_times: int = 0) -> None:
        self.sent: list[tuple[int, str, str]] = []
        self.fail_times = fail_times

    def send(self, message_id: int, recipient: str, subject: str, body: str) -> None:
        if self.fail_times > 0:
            self.fail_times -= 1
            raise ConnectionError("канал недоступен")
        self.sent.append((message_id, recipient, subject))


def outbox(session) -> list[OutboxMessage]:
    return list(session.scalars(select(OutboxMessage).order_by(OutboxMessage.id)))


def queue(uow, count: int = 1) -> None:
    for i in range(count):
        uow.outbox.add(kind="test", recipient=f"user{i}@test.local", subject="Тема", body="Текст")
    uow.commit()


def test_delivery_marks_sent(uow, session):
    queue(uow, count=2)
    notifier = MemoryNotifier()
    assert deliver_pending(session, notifier) == 2
    assert [recipient for _, recipient, _ in notifier.sent] == ["user0@test.local", "user1@test.local"]
    assert all(m.sent_at is not None for m in outbox(session))
    assert deliver_pending(session, notifier) == 0


def test_failed_delivery_is_retried(uow, session):
    queue(uow)
    notifier = MemoryNotifier(fail_times=1)
    assert deliver_pending(session, notifier) == 0
    [message] = outbox(session)
    assert (message.sent_at, message.attempts) == (None, 1)
    assert "канал недоступен" in message.last_error
    assert deliver_pending(session, notifier) == 1
    assert message.sent_at is not None


def test_gives_up_after_max_attempts(uow, session):
    queue(uow)
    notifier = MemoryNotifier(fail_times=100)
    for _ in range(MAX_ATTEMPTS + 2):
        deliver_pending(session, notifier)
    [message] = outbox(session)
    assert (message.sent_at, message.attempts) == (None, MAX_ATTEMPTS)