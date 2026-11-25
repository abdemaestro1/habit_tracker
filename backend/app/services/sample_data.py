"""Optional sample-data generator.

VERBATIM PORT of the legacy `services/sample_data.py` (db session passed
explicitly). All generated rows are flagged with is_demo = True so they are
clearly identified as demonstration data and can be removed with one click
(see Settings -> Sample data).
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.habit import Habit
from app.models.habit_record import (
    STATUS_COMPLETED,
    STATUS_NOT_COMPLETED,
    STATUS_SKIPPED,
    HabitRecord,
)

# name, category, type, target, unit, weekdays (None = daily), base success rate
SAMPLE_HABITS = [
    ("Practice mathematics", "Mathematics", "duration", 45, "minutes", None, 0.72),
    ("Study Python", "Programming", "duration", 60, "minutes", None, 0.65),
    ("Solve exercises", "Programming", "count", 5, "", None, 0.60),
    ("Read pages", "Education", "quantity", 20, "pages", None, 0.55),
    ("Morning workout", "Physical Activity", "boolean", None, "", None, 0.50),
    ("Journal entry", "Personal Development", "boolean", None, "", None, 0.68),
    ("Review lecture notes", "Education", "duration", 30, "minutes",
     [0, 1, 2, 3, 4], 0.62),
    ("Meditate", "Personal Development", "duration", 10, "minutes", None, 0.58),
]


def has_demo_data(db: Session) -> bool:
    habit = db.scalar(select(Habit).where(Habit.is_demo.is_(True)).limit(1))
    if habit is not None:
        return True
    record = db.scalar(select(HabitRecord).where(HabitRecord.is_demo.is_(True)).limit(1))
    return record is not None


def generate(db: Session, days: int = 90, seed: int = 1234,
             today: date | None = None) -> None:
    """Create demo habits and records for the last `days` days."""
    clear(db)
    today = today or date.today()
    rng = random.Random(seed)

    created = datetime.now() - timedelta(days=days + 1)

    for name, cat_name, ttype, target, unit, weekdays, base in SAMPLE_HABITS:
        category = db.scalar(select(Category).where(Category.name == cat_name))
        habit = Habit(
            name=name,
            description="Sample habit created by the demo data generator.",
            category_id=category.id if category else None,
            tracking_type=ttype,
            target_value=target,
            target_unit=unit or "",
            schedule_type="weekly" if weekdays else "daily",
            created_at=created,
            is_demo=True,
        )
        if weekdays:
            habit.weekday_list = weekdays
        db.add(habit)
        db.flush()

        for offset in range(days, -1, -1):
            day = today - timedelta(days=offset)
            if not habit.is_scheduled_on(day):
                continue

            # Weekday effect: weekdays are a bit more reliable for study habits.
            success = base + (0.06 if day.weekday() < 5 else -0.08)
            roll = rng.random()

            if roll > success + 0.18:
                continue  # not recorded (no row) - realistic logging gaps

            if roll > success:
                status = (
                    STATUS_SKIPPED if rng.random() < 0.4 else STATUS_NOT_COMPLETED
                )
            elif roll < success * 0.25:
                status = STATUS_NOT_COMPLETED  # partial progress
            else:
                status = STATUS_COMPLETED

            value = None
            if ttype == "duration" and target:
                if status == STATUS_COMPLETED:
                    value = target + rng.choice([0, 0, 0, 5, -5])
                else:
                    value = max(0, round(target * rng.uniform(0.2, 0.8)))
            elif ttype == "count" and target:
                if status == STATUS_COMPLETED:
                    value = target + rng.choice([0, 0, 1])
                else:
                    value = max(0, int(target * rng.uniform(0.2, 0.8)))
            elif ttype == "quantity" and target:
                if status == STATUS_COMPLETED:
                    value = target + rng.choice([0, 0, 2])
                else:
                    value = max(0, round(target * rng.uniform(0.2, 0.8), 1))

            db.add(
                HabitRecord(
                    habit_id=habit.id,
                    date=day,
                    status=status,
                    value=value,
                    target_value=target,
                    notes="",
                    created_at=datetime.combine(day, datetime.min.time()).replace(
                        hour=20
                    ),
                    is_demo=True,
                )
            )

    db.commit()


def clear(db: Session) -> None:
    """Delete every demo record and demo habit. Keeps user data untouched."""
    demo_records = list(
        db.scalars(select(HabitRecord).where(HabitRecord.is_demo.is_(True)))
    )
    for record in demo_records:
        db.delete(record)
    demo_habits = list(
        db.scalars(select(Habit).where(Habit.is_demo.is_(True)))
    )
    for habit in demo_habits:
        db.delete(habit)
    db.commit()
