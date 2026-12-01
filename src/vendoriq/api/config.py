"""Runtime configuration from ``VIQ_*`` environment variables (12-factor)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VIQ_", env_file=".env", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    database_url: str = "sqlite:///./vendoriq.db"
    # Local development and tests only. Production schemas are managed by Alembic.
    auto_create_schema: bool = False

    bcrypt_rounds: int = Field(default=12, ge=4, le=16)
    token_ttl_hours: int = Field(default=12, ge=1, le=24 * 30)
    login_max_failures: int = Field(default=5, ge=1)
    login_lockout_minutes: int = Field(default=15, ge=1)

    # Optional override of the bundled ruleset / sample country table (same JSON shape).
    ruleset_path: str | None = None
    country_table: str | None = None

    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:8080"]
    log_level: str = "INFO"

    @field_validator("database_url")
    @classmethod
    def _normalize_pg_driver(cls, value: str) -> str:
        # Accept plain postgres URLs (as issued by managed services) and pin the psycopg 3 driver.
        if value.startswith("postgres://"):
            value = "postgresql://" + value[len("postgres://") :]
        if value.startswith("postgresql://"):
            value = "postgresql+psycopg://" + value[len("postgresql://") :]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
