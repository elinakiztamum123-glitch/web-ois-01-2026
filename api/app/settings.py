from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-not-a-secret"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(hide_input_in_errors=True)

    environment: Literal["dev", "test", "prod"] = "dev"

    database_url: str = "postgresql+psycopg://webois:webois@localhost:5433/webois"

    secret_key: str = DEV_SECRET
    cookie_secure: bool = True

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["text", "json"] = "text"
    sql_echo: bool = False

    @model_validator(mode="after")
    def check_production(self):
        if self.environment == "prod":
            if self.secret_key == DEV_SECRET or len(self.secret_key) < 32:
                raise ValueError("ENVIRONMENT=prod: задайте SECRET_KEY — случайную строку от 32 символов")
            if not self.cookie_secure:
                raise ValueError("ENVIRONMENT=prod: COOKIE_SECURE должен быть включён")
        return self


settings = Settings()
