"""Weeks and months of the projection horizon. Weeks start on Monday."""

from datetime import date, timedelta

from app.features.projection.model import Gran
from app.features.projection.rules import DAYS_PER_WEEK

_PAST_ANY_MONTH = 32


def period_start(day: date, gran: Gran) -> date:
    """Return the first day of the week or month that contains ``day``."""
    if gran == "Week":
        return day - timedelta(days=day.weekday())
    return day.replace(day=1)


def next_period(period: date, gran: Gran) -> date:
    """Return the first day of the period after the one starting on ``period``."""
    if gran == "Week":
        return period + timedelta(days=DAYS_PER_WEEK)
    return (period.replace(day=1) + timedelta(days=_PAST_ANY_MONTH)).replace(day=1)


def period_end(period: date, gran: Gran) -> date:
    """Return the last day of the period starting on ``period``."""
    return next_period(period, gran) - timedelta(days=1)


def period_list(today: date, end: date, gran: Gran) -> list[date]:
    """List the periods from the one containing ``today`` to the last starting by ``end``."""
    periods = [period_start(today, gran)]
    while next_period(periods[-1], gran) <= end:
        periods.append(next_period(periods[-1], gran))
    return periods


def horizon_end(today: date, end: date, gran: Gran) -> date:
    """Return the last day of the last period that starts on or before ``end``."""
    return period_end(period_list(today, end, gran)[-1], gran)


def weeks_ahead(today: date, weeks: int) -> date:
    """Return the last day of a horizon of ``weeks`` weeks, counting this week."""
    return period_start(today, "Week") + timedelta(days=DAYS_PER_WEEK * weeks - 1)


def covering_end(today: date, weeks: int, gran: Gran) -> date:
    """Return the last day any view of a ``weeks``-week horizon reads at ``gran``.

    A monthly view runs to the end of the month that holds the horizon's last
    day, and works out its alerts on the weeks up to the end of that month.
    """
    month_end = horizon_end(today, weeks_ahead(today, weeks), "Month")
    return month_end if gran == "Month" else horizon_end(today, month_end, "Week")
