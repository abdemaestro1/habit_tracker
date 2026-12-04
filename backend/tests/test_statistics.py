"""Statistics engine tests (section 8: calculation rules).

Every test uses known sample records and asserts exact numbers, so any
regression in completion rate, coverage, streaks or aggregation is caught.
"""

from datetime import date, datetime, timedelta

from app.services.reports import build_report
from app.services.statistics import (
    compare_totals,
    compute_stats,
    daily_series,
    habit_streaks,
    habit_summary,
    overall_streak,
    rate,
    scheduled_dates,
    weekday_series,
)

TODAY = date(2026, 11, 21)  # Saturday


def records_of(*habits):
    out = []
    for h in habits:
        out.extend(h.records)
    return out


# ---------------------------------------------------------------------------
# Rate helpers
# ---------------------------------------------------------------------------
def test_rate_basic():
    assert rate(4, 1) == 80.0
    assert rate(5, 0) == 100.0
    assert rate(0, 5) == 0.0


def test_rate_is_none_without_confirmed_decisions():
    assert rate(0, 0) is None  # only skipped / unrecorded days


# ---------------------------------------------------------------------------
# Completion rate: skipped excluded, not-recorded reported separately
# ---------------------------------------------------------------------------
def test_completion_rate_rules(db, make_habit, make_record):
    """7 scheduled days: 4 completed, 1 not completed, 1 skipped, 1 missing."""
    habit = make_habit(created=date(2026, 11, 15))
    make_record(habit, date(2026, 11, 15), "completed")
    make_record(habit, date(2026, 11, 16), "completed")
    make_record(habit, date(2026, 11, 17), "not_completed")
    make_record(habit, date(2026, 11, 18), "skipped")
    make_record(habit, date(2026, 11, 19), "completed")
    make_record(habit, date(2026, 11, 20), "completed")
    # 21 Nov: not recorded.

    stats = compute_stats([habit], records_of(habit),
                          date(2026, 11, 15), TODAY, today=TODAY)
    t = stats["totals"]

    assert t["scheduled"] == 7
    assert t["completed"] == 4
    assert t["not_completed"] == 1
    assert t["skipped"] == 1
    assert t["not_recorded"] == 1
    # 4 / (4 + 1) = 80% — skipped and missing days excluded.
    assert t["completion_rate"] == 80.0
    # 6 of 7 scheduled days have a stored record.
    assert t["coverage"] == round(6 / 7 * 100, 2)
    assert t["recorded"] == 6


def test_unrecorded_days_are_not_failures(db, make_habit):
    habit = make_habit(created=date(2026, 11, 15))
    stats = compute_stats([habit], [], date(2026, 11, 15), TODAY, today=TODAY)
    t = stats["totals"]

    assert t["scheduled"] == 7
    assert t["completed"] == 0
    assert t["not_completed"] == 0
    assert t["not_recorded"] == 7
    assert t["completion_rate"] is None  # no confirmed decisions at all
    assert t["coverage"] == 0.0


def test_only_skipped_days_give_no_rate(db, make_habit, make_record):
    habit = make_habit(created=date(2026, 11, 20))
    make_record(habit, date(2026, 11, 20), "skipped")
    make_record(habit, date(2026, 11, 21), "skipped")

    stats = compute_stats([habit], records_of(habit),
                          date(2026, 11, 20), TODAY, today=TODAY)
    t = stats["totals"]
    assert t["scheduled"] == 2
    assert t["skipped"] == 2
    assert t["completion_rate"] is None
    assert t["coverage"] == 100.0  # both days have a stored record


