"""Calendar API: unified events for the interactive calendar.

Event categories (spec section 7):
  habit_scheduled  — a habit is expected on that date (NOT a completion)
  habit_completed  — the habit was recorded completed on that date
  habit_half       — recorded half_done (partial progress) on that date
  habit_missed     — recorded not_completed on that date
  habit_skipped    — explicitly skipped
  goal_deadline    — goal deadline date
  milestone_deadline — milestone deadline date
  reminder         — scheduled reminder occurrence

An unrecorded scheduled day is returned as `habit_scheduled` with
`recorded: false`, so "unrecorded" stays distinguishable from "missed".
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.deps import DbSession, api_error, active_habits, load_records
from app.models.goal import Goal
from app.models.habit_record import HabitRecord
from app.models.milestone import Milestone
from app.models.reminder import Reminder
from app.services.date_utils import PeriodError, parse_date
from app.services.statistics import index_records

router = APIRouter(prefix="/api", tags=["calendar"])

MAX_DAYS = 400

# Which event types exist (drives the filter UI).
EVENT_TYPES = [
    "habit_scheduled",
    "habit_completed",
    "habit_half",
    "habit_missed",
    "habit_skipped",
    "goal_deadline",
    "milestone_deadline",
    "reminder",
]


@router.get("/calendar")
def calendar_events(
    db: DbSession,
    start: str = Query(..., description="YYYY-MM-DD"),
    end: str = Query(..., description="YYYY-MM-DD"),
    types: str | None = Query(None, description="comma-separated event types"),
    habit_ids: str | None = Query(None, description="comma-separated habit ids"),
    category_id: int | None = Query(None),
    include_archived_goals: bool = Query(False),
):
    try:
        start_d = parse_date(start, "start date")
        end_d = parse_date(end, "end date")
    except PeriodError as exc:
        raise api_error(str(exc)) from exc
    if start_d > end_d:
        raise api_error("Start date must be on or before the end date.")
    if (end_d - start_d).days > MAX_DAYS:
        raise api_error(f"Date range too large (max {MAX_DAYS} days).")

    wanted_types = (
        {t.strip() for t in types.split(",") if t.strip()}
        if types
        else set(EVENT_TYPES)
    )
    wanted_habits = (
        {int(x) for x in habit_ids.split(",") if x.strip().isdigit()}
        if habit_ids
        else None
    )

    events: list[dict] = []

    # ---- Habit events --------------------------------------------------
    habits = active_habits(db)
    if wanted_habits is not None:
        habits = [h for h in habits if h.id in wanted_habits]
    if category_id is not None:
        habits = [h for h in habits if h.category_id == category_id]

    if habits and (wanted_types & {
        "habit_scheduled", "habit_completed", "habit_half",
        "habit_missed", "habit_skipped"
    }):
        records = list(
            db.scalars(
                select(HabitRecord).where(
                    HabitRecord.habit_id.in_([h.id for h in habits]),
                    HabitRecord.date >= start_d,
                    HabitRecord.date <= end_d,
                )
            )
        )
        idx = index_records(records)

        for habit in habits:
            # Walk the range once per habit (personal-scale data).
            day = max(start_d, habit.created_date)
            while day <= end_d:
                if habit.is_scheduled_on(day):
                    rec = idx.get((habit.id, day))
                    if rec is None:
                        if "habit_scheduled" in wanted_types:
                            events.append(
                                {
                                    "id": f"hs:{habit.id}:{day.isoformat()}",
                                    "type": "habit_scheduled",
                                    "title": habit.name,
                                    "date": day.isoformat(),
                                    "habit_id": habit.id,
                                    "category": habit.category_name,
                                    "recorded": False,
                                    "color": "scheduled",
                                }
                            )
                    elif rec.status == "completed":
                        if "habit_completed" in wanted_types:
                            events.append(
                                {
                                    "id": f"hc:{habit.id}:{day.isoformat()}",
                                    "type": "habit_completed",
                                    "title": habit.name,
                                    "date": day.isoformat(),
                                    "habit_id": habit.id,
                                    "category": habit.category_name,
                                    "recorded": True,
                                    "value": rec.value,
                                    "color": "completed",
                                }
                            )
                    elif rec.status == "half_done":
                        if "habit_half" in wanted_types:
                            events.append(
                                {
                                    "id": f"hh:{habit.id}:{day.isoformat()}",
                                    "type": "habit_half",
                                    "title": f"{habit.name} (half done)",
                                    "date": day.isoformat(),
                                    "habit_id": habit.id,
                                    "category": habit.category_name,
                                    "recorded": True,
                                    "value": rec.value,
                                    "color": "half",
                                }
                            )
                    elif rec.status == "not_completed":
                        if "habit_missed" in wanted_types:
                            events.append(
                                {
                                    "id": f"hm:{habit.id}:{day.isoformat()}",
                                    "type": "habit_missed",
                                    "title": habit.name,
                                    "date": day.isoformat(),
                                    "habit_id": habit.id,
                                    "category": habit.category_name,
                                    "recorded": True,
                                    "value": rec.value,
                                    "color": "missed",
                                }
                            )
                    elif rec.status == "skipped":
                        if "habit_skipped" in wanted_types:
                            events.append(
                                {
                                    "id": f"hs:{habit.id}:{day.isoformat()}",
                                    "type": "habit_skipped",
                                    "title": f"{habit.name} (skipped)",
                                    "date": day.isoformat(),
                                    "habit_id": habit.id,
                                    "category": habit.category_name,
                                    "recorded": True,
                                    "color": "skipped",
                                }
                            )
                day += timedelta(days=1)

    # ---- Goal deadlines ------------------------------------------------
    if "goal_deadline" in wanted_types:
        stmt = select(Goal).where(
            Goal.deadline.isnot(None),
            Goal.deadline >= start_d,
            Goal.deadline <= end_d,
        )
        if not include_archived_goals:
            stmt = stmt.where(Goal.is_archived.is_(False))
        for goal in db.scalars(stmt):
            events.append(
                {
                    "id": f"gd:{goal.id}",
                    "type": "goal_deadline",
                    "title": goal.title,
                    "date": goal.deadline.isoformat(),
                    "goal_id": goal.id,
                    "category": goal.category.name if goal.category else None,
                    "color": "goal",
                    "status": goal.effective_status,
                }
            )

    # ---- Milestone deadlines ------------------------------------------
    if "milestone_deadline" in wanted_types:
        stmt = (
            select(Milestone, Goal)
            .join(Goal, Milestone.goal_id == Goal.id)
            .where(
                Milestone.deadline.isnot(None),
                Milestone.deadline >= start_d,
                Milestone.deadline <= end_d,
                Milestone.is_completed.is_(False),
            )
        )
        if not include_archived_goals:
            stmt = stmt.where(Goal.is_archived.is_(False))
        for ms, goal in db.execute(stmt).all():
            events.append(
                {
                    "id": f"md:{ms.id}",
                    "type": "milestone_deadline",
                    "title": ms.title,
                    "date": ms.deadline.isoformat(),
                    "goal_id": goal.id,
                    "milestone_id": ms.id,
                    "goal_title": goal.title,
                    "color": "milestone",
                    "overdue": ms.is_overdue,
                }
            )

    # ---- Reminders -----------------------------------------------------
    if "reminder" in wanted_types:
        from app.services.reminder_scheduler import occurrences_between

        reminders = list(db.scalars(select(Reminder)))
        window_start = datetime(start_d.year, start_d.month, start_d.day)
        window_end = datetime(end_d.year, end_d.month, end_d.day, 23, 59, 59)
        for reminder in reminders:
            if not reminder.is_enabled or reminder.status == "cancelled":
                continue
            for moment in occurrences_between(reminder, window_start, window_end):
                events.append(
                    {
                        "id": f"rd:{reminder.id}:{moment.isoformat(timespec='minutes')}",
                        "type": "reminder",
                        "title": reminder.title,
                        "date": moment.date().isoformat(),
                        "time": moment.strftime("%H:%M"),
                        "reminder_id": reminder.id,
                        "entity_type": reminder.entity_type,
                        "entity_id": reminder.entity_id,
                        "color": "reminder",
                    }
                )

    events.sort(key=lambda e: (e["date"], e.get("time") or ""))
    return {
        "start": start_d.isoformat(),
        "end": end_d.isoformat(),
        "events": events,
        "event_types": EVENT_TYPES,
        "counts": _count_by_type(events),
    }


def _count_by_type(events: list[dict]) -> dict:
    counts: dict[str, int] = {}
    for e in events:
        counts[e["type"]] = counts.get(e["type"], 0) + 1
    return counts
