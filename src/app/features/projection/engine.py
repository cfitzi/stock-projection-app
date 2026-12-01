"""The stock projection: which orders count, closing stock per period, alerts.

Ported from the Streamlit stock projection simulator (report_data.py), one
item at a time instead of one data frame for all items. The rules are the
same; where the code below makes a choice, the comment says which rule it is.
"""

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from app.features.projection import rules
from app.features.projection.model import (
    ForecastRow,
    Gran,
    OrderRow,
    PolicyRow,
    PurchaseReq,
    StockRow,
)
from app.features.projection.periods import period_end, period_list, period_start


@dataclass(frozen=True, slots=True)
class SupplyLine:
    """An order as the projection sees it: when, how much, and whether it counts."""

    key: str
    status_group: str
    arrival_date: date
    qty: float
    include: bool
    reason: str


@dataclass(frozen=True, slots=True)
class ItemInputs:
    """Everything the projection of one item reads."""

    unrestricted: float
    lines: Sequence[SupplyLine]
    prs: Sequence[PurchaseReq]
    forecast: Mapping[date, ForecastRow]
    policy: Mapping[date, PolicyRow]


@dataclass(frozen=True, slots=True)
class RunOptions:
    """How to run a projection.

    Attributes:
        gran: Week or month periods.
        today: The date the projection starts from.
        end: Last day of the horizon.
        include_pr: Whether purchase requisitions count as supply.
        demand_from_forecast: Use the remaining forecast as demand instead of
            effective daily demand times the days left in the period.
        demand_pct: What-if change of demand in percent, applied to every period.
        demand_overrides: What-if demand typed for single periods; replaces the
            calculated demand of that period.
    """

    gran: Gran
    today: date
    end: date
    include_pr: bool = True
    demand_from_forecast: bool = False
    demand_pct: float = 0.0
    demand_overrides: Mapping[date, float] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Cell:
    """The projection of one item in one period."""

    period: date
    fc_full: float
    fc_remaining: float
    demand: float
    dd: float | None
    edd: float | None
    sup_orders: float
    sup_manual: float
    sup_past_due: float
    sup_pr: float
    sup_counted: float
    not_counted: float
    closing: float
    ss: float | None
    pol_min: float | None
    pol_max: float | None
    doh: float | None = field(init=False)
    """Days on hand: closing stock divided by effective daily demand."""
    min_doh: float | None = field(init=False)
    """Policy minimum in days."""
    max_doh: float | None = field(init=False)
    """Policy maximum in days."""

    def __post_init__(self) -> None:
        # Worked out once here: alerts, the verdict and the views each read them.
        object.__setattr__(self, "doh", _per_day(self.closing, self.edd))
        object.__setattr__(self, "min_doh", _per_day(self.pol_min, self.edd))
        object.__setattr__(self, "max_doh", _per_day(self.pol_max, self.edd))

    @property
    def edd_ok(self) -> bool:
        """Tell whether days on hand can be calculated for this period."""
        return self.edd is not None and self.edd > 0

    @property
    def stocked_out(self) -> bool:
        """Stock out: closing stock is below one day of average daily demand."""
        return (
            self.dd is not None
            and self.dd > 0
            and self.closing < self.dd * rules.STOCKOUT_DEMAND_DAYS
        )


def _per_day(quantity: float | None, edd: float | None) -> float | None:
    if quantity is None or edd is None or edd <= 0:
        return None
    return quantity / edd


@dataclass(frozen=True, slots=True)
class Projected:
    """An item's projection with the alert of each period, and the worst of them."""

    cells: list[Cell]
    alerts: list[int]
    worst: int = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "worst", max(self.alerts, default=rules.ALERT_NONE))

    @property
    def needs_attention(self) -> bool:
        """Tell whether any period carries an alert."""
        return self.worst > rules.ALERT_NONE


def stock_by_group(stock: Iterable[StockRow]) -> dict[str, float]:
    """Add up an item's stock count per stock group."""
    totals: dict[str, float] = {}
    for row in stock:
        totals[row.stock_group] = totals.get(row.stock_group, 0.0) + row.qty
    return totals