# ---------------------------------------------------------------------------
# Scheduling rules
# ---------------------------------------------------------------------------
def test_only_scheduled_days_are_counted(db, make_habit, make_record):
    """A record saved on an unscheduled day must not affect statistics."""
    habit = make_habit(
        created=date(2026, 11, 2), schedule_type="weekly", weekdays=[0]  # Mondays
    )
    make_record(habit, date(2026, 11, 9), "completed")   # Monday (scheduled)
    make_record(habit, date(2026, 11, 15), "completed")  # Sunday (NOT scheduled)

    days = scheduled_dates(habit, date(2026, 11, 1), TODAY)
    assert days == [date(2026, 11, 2), date(2026, 11, 9), date(2026, 11, 16)]

    stats = compute_stats([habit], records_of(habit),
                          date(2026, 11, 1), TODAY, today=TODAY)
    t = stats["totals"]
    assert t["scheduled"] == 3
    assert t["completed"] == 1  # the Sunday record is ignored
    assert t["not_recorded"] == 2
    assert t["completion_rate"] == 100.0


def test_habit_not_scheduled_before_creation(db, make_habit, make_record):
    habit = make_habit(created=date(2026, 11, 18))
    make_record(habit, date(2026, 11, 19), "completed")

    stats = compute_stats([habit], records_of(habit),
                          date(2026, 11, 1), TODAY, today=TODAY)
    t = stats["totals"]
    # 18, 19, 20, 21 Nov only — nothing before creation counts.
    assert t["scheduled"] == 4
    assert t["completed"] == 1
    assert t["not_recorded"] == 3


def test_daily_series_counts_per_day(db, make_habit, make_record):
    a = make_habit(name="A", created=date(2026, 11, 19))
    b = make_habit(name="B", created=date(2026, 11, 19))
    make_record(a, date(2026, 11, 20), "completed")
    make_record(b, date(2026, 11, 20), "not_completed")
    make_record(a, date(2026, 11, 21), "completed")
    make_record(b, date(2026, 11, 21), "completed")

    stats = compute_stats([a, b], records_of(a, b),
                          date(2026, 11, 19), TODAY, today=TODAY)
    by_date = {row["date"]: row for row in stats["daily"]}

    assert by_date["2026-11-19"]["scheduled"] == 2
    assert by_date["2026-11-19"]["not_recorded"] == 2
    assert by_date["2026-11-19"]["rate"] is None

    assert by_date["2026-11-20"]["completed"] == 1
    assert by_date["2026-11-20"]["not_completed"] == 1
    assert by_date["2026-11-20"]["rate"] == 50.0

    assert by_date["2026-11-21"]["rate"] == 100.0


def test_weekday_series_monday_first(db, make_habit, make_record):
    habit = make_habit(created=date(2026, 11, 9))  # Monday
    make_record(habit, date(2026, 11, 9), "completed")   # Mon
    make_record(habit, date(2026, 11, 10), "not_completed")  # Tue

    rows = compute_stats([habit], records_of(habit),
                         date(2026, 11, 9), date(2026, 11, 15),
                         today=TODAY)["weekday"]
    assert [r["weekday"] for r in rows] == [0, 1, 2, 3, 4, 5, 6]
    assert rows[0]["completed"] == 1 and rows[0]["rate"] == 100.0
    assert rows[1]["not_completed"] == 1 and rows[1]["rate"] == 0.0
    # Sunday 15 Nov: scheduled but missing.
    assert rows[6]["scheduled"] == 1 and rows[6]["not_recorded"] == 1
    assert rows[6]["rate"] is None


# ---------------------------------------------------------------------------
# Duration / count habits: actual vs target
# ---------------------------------------------------------------------------
def test_duration_attainment_and_time(db, make_habit, make_record):
    habit = make_habit(
        created=date(2026, 11, 17),
        tracking_type="duration",
        target_value=60,
        target_unit="minutes",
    )
    make_record(habit, date(2026, 11, 17), "completed", value=45)
    make_record(habit, date(2026, 11, 18), "completed", value=60)
    make_record(habit, date(2026, 11, 19), "not_completed", value=30)
    make_record(habit, date(2026, 11, 20), "skipped")
    # 21 Nov not recorded.

    stats = compute_stats([habit], records_of(habit),
                          date(2026, 11, 17), TODAY, today=TODAY)
    t = stats["totals"]
    s = stats["habits"][0]

    assert t["scheduled"] == 5
    assert t["completed"] == 2
    assert t["not_completed"] == 1
    assert t["completion_rate"] == round(2 / 3 * 100, 2)

    # Time invested counts recorded values only.
    assert t["duration_minutes"] == 135.0
    assert t["duration_sessions"] == 3
    assert t["avg_duration_minutes"] == 45.0

    # Attainment: 135 recorded against 180 target minutes = 75%.
    assert s["actual_sum"] == 135.0
    assert s["target_sum"] == 180.0
    assert s["attainment_rate"] == 75.0


