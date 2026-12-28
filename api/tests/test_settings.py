import pytest
from pydantic import ValidationError

from app.settings import Settings, DEV_SECRET


def test_default_are_for_development(monkeypatch):
    # Docker Compose передаёт COOKIE_SECURE=0 для локального запуска.
    monkeypatch.delenv("COOKIE_SECURE", raising=False)
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    settings = Settings(_env_file=None)
    assert settings.environment in ("dev", "test")
    assert settings.cookie_secure is True

def test_reads_environment(monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "0")
    monkeypatch.setenv("LOG_FORMAT", "json")
    settings = Settings()
    assert settings.cookie_secure is False
    assert settings.log_format == "json"

def test_wrong_value_stops_start(monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "да")
    with pytest.raises(ValidationError):
        Settings()

@pytest.mark.parametrize(
    ("secret", "cookie_secure"),
    [
        (DEV_SECRET, True),
        ("short", True),
        ("x" * 40, False)
    ]
)
def test_production_refuses_unsafe_values(secret, cookie_secure):
    with pytest.raises(ValidationError):
        Settings(environment="prod", secret_key=secret, cookie_secure=cookie_secure)

def test_production_accepts_safe_values():
    Settings(environment="prod", secret_key="x" * 40, cookie_secure=True)