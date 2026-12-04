"""Analytics routes: period statistics and chart payloads.

Faithful port of routes/analytics.py.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Query

from app.api.deps import DbSession, active_habits, load_period, load_records
from app.services.date_utils import PERIOD_PRESETS, format_period_label
from app.services.statistics import (
    compare_totals,
    compute_stats,
    heatmap_days,
    monthly_comparison,
    previous_period_stats,
    trend_points,
    weekly_comparison,
)

router = APIRouter(prefix="/api", tags=["analytics"])


@router.get("/analytics")
def api_analytics(
    db: DbSession,
    period: str | None = Query(None),
    start: str | None = Query(None),
    end: str | None = Query(None),
):
    resolved = load_period(period, start, end)

    today = date.today()
    habits = active_habits(db)
    records = load_records(db, habits)

    current = compute_stats(
        habits, records, resolved["start"], resolved["end"], today=today
    )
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
                "half_done": s.get("half_done", 0),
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

    weekly = weekly_comparison(
        habits, records, resolved["start"], resolved["end"], today=today
    )
    monthly = monthly_comparison(
        habits, records, resolved["start"], resolved["end"], today=today
    )

    return {
        "period": {
            "id": resolved["id"],
            "label": resolved["label"],
            "kind": resolved["kind"],
            "start": resolved["start"].isoformat(),
            "end": resolved["end"].isoformat(),
            "display": format_period_label(resolved["start"], resolved["end"]),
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
