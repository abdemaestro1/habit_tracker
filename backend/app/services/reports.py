"""Report builder.

VERBATIM PORT of the legacy `services/reports.py`.

Produces a factual, data-driven report for a selected period. The report only
states what the records show - it never invents explanations for behaviour.
"""

from __future__ import annotations

from datetime import date

from app.services.date_utils import (
    format_date,
    format_period_label,
    previous_period,
    resolve_period,
)
from app.services.statistics import (
    compare_totals,
    compute_stats,
    heatmap_days,
    trend_points,
)


def _rank_habits(summaries, key, reverse=True, minimum_scheduled=1):
    """Rank habit summaries that have at least `minimum_scheduled` days."""
    eligible = [
        s for s in summaries
        if (s.get(key) is not None and s["scheduled"] >= minimum_scheduled)
    ]
    eligible.sort(key=lambda s: s[key], reverse=reverse)
    return eligible


def _decided(entry) -> int:
    """Recorded decisions: completed + half_done + not_completed."""
    return entry["completed"] + entry.get("half_done", 0) + entry["not_completed"]


def _weekday_ranking(weekday_rows):
    ranked = [w for w in weekday_rows if w["rate"] is not None]
    ranked.sort(key=lambda w: w["rate"], reverse=True)
    return ranked


def build_report(period_id=None, start=None, end=None, habits=None, records=None,
                 today=None):
    """Build the full report payload for a period."""
    today = today or date.today()
    period = resolve_period(period_id, start=start, end=end, today=today)
    p_start, p_end = period["start"], period["end"]

    current = compute_stats(habits, records, p_start, p_end, today=today)

    # Previous equivalent period (same length, immediately before).
    prev_start, prev_end = previous_period(p_start, p_end)
    previous = compute_stats(habits, records, prev_start, prev_end, today=today)
    deltas = compare_totals(current["totals"], previous["totals"])

    summaries = current["habits"]
    ranked_best = _rank_habits(summaries, "completion_rate", reverse=True)
    ranked_worst = _rank_habits(summaries, "completion_rate", reverse=False)
    weekday_ranked = _weekday_ranking(current["weekday"])

    # Habit rows that never had a confirmed decision are excluded from the
    # "lowest completion" list (no data is not the same as poor performance).
    has_data = [s for s in summaries if _decided(s) > 0]
    worst = [s for s in ranked_worst if s in has_data]

    trends = _describe_trends(current, previous, deltas, weekday_ranked)

    return {
        "period": {
            "id": period["id"],
            "label": period["label"],
            "kind": period["kind"],
            "start": p_start.isoformat(),
            "end": p_end.isoformat(),
            "display": format_period_label(p_start, p_end),
        },
        "previous_period": {
            "start": prev_start.isoformat(),
            "end": prev_end.isoformat(),
            "display": format_period_label(prev_start, prev_end),
        },
        "totals": current["totals"],
        "previous_totals": previous["totals"],
        "deltas": deltas,
        "habits": summaries,
        "best_habits": [
            _habit_brief(s) for s in ranked_best[:5] if _decided(s) > 0
        ],
        "lowest_habits": [_habit_brief(s) for s in worst[:5]],
        "weekdays": current["weekday"],
        "most_active_weekdays": [
            {
                "name": w["name"],
                "rate": w["rate"],
                "completed": w["completed"],
                "scheduled": w["scheduled"],
            }
            for w in weekday_ranked[:3]
            if _decided(w) > 0
        ],
        "trends": trends,
        "charts": {
            "trend": trend_points(current["daily"]),
            "distribution": [
                {
                    "name": s["habit"]["name"],
                    "completed": s["completed"],
                    "half_done": s.get("half_done", 0),
                    "not_completed": s["not_completed"],
                    "skipped": s["skipped"],
                    "not_recorded": s["not_recorded"],
                    "rate": s["completion_rate"],
                }
                for s in sorted(summaries, key=lambda x: x["completed"], reverse=True)
            ],
            "heatmap": heatmap_days(current["daily"]),
            "weekday": current["weekday"],
        },
        "generated_at": today.isoformat(),
    }


