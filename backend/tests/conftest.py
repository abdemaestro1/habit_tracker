"""Shared fixtures for the ActionLog backend test suite.

The tests are a port of the legacy Flask suite (87 tests). To keep the
port mechanical, `client` mimics Flask's test-client surface
(``get_json()``, ``delete(json=...)``, ``get_data(as_text=True)``) on top
of FastAPI's TestClient.

Every test runs against its own temporary SQLite database — no PostgreSQL
required for the unit suite.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path

import pytest

# Make the backend importable regardless of how pytest is invoked.
BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

# Configure an isolated database BEFORE the app module is imported.
os.environ.setdefault("ACTIONLOG_DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("ACTIONLOG_SCHEDULER_ENABLED", "false")
os.environ.setdefault("ACTIONLOG_ENVIRONMENT", "testing")


# ---------------------------------------------------------------------------
# Flask-compatible response / client shims
# ---------------------------------------------------------------------------
class _FlaskResponse:
    """Wraps an httpx response with the Flask API the legacy tests use."""

    def __init__(self, response):
        self._r = response

    @property
    def status_code(self) -> int:
        return self._r.status_code

    @property
    def headers(self):
        return self._r.headers

    def get_json(self):
        return self._r.json()

    @property
    def data(self) -> bytes:
        return self._r.content

    def get_data(self, as_text: bool = False):
        return self._r.text if as_text else self._r.content


class _FlaskClient:
    """Wraps TestClient so ``delete(json=...)`` and friends work."""

    def __init__(self, client):
        self._c = client

    def _wrap(self, method: str, url: str, **kwargs):
        return _FlaskResponse(self._c.request(method, url, **kwargs))

    def get(self, url, **kwargs):
        return self._wrap("GET", url, **kwargs)

    def post(self, url, **kwargs):
        return self._wrap("POST", url, **kwargs)

    def put(self, url, **kwargs):
        return self._wrap("PUT", url, **kwargs)

    def patch(self, url, **kwargs):
        return self._wrap("PATCH", url, **kwargs)

    def delete(self, url, **kwargs):
        return self._wrap("DELETE", url, **kwargs)

    def request(self, method: str, url: str, **kwargs):
        return self._wrap(method, url, **kwargs)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture()
def db_engine(tmp_path):
    """Fresh schema on a per-test database.

    Defaults to a temporary SQLite file so the suite runs with no external
    services. Set ``ACTIONLOG_TEST_DATABASE_URL`` to run the *same* tests
    against a real server (PostgreSQL) — the schema is dropped and rebuilt
    for every test, so isolation is identical either way. Running against a
    real server catches SQL dialect problems SQLite would silently accept.
    """
    from sqlalchemy import create_engine

    from app.core.database import Base
    from app import models  # noqa: F401  (register metadata)

    url = os.environ.get("ACTIONLOG_TEST_DATABASE_URL") or (
        f"sqlite:///{tmp_path / 'test.db'}"
    )
    kwargs: dict = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}

    engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):
        Base.metadata.create_all(engine)
    else:
        # Real server: rebuild only the tables this app owns so every test
        # starts from an empty, identical schema.
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def db(db_engine):
    """One session per test, cleaned up afterwards."""
    from sqlalchemy.orm import sessionmaker

    from app.models import DEFAULT_CATEGORIES, Category

    session = sessionmaker(
        bind=db_engine, autocommit=False, autoflush=False,
        expire_on_commit=False,
    )()
    # Seed the default categories exactly like the app does on startup.
    for name in DEFAULT_CATEGORIES:
        session.add(Category(name=name))
    session.commit()

    yield session
    session.close()


@pytest.fixture()
def client(db, db_engine):
    """FastAPI test client wired to the per-test database."""
    from fastapi.testclient import TestClient

    from app.core.database import get_db
    from app.main import app

    def _override_get_db():
        try:
            yield db
        finally:
            pass  # session lifetime is owned by the `db` fixture

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield _FlaskClient(test_client)
    app.dependency_overrides.clear()


@pytest.fixture()
def make_habit(db):
    """Factory: create and commit a Habit."""

    def _make(
        name="Test habit",
        created=None,
        tracking_type="boolean",
        target_value=None,
        target_unit="",
        schedule_type="daily",
        weekdays=None,
        category=None,
        **kwargs,
    ):
        from app.models.habit import Habit

        habit = Habit(
            name=name,
            tracking_type=tracking_type,
            target_value=target_value,
            target_unit=target_unit,
            schedule_type=schedule_type,
            **kwargs,
        )
        if weekdays is not None:
            habit.weekday_list = weekdays
        if category is not None:
            habit.category = category
        if created is not None:
            habit.created_at = datetime(created.year, created.month, created.day)
        db.add(habit)
        db.commit()
        db.refresh(habit)
        return habit

    return _make


@pytest.fixture()
def make_record(db):
    """Factory: create and commit a HabitRecord."""

    def _make(habit, day, status, value=None, target=None):
        from app.models.habit_record import HabitRecord

        record = HabitRecord(
            habit_id=habit.id,
            date=day,
            status=status,
            value=value,
            target_value=(target if target is not None else habit.target_value),
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record

    return _make


@pytest.fixture()
def stats_loader(db):
    """Helper: load habits/records and run compute_stats over a period."""

    def _load(habits, start, end, today=None):
        from app.services.statistics import compute_stats

        records = []
        for habit in habits:
            records.extend(habit.records)
        return compute_stats(habits, records, start, end, today=today)

    return _load
