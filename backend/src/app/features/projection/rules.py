"""Every business value of the stock projection, set once.

Nothing else in the app repeats these numbers, names or groupings: the engine,
the gold queries, the request bounds and the API all read them from here, and
the frontend receives them through ``/projection/context`` instead of keeping
its own copy. To change a rule, change it here.

The values are the ones the Streamlit stock projection simulator used. No
business owner has confirmed them yet; they are reproduced, not redesigned.
"""

from datetime import timedelta
from typing import Final, Literal, get_args

# ------------------------------------------------------------------ data scope
GOLD_CATALOG: Final = "psq_supply_chain_gold"
GOLD_SCHEMA_NAME: Final = "scct"
GOLD_SCHEMA: Final = f"{GOLD_CATALOG}.{GOLD_SCHEMA_NAME}"
FINISHED_GOODS_PATTERN: Final = r"^7[0-9]{6}$"
"""Finished goods only: 7-digit materials starting with 7."""
Uom = Literal["u1", "u3"]
UOMS: Final[tuple[str, ...]] = get_args(Uom)
DEFAULT_UOM: Final = "u1"
DemandBasis = Literal["policy", "forecast"]
DEFAULT_DEMAND_BASIS: Final = "policy"
"""Demand = effective daily demand times the days left in each period."""
DEFAULT_INCLUDE_PURCHASE_REQS: Final = True
STOCK_COUNT_SCENARIOS: Final = (1, 3)
"""Inventory scenarios that hold realised stock counts."""
STOCK_WINDOW_DAYS: Final = 45
"""How far back a stock count, or a completed order, is still read."""
FORECAST_MONTHS_BACK: Final = 3
"""Forecast versions of this many past months are offered."""
FORECAST_VERSION_PATTERN: Final = "^OMP-[0-9]+-"
VERSION_MONTH: Final = slice(4, 10)
"""Where a version name holds its month: ``OMP-202611-local`` -> ``202611``."""
VERSION_VARIANT: Final = slice(11, None)
"""Where a version name holds its variant: ``OMP-202611-local`` -> ``local``."""
LOCAL_VARIANT: Final = "local"
"""The variant offered first within a month."""
FORECAST_BASE_EVENTS: Final = "Base"

# ---------------------------------------------------------- orders and supply
REJECTED_CATEGORY: Final = 13
"""Order category that is never read."""
COMPLETED_CATEGORY: Final = 11
STALE_DAYS: Final = 60
"""Open orders more than this many days overdue are not counted as supply."""

UNCONFIRMED: Final = "Unconfirmed Orders (10)"
OUTSIDE_PRODUCTION: Final = "Outside Production (12)"
NOT_PRODUCED: Final = "Not Produced (16)"
RELEASED: Final = "Released to Production (17-20)"
PRODUCED_NOT_RELEASED: Final = "Produced Not Released (21)"
PRODUCED_RELEASED: Final = "Produced Released (22)"
SHIPMENT_BOOKED: Final = "Shipment booked (30)"
IN_TRANSIT: Final = "In transit (50)"
REPACK: Final = "Repack ongoing (50)"
COMPLETED: Final = "Completed (50)"
MANUAL: Final = "Manual adjustment"
OTHER: Final = "Other"
NOT_ASSIGNED: Final = "Not assigned"

# Order category id -> status group shown to the planner.
STATUS_GROUPS: Final[dict[int, str]] = {
    1: UNCONFIRMED,
    14: UNCONFIRMED,
    2: OUTSIDE_PRODUCTION,
    3: NOT_PRODUCED,
    4: RELEASED,
    5: RELEASED,
    6: RELEASED,
    7: PRODUCED_NOT_RELEASED,
    8: PRODUCED_RELEASED,
    9: SHIPMENT_BOOKED,
    10: IN_TRANSIT,
    12: REPACK,
    COMPLETED_CATEGORY: COMPLETED,
}
CONFIRMED_GROUPS: Final[tuple[str, ...]] = (
    OUTSIDE_PRODUCTION,
    NOT_PRODUCED,
    RELEASED,
    PRODUCED_NOT_RELEASED,
    PRODUCED_RELEASED,
    SHIPMENT_BOOKED,
    IN_TRANSIT,
    REPACK,
)
STATUS_OPTIONS: Final[tuple[str, ...]] = (UNCONFIRMED, *CONFIRMED_GROUPS, COMPLETED, OTHER)
"""Every status group, from the earliest stage of an order to the latest."""
DEFAULT_GROUPS: Final[tuple[str, ...]] = (*CONFIRMED_GROUPS, COMPLETED)
"""Status groups that count as supply unless the planner says otherwise."""

# Why an order is not counted as supply.
REASON_IN_STOCK: Final = "Batch already in stock"
REASON_RECEIVED: Final = "Received before stock count"
REASON_OVERDUE: Final = f"More than {STALE_DAYS} days overdue"
REASON_STATUS: Final = "Status not selected"
REASON_LEFT_OUT: Final = "Left out in your what-if"

