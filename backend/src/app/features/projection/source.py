"""Where the projection's data comes from: gold scct, or demo data."""

from datetime import date
from typing import Protocol

from app.core.identity import Caller
from app.features.projection.model import (
    Dims,
    Entitlements,
    ForecastRow,
    ForecastVersion,
    Gran,
    OrderRow,
    PolicyRow,
    PurchaseReq,
    StockRow,
    TableRefresh,
)


class AccessError(Exception):
    """The caller's data access could not be established, so nothing is shown."""


class DataSource(Protocol):
    """The reads the projection is built from."""

    def entitlements(self, caller: Caller, /) -> Entitlements:
        """Return the countries the caller may see."""
        ...

    def dims(self, caller: Caller, /) -> Dims:
        """Return countries, materials and segments."""
        ...

    def versions(self, caller: Caller, /) -> list[ForecastVersion]:
        """Return the forecast versions on offer."""
        ...

    def refresh_times(self, caller: Caller, /) -> list[TableRefresh]:
        """Return when each source table was last refreshed."""
        ...

    def stock(self, caller: Caller, uom: str, /) -> list[StockRow]:
        """Return the latest stock count per item."""
        ...

    def orders(self, caller: Caller, uom: str, /) -> list[OrderRow]:
        """Return the orders that can be supply."""
        ...

    def purchase_reqs(self, caller: Caller, uom: str, /) -> list[PurchaseReq]:
        """Return open purchase requisitions."""
        ...

    def forecast(
        self, caller: Caller, uom: str, version: ForecastVersion, end: date, gran: Gran, /
    ) -> list[ForecastRow]:
        """Return the forecast per item and period up to ``end``."""
        ...

    def policy(self, caller: Caller, uom: str, end: date, gran: Gran, /) -> list[PolicyRow]:
        """Return the inventory policy per item and period up to ``end``."""
        ...
