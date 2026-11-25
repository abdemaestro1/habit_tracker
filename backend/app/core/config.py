"""Application configuration (environment-driven)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings. All values can be overridden via environment
    variables with the ACTIONLOG_ prefix (e.g. ACTIONLOG_DATABASE_URL)."""

    app_name: str = "ActionLog"
    environment: str = "development"

    # PostgreSQL connection (see docker-compose.yml for the local instance).
    database_url: str = (
        "postgresql+psycopg://actionlog:actionlog_local_dev@127.0.0.1:5432/actionlog"
    )
    # Separate URL used by the test suite (falls back to SQLite when unset).
    test_database_url: str = ""

    # CORS: the Next.js dev/prod origin.
    frontend_origin: str = "http://localhost:3000"

    # Business limits (kept identical to the legacy app).
    max_note_length: int = 1000
    max_name_length: int = 120
    max_description_length: int = 2000
    max_unit_length: int = 30

    # Reminder scheduler.
    scheduler_enabled: bool = True
    scheduler_tick_seconds: int = 30

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="ACTIONLOG_",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
