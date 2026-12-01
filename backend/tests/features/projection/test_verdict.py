from datetime import date, timedelta

import pytest

from app.features.projection.engine import Cell
from app.features.projection.format import compact, day_label
from app.features.projection.verdict import summarise

MONDAY = date(2026, 11, 30)


def cell(index: int, closing: float, *, supply: float = 0.0, edd: float | None = 10.0) -> Cell:
    return Cell(
        period=MONDAY + timedelta(days=7 * index),
        fc_full=0.0,
        fc_remaining=0.0,
        demand=70.0,
        dd=10.0,
        edd=edd,
        sup_orders=supply,
        sup_manual=0.0,
        sup_past_due=0.0,
        sup_pr=0.0,
        sup_counted=supply,
        not_counted=0.0,
        closing=closing,
        ss=140.0,
        pol_min=140.0 if edd else None,
        pol_max=420.0 if edd else None,
    )


def cells(*closings: float, supply_at: int | None = None) -> list[Cell]:
    return [cell(i, c, supply=300.0 if i == supply_at else 0.0) for i, c in enumerate(closings)]


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (950.0, "950"),
        (12400.0, "12.4k"),
        (64000.0, "64k"),
        (3100000.0, "3.1m"),
        (3000000.0, "3m"),
        (-1500.0, "\u22121.5k"),
    ],
)
def test_quantities_are_written_compactly(value: float, text: str) -> None:
    assert compact(value) == text


def test_a_week_is_named_by_its_monday() -> None:
    assert day_label(date(2027, 1, 4)) == "4 Jan"


def test_a_stockout_names_the_week_the_shortfall_and_the_recovery() -> None:
    summary = summarise(cells(200.0, -50.0, -120.0, 180.0, supply_at=3), [0, 4, 4, 0])

    assert summary.headline == "Projected to run out in the week of 7 Dec"
    assert summary.detail == (
        "Short by up to 120 over 2 weeks, until supply in the week of 21 Dec lifts stock again."
    )
    assert (summary.worst, summary.first_week, summary.stockout_weeks) == (4, 1, 2)
    assert (summary.min_closing, summary.min_closing_week) == (-120.0, 2)
    assert (summary.next_supply_week, summary.next_supply_qty) == (3, 300.0)
    assert summary.min_doh == 0.0


def test_a_stockout_without_recovery_or_shortfall_says_so() -> None:
    summary = summarise(cells(200.0, 5.0), [0, 4])

    assert summary.detail == (
        "Stock falls to 5, under 1 day of demand, for 1 week, "
        "with no counted supply that recovers it in this horizon."
    )
    assert summary.next_supply_week is None


def test_critically_low_names_the_lowest_point_against_the_minimum() -> None:
    summary = summarise(cells(130.0, 60.0, 50.0), [2, 3, 3])

    assert summary.headline == "Days on hand drop under 50% of the minimum from the week of 7 Dec"
    assert summary.detail == "Lowest point is 5 days against a minimum of 14 days."


def test_below_minimum_counts_its_weeks() -> None:
    summary = summarise(cells(130.0, 120.0, 110.0), [2, 2, 2])

    assert summary.headline == "Days on hand stay below the minimum for 3 weeks"
    assert summary.detail.startswith("From the week of 30 Nov. Lowest point is 11 days")


def test_above_maximum_names_the_peak() -> None:
    summary = summarise(cells(500.0, 600.0, 550.0, 480.0), [1, 1, 1, 1])

    assert summary.headline == "Stock stays above the maximum for 4 weeks"
    assert summary.detail == (
        "From the week of 30 Nov. It peaks at 60 days against a maximum of 42 days."
    )


def test_a_calm_item_states_its_range_of_days_on_hand() -> None:
    summary = summarise(cells(200.0, 300.0), [0, 0])

    assert summary.headline == "Within the policy range for the whole horizon"
    assert summary.detail == "Days on hand stay between 20 and 30 days."
    assert (summary.worst, summary.first_week) == (0, 0)


def test_an_item_without_policy_says_days_on_hand_are_unknown() -> None:
    summary = summarise([cell(0, 200.0, edd=None)], [0])

    assert summary.headline == "No alert in this horizon"
    assert (summary.min_doh, summary.max_doh) == (None, None)
