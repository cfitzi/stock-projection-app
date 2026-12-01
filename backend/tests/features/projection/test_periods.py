from datetime import date

from app.features.projection.periods import (
    covering_end,
    horizon_end,
    next_period,
    period_end,
    period_list,
    period_start,
    weeks_ahead,
)

WEDNESDAY = date(2026, 12, 2)


def test_a_week_starts_on_monday_and_a_month_on_the_first() -> None:
    assert period_start(WEDNESDAY, "Week") == date(2026, 11, 30)
    assert period_start(WEDNESDAY, "Month") == date(2026, 12, 1)


def test_the_next_period_follows_without_a_gap() -> None:
    assert next_period(date(2026, 11, 30), "Week") == date(2026, 12, 7)
    assert next_period(date(2026, 12, 1), "Month") == date(2027, 1, 1)
    assert period_end(date(2026, 12, 1), "Month") == date(2026, 12, 31)


def test_periods_run_from_today_to_the_last_one_starting_by_the_end() -> None:
    weeks = period_list(WEDNESDAY, date(2026, 12, 20), "Week")

    assert weeks == [date(2026, 11, 30), date(2026, 12, 7), date(2026, 12, 14)]
    assert horizon_end(WEDNESDAY, date(2026, 12, 15), "Week") == date(2026, 12, 20)
    assert horizon_end(WEDNESDAY, date(2027, 1, 10), "Month") == date(2027, 1, 31)


def test_a_horizon_in_weeks_counts_this_week() -> None:
    assert weeks_ahead(WEDNESDAY, 2) == date(2026, 12, 13)


def test_the_covering_end_reaches_past_every_view_of_the_horizon() -> None:
    monday = date(2026, 11, 30)
    weeks_end = weeks_ahead(monday, 26)

    month_end = covering_end(monday, 26, "Month")
    week_end = covering_end(monday, 26, "Week")

    assert month_end == date(2027, 5, 31)
    assert week_end == date(2027, 6, 6)
    assert weeks_end <= month_end <= week_end