def latest_count(stock: Iterable[StockRow]) -> date | None:
    """Return the date of an item's stock count, or ``None`` without one."""
    return max((row.stock_date for row in stock), default=None)


def _reason(order: OrderRow, in_stock: Collection[str], stock_date: date, today: date) -> str:
    """Return why an order is not supply regardless of its status, or ``""``."""
    completed = order.status_group == rules.COMPLETED
    if order.batch_id is not None and order.batch_id in in_stock:
        return rules.REASON_IN_STOCK
    if completed and order.arrival_date <= stock_date:
        return rules.REASON_RECEIVED
    if not completed and order.arrival_date < today - timedelta(days=rules.STALE_DAYS):
        return rules.REASON_OVERDUE
    return ""


def classify_orders(
    orders: Sequence[OrderRow], stock: Sequence[StockRow], statuses: Collection[str], today: date
) -> list[SupplyLine]:
    """Decide which orders of one item count as supply, and why the others do not.

    An order is left out when its batch is already in the stock count, when it
    was completed on or before the stock count, when it is open and more than
    ``STALE_DAYS`` days overdue, or when its status is not one of ``statuses``.
    """
    in_stock = {row.batch_id for row in stock if row.batch_id is not None}
    stock_date = latest_count(stock) or today - timedelta(days=1)
    lines = []
    for order in orders:
        reason = _reason(order, in_stock, stock_date, today)
        if not reason and order.status_group not in statuses:
            reason = rules.REASON_STATUS
        lines.append(
            SupplyLine(
                key=order.key,
                status_group=order.status_group,
                arrival_date=order.arrival_date,
                qty=order.qty,
                include=not reason,
                reason=reason,
            )
        )
    return lines


@dataclass(slots=True)
class _Supply:
    orders: float = 0.0
    manual: float = 0.0
    past_due: float = 0.0
    not_counted: float = 0.0


def _is_past_due(line: SupplyLine, today: date) -> bool:
    return line.arrival_date < today and line.status_group not in (rules.COMPLETED, rules.MANUAL)


def _add_line(supply: _Supply, line: SupplyLine, today: date) -> None:
    if not line.include:
        supply.not_counted += line.qty
        return
    supply.orders += line.qty
    if line.status_group == rules.MANUAL:
        supply.manual += line.qty
    if _is_past_due(line, today):
        supply.past_due += line.qty


def _supply_by_period(lines: Sequence[SupplyLine], opts: RunOptions) -> dict[date, _Supply]:
    """Sum order supply per period. Overdue open orders land in the first period."""
    buckets: dict[date, _Supply] = {}
    for line in lines:
        effective = max(line.arrival_date, opts.today)
        if effective > opts.end:
            continue
        bucket = buckets.setdefault(period_start(effective, opts.gran), _Supply())
        _add_line(bucket, line, opts.today)
    return buckets


def _prs_by_period(prs: Sequence[PurchaseReq], opts: RunOptions) -> dict[date, float]:
    buckets: dict[date, float] = {}
    for pr in prs:
        if pr.arrival_date > opts.end:
            continue
        period = period_start(max(pr.arrival_date, opts.today), opts.gran)
        buckets[period] = buckets.get(period, 0.0) + pr.qty
    return buckets


def _demand(
    period: date, policy: PolicyRow | None, forecast: ForecastRow | None, opts: RunOptions
) -> float:
    """Return the demand the projection consumes in one period."""
    override = opts.demand_overrides.get(period)
    if override is not None:
        return override
    if opts.demand_from_forecast:
        base = forecast.fc_remaining if forecast is not None else 0.0
    else:
        days_left = (period_end(period, opts.gran) - max(period, opts.today)).days + 1
        edd = policy.edd if policy is not None and policy.edd is not None else 0.0
        base = edd * days_left
    return base * (1 + opts.demand_pct / rules.PERCENT)


