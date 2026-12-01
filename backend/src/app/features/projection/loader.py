"""Loads the projection's data once per caller and keeps it for a while.

Everything is keyed by the caller, because what a query returns depends on
the caller's row-level security. Rows of countries the caller may not see are
dropped again here, whatever identity the query ran as.
"""

from collections.abc import Callable, Hashable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Protocol

from app.core.cache import TtlCache
from app.core.clock import Clock
from app.core.concurrency import gather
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

    read_at: datetime
    forecast: Mapping[ItemKey, dict[date, ForecastRow]]
    policy: Mapping[ItemKey, dict[date, PolicyRow]]


@dataclass(frozen=True, slots=True)
class ItemInfo:
    """An item with the dimension values it is filtered and grouped by."""

    key: ItemKey
    country: Country | None
    material: Material | None
    segment: str
    search_text: str = field(init=False)
    """Country name, description and material number, lower case, for search."""

    def __post_init__(self) -> None:
        text = f"{self.country_name} {self.material_text} {self.key[1]}".lower()
        object.__setattr__(self, "search_text", text)

    def attr(self, dimension: str) -> str:
        """Return the item's value in ``dimension``, or "Not assigned"."""
        if dimension == rules.SEGMENT:
            return self.segment
        holder = self.material if dimension in rules.MATERIAL_DIMENSIONS else self.country
        return str(getattr(holder, dimension, rules.NOT_ASSIGNED))

    @property
    def country_name(self) -> str:
        """The country's name."""
        return self.attr("country")

    @property
    def material_text(self) -> str:
        """The material's description."""
        return self.material.material_text if self.material else rules.NOT_ASSIGNED


def version_sort_key(version: ForecastVersion) -> tuple[int, int, str, str]:
    """Order versions: newest month first, the local variant first within a month."""
    return (
        -int(version.month) if version.month.isdigit() else 0,
        int(version.variant != rules.LOCAL_VARIANT),
        version.variant,
        version.strategy,
    )


class Loader:
    """Cached reads from the data source.

    Every key starts with the caller's email, so one caller's reload drops
    that caller's data and nobody else's.
    """

    def __init__(self, source: DataSource, clock: Clock) -> None:
        self._source = source
        self._clock = clock
        self._cache = TtlCache(clock)

    def clear(self, caller: Caller) -> None:
        """Forget the caller's data, so their next request re-reads gold."""
        self._cache.clear(lambda key: isinstance(key, tuple) and key[:1] == (caller.email,))

    def remember[T](self, caller: Caller, key: tuple[Hashable, ...], load: Callable[[], T]) -> T:
        """Keep a result worked out from the caller's data as long as the data itself.

        ``key`` must name the data the result was worked out from, such as
        the ``read_at`` of the base and series it read.
        """
        return self._cache.get_or_load((caller.email, "derived", *key), rules.DATA_TTL, load)

    def entitlements(self, caller: Caller) -> Entitlements:
        """Return the countries the caller may see."""
        return self._cache.get_or_load(
            (caller.email, "access"), rules.ACCESS_TTL, lambda: self._source.entitlements(caller)
        )

    def dims(self, caller: Caller) -> Dims:
        """Return countries, materials and segments."""
        return self._cache.get_or_load(
            (caller.email, "dims"), rules.DIMS_TTL, lambda: self._source.dims(caller)
        )

    def versions(self, caller: Caller) -> list[ForecastVersion]:
        """Return the forecast versions on offer, the standard one first."""
        return self._cache.get_or_load(
            (caller.email, "versions"),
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

        return self._cache.get_or_load((caller.email, "refresh"), rules.DATA_TTL, load)

    def base(self, caller: Caller, uom: str) -> Base:
        """Return stock, orders and purchase requisitions of the caller's countries."""

        def load() -> Base:
            allowed = self.entitlements(caller).countries
            stock, orders, prs = gather(
                lambda: self._source.stock(caller, uom),
                lambda: self._source.orders(caller, uom),
                lambda: self._source.purchase_reqs(caller, uom),
            )
            return Base(
                read_at=self._clock.now(),
                stock=_by_item(stock, allowed),
                orders=_by_item(orders, allowed),
                prs=_by_item(prs, allowed),
            )

        return self._cache.get_or_load((caller.email, "base", uom), rules.DATA_TTL, load)

    def series(
        self, caller: Caller, uom: str, version: ForecastVersion, end: date, gran: Gran
    ) -> Series:
        """Return forecast and policy of the caller's countries up to ``end``."""

        def load() -> Series:
            allowed = self.entitlements(caller).countries
            forecast, policy = gather(
                lambda: self._source.forecast(caller, uom, version, end, gran),
                lambda: self._source.policy(caller, uom, end, gran),
            )
            return Series(
                read_at=self._clock.now(),
                forecast=_by_period(forecast, allowed),
                policy=_by_period(policy, allowed),
            )

        key = (caller.email, "series", uom, version, end, gran)
        return self._cache.get_or_load(key, rules.DATA_TTL, load)


def _segment_id(policy: Mapping[date, PolicyRow], end: date) -> str | None:
    """Return the segment of the item's earliest policy period up to ``end`` that has one."""
    return next(
        (
            policy[period].segment_id
            for period in sorted(policy)
            if period <= end and policy[period].segment_id
        ),
        None,
    )


def item_infos(base: Base, series: Series, dims: Dims, end: date) -> dict[ItemKey, ItemInfo]:
    """List the items of the projection: everything with stock, an order or a forecast.

    ``series`` may reach past ``end``; only forecast periods up to ``end`` make
    an item part of the projection.
    """
    forecast = {key for key, rows in series.forecast.items() if any(p <= end for p in rows)}
    keys = sorted({*base.stock, *base.orders, *forecast})
    infos = {}
    for key in keys:
        segment_id = _segment_id(series.policy.get(key, {}), end)
        infos[key] = ItemInfo(
            key=key,
            country=dims.countries.get(key[0]),
            material=dims.materials.get(key[1]),
            segment=dims.segments.get(segment_id or "", rules.NOT_ASSIGNED),
        )
    return infos