# ----------------------------------------------------------------------- stock
UNRESTRICTED: Final = "Unrestricted"
# Stock type id -> stock group. Only unrestricted stock opens the projection.
STOCK_GROUPS: Final[dict[str, str]] = {
    "A": UNRESTRICTED,
    "K": UNRESTRICTED,
    "B": "QI",
    "L": "QI",
    "H": "Transit",
    "I": "Transit",
    "C": "Returns",
    "F": "Transfer",
    "D": "Blocked",
}

# ---------------------------------------------------------------------- alerts
# Alert codes; the highest wins.
ALERT_NONE: Final = 0
ALERT_ABOVE: Final = 1
ALERT_BELOW: Final = 2
ALERT_CRITICAL: Final = 3
ALERT_STOCKOUT: Final = 4
ALERT_CODES: Final = (ALERT_NONE, ALERT_ABOVE, ALERT_BELOW, ALERT_CRITICAL, ALERT_STOCKOUT)
AlertKey = Literal["none", "above", "below", "critical", "stockout"]
# Alert code -> the name the frontend refers to it by, and the label it shows.
ALERTS: Final[dict[int, tuple[AlertKey, str]]] = {
    ALERT_NONE: ("none", "Within range"),
    ALERT_ABOVE: ("above", "Above maximum"),
    ALERT_BELOW: ("below", "Below minimum"),
    ALERT_CRITICAL: ("critical", "Critically low"),
    ALERT_STOCKOUT: ("stockout", "Stockout"),
}

STOCKOUT_DEMAND_DAYS: Final = 1.0
"""Stockout: closing stock is below this many days of average daily demand."""
CRITICAL_SHARE: Final = 0.5
"""Critically low: days on hand under this share of the policy minimum ..."""
CRITICAL_WEEKS: Final = 2
"""... for at least this many weeks in a row."""
BELOW_WEEKS: Final = 3
"""Below minimum: days on hand under the policy minimum for this many weeks in a row."""
ABOVE_WEEKS: Final = 4
"""Above maximum: days on hand over the policy maximum for this many weeks in a row."""

# --------------------------------------------------------- horizon and what-if
MIN_WEEKS: Final = 4
MAX_WEEKS: Final = 104
DEFAULT_WEEKS: Final = 26
HORIZON_CHOICES: Final = (13, 26, 52)
"""Horizons, in weeks, offered in the scope bar."""
SERIES_WEEKS: Final = max(HORIZON_CHOICES)
"""Forecast and policy are read at least this far ahead, so moving between the
offered horizons reads nothing again. Longer horizons read up to ``MAX_WEEKS``."""
MIN_DEMAND_PCT: Final = -100.0
MAX_DEMAND_PCT: Final = 500.0

# ------------------------------------------------------------------ dimensions
Dimension = Literal[
    "region",
    "sales_area",
    "country_cluster",
    "country",
    "affiliate_type",
    "therapy",
    "brand",
    "platform",
    "product",
    "segment",
]
DIMENSION_LABELS: Final[dict[Dimension, str]] = {
    "region": "Region",
    "sales_area": "Sales area",
    "country_cluster": "Country cluster",
    "country": "Country",
    "affiliate_type": "Affiliate type",
    "therapy": "Therapy",
    "brand": "Brand",
    "platform": "Platform",
    "product": "Product",
    "segment": "Segment",
}
COUNTRY_DIMENSIONS: Final[frozenset[Dimension]] = frozenset(
    {"region", "sales_area", "country_cluster", "country", "affiliate_type"}
)
"""Dimensions read from the country: each is a field of ``model.Country``."""
MATERIAL_DIMENSIONS: Final[frozenset[Dimension]] = frozenset(
    {"therapy", "brand", "platform", "product"}
)
"""Dimensions read from the material: each is a field of ``model.Material``."""
SEGMENT: Final = "segment"
"""The one dimension read from the inventory policy."""
GROUP_BY_CHOICES: Final[tuple[Dimension, ...]] = (
    "country",
    "region",
    "sales_area",
    "brand",
    "therapy",
    "product",
    "segment",
)
"""How the explore table can be grouped; the first is the default."""

# The view the app opens on.
STANDARD_FILTERS: Final[dict[str, tuple[str, ...]]] = {
    "region": ("Region EUCAN",),
    "brand": ("Wegovy",),
}

# ------------------------------------------------------------- app behaviour
DATA_TTL: Final = timedelta(minutes=30)
"""Stock, orders, policy and forecast are re-read from gold this often."""
DIMS_TTL: Final = timedelta(minutes=60)
ACCESS_TTL: Final = timedelta(minutes=15)
SEARCH_LIMIT: Final = 20
MAX_SEARCH_TEXT: Final = 80

# ----------------------------------------------------------------------- units
DAYS_PER_WEEK: Final = 7
PERCENT: Final = 100.0
