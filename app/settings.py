from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRETS = frozenset({"", "dev-secret-change-me", "replace-with-random-secret"})


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://booking_user:booking_pass@localhost:5432/bookings"
    calendar_base_url: str = "http://localhost:9000"
    jwt_secret: str = "dev-secret-change-me"
    token_ttl_minutes: int = 720
    pending_timeout_minutes: int = 15
    calendar_timeout_seconds: float = 1.5
    calendar_retries: int = 3

    @field_validator("jwt_secret")
    @classmethod
    def _validate_jwt_secret(cls, value: str) -> str:
        if value in DEFAULT_JWT_SECRETS or len(value) < 32:
            raise ValueError(
                "JWT_SECRET must be set to a random value of at least 32 characters"
            )
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
