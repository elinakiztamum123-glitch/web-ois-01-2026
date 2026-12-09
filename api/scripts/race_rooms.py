"""Запуск: python scripts/race_rooms.py [http://localhost:8000]."""
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

import httpx


def main() -> None:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
    start = datetime.now(timezone.utc) + timedelta(days=1)
    barrier = Barrier(3)
    with httpx.Client(base_url=base, timeout=20) as client:
        login = client.post("/api/auth/login", json={
            "email": os.environ.get("RACE_EMAIL", "it.club@web-ois.local"),
            "password": os.environ.get("RACE_PASSWORD", "webois-demo"),
        })
        login.raise_for_status()

        def create(number: int) -> httpx.Response:
            payload = {
                "title": f"Проверка аудитории {number}", "room_id": 1, "club_id": 1,
                "starts_at": start.isoformat(), "ends_at": (start + timedelta(hours=1)).isoformat(),
                "capacity": 1,
            }
            barrier.wait(timeout=10)
            return client.post("/api/events", json=payload)

        with ThreadPoolExecutor(max_workers=3) as pool:
            responses = list(pool.map(create, range(1, 4)))
        for number, response in enumerate(responses, 1):
            body = response.json()
            print(number, response.status_code, body.get("detail", body.get("title")))
        # Освобождаем интервал для следующего запуска.
        for response in responses:
            if response.status_code == 201:
                client.delete(f"/api/events/{response.json()['id']}").raise_for_status()
        if sorted(r.status_code for r in responses) != [201, 409, 409]:
            raise SystemExit("Ожидались один ответ 201 и два ответа 409")


if __name__ == "__main__":
    main()
