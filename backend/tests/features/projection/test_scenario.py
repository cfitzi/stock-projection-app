from datetime import date, timedelta

from app.features.projection import rules
from app.features.projection.engine import RunOptions
from app.features.projection.model import OrderRow
from app.features.projection.scenario import scenario_lines, scenario_options
from app.features.projection.schemas import OrderEdit, Scenario, WeekQuantity

TODAY = date(2026, 11, 30)
NEXT_WEEK = TODAY + timedelta(days=9)


def order(key: str, status: str) -> OrderRow:
    return OrderRow(key, "DE", "7000001", NEXT_WEEK, key, status, status, None, None, 100.0)


ORDERS = [order("confirmed", "In transit (50)"), order("unconfirmed", rules.UNCONFIRMED)]


def lines(scenario: Scenario) -> dict[str, tuple[bool, str, date]]:
    result = scenario_lines(ORDERS, [], rules.DEFAULT_GROUPS, TODAY, scenario)
    return {line.key: (line.include, line.reason, line.arrival_date) for line in result}


def test_an_empty_what_if_counts_orders_as_live_data_does() -> None:
    assert lines(Scenario()) == {
        "confirmed": (True, "", NEXT_WEEK),
        "unconfirmed": (False, rules.REASON_STATUS, NEXT_WEEK),
    }


def test_a_what_if_can_count_another_set_of_statuses() -> None:
    counted = lines(Scenario(statuses=[rules.UNCONFIRMED]))

    assert counted["unconfirmed"][0] is True
    assert counted["confirmed"][:2] == (False, rules.REASON_STATUS)


def test_single_orders_can_be_left_out_brought_in_and_moved() -> None:
    later = NEXT_WEEK + timedelta(days=7)
    edits = [
        OrderEdit(key="confirmed", include=False),
        OrderEdit(key="unconfirmed", include=True, arrival_date=later),
    ]

    changed = lines(Scenario(orders=edits))

    assert changed["confirmed"] == (False, rules.REASON_LEFT_OUT, NEXT_WEEK)
    assert changed["unconfirmed"] == (True, "", later)


def test_moving_an_order_keeps_whether_it_counts() -> None:
    earlier = NEXT_WEEK - timedelta(days=7)

    changed = lines(Scenario(orders=[OrderEdit(key="unconfirmed", arrival_date=earlier)]))

    assert changed["unconfirmed"] == (False, rules.REASON_STATUS, earlier)


def test_supply_added_by_hand_becomes_a_counted_manual_line_in_its_week() -> None:
    scenario = Scenario(supply=[WeekQuantity(week=NEXT_WEEK, qty=-40.0)])

    added = scenario_lines([], [], rules.DEFAULT_GROUPS, TODAY, scenario)[0]

    assert (added.status_group, added.qty, added.include) == (rules.MANUAL, -40.0, True)
    assert added.arrival_date == TODAY + timedelta(days=7)


def test_demand_changes_reach_the_run_options_on_the_week_start() -> None:
    opts = RunOptions(gran="Week", today=TODAY, end=TODAY + timedelta(days=27))
    scenario = Scenario(demand_pct=15.0, demand=[WeekQuantity(week=NEXT_WEEK, qty=30.0)])

    changed = scenario_options(opts, scenario)

    assert changed.demand_pct == 15.0
    assert changed.demand_overrides == {TODAY + timedelta(days=7): 30.0}