def test_count_habit_attainment(db, make_habit, make_record):
    habit = make_habit(
        created=date(2026, 11, 19),
        tracking_type="count",
        target_value=5,
        target_unit="exercises",
    )
    make_record(habit, date(2026, 11, 19), "completed", value=5)
    make_record(habit, date(2026, 11, 20), "not_completed", value=3)

    stats = compute_stats([habit], records_of(habit),
                          date(2026, 11, 19), TODAY, today=TODAY)
    s = stats["habits"][0]
    assert s["actual_sum"] == 8.0
    assert s["target_sum"] == 10.0
    assert s["attainment_rate"] == 80.0
    assert stats["totals"]["duration_minutes"] == 0.0  # count != duration


def test_boolean_habits_have_no_attainment(db, make_habit, make_record):
    habit = make_habit(created=date(2026, 11, 20))
    make_record(habit, date(2026, 11, 20), "completed")
    stats = compute_stats([habit], records_of(habit),
                          date(2026, 11, 20), TODAY, today=TODAY)
    assert stats["habits"][0]["attainment_rate"] is None
    assert stats["totals"]["duration_minutes"] == 0.0


# ---------------------------------------------------------------------------
# Streaks
# ---------------------------------------------------------------------------
def test_habit_streak_with_grace_for_today(db, make_habit, make_record):
    """Today may be pending without breaking the current streak."""
    habit = make_habit(created=date(2026, 11, 15))
    for day in range(15, 21):  # 15-20 Nov completed, 21 Nov missing
        make_record(habit, date(2026, 11, day), "completed")

    streaks = habit_streaks(habit, records_of(habit), today=TODAY)
    assert streaks["current"] == 6
    assert streaks["longest"] == 6


def test_habit_streak_broken_by_miss(db, make_habit, make_record):
    habit = make_habit(created=date(2026, 11, 15))
    make_record(habit, date(2026, 11, 15), "completed")
    make_record(habit, date(2026, 11, 16), "completed")
    make_record(habit, date(2026, 11, 17), "not_completed")
    make_record(habit, date(2026, 11, 18), "completed")
    make_record(habit, date(2026, 11, 19), "completed")
    make_record(habit, date(2026, 11, 20), "completed")
    # 21 Nov pending (grace)

    streaks = habit_streaks(habit, records_of(habit), today=TODAY)
    assert streaks["current"] == 3  # 18, 19, 20 (today pending)
    assert streaks["longest"] == 3  # 18-20 beats 15-16


def test_habit_streak_zero_when_latest_day_missed(db, make_habit, make_record):
    """Yesterday missed (and today pending) => current streak is 0."""
    habit = make_habit(created=date(2026, 11, 15))
    make_record(habit, date(2026, 11, 15), "completed")
    make_record(habit, date(2026, 11, 16), "completed")
    make_record(habit, date(2026, 11, 17), "not_completed")
    make_record(habit, date(2026, 11, 18), "completed")

    streaks = habit_streaks(habit, records_of(habit), today=TODAY)
    # 19 and 20 are scheduled and incomplete -> streak broken.
    assert streaks["current"] == 0
    assert streaks["longest"] == 2


