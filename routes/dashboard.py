"""Dashboard routes: overview statistics and live update feed."""

from __future__ import annotations

from datetime import date, timedelta

from flask import Blueprint, jsonify, render_template, request

from models import db_session
from models.habit import Habit
from models.habit_record import HabitRecord, STATUS_LABELS
from services.date_utils import WEEKDAY_SHORT, format_date, monday_of
from services.statistics import (
    compute_stats,
    daily_series,
    heatmap_days,
    index_records,
    overall_streak,
    rate,
    scheduled_dates,
    trend_points,
)

dashboard_bp = Blueprint("dashboard", __name__)

HEATMAP_WEEKS = 16  # trailing weeks shown on the dashboard calendar


@dashboard_bp.route("/")
def page():
    return render_template("dashboard.html")


@dashboard_bp.route("/api/dashboard")
def api_dashboard():
    today = date.today()
    habits = (
        db_session.query(Habit).filter(Habit.is_archived.is_(False)).all()
    )
    habit_ids = [h.id for h in habits]
    records = []
    if habit_ids:
        records = (
            db_session.query(HabitRecord)
            .filter(HabitRecord.habit_id.in_(habit_ids))
            .all()
        )

    has_any_habit = db_session.query(Habit).first() is not None
    has_any_record = db_session.query(HabitRecord).first() is not None

    if not habits:
        return jsonify(
            {
                "has_habits": has_any_habit,
                "has_data": False,
                "today": today.isoformat(),
                "stats": None,
                "trend": [],
                "heatmap": [],
                "week": [],
                "recent": [],
            }
        )

    # Overall (all-time) statistics, from first habit creation to today.
    first_day = min(h.created_date for h in habits)
    overall = compute_stats(habits, records, first_day, today, today=today)

    # Today's numbers.
    idx = index_records(records)
    today_scheduled = [h for h in habits if h.is_scheduled_on(today)]
    today_completed = 0
    today_recorded = 0
    for h in today_scheduled:
        rec = idx.get((h.id, today))
        if rec is not None:
            today_recorded += 1
            if rec.status == "completed":
                today_completed += 1

    # Completion trend: last 30 calendar days.
    trend_start = max(first_day, today - timedelta(days=29))
    trend_rows = daily_series(habits, records, trend_start, today)

    # Heatmap: trailing N weeks (Monday-Sunday columns). The full grid is
    # always shown so the layout is stable; days before the first habit are
    # simply empty (they have no data).
    heatmap_start = monday_of(today) - timedelta(weeks=HEATMAP_WEEKS - 1)
    heatmap_rows = daily_series(habits, records, heatmap_start, today)

    # Current week overview (Mon..Sun), including future days as empty.
    week_start = monday_of(today)
    week_rows = daily_series(habits, records, week_start, week_start + timedelta(days=6))

    # Recent activity (latest edits).
    recent = []
    if habit_ids:
        rows = (
            db_session.query(HabitRecord, Habit)
            .join(Habit, HabitRecord.habit_id == Habit.id)
            .filter(HabitRecord.habit_id.in_(habit_ids))
            .order_by(HabitRecord.updated_at.desc())
            .limit(12)
            .all()
        )
        for record, habit in rows:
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

    return jsonify(
        {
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
                    + row["not_completed"]
                    + row["skipped"],
                    "rate": row["rate"],
                }
                for row in week_rows
            ],
            "recent": recent,
        }
    )


@dashboard_bp.route("/api/page")
def api_page():
    """Return minimal page payload used by common.js loadPage()
       to bootstrap each SPA without full HTML reload."""
    from urllib.parse import unquote

    slug = unquote(request.args.get("slug", ""))
    allowed = ("dashboard", "tracker", "analytics", "reports", "habits", "settings")
    if slug not in allowed:
        return jsonify({"error": f"unknown page: {slug}"}), 400

    # Reuse the same machinery as /api/dashboard — just ask for it
    # and strip fields each page doesn't need.  For now return a
    # minimal payload with the today date and completion_rate so the
    # onboarding banner and theme work before the first real data load.
    today = date.today()
    habits = db_session.query(Habit).filter(Habit.is_archived.is_(False)).all()
    has_any_record = db_session.query(HabitRecord).first() is not None

    return jsonify({
        "slug": slug,
        "data": {
            "has_habits": len(habits) > 0,
            "has_data": has_any_record,
            "today": today.isoformat(),
            "stats": {"completion_rate": None},
            "trend": [],
            "heatmap": [],
            "week": [],
            "recent": [],
        },
        "meta": {"note": "initial stub — will be replaced by /api/dashboard payload"},
    })