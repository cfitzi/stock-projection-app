"""Shapes the engine's results into the API's response models."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from typing import TYPE_CHECKING, get_args

from app.features.projection import rules
from app.features.projection.engine import Cell, SupplyLine, weekly_alerts
from app.features.projection.loader import ItemInfo
from app.features.projection.model import Dims, ForecastVersion, TableRefresh
from app.features.projection.schemas import (
    Dimension,
    ExploreCell,
    ExploreGroup,
    ExploreItem,
    ExploreQuery,
    ExploreView,
    Freshness,
    ItemHeader,
    ItemRef,
    ItemView,
    OrderView,
    Overview,
    OverviewItem,
    Projection,
    RuleSet,
    StandardView,
    StatusGroup,
    TableFreshness,
    VersionOption,
    WeekCell,
)
from app.features.projection.verdict import summarise

if TYPE_CHECKING:
    from app.features.projection.service import Frame

Row = tuple[ItemInfo, list[Cell], list[int]]
"""An item with its projection and the alert of each period."""
Lines = tuple[list[SupplyLine], list[Cell]]
"""An item's order lines and the projection they lead to."""


def rule_set() -> RuleSet:
    """Return the rules the frontend states in its texts and controls."""
    return RuleSet(
        stale_days=rules.STALE_DAYS,
        stock_window_days=rules.STOCK_WINDOW_DAYS,
        stockout_demand_days=rules.STOCKOUT_DEMAND_DAYS,
        critical_share=rules.CRITICAL_SHARE,
        critical_weeks=rules.CRITICAL_WEEKS,
        below_weeks=rules.BELOW_WEEKS,
        above_weeks=rules.ABOVE_WEEKS,
        default_weeks=rules.DEFAULT_WEEKS,
        horizon_choices=list(rules.HORIZON_CHOICES),
        min_demand_pct=rules.MIN_DEMAND_PCT,
        max_demand_pct=rules.MAX_DEMAND_PCT,
        uoms=list(rules.UOMS),
        refresh_minutes=int(rules.DATA_TTL.total_seconds() // 60),
        manual_group=rules.MANUAL,
    )


def standard_view() -> StandardView:
    """Return the scope and assumptions the app opens on."""
    return StandardView(
        filters={
            dimension: list(rules.STANDARD_FILTERS[dimension])
            for dimension in get_args(Dimension)
            if dimension in rules.STANDARD_FILTERS
        },
        weeks=rules.DEFAULT_WEEKS,
        uom=rules.DEFAULT_UOM,
        demand_basis=rules.DEFAULT_DEMAND_BASIS,
        statuses=list(rules.DEFAULT_GROUPS),
        include_purchase_reqs=rules.DEFAULT_INCLUDE_PURCHASE_REQS,
    )


def status_groups() -> list[StatusGroup]:
    """Return the order status groups, earliest stage first."""
    return [
        StatusGroup(name=name, counted_by_default=name in rules.DEFAULT_GROUPS)
        for name in rules.STATUS_OPTIONS
    ]


def version_option(version: ForecastVersion) -> VersionOption:
    """Return a forecast version with the label the planner picks it by."""
    month, variant = version.version[4:10], version.version[11:]
    return VersionOption(
        version=version.version,
        strategy=version.strategy,
        label=f"{month} ({variant}) + {version.strategy}",
    )


def freshness(tables: Sequence[TableRefresh], read_at: datetime) -> Freshness:
    """Return when the source tables were refreshed."""
    return Freshness(
        read_at=read_at,
        tables=[TableFreshness(label=t.label, last_altered=t.last_altered) for t in tables],
    )


def dimension_options(dims: Dims, allowed: frozenset[str]) -> dict[Dimension, list[str]]:
    """List the values each scope filter can offer to this caller."""
    holders: list[object] = [c for c in dims.countries.values() if c.country_id in allowed]
    holders += dims.materials.values()
    options: dict[Dimension, list[str]] = {}
    for dimension in get_args(Dimension):
        values = {
            str(getattr(holder, dimension)) for holder in holders if hasattr(holder, dimension)
        }
        if dimension == "segment":
            values = set(dims.segments.values())
        options[dimension] = sorted(values - {rules.NOT_ASSIGNED})
    return options


def item_ref(info: ItemInfo) -> ItemRef:
    """Return an item's ids and names."""
    return ItemRef(
        country_id=info.key[0],
        material_id=info.key[1],
        country=info.country_name,
        material_text=info.material_text,
    )


def _overview_item(row: Row) -> OverviewItem:
    info, cells, alerts = row
    worst = max(alerts)
    now = cells[0]
    return OverviewItem(
        **item_ref(info).model_dump(),
        worst=worst,
        first_week=alerts.index(worst),
        strip=alerts,
        doh_now=now.doh,
        min_doh=now.min_doh,
        max_doh=now.max_doh,
    )


def overview(frame: Frame, rows: Sequence[Row]) -> Overview:
    """Return the worklist: counts per alert and the items that carry one."""
    counts = [0] * len(rules.ALERT_CODES)
    for _info, _cells, alerts in rows:
        counts[max(alerts)] += 1
    attention = [_overview_item(row) for row in rows if max(row[2]) > rules.ALERT_NONE]
    attention.sort(
        key=lambda item: (-item.worst, item.first_week, item.country, item.material_text)
    )
    stock_dates = [
        stock.stock_date for info, _c, _a in rows for stock in frame.base.stock.get(info.key, ())
    ]
    return Overview(
        today=frame.opts.today,
        read_at=frame.base.read_at,
        weeks=[cell.period for cell in rows[0][1]] if rows else [],
        total_items=len(rows),
        counts=counts,
        latest_stock_date=max(stock_dates, default=None),
        items=attention,
    )


def _week_cell(cell: Cell, alert: int) -> WeekCell:
    return WeekCell(
        closing=cell.closing,
        supply=cell.sup_orders,
        purchase_reqs=cell.sup_pr,
        not_counted=cell.not_counted,
        demand=cell.demand,
        doh=cell.doh,
        min_doh=cell.min_doh,
        max_doh=cell.max_doh,
        pol_min=cell.pol_min,
        pol_max=cell.pol_max,
        status=alert,
    )


def projection(cells: Sequence[Cell], alerts: list[int]) -> Projection:
    """Return a weekly projection with its summary."""
    return Projection(
        cells=[_week_cell(cell, alert) for cell, alert in zip(cells, alerts, strict=True)],
        summary=summarise(cells, alerts),
    )


def _orders(frame: Frame, info: ItemInfo, live: Lines, what_if: Lines | None) -> list[OrderView]:
    changed = {line.key: line for line in (what_if or live)[0]}
    views = []
    for order, line in zip(frame.base.orders.get(info.key, ()), live[0], strict=True):
        after = changed[order.key]
        views.append(
            OrderView(
                key=order.key,
                order_id=order.order_id,
                status_group=order.status_group,
                status_detail=order.status_detail,
                from_location=order.from_location,
                batch_id=order.batch_id,
                qty=order.qty,
                arrival_date=order.arrival_date,
                counted=line.include,
                reason=line.reason,
                what_if_arrival_date=after.arrival_date,
                what_if_counted=after.include,
            )
        )
    return views


def _header(frame: Frame, info: ItemInfo) -> ItemHeader:
    stock: dict[str, float] = {}
    rows = frame.base.stock.get(info.key, ())
    for row in rows:
        stock[row.stock_group] = stock.get(row.stock_group, 0.0) + row.qty
    return ItemHeader(
        **item_ref(info).model_dump(),
        unrestricted=stock.get(rules.UNRESTRICTED, 0.0),
        stock_date=max((row.stock_date for row in rows), default=None),
        stock=stock,
    )


def item_view(frame: Frame, info: ItemInfo, live: Lines, what_if: Lines | None) -> ItemView:
    """Return one item on live data and, when given, in the what-if."""
    return ItemView(
        header=_header(frame, info),
        weeks=[cell.period for cell in live[1]],
        purchase_reqs_counted=frame.opts.include_pr,
        baseline=projection(live[1], weekly_alerts(live[1])),
        what_if=projection(what_if[1], weekly_alerts(what_if[1])) if what_if else None,
        orders=_orders(frame, info, live, what_if),
    )


def _explore_cell(cell: Cell, alert: int) -> ExploreCell:
    return ExploreCell(
        closing=cell.closing,
        doh=cell.doh,
        supply=cell.sup_counted,
        demand=cell.demand,
        status=alert,
    )


def _group_cell(cells: Sequence[Cell], alerts: Sequence[int]) -> ExploreCell:
    """Add up one period over a group. Days on hand = stock over demand of the items that have one."""
    covered = [cell for cell in cells if cell.edd_ok]
    edd = sum(cell.edd or 0.0 for cell in covered)
    return ExploreCell(
        closing=sum(cell.closing for cell in cells),
        doh=sum(cell.closing for cell in covered) / edd if edd > 0 else None,
        supply=sum(cell.sup_counted for cell in cells),
        demand=sum(cell.demand for cell in cells),
        status=max(alerts),
    )


def _group(name: str, rows: Sequence[Row]) -> ExploreGroup:
    periods = range(len(rows[0][1]))
    return ExploreGroup(
        name=name,
        attention=sum(1 for row in rows if max(row[2]) > rules.ALERT_NONE),
        cells=[
            _group_cell([row[1][p] for row in rows], [row[2][p] for row in rows]) for p in periods
        ],
        items=[
            ExploreItem(
                **item_ref(info).model_dump(),
                worst=max(alerts),
                cells=[_explore_cell(c, a) for c, a in zip(cells, alerts, strict=True)],
            )
            for info, cells, alerts in rows
        ],
    )


def explore(query: ExploreQuery, periods: Sequence[date], rows: Sequence[Row]) -> ExploreView:
    """Return the rows grouped by the dimension asked for."""
    kept = [row for row in rows if not query.only_attention or max(row[2]) > rules.ALERT_NONE]
    groups: dict[str, list[Row]] = {}
    for row in kept:
        groups.setdefault(row[0].attr(query.group_by), []).append(row)
    return ExploreView(
        period=query.period,
        periods=list(periods),
        total_items=len(kept),
        groups=[_group(name, groups[name]) for name in sorted(groups)],
    )
