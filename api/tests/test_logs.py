import json
import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.settings import settings
from app.logs import RequestLogMiddleware, setup_logging


@pytest.fixture(autouse=True)
def configure_logs(monkeypatch):
    logger = logging.getLogger("app")
    monkeypatch.setattr(logger, "handlers", [])
    monkeypatch.setattr(logger, "level", logging.INFO)
    setup_logging()


def test_unhandled_exception(caplog):
    app = FastAPI()
    app.add_middleware(RequestLogMiddleware)

    @app.get("/fail")
    def fail():
        raise RuntimeError("private error details")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/fail", headers={"X-Request-ID": "test-500"})
    assert response.status_code == 500
    assert response.headers["x-request-id"] == "test-500"
    assert response.json() == {"detail": "Internal Server Error"}
    record = next(r for r in caplog.records if r.levelno == logging.ERROR and r.name == "app.access")
    assert record.request_id == "test-500"
    assert record.exc_info and record.exc_info[0] is RuntimeError
    assert "Traceback" in caplog.text and "private error details" in caplog.text


@pytest.mark.parametrize("fail", [False, True])
def test_json_logs(monkeypatch, capsys, fail):
    monkeypatch.setattr(settings, "log_format", "json")
    logger = logging.getLogger("app")
    setup_logging()
    app = FastAPI()
    app.add_middleware(RequestLogMiddleware)

    @app.get("/sample")
    def sample():
        logger.warning("Первая строка\nвторая", extra={"reason": "full"})
        if fail:
            raise RuntimeError("Ошибка в JSON")
        return {"ok": True}

    with TestClient(app) as client:
        response = client.get("/sample")
    assert response.status_code == (500 if fail else 200)
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert len(rows) == (3 if fail else 2)
    if fail:
        assert rows[1]["level"] == "ERROR"
        assert "Traceback" in rows[1]["exception"]
    for row in rows:
        assert row["level"] in ("WARNING", "INFO", "ERROR")
        assert row["request_id"] == response.headers["x-request-id"]
        assert row["message"]
    assert rows[0]["reason"] == "full"
