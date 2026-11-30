from dataclasses import replace
from datetime import date, timedelta
from typing import Any

import pytest

from app.features.projection import rules
from app.features.projection.engine import (
    Cell,
    ItemInputs,
    RunOptions,
    SupplyLine,
    classify_orders,
    monthly_alerts,
    project,
    weekly_alerts,
)
from app.features.projection.model import ForecastRow, OrderRow, PolicyRow, PurchaseReq, StockRow

TODAY = date(2026, 11, 30)  # a Monday
IN_TRANSIT = "In transit (50)"


def week(index: int) -> date:
    return TODAY + timedelta(days=7 * index)


def order(arrival: date, status: str = IN_TRANSIT, batch: str | None = None) -> OrderRow:
    return OrderRow(
        key=f"k|{arrival}|{status}",
        country_id="DE",
        material_id="7000001",
        arrival_date=arrival,
        order_id="450",
        status_group=status,
        status_detail=status,
        from_location=None,
        batch_id=batch,
        qty=100.0,
    )


def stock(batch: str | None = None, counted: date = TODAY - timedelta(days=1)) -> StockRow:
    return StockRow("DE", "7000001", counted, rules.UNRESTRICTED, batch, 50.0)


def policy(index: int, *, edd: float | None = 10.0, dd: float | None = 10.0) -> PolicyRow:
    return PolicyRow(
        "DE", "7000001", week(index), dd, edd, ss=100.0, strat=40.0, ls=280.0, segment_id="A"
    )


def line(
    arrival: date, qty: float = 100.0, *, include: bool = True, status: str = IN_TRANSIT
) -> SupplyLine:
    return SupplyLine("k", status, arrival, qty, include, "" if include else rules.REASON_STATUS)


def options(weeks: int = 4) -> RunOptions:
    return RunOptions(gran="Week", today=TODAY, end=week(weeks) - timedelta(days=1))


def run(item: ItemInputs, opts: RunOptions | None = None) -> list[Cell]:
    return project(item, opts or options())


BASE = ItemInputs(
    unrestricted=500.0,
    lines=[],
    prs=[],
    forecast={},
    policy={week(i): policy(i) for i in range(8)},
)


def inputs(**changes: Any) -> ItemInputs:
    return replace(BASE, **changes)


# ----------------------------------------------------------- which orders count


@pytest.mark.parametrize(
    ("an_order", "stock_rows", "reason"),
    [
        (order(week(1)), [stock()], ""),
        (order(week(1), batch="B1"), [stock(batch="B1")], rules.REASON_IN_STOCK),
        (order(TODAY - timedelta(days=3), rules.COMPLETED), [stock()], rules.REASON_RECEIVED),
        (order(TODAY, rules.COMPLETED), [stock()], ""),
        (order(TODAY - timedelta(days=rules.STALE_DAYS + 1)), [stock()], rules.REASON_OVERDUE),
        (order(TODAY - timedelta(days=rules.STALE_DAYS)), [stock()], ""),
        (order(week(1), rules.UNCONFIRMED), [stock()], rules.REASON_STATUS),
        (order(TODAY - timedelta(days=1), rules.COMPLETED), [], rules.REASON_RECEIVED),
    ],
)
def test_an_order_counts_unless_a_rule_leaves_it_out(
    an_order: OrderRow, stock_rows: list[StockRow], reason: str
) -> None:
    [classified] = classify_orders([an_order], stock_rows, rules.DEFAULT_GROUPS, TODAY)

    assert classified.reason == reason
    assert classified.include is (reason == "")


# ------------------------------------------------------------------ projection


def test_closing_stock_is_stock_plus_supply_minus_demand_week_by_week() -> None:
    cells = run(inputs(lines=[line(week(1) + timedelta(days=2), 300.0)]))

    assert [cell.closing for cell in cells] == [430.0, 660.0, 590.0, 520.0]
    assert [cell.sup_orders for cell in cells] == [0.0, 300.0, 0.0, 0.0]
    assert [cell.demand for cell in cells] == [70.0] * 4


def test_demand_in_the_first_week_covers_only_the_days_left() -> None:
    thursday = TODAY + timedelta(days=3)
    opts = RunOptions(gran="Week", today=thursday, end=week(2) - timedelta(days=1))

    cells = project(inputs(), opts)

    assert [cell.demand for cell in cells] == [40.0, 70.0]


def test_an_overdue_open_order_lands_in_the_first_week_as_past_due() -> None:
    cells = run(inputs(lines=[line(TODAY - timedelta(days=10), 80.0)]))

    assert cells[0].sup_orders == 80.0
    assert cells[0].sup_past_due == 80.0


