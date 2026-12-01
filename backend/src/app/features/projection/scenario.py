"""Applies a planner's what-if to the orders and the demand of one item."""

from collections.abc import Collection, Sequence
from dataclasses import replace
from datetime import date

from app.features.projection import rules
from app.features.projection.engine import RunOptions, SupplyLine, classify_orders
from app.features.projection.model import OrderRow, StockRow
from app.features.projection.periods import period_start
from app.features.projection.schemas import OrderEdit, Scenario


def _edited(line: SupplyLine, edit: OrderEdit) -> SupplyLine:
    include = line.include if edit.include is None else edit.include
    reason = line.reason
    if include:
        reason = ""
    elif line.include:
        reason = rules.REASON_LEFT_OUT
    return replace(
        line,
        include=include,
        reason=reason,
        arrival_date=edit.arrival_date or line.arrival_date,
    )


def edit_lines(lines: Sequence[SupplyLine], today: date, scenario: Scenario) -> list[SupplyLine]:
    """Apply the what-if's order edits to classified lines and add the supply typed by hand."""
    edits = {edit.key: edit for edit in scenario.orders}
    edited = [_edited(line, edits[line.key]) if line.key in edits else line for line in lines]
    edited.extend(
        SupplyLine(
            key=f"manual|{index}",
            status_group=rules.MANUAL,
            arrival_date=max(period_start(change.week, "Week"), today),
            qty=change.qty,
            include=True,
            reason="",
        )
        for index, change in enumerate(scenario.supply)
    )
    return edited


def scenario_lines(
    orders: Sequence[OrderRow],
    stock: Sequence[StockRow],
    statuses: Collection[str],
    today: date,
    scenario: Scenario,
) -> list[SupplyLine]:
    """Return the orders as the what-if counts them, plus supply added by hand.

    The what-if may change which status groups count, leave single orders out
    or bring them in, move their arrival, and add or remove supply in a week.
    When it keeps the status groups, ``edit_lines`` on the live lines gives the
    same answer without classifying the orders again.
    """
    counted = statuses if scenario.statuses is None else scenario.statuses
    return edit_lines(classify_orders(orders, stock, counted, today), today, scenario)


def scenario_options(opts: RunOptions, scenario: Scenario) -> RunOptions:
    """Return the run options with the what-if's demand changes."""
    overrides = {period_start(change.week, opts.gran): change.qty for change in scenario.demand}
    return replace(opts, demand_pct=scenario.demand_pct, demand_overrides=overrides)
