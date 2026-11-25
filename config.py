"""Application configuration for ActionLog."""

import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class Config:
    """Default configuration.

    Everything is local: the database is a SQLite file inside the project
    folder. No external services are contacted.
    """

    # Used only for Flask session cookies (flash messages / forms).
    SECRET_KEY = os.environ.get("ACTIONLOG_SECRET_KEY", "actionlog-local-only")

    # SQLite database file path (override with ACTIONLOG_DATABASE env var).
    DATABASE_URI = os.environ.get(
        "ACTIONLOG_DATABASE", os.path.join(BASE_DIR, "actionlog.db")
    )

    # Maximum accepted note length on a habit record.
    MAX_NOTE_LENGTH = 1000

    JSON_SORT_KEYS = False