def test_orders_after_the_horizon_and_orders_left_out_are_not_supply() -> None:
    cells = run(
        inputs(lines=[line(week(9)), line(week(1), 60.0, include=False)]),
    )

    assert sum(cell.sup_orders for cell in cells) == 0.0
    assert cells[1].not_counted == 60.0


def test_supply_added_by_hand_is_counted_and_reported_on_its_own() -> None:
    cells = run(inputs(lines=[line(week(2), 200.0, status=rules.MANUAL)]))

    assert cells[2].sup_manual == 200.0
    assert cells[2].sup_orders == 200.0
    assert cells[2].sup_past_due == 0.0


@pytest.mark.parametrize(("include_pr", "closing"), [(True, 480.0), (False, 430.0)])
def test_purchase_requisitions_count_only_when_asked_for(include_pr: bool, closing: float) -> None:
    prs = [PurchaseReq("DE", "7000001", TODAY, 50.0), PurchaseReq("DE", "7000001", week(20), 9.0)]

    cells = run(inputs(prs=prs), replace(options(), include_pr=include_pr))

    assert cells[0].sup_pr == 50.0
    assert cells[0].closing == closing


def test_demand_can_come_from_the_remaining_forecast() -> None:
    forecast = {week(0): ForecastRow("DE", "7000001", week(0), fc_full=90.0, fc_remaining=45.0)}

    cells = run(inputs(forecast=forecast), replace(options(2), demand_from_forecast=True))

    assert [cell.demand for cell in cells] == [45.0, 0.0]
    assert cells[0].fc_full == 90.0


def test_a_what_if_changes_demand_by_percent_and_by_typed_weeks() -> None:
    cells = run(inputs(), replace(options(2), demand_pct=10.0, demand_overrides={week(1): 5.0}))

    assert [round(cell.demand, 6) for cell in cells] == [77.0, 5.0]


def test_days_on_hand_and_the_corridor_follow_effective_daily_demand() -> None:
    [cell] = run(inputs(), options(1))

    assert cell.doh == 43.0
    assert (cell.pol_min, cell.pol_max) == (140.0, 420.0)
    assert (cell.min_doh, cell.max_doh) == (14.0, 42.0)


def test_without_policy_or_demand_there_are_no_days_on_hand() -> None:
    missing = run(inputs(policy={}), options(1))[0]
    no_demand = run(inputs(policy={week(0): policy(0, edd=0.0, dd=None)}), options(1))[0]
    bare = PolicyRow("DE", "7000001", week(0), None, None, None, None, None, None)

    assert (missing.doh, missing.pol_min, missing.dd) == (None, None, None)
    assert no_demand.doh is None
    assert no_demand.stocked_out is False
    assert run(inputs(policy={week(0): bare}), options(1))[0].pol_max is None


# ---------------------------------------------------------------------- alerts


def alerts_for(unrestricted: float, weeks: int = 6) -> list[int]:
    return weekly_alerts(run(inputs(unrestricted=unrestricted), options(weeks)))


def test_a_stockout_is_closing_stock_under_one_day_of_demand() -> None:
    # closing stock: 75, 5, -65 against a daily demand of 10
    assert alerts_for(145.0, weeks=3) == [
        rules.ALERT_BELOW,
        rules.ALERT_STOCKOUT,
        rules.ALERT_STOCKOUT,
    ]


def test_a_single_low_week_raises_nothing() -> None:
    # days on hand: 13.5 then 6.5. One week under half the minimum, two under the minimum.
    assert alerts_for(205.0, weeks=2) == [rules.ALERT_NONE, rules.ALERT_NONE]


def test_runs_of_low_days_on_hand_raise_below_minimum_then_critical() -> None:
    # days on hand per week: 13, 6, -1: three under the minimum, two under half of it
    no_dd = {week(i): policy(i, dd=None) for i in range(3)}
    cells = run(inputs(unrestricted=200.0, policy=no_dd), options(3))

    assert weekly_alerts(cells) == [rules.ALERT_BELOW, rules.ALERT_CRITICAL, rules.ALERT_CRITICAL]


def test_above_maximum_needs_four_weeks_over_it() -> None:
    # days on hand: 73, 66, 59, 52 against a maximum of 42
    assert alerts_for(800.0, weeks=4) == [rules.ALERT_ABOVE] * 4
    # 63, 56, 49, 42: the fourth week is on the maximum, not over it
    assert alerts_for(700.0, weeks=4) == [rules.ALERT_NONE] * 4


def test_a_month_takes_the_worst_alert_of_its_weeks() -> None:
    weeks = [date(2026, 11, 23), date(2026, 11, 30), date(2026, 12, 7), date(2027, 1, 4)]

    worst = monthly_alerts(weeks, [4, 1, 3, 0], today=date(2026, 12, 2))

    assert worst == {date(2026, 12, 1): 4, date(2027, 1, 1): 0}
