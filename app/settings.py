from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://booking_user:booking_pass@localhost:5432/bookings"
    calendar_base_url: str = "http://localhost:9000"
    jwt_secret: str = "dev-secret-change-me"
    token_ttl_minutes: int = 720
    pending_timeout_minutes: int = 15
    calendar_timeout_seconds: float = 1.5
    calendar_retries: int = 3


@lru_cache
def get_settings() -> Settings:
    return Settings()
