"""Application settings, read from environment variables (see .env.example)."""

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="SAFESHIFT_", extra="ignore")

    database_url: str = "postgresql+psycopg://safeshift:safeshift@localhost:5432/safeshift"
    open_meteo_forecast_url: str = "https://api.open-meteo.com/v1/forecast"
    open_meteo_archive_url: str = "https://archive-api.open-meteo.com/v1/archive"
    open_meteo_historical_forecast_url: str = (
        "https://historical-forecast-api.open-meteo.com/v1/forecast"
    )
    open_meteo_air_quality_url: str = "https://air-quality-api.open-meteo.com/v1/air-quality"
    timezone: str = "Asia/Qatar"
    http_timeout_seconds: float = 60.0
    waqi_token: str | None = None

    # API
    jwt_secret: str | None = None  # required for login; set SAFESHIFT_JWT_SECRET
    jwt_expire_minutes: int = 60 * 24
    cors_origins: list[str] = ["http://localhost:3000"]
    max_sites_per_user: int = 25

    @field_validator("database_url")
    @classmethod
    def _use_psycopg_driver(cls, url: str) -> str:
        # Hosted providers (Neon, Supabase) give postgres:// or postgresql:// URLs.
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix) :]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
