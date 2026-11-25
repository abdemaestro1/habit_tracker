"""Shared fixtures for the ActionLog test suite."""

import os
import sys
from datetime import datetime

import pytest

# Make the project root importable regardless of how pytest is invoked.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Tell app.py not to auto-create the real database when imported by tests.
os.environ["ACTIONLOG_TESTING"] = "1"


@pytest.fixture()
def app(tmp_path):
    """A fresh application with an isolated temporary database."""
    from app import create_app

    db_path = tmp_path / "test.db"
    application = create_app(f"sqlite:///{db_path}", testing=True)
    yield application


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def db():
    """The global scoped session, cleaned up after each test."""
    from models import db_session

    yield db_session
    db_session.remove()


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
        from models.habit import Habit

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
        from models.habit_record import HabitRecord

        record = HabitRecord(
            habit_id=habit.id,
            date=day,
            status=status,
            value=value,
            target_value=(
                target if target is not None else habit.target_value
            ),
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
        from services.statistics import compute_stats

        records = []
        for habit in habits:
            records.extend(habit.records)
        return compute_stats(habits, records, start, end, today=today)

    return _load
