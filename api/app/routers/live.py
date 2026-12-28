from collections.abc import AsyncIterable

import psycopg
from fastapi import APIRouter
from fastapi.sse import EventSourceResponse, ServerSentEvent
from starlette.concurrency import run_in_threadpool

from app.db import SessionLocal
from app.live import hub, seats_snapshot, viewers

router = APIRouter(prefix="/api/live", tags=["Реальное время"])

def load_snapshot() -> list[dict]:
    with SessionLocal() as session:
        return seats_snapshot(session)

@router.get("/seats", response_class=EventSourceResponse, summary="Поток свободных мест")
async def seats_stream() -> AsyncIterable[ServerSentEvent]:
    subscription = hub.subscribe()
    try:
        snapshot = await run_in_threadpool(load_snapshot)
        yield ServerSentEvent(event="snapshot", data=snapshot, retry=3000)
        while not (subscription.dropped and subscription.queue.empty()):
            payload = await subscription.queue.get()
            yield ServerSentEvent(event="seats", raw_data=payload)
    finally:
        hub.unsubscribe(subscription)

@router.get("/events/{event_id}/viewers", response_class=EventSourceResponse,
            summary="Число зрителей мероприятия")
async def viewers_stream(event_id: int) -> AsyncIterable[ServerSentEvent]:
    queue = viewers.join(event_id)
    try:
        while True:
            yield ServerSentEvent(event="viewers", data=await queue.get(), retry=3000)
    finally:
        viewers.leave(event_id, queue)
