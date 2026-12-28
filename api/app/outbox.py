import asyncio
import logging
from datetime import datetime, timedelta, timezone
from time import monotonic

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import OutboxMessage
from app.notifier import Notifier
from app.repositories import OutboxRepository

logger = logging.getLogger("app.outbox")

BATCH = 20
MAX_ATTEMPTS = 5
INTERVAL = 2.0


def cleanup(session: Session) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    return session.execute(delete(OutboxMessage).where(OutboxMessage.sent_at < cutoff)).rowcount


def stats(session: Session):
    waiting, exhausted, oldest = session.execute(
        select(
            func.count().filter(OutboxMessage.attempts < MAX_ATTEMPTS),
            func.count().filter(OutboxMessage.attempts >= MAX_ATTEMPTS),
            func.min(OutboxMessage.created_at),
        ).where(OutboxMessage.sent_at.is_(None))
    ).one()
    seconds = (datetime.now(timezone.utc) - oldest).total_seconds() if oldest else None
    return {
        "pending": waiting,
        "exhausted": exhausted,
        "oldest_unsent_age_seconds": max(0, int(seconds)) if seconds is not None else None,
    }


def deliver_pending(session: Session, notifier: Notifier, *, skip_locked=True) -> int:
    delivered = 0
    for message in OutboxRepository(session).take_pending(BATCH, MAX_ATTEMPTS, skip_locked=skip_locked):
        message.attempts += 1
        try:
            notifier.send(message.id, message.recipient, message.subject, message.body)
        except Exception as exc:
            message.last_error = f"{type(exc).__name__}: {exc}"[:500]
            logger.warning(
                "Не доставлено сообщение %s (попытка %s): %s",
                message.id,
                message.attempts,
                exc,
                extra={"action": "notify_failed", "message_id": message.id},
            )
        else:
            message.sent_at = datetime.now(timezone.utc)
            delivered += 1
    session.commit()
    return delivered


def deliver_once(notifier: Notifier, *, skip_locked=True) -> int:
    with SessionLocal() as session:
        return deliver_pending(session, notifier, skip_locked=skip_locked)


def cleanup_once():
    with SessionLocal.begin() as session:
        cleanup(session)


async def run_outbox(notifier: Notifier) -> None:
    next_cleanup = 0
    while True:
        try:
            await asyncio.to_thread(deliver_once, notifier)
            if monotonic() >= next_cleanup:
                await asyncio.to_thread(cleanup_once)
                next_cleanup = monotonic() + 86400
        except Exception:
            logger.exception("Сбой цикла доставки, повтор через %s с", INTERVAL)
        await asyncio.sleep(INTERVAL)
