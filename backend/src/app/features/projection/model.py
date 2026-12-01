"""Domain records of the stock projection. The rules that govern them are in rules.py."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from app.features.projection import rules

Gran = Literal["Week", "Month"]
ItemKey = tuple[str, str]
"""(country id, material id): the grain of the projection."""


@dataclass(frozen=True, slots=True)
class StockRow:
    """One batch-level line of the latest realised stock count of an item."""

    country_id: str
    material_id: str
    stock_date: date
    stock_group: str
    batch_id: str | None
    qty: float


@dataclass(frozen=True, slots=True)
class OrderRow:
    """One order-book line that may count as supply."""

    key: str
    country_id: str
    material_id: str
    arrival_date: date
    order_id: str
    status_group: str
    status_detail: str
    from_location: str | None
    batch_id: str | None
    qty: float


@dataclass(frozen=True, slots=True)
class PurchaseReq:
    """One purchase requisition, dated on its expected availability."""

    country_id: str
    material_id: str
    arrival_date: date
    qty: float


@dataclass(frozen=True, slots=True)
class ForecastRow:
    """Forecast of an item in one period: the whole period and what is left of it."""

    country_id: str
    material_id: str
    period: date
    fc_full: float
    fc_remaining: float


@dataclass(frozen=True, slots=True)
class PolicyRow:
    """Inventory policy of an item in one period.

    Attributes:
        dd: Average daily demand.
        edd: Effective daily demand, the default demand of the projection.
        ss: Safety stock quantity at period end.
        strat: Strategic stock quantity at period end.
        ls: Lot size at period end.
        segment_id: The item's segment, as recorded on the policy.
    """

    country_id: str
    material_id: str
    period: date
    dd: float | None
    edd: float | None
    ss: float | None
    strat: float | None
    ls: float | None
    segment_id: str | None


@dataclass(frozen=True, slots=True)
class Country:
    """A country and where it sits in the sales hierarchy."""

    country_id: str
    country: str
    region: str
    sales_area: str
    country_cluster: str
    affiliate_type: str


@dataclass(frozen=True, slots=True)
class Material:
    """A finished-goods material and its product hierarchy."""

    material_id: str
    material_text: str
    therapy: str
    brand: str
    platform: str
    product: str


@dataclass(frozen=True, slots=True)
class Dims:
    """The dimension tables, keyed by id."""

    countries: dict[str, Country]
    materials: dict[str, Material]
    segments: dict[str, str]


@dataclass(frozen=True, slots=True)
class ForecastVersion:
    """A forecast version and strategy the planner may pick."""

    version: str
    strategy: str

    @property
    def month(self) -> str:
        """The month the version was made in, as ``yyyyMM``."""
        return self.version[rules.VERSION_MONTH]

    @property
    def variant(self) -> str:
        """The version's variant, such as ``local``."""
        return self.version[rules.VERSION_VARIANT]


@dataclass(frozen=True, slots=True)
class TableRefresh:
    """When a gold table was last refreshed."""

    label: str
    last_altered: datetime


@dataclass(frozen=True, slots=True)
class Entitlements:
    """The countries a caller may see, and how that was established."""

    countries: frozenset[str]
    source: str