def _corridor(policy: PolicyRow | None) -> tuple[float | None, float | None]:
    """Policy minimum = safety + strategic stock; maximum = minimum + lot size."""
    if policy is None or (policy.ss is None and policy.strat is None and policy.ls is None):
        return None, None
    minimum = (policy.ss or 0.0) + (policy.strat or 0.0)
    return minimum, minimum + (policy.ls or 0.0)


def project(inputs: ItemInputs, opts: RunOptions) -> list[Cell]:
    """Project one item over the horizon.

    Closing stock = unrestricted stock today + cumulative (counted order
    supply + purchase requisitions, when counted - demand).
    """
    supply = _supply_by_period(inputs.lines, opts)
    prs = _prs_by_period(inputs.prs, opts)
    closing = inputs.unrestricted
    cells = []
    for period in period_list(opts.today, opts.end, opts.gran):
        policy = inputs.policy.get(period)
        forecast = inputs.forecast.get(period)
        bucket = supply.get(period, _Supply())
        sup_pr = prs.get(period, 0.0)
        counted = bucket.orders + (sup_pr if opts.include_pr else 0.0)
        demand = _demand(period, policy, forecast, opts)
        closing += counted - demand
        pol_min, pol_max = _corridor(policy)
        cells.append(
            Cell(
                period=period,
                fc_full=forecast.fc_full if forecast is not None else 0.0,
                fc_remaining=forecast.fc_remaining if forecast is not None else 0.0,
                demand=demand,
                dd=policy.dd if policy is not None else None,
                edd=policy.edd if policy is not None else None,
                sup_orders=bucket.orders,
                sup_manual=bucket.manual,
                sup_past_due=bucket.past_due,
                sup_pr=sup_pr,
                sup_counted=counted,
                not_counted=bucket.not_counted,
                closing=closing,
                ss=policy.ss if policy is not None else None,
                pol_min=pol_min,
                pol_max=pol_max,
            )
        )
    return cells


def _runs(flags: Sequence[bool], length: int) -> list[bool]:
    """Keep only the flags that sit in a run of at least ``length`` in a row."""
    kept = [False] * len(flags)
    start = 0
    while start < len(flags):
        stop = start
        while stop < len(flags) and flags[stop]:
            stop += 1
        if stop - start >= length:
            kept[start:stop] = [True] * (stop - start)
        start = stop + 1
    return kept


def _under(cell: Cell, share: float) -> bool:
    return cell.doh is not None and cell.min_doh is not None and cell.doh < share * cell.min_doh


def _over(cell: Cell) -> bool:
    return (
        cell.doh is not None
        and cell.max_doh is not None
        and cell.max_doh > 0
        and cell.doh > cell.max_doh
    )


def weekly_alerts(cells: Sequence[Cell]) -> list[int]:
    """Return the alert of each week of a weekly projection of one item.

    Stockout beats everything. Otherwise, in this order: critically low,
    below minimum, above maximum. Each needs its condition to hold for a
    number of weeks in a row; the numbers are in rules.py.
    """
    critical = _runs([_under(cell, rules.CRITICAL_SHARE) for cell in cells], rules.CRITICAL_WEEKS)
    below = _runs([_under(cell, 1.0) for cell in cells], rules.BELOW_WEEKS)
    above = _runs([_over(cell) for cell in cells], rules.ABOVE_WEEKS)
    alerts = []
    for index, cell in enumerate(cells):
        ranked = (
            (cell.stocked_out, rules.ALERT_STOCKOUT),
            (critical[index], rules.ALERT_CRITICAL),
            (below[index], rules.ALERT_BELOW),
            (above[index], rules.ALERT_ABOVE),
        )
        alerts.append(next((code for flag, code in ranked if flag), rules.ALERT_NONE))
    return alerts


def monthly_alerts(weeks: Sequence[date], alerts: Sequence[int], today: date) -> dict[date, int]:
    """Give each month the worst alert of its weeks."""
    worst: dict[date, int] = {}
    for week, alert in zip(weeks, alerts, strict=True):
        month = period_start(max(week, today), "Month")
        worst[month] = max(worst.get(month, rules.ALERT_NONE), alert)
    return worst
