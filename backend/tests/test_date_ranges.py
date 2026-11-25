"""Tests for period resolution and calendar math (section 8 / analytics).

Reference date for all preset tests: Saturday, 21 November 2026.
"""

from datetime import date

import pytest

from app.services.date_utils import (
    PERIOD_PRESETS,
    PeriodError,
    format_period_label,
    iso_weeks_in_range,
    monday_of,
    month_bounds,
    months_in_range,
    parse_date,
    previous_period,
    resolve_period,
    sunday_of,
)

TODAY = date(2026, 11, 21)  # Saturday


# ---------------------------------------------------------------------------
# Presets
# ---------------------------------------------------------------------------
def test_today():
    period = resolve_period("today", today=TODAY)
    assert period["start"] == TODAY
    assert period["end"] == TODAY
    assert period["kind"] == "calendar"


def test_last_7_days_is_rolling_and_includes_today():
    period = resolve_period("last_7_days", today=TODAY)
    assert period["kind"] == "rolling"
    assert period["start"] == date(2026, 11, 15)
    assert period["end"] == TODAY
    assert (period["end"] - period["start"]).days + 1 == 7


def test_last_30_days_length():
    period = resolve_period("last_30_days", today=TODAY)
    assert (period["end"] - period["start"]).days + 1 == 30
    assert period["start"] == date(2026, 10, 23)


def test_this_week_is_monday_to_sunday():
    period = resolve_period("this_week", today=TODAY)
    assert period["start"] == date(2026, 11, 16)  # Monday
    assert period["end"] == date(2026, 11, 22)  # Sunday
    assert period["start"].weekday() == 0
    assert period["end"].weekday() == 6


def test_last_week_is_the_previous_full_iso_week():
    period = resolve_period("last_week", today=TODAY)
    assert period["start"] == date(2026, 11, 9)
    assert period["end"] == date(2026, 11, 15)
    assert (period["end"] - period["start"]).days == 6


def test_this_month():
    period = resolve_period("this_month", today=TODAY)
    assert period["start"] == date(2026, 11, 1)
    assert period["end"] == date(2026, 11, 30)


def test_last_month():
    period = resolve_period("last_month", today=TODAY)
    assert period["start"] == date(2026, 10, 1)
    assert period["end"] == date(2026, 10, 31)


def test_custom_period():
    period = resolve_period(
        "custom", start="2026-11-01", end="2026-11-10", today=TODAY
    )
    assert period["start"] == date(2026, 11, 1)
    assert period["end"] == date(2026, 11, 10)
    assert period["kind"] == "custom"


def test_custom_period_reversed_dates_rejected():
    with pytest.raises(PeriodError):
        resolve_period("custom", start="2026-11-10", end="2026-11-01")


def test_custom_period_missing_dates_rejected():
    with pytest.raises(PeriodError):
        resolve_period("custom", start="2026-11-01", end=None)


def test_unknown_period_rejected():
    with pytest.raises(PeriodError):
        resolve_period("last_5_years", today=TODAY)


def test_every_preset_resolves():
    for preset in PERIOD_PRESETS:
        if preset["id"] == "custom":
            period = resolve_period(
                "custom", start="2026-11-01", end="2026-11-05", today=TODAY
            )
        else:
            period = resolve_period(preset["id"], today=TODAY)
        assert period["start"] <= period["end"]
        assert period["id"] == preset["id"]


# ---------------------------------------------------------------------------
# Previous (comparison) period
# ---------------------------------------------------------------------------
def test_previous_period_same_length():
    start, end = date(2026, 11, 10), date(2026, 11, 16)
    prev_start, prev_end = previous_period(start, end)
    assert prev_end == date(2026, 11, 9)
    assert prev_start == date(2026, 11, 3)
    assert (prev_end - prev_start).days == (end - start).days


def test_previous_period_of_single_day():
    day = date(2026, 11, 21)
    prev_start, prev_end = previous_period(day, day)
    assert prev_end == date(2026, 11, 20)
    assert prev_start == date(2026, 11, 20)


def test_previous_period_disjoint_and_adjacent():
    start, end = date(2026, 11, 1), date(2026, 11, 30)
    prev_start, prev_end = previous_period(start, end)
    assert prev_end < start
    assert (start - prev_end).days == 1


# ---------------------------------------------------------------------------
# Calendar helpers
# ---------------------------------------------------------------------------
def test_monday_and_sunday_of_week():
    assert monday_of(TODAY) == date(2026, 11, 16)
    assert sunday_of(TODAY) == date(2026, 11, 22)


def test_month_bounds():
    first, last = month_bounds(date(2026, 2, 10))
    assert first == date(2026, 2, 1)
    assert last == date(2026, 2, 28)  # 2026 is not a leap year


def test_month_bounds_december_rolls_year():
    first, last = month_bounds(date(2026, 12, 31))
    assert first == date(2026, 12, 1)
    assert last == date(2026, 12, 31)


def test_iso_weeks_in_range():
    weeks = iso_weeks_in_range(date(2026, 11, 18), date(2026, 11, 30))
    # Both ends are clipped to the range, so weekly slices always sum
    # exactly to the selected period.
    assert weeks[0] == (date(2026, 11, 18), date(2026, 11, 22))
    assert weeks[1] == (date(2026, 11, 23), date(2026, 11, 29))
    assert weeks[2] == (date(2026, 11, 30), date(2026, 11, 30))
    assert len(weeks) == 3


def test_iso_weeks_full_week_when_range_is_a_whole_week():
    weeks = iso_weeks_in_range(date(2026, 11, 16), date(2026, 11, 22))
    assert weeks == [(date(2026, 11, 16), date(2026, 11, 22))]


def test_months_in_range():
    months = months_in_range(date(2025, 12, 20), date(2026, 1, 5))
    assert len(months) == 2
    assert months[0][:3] == (2025, 12, date(2025, 12, 1))
    assert months[1][:3] == (2026, 1, date(2026, 1, 1))


def test_parse_date_rejects_garbage():
    with pytest.raises(PeriodError):
        parse_date("not-a-date")
    with pytest.raises(PeriodError):
        parse_date(None)


def test_format_period_label():
    assert format_period_label(date(2026, 11, 21), date(2026, 11, 21)) == \
        "21 Nov 2026"
    label = format_period_label(date(2026, 11, 1), date(2026, 11, 30))
    assert "Nov 2026" in label
    cross = format_period_label(date(2026, 10, 28), date(2026, 11, 4))
    assert "Oct 2026" in cross and "Nov 2026" in cross
