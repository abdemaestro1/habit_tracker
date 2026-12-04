"""Personal productivity insights — deterministic, explainable, data-driven.

Rules (spec section 10):

* Every insight is derived from actual records via the shared statistics
  engine — no invented explanations, no personality/health claims.
* Each insight carries its underlying numbers and comparison period.
* Insights with insufficient data are omitted rather than guessed.
* No external AI dependency.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.goal import Goal
from app.models.habit import Habit
from app.models.habit_record import HabitRecord
from app.models.milestone import Milestone
from app.services.date_utils import previous_period, resolve_period
from app.services.statistics import compute_stats

# Minimum data before we state anything about a habit.
MIN_SCHEDULED_FOR_CLAIM = 3


def _load(db: Session, start: date, end: date) -> tuple[list[Habit], list[HabitRecord]]:
    habits = list(db.scalars(select(Habit).where(Habit.is_archived.is_(False))))
    if not habits:
        return [], []
    ids = [h.id for h in habits]
    records = list(
        db.scalars(
            select(HabitRecord).where(
                HabitRecord.habit_id.in_(ids),
                HabitRecord.date.between(start, end),
            )
        )
    )
    # Streaks need full history; load everything for the involved habits when
    # the window is small (personal-scale data).
    if (end - start).days <= 400:
        records = list(
            db.scalars(select(HabitRecord).where(HabitRecord.habit_id.in_(ids)))
        )
    return habits, records


def generate_insights(
    db: Session,
    period_id: str = "last_7_days",
    start: date | None = None,
    end: date | None = None,
    today: date | None = None,
) -> dict:
    """Return a list of factual insights for the selected period."""
    today = today or date.today()
    period = resolve_period(period_id, start=start, end=end, today=today)
    p_start, p_end = period["start"], period["end"]

    habits, records = _load(db, p_start, p_end)

    insights: list[dict] = []
    note: str | None = None
    previous_period_info = None

    if not habits:
        # Goal/deadline insights are still relevant without habits.
        note = "No active habits yet."
    else:
        current = compute_stats(habits, records, p_start, p_end, today=today)
        prev_start, prev_end = previous_period(p_start, p_end)
        previous = compute_stats(habits, records, prev_start, prev_end, today=today)
        previous_period_info = {
            "start": prev_start.isoformat(),
            "end": prev_end.isoformat(),
        }

        insights.extend(_consistency_insights(current))
        insights.extend(_weekday_insights(current))
        insights.extend(
            _trend_insights(current, previous, p_start, p_end, prev_start, prev_end)
        )

    insights.extend(_deadline_insights(db, today))

    result = {
        "period": _period_dict(period),
        "insights": insights,
        "generated_at": today.isoformat(),
    }
    if previous_period_info is not None:
        result["previous_period"] = previous_period_info
    if note is not None:
        result["note"] = note
    return result


def _period_dict(period: dict) -> dict:
    return {
        "id": period["id"],
        "label": period["label"],
        "start": period["start"].isoformat(),
        "end": period["end"].isoformat(),
    }


def _mk(kind: str, text: str, numbers: dict, severity: str = "info") -> dict:
    return {"kind": kind, "text": text, "numbers": numbers, "severity": severity}


def _decided(entry: dict) -> int:
    """Recorded decisions for an entry: completed + half_done + not_completed.

    A half-done record is a decision that the habit was not completed in full,
    so it belongs in every "X of Y recorded days" denominator.
    """
    return entry["completed"] + entry.get("half_done", 0) + entry["not_completed"]


# ----------------------------------------------------------------------
# Consistency: most / least consistent habits
# ----------------------------------------------------------------------
def _consistency_insights(current: dict) -> list[dict]:
    out: list[dict] = []
    eligible = [
        s
        for s in current["habits"]
        if s["scheduled"] >= MIN_SCHEDULED_FOR_CLAIM and _decided(s) > 0
    ]
    if len(eligible) < 2:
        # Still allow a single-habit statement when it has real data.
        if len(eligible) == 1:
            s = eligible[0]
            out.append(
                _mk(
                    "consistency",
                    f"{s['habit']['name']} was completed on {s['completed']} of "
                    f"{_decided(s)} recorded scheduled "
                    f"day(s) in this period ({s['completion_rate']}%).",
                    {
                        "habit": s["habit"]["name"],
                        "completed": s["completed"],
                        "decided": _decided(s),
                        "rate": s["completion_rate"],
                        "scheduled": s["scheduled"],
                    },
                )
            )
        return out

    ranked = sorted(eligible, key=lambda s: s["completion_rate"], reverse=True)
    best, worst = ranked[0], ranked[-1]

    out.append(
        _mk(
            "consistency",
            f"Most consistent: {best['habit']['name']} at "
            f"{best['completion_rate']}% "
            f"({best['completed']} of {_decided(best)} "
            f"recorded scheduled days).",
            {
                "habit": best["habit"]["name"],
                "rate": best["completion_rate"],
                "completed": best["completed"],
                "decided": _decided(best),
            },
        )
    )
    if worst is not best and worst["completion_rate"] is not None:
        out.append(
            _mk(
                "consistency",
                f"Needs attention: {worst['habit']['name']} at "
                f"{worst['completion_rate']}% "
                f"({worst['completed']} of "
                f"{_decided(worst)} "
                f"recorded scheduled days).",
                {
                    "habit": worst["habit"]["name"],
                    "rate": worst["completion_rate"],
                    "completed": worst["completed"],
                    "decided": _decided(worst),
                },
                severity="warning",
            )
        )

    # Coverage: habits that were mostly not recorded this period.
    low_coverage = [
        s
        for s in current["habits"]
        if s["scheduled"] >= MIN_SCHEDULED_FOR_CLAIM
        and s["coverage"] is not None
        and s["coverage"] < 50
    ]
    for s in low_coverage[:2]:
        out.append(
            _mk(
                "coverage",
                f"{s['habit']['name']} was logged on only {s['recorded']} of "
                f"{s['scheduled']} scheduled days ({s['coverage']}% coverage); "
                "missing days are reported as missing data, not failures.",
                {
                    "habit": s["habit"]["name"],
                    "recorded": s["recorded"],
                    "scheduled": s["scheduled"],
                    "coverage": s["coverage"],
                },
                severity="warning",
            )
        )
    return out


# ----------------------------------------------------------------------
# Weekdays
# ----------------------------------------------------------------------
def _weekday_insights(current: dict) -> list[dict]:
    out: list[dict] = []
    rows = [w for w in current["weekday"] if _decided(w) > 0]
    if len(rows) < 3:
        return out
    ranked = sorted(rows, key=lambda w: w["rate"], reverse=True)
    best, worst = ranked[0], ranked[-1]
    out.append(
        _mk(
            "weekday",
            f"{best['name']} had the highest completion rate in this period "
            f"({best['rate']}%).",
            {"weekday": best["name"], "rate": best["rate"],
             "completed": best["completed"], "scheduled": best["scheduled"]},
        )
    )
    if worst is not best:
        out.append(
            _mk(
                "weekday",
                f"{worst['name']} had the lowest completion rate in this period "
                f"({worst['rate']}%).",
                {"weekday": worst["name"], "rate": worst["rate"],
                 "completed": worst["completed"], "scheduled": worst["scheduled"]},
                severity="warning",
            )
        )
    return out


# ----------------------------------------------------------------------
# Period-over-period movement
# ----------------------------------------------------------------------
def _trend_insights(current, previous, p_start, p_end, prev_start, prev_end) -> list[dict]:
    out: list[dict] = []
    cur_t, prev_t = current["totals"], previous["totals"]

    # Overall completion-rate movement.
    if cur_t["completion_rate"] is not None and prev_t["completion_rate"] is not None:
        diff = round(cur_t["completion_rate"] - prev_t["completion_rate"], 2)
        if abs(diff) >= 0.01:
            direction = "increased" if diff > 0 else "decreased"
            out.append(
                _mk(
                    "trend",
                    f"Completion rate {direction} from {prev_t['completion_rate']}% "
                    f"({prev_start.isoformat()} – {prev_end.isoformat()}) to "
                    f"{cur_t['completion_rate']}% "
                    f"({p_start.isoformat()} – {p_end.isoformat()}), "
                    f"{'+' if diff > 0 else ''}{diff} points.",
                    {
                        "current_rate": cur_t["completion_rate"],
                        "previous_rate": prev_t["completion_rate"],
                        "delta": diff,
                        "current_period": [p_start.isoformat(), p_end.isoformat()],
                        "previous_period": [prev_start.isoformat(), prev_end.isoformat()],
                    },
                    severity="info" if diff > 0 else "warning",
                )
            )

    # Duration movement per habit.
    for s in current["habits"]:
        if s["habit"]["tracking_type"] != "duration" or s["duration_minutes"] <= 0:
            continue
        prev_summary = next(
            (p for p in previous["habits"] if p["habit_id"] == s["habit_id"]), None
        )
        prev_minutes = prev_summary["duration_minutes"] if prev_summary else 0.0
        change = round(s["duration_minutes"] - prev_minutes, 2)
        if abs(change) < 1:
            continue
        direction = "increased" if change > 0 else "decreased"
        out.append(
            _mk(
                "trend",
                f"Time spent on {s['habit']['name']} {direction} from "
                f"{prev_minutes:g} to {s['duration_minutes']:g} minutes "
                f"compared with the previous period.",
                {
                    "habit": s["habit"]["name"],
                    "current_minutes": s["duration_minutes"],
                    "previous_minutes": prev_minutes,
                    "delta": change,
                },
                severity="info" if change > 0 else "warning",
            )
        )

    # Improving / declining habits (rate movement with enough data on both sides).
    movements = []
    for s in current["habits"]:
        if s["completion_rate"] is None or s["scheduled"] < MIN_SCHEDULED_FOR_CLAIM:
            continue
        prev_summary = next(
            (p for p in previous["habits"] if p["habit_id"] == s["habit_id"]), None
        )
        if prev_summary is None or prev_summary["completion_rate"] is None:
            continue
        if prev_summary["scheduled"] < MIN_SCHEDULED_FOR_CLAIM:
            continue
        delta = round(s["completion_rate"] - prev_summary["completion_rate"], 2)
        if abs(delta) < 10:
            continue
        movements.append((s, prev_summary["completion_rate"], delta))
    movements.sort(key=lambda item: item[2], reverse=True)
    if movements:
        top, prev_rate, delta = movements[0]
        if delta > 0:
            text = (
                f"{top['habit']['name']} improved the most: "
                f"{prev_rate}% → {top['completion_rate']}% (+{delta} points)."
            )
        else:
            text = (
                f"{top['habit']['name']} declined the most: "
                f"{prev_rate}% → {top['completion_rate']}% ({delta} points)."
            )
        out.append(
            _mk(
                "trend",
                text,
                {
                    "habit": top["habit"]["name"],
                    "delta": delta,
                    "previous_rate": prev_rate,
                    "current_rate": top["completion_rate"],
                },
                severity="info" if delta > 0 else "warning",
            )
        )
    return out


# ----------------------------------------------------------------------
# Deadlines (goals / milestones)
# ----------------------------------------------------------------------
def _deadline_insights(db: Session, today: date) -> list[dict]:
    out: list[dict] = []
    horizon = today + timedelta(days=7)

    milestones = list(
        db.scalars(
            select(Milestone)
            .join(Goal, Milestone.goal_id == Goal.id)
            .where(Goal.is_archived.is_(False), Milestone.is_completed.is_(False))
        )
    )
    due_soon = [m for m in milestones if m.deadline and today <= m.deadline <= horizon]
    overdue_ms = [m for m in milestones if m.is_overdue]

    if len(due_soon) >= 1:
        out.append(
            _mk(
                "deadline",
                f"{len(due_soon)} milestone(s) have deadlines within the next "
                f"seven days.",
                {"count": len(due_soon),
                 "titles": [m.title for m in due_soon[:5]],
                 "window": [today.isoformat(), horizon.isoformat()]},
                severity="warning",
            )
        )
    if overdue_ms:
        out.append(
            _mk(
                "deadline",
                f"{len(overdue_ms)} milestone(s) are overdue: "
                + ", ".join(m.title for m in overdue_ms[:3]) + ".",
                {"count": len(overdue_ms),
                 "titles": [m.title for m in overdue_ms[:5]]},
                severity="error",
            )
        )

    goals = list(
        db.scalars(select(Goal).where(Goal.is_archived.is_(False)))
    )
    overdue_goals = [g for g in goals if g.is_overdue]
    if overdue_goals:
        out.append(
            _mk(
                "deadline",
                f"{len(overdue_goals)} goal(s) are past their deadline: "
                + ", ".join(g.title for g in overdue_goals[:3]) + ".",
                {"count": len(overdue_goals),
                 "titles": [g.title for g in overdue_goals[:5]]},
                severity="error",
            )
        )
    return out
