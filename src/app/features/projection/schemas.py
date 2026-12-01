"""Request and response models of the projection API."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.features.projection import rules
from app.features.projection.rules import Dimension


class Assumptions(BaseModel):
    """How the projection is calculated. Every field has the standard value as default.

    Attributes:
        uom: Unit of measure of all quantities.
        demand_basis: ``policy`` = effective daily demand times the days left
            in each period; ``forecast`` = remaining forecast of the version.
        statuses: Order status groups that count as supply. ``None`` means the
            standard set: confirmed and completed orders.
        include_purchase_reqs: Whether purchase requisitions count as supply.
        forecast_version: Forecast version, or ``None`` for the latest.
        forecast_strategy: Forecast strategy that goes with the version.
    """

    uom: rules.Uom = rules.DEFAULT_UOM
    demand_basis: rules.DemandBasis = rules.DEFAULT_DEMAND_BASIS
    statuses: list[str] | None = None
    include_purchase_reqs: bool = rules.DEFAULT_INCLUDE_PURCHASE_REQS
    forecast_version: str | None = None
    forecast_strategy: str | None = None


class Scope(BaseModel):
    """Which items to look at, and how far ahead."""

    filters: dict[Dimension, list[str]] = Field(default_factory=dict)
    weeks: int = Field(default=rules.DEFAULT_WEEKS, ge=rules.MIN_WEEKS, le=rules.MAX_WEEKS)


class ProjectionQuery(BaseModel):
    """Scope and assumptions: what every projection request carries."""

    scope: Scope = Field(default_factory=Scope)
    assumptions: Assumptions = Field(default_factory=Assumptions)


class OrderEdit(BaseModel):
    """A what-if change to one order: count it or not, or move its arrival."""

    key: str
    include: bool | None = None
    arrival_date: date | None = None


class WeekQuantity(BaseModel):
    """A quantity in one week, identified by any day of that week."""

    week: date
    qty: float


class Scenario(BaseModel):
    """A planner's what-if. It lives in the browser session and is never stored.

    Attributes:
        demand_pct: Change of demand in percent, in every week.
        statuses: Order status groups that count as supply in the what-if,
            or ``None`` to keep the assumptions' set.
        orders: Changes to single orders.
        supply: Supply added (or, when negative, removed) by hand per week.
        demand: Demand typed for single weeks; replaces the calculated demand.
    """

    demand_pct: float = Field(default=0.0, ge=rules.MIN_DEMAND_PCT, le=rules.MAX_DEMAND_PCT)
    statuses: list[str] | None = None
    orders: list[OrderEdit] = Field(default_factory=list)
    supply: list[WeekQuantity] = Field(default_factory=list)
    demand: list[WeekQuantity] = Field(default_factory=list)


class ItemQuery(ProjectionQuery):
    """One country and material, optionally with a what-if."""

    country_id: str
    material_id: str
    scenario: Scenario | None = None


class ExploreQuery(ProjectionQuery):
    """Everything in scope as a table."""

    period: Literal["week", "month"] = "month"
    group_by: Dimension = rules.GROUP_BY_CHOICES[0]
    only_attention: bool = False


class SearchQuery(ProjectionQuery):
    """Find items by country or material."""

    text: str = Field(min_length=1, max_length=rules.MAX_SEARCH_TEXT)


class ExportQuery(ProjectionQuery):
    """What to export: the scope, or one item with its what-if."""

    country_id: str | None = None
    material_id: str | None = None
    scenario: Scenario | None = None


# ----------------------------------------------------------------- responses


class StatusGroup(BaseModel):
    """An order status group and whether it counts as supply by default."""

    name: str
    counted_by_default: bool


class VersionOption(BaseModel):
    """A forecast version on offer."""

    version: str
    strategy: str
    label: str


class TableFreshness(BaseModel):
    """When one source table was last refreshed."""

    label: str
    last_altered: datetime


class Freshness(BaseModel):
    """How fresh the data behind the projection is."""

    read_at: datetime
    tables: list[TableFreshness]


class Access(BaseModel):
    """Who the caller is and what they may see."""

    email: str
    countries: int
    source: str
    querying_as: Literal["user", "service principal", "demo"]


class RuleSet(BaseModel):
    """The rules of the projection, so the frontend never repeats a number.

    Every value comes from rules.py.
    """

    stale_days: int
    stock_window_days: int
    stockout_demand_days: float
    critical_share: float
    critical_weeks: int
    below_weeks: int
    above_weeks: int
    default_weeks: int
    horizon_choices: list[int]
    min_demand_pct: float
    max_demand_pct: float
    uoms: list[str]
    refresh_minutes: int
    manual_group: str
    group_by_choices: list[Dimension]


class Alert(BaseModel):
    """An alert the projection can raise, so the frontend never repeats a code or a label.

    Attributes:
        code: The value the projection sends in ``status`` and ``worst``. A
            higher code is more urgent; 0 means no alert.
        key: The name the frontend refers to the alert by.
        label: The alert's name as the planner reads it.
        description: When the alert is raised, written from the rules in force.
    """

    code: int
    key: rules.AlertKey
    label: str
    description: str


class StandardView(BaseModel):
    """The scope and assumptions the app opens on, every value stated.

    The frontend starts from this and compares against it, so it holds no
    defaults of its own.
    """

    filters: dict[Dimension, list[str]]
    weeks: int
    uom: rules.Uom
    demand_basis: rules.DemandBasis
    statuses: list[str]
    include_purchase_reqs: bool


class ProjectionContext(BaseModel):
    """What the app shell needs before the first projection request."""

    data_source: Literal["demo", "databricks"]
    today: date
    rules: RuleSet
    access: Access
    alerts: list[Alert]
    status_groups: list[StatusGroup]
    versions: list[VersionOption]
    dimensions: dict[Dimension, list[str]]
    dimension_labels: dict[Dimension, str]
    standard: StandardView
    freshness: Freshness


class ItemRef(BaseModel):
    """A country and material, with their names."""

    country_id: str
    material_id: str
    country: str
    material_text: str


class OverviewItem(ItemRef):
    """An item that needs attention, with its week-by-week status."""

    worst: int
    first_week: int
    strip: list[int]
    doh_now: float | None
    min_doh: float | None
    max_doh: float | None


class Overview(BaseModel):
    """The worklist: how many items need attention, and which."""

    today: date
    read_at: datetime
    weeks: list[date]
    total_items: int
    counts: list[int]
    latest_stock_date: date | None
    items: list[OverviewItem]


class WeekCell(BaseModel):
    """The projection of one item in one week.

    Attributes:
        closing: Projected closing stock, unrestricted.
        supply: Order supply counted, including supply added by hand.
        purchase_reqs: Purchase requisitions arriving in the week.
        counted: All supply the projection counts: order supply, plus
            purchase requisitions when they are counted.
        not_counted: Orders arriving in the week that are not counted.
        demand: Demand consumed by the projection.
        doh: Days on hand.
        min_doh: Policy minimum in days.
        max_doh: Policy maximum in days.
        pol_min: Policy minimum as a quantity.
        pol_max: Policy maximum as a quantity.
        status: Alert code, 0 (none) to 4 (stockout).
    """

    closing: float
    supply: float
    purchase_reqs: float
    counted: float
    not_counted: float
    demand: float
    doh: float | None
    min_doh: float | None
    max_doh: float | None
    pol_min: float | None
    pol_max: float | None
    status: int


class Summary(BaseModel):
    """What a projection amounts to, in facts and in one sentence."""

    worst: int
    first_week: int
    weeks_in_worst: int
    stockout_weeks: int
    min_closing: float
    min_closing_week: int
    min_doh: float | None
    max_doh: float | None
    next_supply_week: int | None
    next_supply_qty: float
    headline: str
    detail: str


class Projection(BaseModel):
    """A weekly projection of one item."""

    cells: list[WeekCell]
    summary: Summary


class OrderView(BaseModel):
    """One order of an item, on live data and in the what-if."""

    key: str
    order_id: str
    status_group: str
    status_detail: str
    from_location: str | None
    batch_id: str | None
    qty: float
    arrival_date: date
    counted: bool
    reason: str
    what_if_arrival_date: date
    what_if_counted: bool


class ItemHeader(ItemRef):
    """The item and its stock today."""

    unrestricted: float
    stock_date: date | None
    stock: dict[str, float]


class ItemView(BaseModel):
    """One item: live projection, what-if projection when asked for, and orders."""

    header: ItemHeader
    weeks: list[date]
    purchase_reqs_counted: bool
    baseline: Projection
    what_if: Projection | None
    orders: list[OrderView]


class ExploreCell(BaseModel):
    """One period of one row of the explore table."""

    closing: float
    doh: float | None
    supply: float
    demand: float
    status: int


class ExploreItem(ItemRef):
    """An item row of the explore table."""

    worst: int
    cells: list[ExploreCell]


class ExploreGroup(BaseModel):
    """A group row of the explore table, with its items."""

    name: str
    attention: int
    cells: list[ExploreCell]
    items: list[ExploreItem]


class ExploreView(BaseModel):
    """Everything in scope, grouped, one cell per period."""

    period: Literal["week", "month"]
    periods: list[date]
    total_items: int
    groups: list[ExploreGroup]


class Reloaded(BaseModel):
    """Confirmation that cached data was dropped."""

    reloaded_at: datetime
