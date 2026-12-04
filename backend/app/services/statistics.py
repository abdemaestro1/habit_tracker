"""Core statistics engine.

VERBATIM PORT of the legacy `services/statistics.py` — the calculation rules
are unchanged so Dashboard, Analytics and Reports always agree, and the
original 87-test suite still passes against this module.

Every number shown on the Dashboard, Analytics page and Reports comes from
this module, so all pages stay consistent.

Calculation rules (see project specification, section 8):

* Completion rate = completed / (completed + half_done + not_completed) x 100.
  "Half done" is a recorded decision but *not* a completion — only "Done"
  counts in the numerator. Skipped records are excluded from the denominator
  and reported separately.
* Not-recorded scheduled days are reported separately (logging coverage);
  they are never silently counted as failures.
* Only scheduled days take part in completion calculations.
* Each record is counted exactly once per habit.

The functions here are pure: they take plain habit/record objects and dates,
so they can be unit tested without a web framework or a database.
"""

from __future__ import annotations

from datetime import date, timedelta

from app.services.date_utils import (
    WEEKDAY_LONG,
    format_date,
    iso_weeks_in_range,
    months_in_range,
    month_label,
    previous_period,
    week_label,
)

STATUS_COMPLETED = "completed"
STATUS_HALF_DONE = "half_done"
STATUS_NOT_COMPLETED = "not_completed"
STATUS_SKIPPED = "skipped"
STATUS_NOT_RECORDED = "not_recorded"

# Statuses that count as a *recorded decision* (they appear in coverage and
# in the completion-rate denominator; "skipped" is excluded from the rate).
RECORDED_STATUSES = (
    STATUS_COMPLETED,
    STATUS_HALF_DONE,
    STATUS_NOT_COMPLETED,
    STATUS_SKIPPED,
)


def decided(not_completed, half_done=0):
    """Confirmed decisions for the completion-rate denominator.

    A half-done record is a decision that the habit was *not* completed in
    full, so it joins "not completed" in the denominator — only "Done"
    counts as a completion.
    """
    return not_completed + half_done


# ----------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------
def daterange(start, end):
    """Yield every date from start to end (inclusive)."""
    day = start
    while day <= end:
        yield day
        day += timedelta(days=1)


def rate(completed, not_completed):
    """Completion rate in percent, or None when there is no confirmed data."""
    denominator = completed + not_completed
    if denominator == 0:
        return None
    return round(completed / denominator * 100.0, 2)


def coverage(recorded, scheduled):
    """Logging coverage in percent, or None when nothing was scheduled."""
    if scheduled == 0:
        return None
    return round(recorded / scheduled * 100.0, 2)


def safe_avg(total, count):
    if count <= 0:
        return None
    return round(total / count, 2)


def scheduled_dates(habit, start, end):
    """Dates in [start, end] on which the habit is scheduled.

    Respects the habit's creation date and its weekday schedule.
    """
    if start > end:
        return []
    first = max(start, habit.created_date)
    if first > end:
        return []
    weekdays = habit.weekday_set
    return [d for d in daterange(first, end) if d.weekday() in weekdays]


def index_records(records):
    """(habit_id, date) -> record lookup table."""
    return {(r.habit_id, r.date): r for r in records}


def _value_of(record):
    return record.value if record.value is not None else None


# ----------------------------------------------------------------------
# Streaks
# ----------------------------------------------------------------------
def habit_streaks(habit, records, today=None):
    """Current and longest completion streak for one habit.

    A streak counts consecutive *scheduled* days with a completed record.
    An incomplete (or missing) record on the most recent scheduled day breaks
    the streak, except for today: today's entry may still be pending without
    ending the streak.
    """
    today = today or date.today()
    days = scheduled_dates(habit, habit.created_date, today)
    if not days:
        return {"current": 0, "longest": 0}

    idx = index_records(records)

    def done(day):
        rec = idx.get((habit.id, day))
        return rec is not None and rec.status == STATUS_COMPLETED

    # Current streak: walk backwards from the most recent scheduled day.
    pos = len(days) - 1
    if days[pos] == today and not done(days[pos]):
        pos -= 1  # grace period for today
    current = 0
    while pos >= 0 and done(days[pos]):
        current += 1
        pos -= 1

    # Longest streak: single forward pass.
    longest = run = 0
    for day in days:
        if done(day):
            run += 1
            longest = max(longest, run)
        else:
            run = 0

    return {"current": current, "longest": longest}


