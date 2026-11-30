"""Turns a weekly projection into facts and one plain sentence."""

from collections.abc import Sequence
from datetime import date

from app.features.projection import rules
from app.features.projection.engine import Cell
from app.features.projection.schemas import Summary

_THOUSAND = 1_000.0
_MILLION = 1_000_000.0


def day_label(day: date) -> str:
    """Format a date the way the app writes weeks: ``4 Jan``."""
    return f"{day.day} {day:%b}"


def compact(value: float) -> str:
    """Format a quantity compactly: ``12.4k``, ``3.1m``."""
    size = abs(value)
    sign = "-" if value < 0 else ""
    if size >= _MILLION:
        return f"{sign}{size / _MILLION:.1f}m"
    if size >= _THOUSAND:
        return f"{sign}{size / _THOUSAND:.1f}".removesuffix(".0") + "k"
    return f"{sign}{size:.0f}"


def _weeks(count: int) -> str:
    return f"{count} week" if count == 1 else f"{count} weeks"


def _days(value: float | None) -> str:
    return "no" if value is None else f"{value:.0f}"


def _doh(cell: Cell) -> float | None:
    """Days on hand as shown to the planner: never below zero."""
    return None if cell.doh is None else max(0.0, cell.doh)


def _recovery(cells: Sequence[Cell], first: int) -> date | None:
    """Return the first week after ``first`` in which supply ends the stockout."""
    return next(
        (c.period for c in cells[first + 1 :] if c.sup_counted > 0 and not c.stocked_out), None
    )


def _stockout(cells: Sequence[Cell], first: int, count: int) -> tuple[str, str]:
    lowest = min(cell.closing for cell in cells)
    if lowest < 0:
        opening = f"Short by up to {compact(-lowest)} over {_weeks(count)}"
    else:
        days = f"{rules.STOCKOUT_DEMAND_DAYS:g}"
        opening = (
            f"Stock falls to {compact(lowest)}, under {days} day of demand, for {_weeks(count)}"
        )
    recovery = _recovery(cells, first)
    if recovery is None:
        ending = ", with no counted supply that recovers it in this horizon."
    else:
        ending = f", until supply in the week of {day_label(recovery)} lifts stock again."
    return f"Projected to run out in the week of {day_label(cells[first].period)}", opening + ending


def _low(cells: Sequence[Cell], first: int, count: int, critical: bool) -> tuple[str, str]:
    lowest = min(cells, key=lambda cell: cell.doh if cell.doh is not None else float("inf"))
    facts = (
        f"Lowest point is {_days(_doh(lowest))} days "
        f"against a minimum of {_days(lowest.min_doh)} days."
    )
    start = day_label(cells[first].period)
    if critical:
        share = f"{rules.CRITICAL_SHARE:.0%}"
        return f"Days on hand drop under {share} of the minimum from the week of {start}", facts
    return (
        f"Days on hand stay below the minimum for {_weeks(count)}",
        f"From the week of {start}. {facts}",
    )


def _high(cells: Sequence[Cell], first: int, count: int) -> tuple[str, str]:
    peak = max(cells, key=lambda cell: cell.doh if cell.doh is not None else float("-inf"))
    return (
        f"Stock stays above the maximum for {_weeks(count)}",
        f"From the week of {day_label(cells[first].period)}. It peaks at {_days(_doh(peak))} "
        f"days against a maximum of {_days(peak.max_doh)} days.",
    )


def _calm(lowest: float | None, highest: float | None) -> tuple[str, str]:
    if lowest is None:
        return (
            "No alert in this horizon",
            "No inventory policy is set, so days on hand are unknown.",
        )
    return (
        "Within the policy range for the whole horizon",
        f"Days on hand stay between {_days(lowest)} and {_days(highest)} days.",
    )


def _sentence(
    cells: Sequence[Cell],
    worst: int,
    first: int,
    count: int,
    span: tuple[float | None, float | None],
) -> tuple[str, str]:
    if worst == rules.ALERT_STOCKOUT:
        return _stockout(cells, first, count)
    if worst in (rules.ALERT_CRITICAL, rules.ALERT_BELOW):
        return _low(cells, first, count, critical=worst == rules.ALERT_CRITICAL)
    if worst == rules.ALERT_ABOVE:
        return _high(cells, first, count)
    return _calm(*span)


def _doh_span(cells: Sequence[Cell]) -> tuple[float | None, float | None]:
    dohs = [value for value in map(_doh, cells) if value is not None]
    return min(dohs, default=None), max(dohs, default=None)


def _next_supply(cells: Sequence[Cell]) -> tuple[int | None, float]:
    for index, cell in enumerate(cells):
        if cell.sup_counted > 0:
            return index, cell.sup_counted
    return None, 0.0


def summarise(cells: Sequence[Cell], alerts: list[int]) -> Summary:
    """Summarise a weekly projection of one item: the facts and one sentence."""
    worst = max(alerts)
    first = alerts.index(worst) if worst else 0
    count = alerts.count(worst)
    span = _doh_span(cells)
    closings = [cell.closing for cell in cells]
    supply_week, supply_qty = _next_supply(cells)
    headline, detail = _sentence(cells, worst, first, count, span)
    return Summary(
        worst=worst,
        first_week=first,
        weeks_in_worst=count,
        stockout_weeks=alerts.count(rules.ALERT_STOCKOUT),
        min_closing=min(closings),
        min_closing_week=closings.index(min(closings)),
        min_doh=span[0],
        max_doh=span[1],
        next_supply_week=supply_week,
        next_supply_qty=supply_qty,
        headline=headline,
        detail=detail,
    )