def test_streak_ignores_unscheduled_gaps(db, make_habit, make_record):
    """A weekly habit's off-days do not break its streak."""
    habit = make_habit(
        created=date(2026, 11, 9), schedule_type="weekly", weekdays=[0]
    )
    make_record(habit, date(2026, 11, 9), "completed")
    make_record(habit, date(2026, 11, 16), "completed")
    # 23 Nov is the next Monday (after today).

    streaks = habit_streaks(habit, records_of(habit), today=TODAY)
    assert streaks["current"] == 2
    assert streaks["longest"] == 2


def test_overall_streak_across_habits(db, make_habit, make_record):
    a = make_habit(name="A", created=date(2026, 11, 15))
    b = make_habit(name="B", created=date(2026, 11, 15))
    for day in range(15, 21):
        make_record(a, date(2026, 11, day), "completed")
        make_record(b, date(2026, 11, day), "completed")
    # 21 Nov: neither recorded (grace for today).

    streaks = overall_streak([a, b], records_of(a, b), today=TODAY)
    assert streaks["current"] == 6
    assert streaks["longest"] == 6


def test_overall_streak_breaks_when_one_habit_missed(db, make_habit, make_record):
    a = make_habit(name="A", created=date(2026, 11, 15))
    b = make_habit(name="B", created=date(2026, 11, 15))
    for day in range(15, 21):
        make_record(a, date(2026, 11, day), "completed")
        make_record(b, date(2026, 11, day), "completed")
    # B not completed on the 19th.
    rec = [r for r in b.records if r.date == date(2026, 11, 19)][0]
    rec.status = "not_completed"
    db.commit()

    streaks = overall_streak([a, b], records_of(a, b), today=TODAY)
    assert streaks["current"] == 1  # only 20 Nov (19 broke it; 21 is pending)
    assert streaks["longest"] == 4  # 15-18


def test_overall_streak_neutral_days_do_not_break(db, make_habit, make_record):
    """Days on which nothing is scheduled neither break nor count."""
    a = make_habit(
        name="A", created=date(2026, 11, 10), schedule_type="weekly",
        weekdays=[0, 2, 4],  # Mon, Wed, Fri
    )
    make_record(a, date(2026, 11, 13), "completed")  # Fri
    # 14-15 Nov (Sat/Sun) unscheduled -> neutral
    make_record(a, date(2026, 11, 16), "completed")  # Mon
    # 17 Nov (Tue) unscheduled
    make_record(a, date(2026, 11, 18), "completed")  # Wed
    # 19 Nov (Thu) unscheduled, 20 Nov (Fri) pending, 21 pending

    streaks = overall_streak([a], records_of(a), today=TODAY)
    # 20 Nov missed (Fri, scheduled) -> streak broken -> current 0.
    assert streaks["current"] == 0
    # Longest run: 13, 16, 18 Nov = 3 completed scheduled days in a row.
    assert streaks["longest"] == 3


# ---------------------------------------------------------------------------
# Aggregation consistency (no double counting)
# ---------------------------------------------------------------------------
def test_totals_equal_sum_of_habit_summaries(db, make_habit, make_record):
    a = make_habit(name="A", created=date(2026, 11, 15),
                   tracking_type="duration", target_value=30, target_unit="min")
    b = make_habit(name="B", created=date(2026, 11, 15))
    make_record(a, date(2026, 11, 16), "completed", value=30)
    make_record(a, date(2026, 11, 17), "not_completed", value=10)
    make_record(b, date(2026, 11, 16), "completed")
    make_record(b, date(2026, 11, 17), "skipped")

    stats = compute_stats([a, b], records_of(a, b),
                          date(2026, 11, 15), TODAY, today=TODAY)
    t = stats["totals"]

    for key in ("scheduled", "completed", "not_completed", "skipped",
                "not_recorded", "recorded", "duration_minutes"):
        per_habit = sum(s[key] for s in stats["habits"])
        assert round(per_habit, 2) == round(t[key], 2), key

    assert t["scheduled"] == 14  # 7 days x 2 habits


