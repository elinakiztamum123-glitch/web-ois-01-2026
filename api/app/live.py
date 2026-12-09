import asyncio
import logging
from dataclasses import dataclass, field

import psycopg
from sqlalchemy import select, func, make_url
from sqlalchemy.orm import Session

from app.db import DATABASE_URL
from app.models import Event

CHANNEL = "seats"
logger = logging.getLogger("app.live")

LISTEN_DSN = make_url(DATABASE_URL).set(drivername="postgresql").render_as_string(hide_password=False)

def seats_snapshot(session: Session) -> list[dict]:
    rows = session.execute(
        select(Event.id, Event.free_seats, Event.capacity, Event.status)
        .where(Event.status != "pending")
    )
    return [
        {"event_id": eid, "free_seats": free if status == "published" else 0,
         "capacity": capacity, "status": status}
        for eid, free, capacity, status in rows
    ]


@dataclass(eq=False)
class Subscription:
    queue: asyncio.Queue[str] = field(default_factory=lambda: asyncio.Queue(maxsize=100))
    dropped: bool = False


class SeatsHub:

    def __init__(self) -> None:
        self._subscriptions: set[Subscription] = set()

    @property
    def size(self) -> int:
        return len(self._subscriptions)

    def subscribe(self) -> Subscription:
        subscription = Subscription()
        self._subscriptions.add(subscription)
        return subscription

    def unsubscribe(self, subscription: Subscription) -> None:
        self._subscriptions.discard(subscription)

    def publish(self, payload: str) -> None:
        for subscription in list(self._subscriptions):
            try:
                subscription.queue.put_nowait(payload)
            except asyncio.QueueFull:
                subscription.dropped = True
                self._subscriptions.discard(subscription)

    async def listen(self) -> None:
        """Одно соединение LISTEN на весь процесс. Оборвалось — через 2 секунды заново."""
        while True:
            try:
                async with await psycopg.AsyncConnection.connect(LISTEN_DSN, autocommit=True) as conn:
                    await conn.execute(f"LISTEN {CHANNEL}")
                    logger.info("live: слушаю канал %s", CHANNEL)
                    async for notify in conn.notifies():
                        self.publish(notify.payload)
            except psycopg.OperationalError as exc:
                logger.warning("live: нет соединения с базой (%s), повтор через 2 с", exc)
                await asyncio.sleep(2)

hub = SeatsHub()

class ViewersHub:
    def __init__(self) -> None:
        self.groups: dict[int, set[asyncio.Queue[int]]] = {}

    def _broadcast(self, group: set[asyncio.Queue[int]]) -> None:
        for queue in group:
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(len(group))

    def join(self, event_id: int) -> asyncio.Queue[int]:
        group = self.groups.setdefault(event_id, set())
        queue: asyncio.Queue[int] = asyncio.Queue(maxsize=1)
        group.add(queue)
        self._broadcast(group)
        return queue

    def leave(self, event_id: int, queue: asyncio.Queue[int]) -> None:
        group = self.groups[event_id]
        group.remove(queue)
        if group:
            self._broadcast(group)
        else:
            del self.groups[event_id]


viewers = ViewersHub()