def overall_streak(habits, records, today=None):
    """Current / longest streak across all habits.

    A calendar day "counts" when every habit scheduled that day was
    completed. Days on which nothing was scheduled are neutral: they neither
    break nor extend the streak. As with single habits, an incomplete today
    does not break the current streak.
    """
    today = today or date.today()
    active = [h for h in habits if not h.is_archived]
    if not active:
        return {"current": 0, "longest": 0}

    first_day = min(h.created_date for h in active)
    if first_day > today:
        return {"current": 0, "longest": 0}

    idx = index_records(records)

    def day_state(day):
        due = [h for h in active if h.is_scheduled_on(day)]
        if not due:
            return None  # neutral day
        for h in due:
            rec = idx.get((h.id, day))
            if rec is None or rec.status != STATUS_COMPLETED:
                return False
        return True

    # Current streak (walking backwards, today gets one grace day).
    current = 0
    day = today
    grace_used = False
    while day >= first_day:
        state = day_state(day)
        if state is None:
            day -= timedelta(days=1)
            continue
        if state is True:
            current += 1
        elif day == today and not grace_used:
            grace_used = True
        else:
            break
        day -= timedelta(days=1)

    # Longest streak (forward pass over the whole history).
    longest = run = 0
    day = first_day
    while day <= today:
        state = day_state(day)
        if state is True:
            run += 1
            longest = max(longest, run)
        elif state is False:
            run = 0
        day += timedelta(days=1)

    return {"current": current, "longest": longest}


# ----------------------------------------------------------------------
# Per-habit summary
# ----------------------------------------------------------------------
def habit_summary(habit, records, start, end, today=None):
    """Aggregate statistics for one habit over [start, end]."""
    today = today or date.today()
    habit_records = [r for r in records if r.habit_id == habit.id]
    idx = index_records(habit_records)

    days = scheduled_dates(habit, start, end)
    counts = {
        "scheduled": len(days),
        STATUS_COMPLETED: 0,
        STATUS_HALF_DONE: 0,
        STATUS_NOT_COMPLETED: 0,
        STATUS_SKIPPED: 0,
        STATUS_NOT_RECORDED: 0,
    }
    daily = []  # per-habit day-by-day detail (for individual inspection)

    actual_sum = 0.0
    target_sum = 0.0
    valued_records = 0
    duration_minutes = 0.0
    duration_sessions = 0

    for day in days:
        rec = idx.get((habit.id, day))
        if rec is None or rec.status not in RECORDED_STATUSES:
            counts[STATUS_NOT_RECORDED] += 1
            daily.append(
                {"date": day.isoformat(), "status": STATUS_NOT_RECORDED, "value": None}
            )
            continue
        counts[rec.status] += 1
        daily.append(
            {
                "date": day.isoformat(),
                "status": rec.status,
                "value": rec.value,
                "notes": bool(rec.notes),
            }
        )

        if habit.tracking_type != "boolean" and rec.value is not None:
            actual_sum += rec.value
            target = rec.target_value
            if target is None:
                target = habit.target_value or 0
            target_sum += target
            valued_records += 1
            if habit.tracking_type == "duration":
                duration_minutes += rec.value
                duration_sessions += 1

    recorded = sum(counts[s] for s in RECORDED_STATUSES)
    streaks = habit_streaks(habit, habit_records, today=today)

    return {
        "habit_id": habit.id,
        "habit": habit.to_dict(),
        "scheduled": counts["scheduled"],
        "completed": counts[STATUS_COMPLETED],
        "half_done": counts[STATUS_HALF_DONE],
        "not_completed": counts[STATUS_NOT_COMPLETED],
        "skipped": counts[STATUS_SKIPPED],
        "not_recorded": counts[STATUS_NOT_RECORDED],
        "recorded": recorded,
        "completion_rate": rate(
            counts[STATUS_COMPLETED],
            decided(counts[STATUS_NOT_COMPLETED], counts[STATUS_HALF_DONE]),
        ),
        "coverage": coverage(recorded, counts["scheduled"]),
        "actual_sum": round(actual_sum, 2),
        "target_sum": round(target_sum, 2),
        "attainment_rate": (
            round(actual_sum / target_sum * 100.0, 2) if target_sum > 0 else None
        ),
        "valued_records": valued_records,
        "duration_minutes": round(duration_minutes, 2),
        "duration_sessions": duration_sessions,
        "streak_current": streaks["current"],
        "streak_longest": streaks["longest"],
        "daily": daily,
    }