def _habit_brief(summary):
    return {
        "name": summary["habit"]["name"],
        "category": summary["habit"]["category"],
        "tracking_type": summary["habit"]["tracking_type"],
        "scheduled": summary["scheduled"],
        "completed": summary["completed"],
        "half_done": summary.get("half_done", 0),
        "not_completed": summary["not_completed"],
        "skipped": summary["skipped"],
        "not_recorded": summary["not_recorded"],
        "completion_rate": summary["completion_rate"],
        "coverage": summary["coverage"],
        "attainment_rate": summary["attainment_rate"],
        "duration_minutes": summary["duration_minutes"],
        "streak_current": summary["streak_current"],
    }


def _describe_trends(current, previous, deltas, weekday_ranked):
    """Factual observations. Descriptive only - never causal."""
    totals = current["totals"]
    prev = previous["totals"]
    trends = []

    if totals["scheduled"] == 0:
        trends.append("Nothing was scheduled in this period.")
        return trends

    if totals["recorded"] == 0:
        trends.append(
            "No records were stored for this period; completion rate cannot be computed."
        )
        return trends

    # Completion rate movement.
    cur_rate = totals["completion_rate"]
    prev_rate = prev["completion_rate"]
    if cur_rate is not None and prev_rate is not None:
        diff = round(cur_rate - prev_rate, 2)
        if diff > 0:
            trends.append(
                f"Completion rate rose from {prev_rate}% in the previous period "
                f"to {cur_rate}% (+{diff} points)."
            )
        elif diff < 0:
            trends.append(
                f"Completion rate fell from {prev_rate}% in the previous period "
                f"to {cur_rate}% ({diff} points)."
            )
        else:
            trends.append(
                f"Completion rate was unchanged from the previous period ({cur_rate}%)."
            )
    elif cur_rate is not None:
        trends.append(f"Completion rate for this period is {cur_rate}%.")
    else:
        trends.append(
            "No completed/not-completed decisions were recorded, so no completion "
            "rate can be computed."
        )

    # Logging coverage.
    cov = totals["coverage"]
    if cov is not None:
        trends.append(
            f"Logging coverage is {cov}%: {totals['recorded']} of "
            f"{totals['scheduled']} scheduled entries were stored."
        )

    # Time invested.
    if totals["duration_minutes"]:
        prev_duration = prev.get("duration_minutes") or 0
        change = round(totals["duration_minutes"] - prev_duration, 2)
        direction = "increase" if change >= 0 else "decrease"
        trends.append(
            f"Total time invested in duration habits: {totals['duration_minutes']:g} minutes "
            f"({abs(change):g} minutes {direction} versus the previous period)."
        )

    # Skipped entries.
    if totals["skipped"]:
        trends.append(
            f"{totals['skipped']} scheduled entries were explicitly skipped and are "
            "excluded from the completion-rate denominator."
        )

    # Half-done (partial progress) entries.
    if totals.get("half_done"):
        trends.append(
            f"{totals['half_done']} scheduled entries were recorded as half done "
            "(partial progress): they count as recorded decisions but not as "
            "completions."
        )

    # Not recorded.
    if totals["not_recorded"]:
        trends.append(
            f"{totals['not_recorded']} scheduled entries were not recorded; they are "
            "reported as missing data rather than failures."
        )

    # Weekday observation.
    if weekday_ranked:
        best = weekday_ranked[0]
        worst_candidates = [
            w for w in reversed(weekday_ranked) if _decided(w) > 0
        ]
        line = f"Highest recorded completion rate: {best['name']} ({best['rate']}%)."
        if worst_candidates and worst_candidates[0] is not best:
            low = worst_candidates[0]
            line += f" Lowest: {low['name']} ({low['rate']}%)."
        trends.append(line)

    return trends
