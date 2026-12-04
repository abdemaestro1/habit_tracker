"""Dashboard routes: overview statistics, goals overview, upcoming events."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import DbSession, active_habits, load_records
from app.models.habit import Habit
from app.models.habit_record import STATUS_HALF_DONE, STATUS_LABELS, HabitRecord
from app.models.reminder import Reminder
from app.services.date_utils import WEEKDAY_SHORT, format_date, monday_of
from app.services.goal_progress import goal_dashboard_stats
from app.services.notification_service import deadline_indicators, list_notifications
from app.services.reminder_scheduler import upcoming_occurrences
from app.services.statistics import (
    compute_stats,
    daily_series,
    decided,
    heatmap_days,
    index_records,
    rate,
    trend_points,
)

router = APIRouter(prefix="/api", tags=["dashboard"])

HEATMAP_WEEKS = 16


@router.get("/dashboard")
def api_dashboard(db: DbSession):
    today = date.today()
    habits = active_habits(db)
    records = load_records(db, habits)

    has_any_habit = db.scalar(select(Habit.id).limit(1)) is not None
    has_any_record = db.scalar(select(HabitRecord.id).limit(1)) is not None

    # ---- Goals overview (new module) ----
    goals_overview = goal_dashboard_stats(db, today=today)

    # ---- Today's reminders + upcoming events ----
    reminders = list(
        db.scalars(select(Reminder).where(Reminder.is_enabled.is_(True)))
    )
    now = datetime.now()
    upcoming = [
        {
            "reminder_id": r.id,
            "title": r.title,
            "type": r.reminder_type,
            "at": moment.isoformat(timespec="minutes"),
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
        }
        for r, moment in upcoming_occurrences(reminders, now, horizon_days=7)
    ]
    due_today = [u for u in upcoming if u["at"][:10] == today.isoformat()]

    deadlines = deadline_indicators(db, today=today)
    unread = _unread_count(db)

    if not habits:
        return {
            "has_habits": has_any_habit,
            "has_data": False,
            "today": today.isoformat(),
            "stats": None,
            "trend": [],
            "heatmap": [],
            "week": [],
            "recent": [],
            "goals": goals_overview,
            "upcoming": upcoming,
            "due_today": due_today,
            "deadlines": deadlines,
            "unread_notifications": unread,
        }

    # Overall (all-time) statistics, from first habit creation to today.
    first_day = min(h.created_date for h in habits)
    overall = compute_stats(habits, records, first_day, today, today=today)

    # Today's numbers.
    idx = index_records(records)
    today_scheduled = [h for h in habits if h.is_scheduled_on(today)]
    today_completed = 0
    today_half = 0
    today_recorded = 0
    for h in today_scheduled:
        rec = idx.get((h.id, today))
        if rec is not None:
            today_recorded += 1
            if rec.status == "completed":
                today_completed += 1
            elif rec.status == STATUS_HALF_DONE:
                today_half += 1

    # Completion trend: last 30 calendar days.
    trend_start = max(first_day, today - timedelta(days=29))
    trend_rows = daily_series(habits, records, trend_start, today)

    # Heatmap: trailing N weeks (Monday-Sunday columns).
    heatmap_start = monday_of(today) - timedelta(weeks=HEATMAP_WEEKS - 1)
    heatmap_rows = daily_series(habits, records, heatmap_start, today)

    # Current week overview (Mon..Sun).
    week_start = monday_of(today)
    week_rows = daily_series(
        habits, records, week_start, week_start + timedelta(days=6)
    )

    # Recent activity (latest edits).
    recent = []
    if records:
        rows = sorted(records, key=lambda r: r.updated_at or r.created_at,
                      reverse=True)[:12]
        habit_map = {h.id: h for h in habits}
        for record in rows:
            habit = habit_map.get(record.habit_id)
            if habit is None:
                continue
            recent.append(
                {
                    "habit_id": habit.id,
                    "habit_name": habit.name,
                    "date": record.date.isoformat(),
                    "date_label": format_date(record.date),
                    "status": record.status,
                    "status_label": STATUS_LABELS.get(record.status, record.status),
                    "value": record.value,
                    "unit": habit.target_unit or "",
                    "updated_at": record.updated_at.isoformat()
                    if record.updated_at
                    else None,
                    "is_demo": bool(record.is_demo),
                }
            )

    totals = overall["totals"]
    stats = {
        "active_habits": totals["habits"],
        "today_scheduled": len(today_scheduled),
        "today_completed": today_completed,
        "today_half": today_half,
        "today_remaining": len(today_scheduled) - today_completed,
        "today_recorded": today_recorded,
        "completion_rate": totals["completion_rate"],
        "coverage": totals["coverage"],
        "total_duration_minutes": totals["duration_minutes"],
        "avg_duration_minutes": totals["avg_duration_minutes"],
        "streak_current": totals["streaks"]["current"],
        "streak_longest": totals["streaks"]["longest"],
        "total_completed": totals["completed"],
        "total_scheduled": totals["scheduled"],
        "total_not_recorded": totals["not_recorded"],
        "first_day": first_day.isoformat(),
    }

    return {
        "has_habits": True,
        "has_data": has_any_record,
        "today": today.isoformat(),
        "today_label": format_date(today),
        "stats": stats,
        "trend": trend_points(trend_rows),
        "heatmap": heatmap_days(heatmap_rows),
        "heatmap_weeks": HEATMAP_WEEKS,
        "week": [
            {
                "date": row["date"],
                "label": WEEKDAY_SHORT[date.fromisoformat(row["date"]).weekday()],
                "completed": row["completed"],
                "scheduled": row["scheduled"],
                "recorded": row["completed"]
                + row.get("half_done", 0)
                + row["not_completed"]
                + row["skipped"],
                "rate": row["rate"],
            }
            for row in week_rows
        ],
        "recent": recent,
        "goals": goals_overview,
        "upcoming": upcoming,
        "due_today": due_today,
        "deadlines": deadlines,
        "unread_notifications": unread,
    }


@router.get("/dashboard/week")
def api_week(db: DbSession):
    """Weekly completion series for the dashboard chart (last 8 ISO weeks)."""
    today = date.today()
    habits = active_habits(db)
    records = load_records(db, habits)
    start = monday_of(today) - timedelta(weeks=7)
    rows = daily_series(habits, records, start, today)

    weeks: list[dict] = []
    current = None
    for row in rows:
        day = date.fromisoformat(row["date"])
        monday = monday_of(day)
        if current is None or current["week_start"] != monday.isoformat():
            current = {
                "week_start": monday.isoformat(),
                "label": WEEKDAY_SHORT[monday.weekday()],
                "scheduled": 0,
                "completed": 0,
                "half_done": 0,
                "not_completed": 0,
                "skipped": 0,
                "not_recorded": 0,
            }
            weeks.append(current)
        for key in ("scheduled", "completed", "half_done", "not_completed",
                    "skipped", "not_recorded"):
            current[key] += row.get(key, 0)
    for w in weeks:
        w["rate"] = rate(w["completed"], decided(w["not_completed"], w["half_done"]))
    return {"weeks": weeks}


def _unread_count(db: DbSession) -> int:
    from app.services.notification_service import unread_count

    return unread_count(db)
