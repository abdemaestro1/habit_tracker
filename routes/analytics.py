"""Analytics routes: period statistics and chart payloads."""

from __future__ import annotations

from datetime import date

from flask import Blueprint, jsonify, render_template, request

from models import db_session
from models.habit import Habit
from models.habit_record import HabitRecord
from services.date_utils import PERIOD_PRESETS, PeriodError, format_period_label, resolve_period
from services.statistics import (
    compare_totals,
    compute_stats,
    heatmap_days,
    monthly_comparison,
    previous_period_stats,
    trend_points,
    weekly_comparison,
)

analytics_bp = Blueprint("analytics", __name__)


@analytics_bp.route("/analytics")
def page():
    return render_template("analytics.html", period_presets=PERIOD_PRESETS)


def _load_period():
    period_id = request.args.get("period")
    start = request.args.get("start")
    end = request.args.get("end")
    if not period_id:
        period_id = "custom" if (start or end) else "last_30_days"
    return resolve_period(period_id, start=start, end=end)


@analytics_bp.route("/api/analytics")
def api_analytics():
    try:
        period = _load_period()
    except PeriodError as exc:
        return jsonify({"errors": [str(exc)]}), 400

    today = date.today()
    habits = db_session.query(Habit).filter(Habit.is_archived.is_(False)).all()
    habit_ids = [h.id for h in habits]
    records = []
    if habit_ids:
        records = (
            db_session.query(HabitRecord)
            .filter(HabitRecord.habit_id.in_(habit_ids))
            .all()
        )

    current = compute_stats(habits, records, period["start"], period["end"], today=today)
    previous = previous_period_stats(current, habits, records, today=today)
    deltas = compare_totals(current["totals"], previous["totals"])

    prev_start, prev_end = previous["start"], previous["end"]

    # Per-habit time investment (duration habits only).
    time_investment = [
        {
            "name": s["habit"]["name"],
            "minutes": s["duration_minutes"],
            "sessions": s["duration_sessions"],
            "avg": (
                round(s["duration_minutes"] / s["duration_sessions"], 2)
                if s["duration_sessions"]
                else None
            ),
        }
        for s in current["habits"]
        if s["duration_minutes"] > 0
    ]
    time_investment.sort(key=lambda x: x["minutes"], reverse=True)

    # Activity distribution: completed actions per habit.
    distribution = sorted(
        [
            {
                "name": s["habit"]["name"],
                "completed": s["completed"],
                "not_completed": s["not_completed"],
                "skipped": s["skipped"],
                "not_recorded": s["not_recorded"],
                "rate": s["completion_rate"],
            }
            for s in current["habits"]
        ],
        key=lambda x: x["completed"],
        reverse=True,
    )

    weekly = weekly_comparison(habits, records, period["start"], period["end"], today=today)
    monthly = monthly_comparison(habits, records, period["start"], period["end"], today=today)

    return jsonify(
        {
            "period": {
                "id": period["id"],
                "label": period["label"],
                "kind": period["kind"],
                "start": period["start"].isoformat(),
                "end": period["end"].isoformat(),
                "display": format_period_label(period["start"], period["end"]),
            },
            "previous_period": {
                "start": prev_start,
                "end": prev_end,
                "display": format_period_label(
                    date.fromisoformat(prev_start), date.fromisoformat(prev_end)
                ),
            },
            "totals": current["totals"],
            "previous_totals": previous["totals"],
            "deltas": deltas,
            "habits": current["habits"],
            "daily": current["daily"],
            "weekday": current["weekday"],
            "weekly": weekly,
            "monthly": monthly,
            "distribution": distribution,
            "time_investment": time_investment,
            "charts": {
                "trend": trend_points(current["daily"]),
                "heatmap": heatmap_days(current["daily"]),
            },
            "presets": PERIOD_PRESETS,
        }
    )