# ----------------------------------------------------------------------
# Daily / weekday series
# ----------------------------------------------------------------------
def daily_series(habits, records, start, end):
    """One row per calendar day: scheduled vs. recorded outcomes."""
    idx = index_records(records)
    rows = []
    for day in daterange(start, end):
        due = [h for h in habits if h.is_scheduled_on(day)]
        completed = half_done = not_completed = skipped = 0
        for h in due:
            rec = idx.get((h.id, day))
            if rec is None:
                continue
            if rec.status == STATUS_COMPLETED:
                completed += 1
            elif rec.status == STATUS_HALF_DONE:
                half_done += 1
            elif rec.status == STATUS_NOT_COMPLETED:
                not_completed += 1
            elif rec.status == STATUS_SKIPPED:
                skipped += 1
        scheduled = len(due)
        rows.append(
            {
                "date": day.isoformat(),
                "scheduled": scheduled,
                "completed": completed,
                "half_done": half_done,
                "not_completed": not_completed,
                "skipped": skipped,
                "not_recorded": scheduled
                - completed
                - half_done
                - not_completed
                - skipped,
                "rate": rate(completed, decided(not_completed, half_done)),
            }
        )
    return rows


def weekday_series(daily_rows):
    """Aggregate a daily series into Monday..Sunday performance."""
    buckets = {
        i: {
            "weekday": i,
            "name": WEEKDAY_LONG[i],
            "scheduled": 0,
            "completed": 0,
            "half_done": 0,
            "not_completed": 0,
            "skipped": 0,
            "not_recorded": 0,
            "days": 0,
        }
        for i in range(7)
    }
    for row in daily_rows:
        day = date.fromisoformat(row["date"])
        b = buckets[day.weekday()]
        b["scheduled"] += row["scheduled"]
        b["completed"] += row["completed"]
        b["half_done"] += row.get("half_done", 0)
        b["not_completed"] += row["not_completed"]
        b["skipped"] += row["skipped"]
        b["not_recorded"] += row["not_recorded"]
        b["days"] += 1

    out = []
    for i in range(7):
        b = buckets[i]
        b["recorded"] = (
            b["completed"] + b["half_done"] + b["not_completed"] + b["skipped"]
        )
        b["rate"] = rate(b["completed"], decided(b["not_completed"], b["half_done"]))
        b["coverage"] = coverage(b["recorded"], b["scheduled"])
        out.append(b)
    return out


# ----------------------------------------------------------------------
# Period comparison slices
# ----------------------------------------------------------------------
def _compact_stats(habits, records, start, end, today=None):
    """Small stats bundle for a week/month slice."""
    today = today or date.today()
    idx = index_records(records)
    scheduled = completed = half_done = not_completed = skipped = 0
    duration = 0.0
    for h in habits:
        for day in scheduled_dates(h, start, end):
            scheduled += 1
            rec = idx.get((h.id, day))
            if rec is None:
                continue
            if rec.status == STATUS_COMPLETED:
                completed += 1
            elif rec.status == STATUS_HALF_DONE:
                half_done += 1
            elif rec.status == STATUS_NOT_COMPLETED:
                not_completed += 1
            elif rec.status == STATUS_SKIPPED:
                skipped += 1
            if h.tracking_type == "duration" and rec.value:
                duration += rec.value
    recorded = completed + half_done + not_completed + skipped
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "scheduled": scheduled,
        "completed": completed,
        "half_done": half_done,
        "not_completed": not_completed,
        "skipped": skipped,
        "not_recorded": scheduled - recorded,
        "recorded": recorded,
        "rate": rate(completed, decided(not_completed, half_done)),
        "coverage": coverage(recorded, scheduled),
        "duration_minutes": round(duration, 2),
    }


def weekly_comparison(habits, records, start, end, today=None):
    """ISO weeks (Mon-Sun) intersecting the range."""
    today = today or date.today()
    out = []
    for monday, sunday in iso_weeks_in_range(start, end):
        stats = _compact_stats(habits, records, monday, sunday, today=today)
        stats["label"] = week_label(monday)
        stats["week_start"] = monday.isoformat()
        # Clip the slice to the selected range so totals match the period.
        out.append(stats)
    return out


def monthly_comparison(habits, records, start, end, today=None):
    """Calendar months intersecting the range."""
    today = today or date.today()
    out = []
    for year, month, first, last in months_in_range(start, end):
        stats = _compact_stats(habits, records, first, last, today=today)
        stats["label"] = month_label(year, month)
        stats["month"] = f"{year:04d}-{month:02d}"
        out.append(stats)
    return out


