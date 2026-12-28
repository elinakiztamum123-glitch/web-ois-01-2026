"""Из каталога API: python -m scripts.race_outbox. Используется временная схема."""

import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock
from time import perf_counter, sleep
from uuid import uuid4

from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from app.db import engine
from app.models import OutboxMessage
from app.outbox import deliver_pending


def experiment(skip_locked):
    schema = "queue_" + uuid4().hex
    isolated = engine.execution_options(schema_translate_map={None: schema})
    with isolated.begin() as conn:
        conn.execute(CreateSchema(schema))
        OutboxMessage.__table__.create(conn)
    try:
        with Session(isolated) as session:
            batch = [
                OutboxMessage(kind="test", recipient="test@example.com", subject=str(i), body="test")
                for i in range(100)
            ]
            session.add_all(batch)
            session.flush()
            ids = [m.id for m in batch]
            session.commit()

        start = Barrier(2)
        counts = Counter()
        lock = Lock()

        class Recorder:
            def send(self, message_id, recipient, subject, body):
                sleep(0.01)
                with lock:
                    counts[message_id] += 1

        def worker():
            sent = 0
            with Session(isolated) as session:
                start.wait(timeout=10)
                while n := deliver_pending(session, Recorder(), skip_locked=skip_locked):
                    sent += n
            return sent

        with ThreadPoolExecutor(max_workers=2) as pool:
            begin = perf_counter()
            futures = [pool.submit(worker) for _ in range(2)]
            totals = [future.result() for future in futures]
            seconds = round(perf_counter() - begin, 3)
        histogram = Counter(counts[i] for i in ids)
        return dict(skip_locked=skip_locked, workers=totals, seconds=seconds, histogram=dict(histogram))
    finally:
        with isolated.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))


if __name__ == "__main__":
    for mode in (True, False):
        print("RESULT=" + json.dumps(experiment(mode)), flush=True)
