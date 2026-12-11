"""Application configuration (environment-driven)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/ — the SQLite file lives next to requirements.txt so it is easy to
# find, back up and delete. Overridable with ACTIONLOG_DATABASE_URL.
BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_SQLITE_PATH = BACKEND_DIR / "actionlog.db"


class Settings(BaseSettings):
    """Runtime settings. All values can be overridden via environment
    variables with the ACTIONLOG_ prefix (e.g. ACTIONLOG_DATABASE_URL)."""

    app_name: str = "ActionLog"
    environment: str = "development"

    # Single-file SQLite database — no database server, no Docker.
    # Set ACTIONLOG_DATABASE_URL to point somewhere else (e.g. PostgreSQL).
    database_url: str = f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}"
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
