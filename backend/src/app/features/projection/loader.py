"""Loads the projection's data once per caller and keeps it for a while.

Everything is keyed by the caller, because what a query returns depends on
the caller's row-level security. Rows of countries the caller may not see are
dropped again here, whatever identity the query ran as.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol

from app.core.cache import TtlCache
from app.core.clock import Clock
from app.core.identity import Caller
from app.core.warehouse import WarehouseError
from app.features.projection import rules
from app.features.projection.model import (
    Country,
    Dims,
    Entitlements,
    ForecastRow,
    ForecastVersion,
    Gran,
    ItemKey,
    Material,
    OrderRow,
    PolicyRow,
    PurchaseReq,
    StockRow,
    TableRefresh,
)
from app.features.projection.source import DataSource


class _Keyed(Protocol):
    @property
    def country_id(self) -> str: ...
    @property
    def material_id(self) -> str: ...


def _by_item[T: _Keyed](rows: Iterable[T], allowed: frozenset[str]) -> dict[ItemKey, list[T]]:
    grouped: dict[ItemKey, list[T]] = {}
    for row in rows:
        if row.country_id in allowed:
            grouped.setdefault((row.country_id, row.material_id), []).append(row)
    return grouped


class _Period(_Keyed, Protocol):
    @property
    def period(self) -> date: ...


def _by_period[T: _Period](
    rows: Iterable[T], allowed: frozenset[str]
) -> dict[ItemKey, dict[date, T]]:
    return {
        key: {row.period: row for row in group} for key, group in _by_item(rows, allowed).items()
    }


@dataclass(frozen=True, slots=True)
class Base:
    """Stock, orders and purchase requisitions per item, for one unit of measure."""

    read_at: datetime
    stock: Mapping[ItemKey, list[StockRow]]
    orders: Mapping[ItemKey, list[OrderRow]]
    prs: Mapping[ItemKey, list[PurchaseReq]]


@dataclass(frozen=True, slots=True)
class Series:
    """Forecast and policy per item and period, for one granularity and horizon."""

    forecast: Mapping[ItemKey, dict[date, ForecastRow]]
    policy: Mapping[ItemKey, dict[date, PolicyRow]]


@dataclass(frozen=True, slots=True)
class ItemInfo:
    """An item with the dimension values it is filtered and grouped by."""

    key: ItemKey
    country: Country | None
    material: Material | None
    segment: str

    def attr(self, dimension: str) -> str:
        """Return the item's value in ``dimension``, or "Not assigned"."""
        if dimension == "segment":
            return self.segment
        holder = self.material if dimension in _MATERIAL_DIMENSIONS else self.country
        return str(getattr(holder, dimension, rules.NOT_ASSIGNED))

    @property
    def country_name(self) -> str:
        """The country's name."""
        return self.attr("country")

    @property
    def material_text(self) -> str:
        """The material's description."""
        return self.material.material_text if self.material else rules.NOT_ASSIGNED


_MATERIAL_DIMENSIONS = frozenset({"therapy", "brand", "platform", "product"})


def version_sort_key(version: ForecastVersion) -> tuple[int, int, str, str]:
    """Order versions: newest month first, the local variant first within a month."""
    month = version.version[4:10]
    variant = version.version[11:]
    return (
        -int(month) if month.isdigit() else 0,
        int(variant != "local"),
        variant,
        version.strategy,
    )


class Loader:
    """Cached reads from the data source."""

    def __init__(self, source: DataSource, clock: Clock) -> None:
        self._source = source
        self._clock = clock
        self._cache = TtlCache(clock)

    def clear(self) -> None:
        """Forget everything, so the next request re-reads gold."""
        self._cache.clear()

    def entitlements(self, caller: Caller) -> Entitlements:
        """Return the countries the caller may see."""
        return self._cache.get_or_load(
            ("access", caller.email), rules.ACCESS_TTL, lambda: self._source.entitlements(caller)
        )

    def dims(self, caller: Caller) -> Dims:
        """Return countries, materials and segments."""
        return self._cache.get_or_load(
            ("dims", caller.email), rules.DIMS_TTL, lambda: self._source.dims(caller)
        )

    def versions(self, caller: Caller) -> list[ForecastVersion]:
        """Return the forecast versions on offer, the standard one first."""
        return self._cache.get_or_load(
            ("versions", caller.email),
            rules.DIMS_TTL,
            lambda: sorted(self._source.versions(caller), key=version_sort_key),
        )

    def refresh_times(self, caller: Caller) -> list[TableRefresh]:
        """Return when the source tables were refreshed; empty when that cannot be read."""

        def load() -> list[TableRefresh]:
            try:
                return self._source.refresh_times(caller)
            except WarehouseError:
                return []

        return self._cache.get_or_load(("refresh", caller.email), rules.DATA_TTL, load)

    def base(self, caller: Caller, uom: str) -> Base:
        """Return stock, orders and purchase requisitions of the caller's countries."""

        def load() -> Base:
            allowed = self.entitlements(caller).countries
            return Base(
                read_at=self._clock.now(),
                stock=_by_item(self._source.stock(caller, uom), allowed),
                orders=_by_item(self._source.orders(caller, uom), allowed),
                prs=_by_item(self._source.purchase_reqs(caller, uom), allowed),
            )

        return self._cache.get_or_load(("base", caller.email, uom), rules.DATA_TTL, load)

    def series(
        self, caller: Caller, uom: str, version: ForecastVersion, end: date, gran: Gran
    ) -> Series:
        """Return forecast and policy of the caller's countries up to ``end``."""

        def load() -> Series:
            allowed = self.entitlements(caller).countries
            return Series(
                forecast=_by_period(
                    self._source.forecast(caller, uom, version, end, gran), allowed
                ),
                policy=_by_period(self._source.policy(caller, uom, end, gran), allowed),
            )

        key = ("series", caller.email, uom, version, end, gran)
        return self._cache.get_or_load(key, rules.DATA_TTL, load)


def item_infos(base: Base, series: Series, dims: Dims) -> dict[ItemKey, ItemInfo]:
    """List the items of the projection: everything with stock, an order or a forecast."""
    keys = sorted({*base.stock, *base.orders, *series.forecast})
    infos = {}
    for key in keys:
        segment_id = next(
            (row.segment_id for row in series.policy.get(key, {}).values() if row.segment_id),
            None,
        )
        infos[key] = ItemInfo(
            key=key,
            country=dims.countries.get(key[0]),
            material=dims.materials.get(key[1]),
            segment=dims.segments.get(segment_id or "", rules.NOT_ASSIGNED),
        )
    return infos