def test_archived_habits_are_excluded(db, make_habit, make_record):
    active = make_habit(name="Active", created=date(2026, 11, 20))
    archived = make_habit(name="Archived", created=date(2026, 11, 20),
                          is_archived=True)
    make_record(active, date(2026, 11, 20), "completed")
    make_record(archived, date(2026, 11, 20), "completed")

    stats = compute_stats([active, archived], records_of(active, archived),
                          date(2026, 11, 20), TODAY, today=TODAY)
    assert stats["totals"]["habits"] == 1
    assert stats["totals"]["scheduled"] == 2  # 20 + 21 Nov, active only


# ---------------------------------------------------------------------------
# Period comparison
# ---------------------------------------------------------------------------
def test_compare_totals_deltas():
    current = {
        "scheduled": 10, "completed": 7, "not_completed": 2, "skipped": 1,
        "not_recorded": 0, "recorded": 10, "duration_minutes": 120.0,
        "active_days": 7, "completion_rate": 70.0,
    }
    previous = {
        "scheduled": 8, "completed": 4, "not_completed": 4, "skipped": 0,
        "not_recorded": 0, "recorded": 8, "duration_minutes": 60.0,
        "active_days": 5, "completion_rate": 50.0,
    }
    deltas = compare_totals(current, previous)
    assert deltas["completed"] == 3
    assert deltas["completion_rate"] == 20.0
    assert deltas["duration_minutes"] == 60.0


def test_compare_totals_handles_missing_rate():
    deltas = compare_totals({"completion_rate": None},
                            {"completion_rate": 50.0})
    assert deltas["completion_rate"] is None


# ---------------------------------------------------------------------------
# Report builder (factual, no invented explanations)
# ---------------------------------------------------------------------------
def test_report_is_factual(db, make_habit, make_record):
    habit = make_habit(name="Study", created=date(2026, 11, 10))
    for day in range(10, 21):
        status = "completed" if day % 2 else "not_completed"
        make_record(habit, date(2026, 11, day), status)

    report = build_report(
        period_id="custom",
        start=date(2026, 11, 10),
        end=date(2026, 11, 20),
        habits=[habit],
        records=records_of(habit),
        today=TODAY,
    )

    assert report["period"]["start"] == "2026-11-10"
    # Odd days completed (11,13,15,17,19); even days not completed.
    assert report["totals"]["completed"] == 5
    assert report["totals"]["not_completed"] == 6
    assert report["totals"]["completion_rate"] == round(5 / 11 * 100, 2)
    assert len(report["trends"]) > 0

    # The report must never claim causes.
    forbidden = ("because", "caused", "you failed", "lazy", "lacks",
                 "proves that", "you are")
    blob = " ".join(report["trends"]).lower()
    for word in forbidden:
        assert word not in blob, f"report must not contain {word!r}"


def test_report_empty_period(db):
    report = build_report(
        period_id="custom",
        start=date(2026, 11, 1),
        end=date(2026, 11, 5),
        habits=[],
        records=[],
        today=TODAY,
    )
    assert report["totals"]["scheduled"] == 0
    assert any("Nothing was scheduled" in t for t in report["trends"])


def test_daily_series_helper_handles_empty():
    assert daily_series([], [], date(2026, 11, 1), date(2026, 11, 3)) == [
        {
            "date": "2026-11-01",
            "scheduled": 0,
            "completed": 0,
            "half_done": 0,
            "not_completed": 0,
            "skipped": 0,
            "not_recorded": 0,
            "rate": None,
        },
        {
            "date": "2026-11-02",
            "scheduled": 0,
            "completed": 0,
            "half_done": 0,
            "not_completed": 0,
            "skipped": 0,
            "not_recorded": 0,
            "rate": None,
        },
        {
            "date": "2026-11-03",
            "scheduled": 0,
            "completed": 0,
            "half_done": 0,
            "not_completed": 0,
            "skipped": 0,
            "not_recorded": 0,
            "rate": None,
        },
    ]


def test_weekday_series_helper_empty():
    rows = weekday_series([])
    assert len(rows) == 7
    assert all(r["rate"] is None for r in rows)