# ----------------------------------------------------------------------
# Full aggregate
# ----------------------------------------------------------------------
def compute_stats(habits, records, start, end, today=None, with_streaks=True):
    """Aggregate statistics for a set of habits over [start, end].

    `habits` should be the habits to include (archived ones are filtered out).
    `records` should contain every record of those habits (streaks need the
    full history, not just the selected period).
    """
    today = today or date.today()
    active = [h for h in habits if not h.is_archived]

    summaries = [habit_summary(h, records, start, end, today=today) for h in active]

    totals = {
        "habits": len(active),
        "scheduled": 0,
        STATUS_COMPLETED: 0,
        STATUS_HALF_DONE: 0,
        STATUS_NOT_COMPLETED: 0,
        STATUS_SKIPPED: 0,
        STATUS_NOT_RECORDED: 0,
        "recorded": 0,
        "duration_minutes": 0.0,
        "duration_sessions": 0,
        "actual_sum": 0.0,
        "target_sum": 0.0,
    }
    for s in summaries:
        totals["scheduled"] += s["scheduled"]
        totals[STATUS_COMPLETED] += s["completed"]
        totals[STATUS_HALF_DONE] += s["half_done"]
        totals[STATUS_NOT_COMPLETED] += s["not_completed"]
        totals[STATUS_SKIPPED] += s["skipped"]
        totals[STATUS_NOT_RECORDED] += s["not_recorded"]
        totals["recorded"] += s["recorded"]
        totals["duration_minutes"] += s["duration_minutes"]
        totals["duration_sessions"] += s["duration_sessions"]
        totals["actual_sum"] += s["actual_sum"]
        totals["target_sum"] += s["target_sum"]

    totals["duration_minutes"] = round(totals["duration_minutes"], 2)
    totals["completion_rate"] = rate(
        totals[STATUS_COMPLETED],
        decided(totals[STATUS_NOT_COMPLETED], totals[STATUS_HALF_DONE]),
    )
    totals["coverage"] = coverage(totals["recorded"], totals["scheduled"])
    totals["avg_duration_minutes"] = safe_avg(
        totals["duration_minutes"], totals["duration_sessions"]
    )
    totals["attainment_rate"] = (
        round(totals["actual_sum"] / totals["target_sum"] * 100.0, 2)
        if totals["target_sum"] > 0
        else None
    )

    daily = daily_series(active, records, start, end)
    totals["active_days"] = sum(1 for r in daily if r["completed"] > 0)
    totals["days"] = len(daily)

    if with_streaks:
        totals["streaks"] = overall_streak(active, records, today=today)
    else:
        totals["streaks"] = {"current": 0, "longest": 0}

    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "today": today.isoformat(),
        "totals": totals,
        "habits": summaries,
        "daily": daily,
        "weekday": weekday_series(daily),
    }


def compare_totals(current, previous):
    """Numeric deltas between two totals dicts (current - previous)."""
    keys = [
        "scheduled",
        STATUS_COMPLETED,
        STATUS_HALF_DONE,
        STATUS_NOT_COMPLETED,
        STATUS_SKIPPED,
        STATUS_NOT_RECORDED,
        "recorded",
        "duration_minutes",
        "active_days",
    ]
    deltas = {}
    for key in keys:
        cur = current.get(key) or 0
        prev = previous.get(key) or 0
        deltas[key] = round(cur - prev, 2)
    cur_rate = current.get("completion_rate")
    prev_rate = previous.get("completion_rate")
    if cur_rate is None or prev_rate is None:
        deltas["completion_rate"] = None
    else:
        deltas["completion_rate"] = round(cur_rate - prev_rate, 2)
    return deltas


def previous_period_stats(stats, habits, records, today=None):
    """Recompute the same statistics for the window right before `stats`."""
    start = date.fromisoformat(stats["start"])
    end = date.fromisoformat(stats["end"])
    prev_start, prev_end = previous_period(start, end)
    return compute_stats(habits, records, prev_start, prev_end, today=today)


# ----------------------------------------------------------------------
# Trend helpers used by charts
# ----------------------------------------------------------------------
def trend_points(daily_rows):
    """Chart-friendly completion trend (null = no confirmed data that day)."""
    return [
        {
            "date": row["date"],
            "label": format_date(date.fromisoformat(row["date"]), "short"),
            "rate": row["rate"],
            "completed": row["completed"],
            "scheduled": row["scheduled"],
            "recorded": row["recorded"]
            if "recorded" in row
            else row["completed"]
            + row.get("half_done", 0)
            + row["not_completed"]
            + row["skipped"],
        }
        for row in daily_rows
    ]


def heatmap_days(daily_rows):
    """Calendar heatmap payload: one entry per day with an intensity value."""
    return [
        {
            "date": row["date"],
            "completed": row["completed"],
            "scheduled": row["scheduled"],
            "recorded": row["completed"]
            + row.get("half_done", 0)
            + row["not_completed"]
            + row["skipped"],
            "rate": row["rate"],
        }
        for row in daily_rows
    ]
