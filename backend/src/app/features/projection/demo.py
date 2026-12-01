"""Made-up data for local development and tests. Never real figures.

Used when no SQL warehouse is configured. The numbers are generated from a
fixed seed, so every run shows the same picture: most items inside their
policy range, a few running out, running low or overstocked.
"""

import math
from dataclasses import dataclass
from datetime import date, timedelta

from app.core.clock import Clock, today
from app.core.identity import Caller
from app.features.projection.model import (
    Country,
    Dims,
    Entitlements,
    ForecastRow,
    ForecastVersion,
    Gran,
    Material,
    OrderRow,
    PolicyRow,
    PurchaseReq,
    StockRow,
    TableRefresh,
)
from app.features.projection.periods import next_period, period_list, period_start
from app.features.projection.rules import (
    DAYS_PER_WEEK,
    IN_TRANSIT,
    NOT_PRODUCED,
    OUTSIDE_PRODUCTION,
    PRODUCED_NOT_RELEASED,
    PRODUCED_RELEASED,
    RELEASED,
    SHIPMENT_BOOKED,
    UNCONFIRMED,
    UNRESTRICTED,
)

_HORIZON_WEEKS = 110
_ROUND_TO = 500
_SEED = 11
_MASK = 0xFFFFFFFF

# (name, weekly demand in thousands for a strength with share 1.0)
_COUNTRIES = (
    ("Germany", 24),
    ("United Kingdom", 26),
    ("France", 18),
    ("Canada", 16),
    ("Italy", 14),
    ("Spain", 12),
    ("Poland", 8),
    ("Netherlands", 7),
    ("Switzerland", 5),
    ("Denmark", 4),
)
# (material text, brand, share of the country's demand)
_MATERIALS = (
    ("Wegovy 0.25 mg FlexTouch", "Wegovy", 0.6),
    ("Wegovy 0.5 mg FlexTouch", "Wegovy", 0.8),
    ("Wegovy 1 mg FlexTouch", "Wegovy", 1.0),
    ("Wegovy 1.7 mg FlexTouch", "Wegovy", 0.9),
    ("Wegovy 2.4 mg FlexTouch", "Wegovy", 1.3),
    ("Ozempic 1 mg FlexTouch", "Ozempic", 0.7),
)
# Arrival week -> status group and its order category id, earliest stage last.
_STAGES = (
    (1, IN_TRANSIT),
    (3, SHIPMENT_BOOKED),
    (5, PRODUCED_RELEASED),
    (7, PRODUCED_NOT_RELEASED),
    (11, RELEASED),
    (17, NOT_PRODUCED),
)
_LATE_STAGE = OUTSIDE_PRODUCTION
# The hand-made example: Germany, Wegovy 1 mg. (week, quantity, status)
_EXAMPLE = (
    (1, 30000, IN_TRANSIT),
    (3, 28000, SHIPMENT_BOOKED),
    (5, 60000, UNCONFIRMED),
    (8, 180000, RELEASED),
    (11, 72000, RELEASED),
    (14, 72000, NOT_PRODUCED),
    (17, 72000, NOT_PRODUCED),
    (20, 72000, _LATE_STAGE),
    (23, 72000, _LATE_STAGE),
)
_EXAMPLE_DEMAND = 24000.0
_EXAMPLE_STOCK = 70000.0
_MODES = ((0.78, "ok"), (0.84, "thin"), (0.90, "lowstart"), (0.96, "gap"), (1.01, "rich"))
_MIN_DAY_CHOICES = (14, 21, 28)
_RANGE_CHOICES = (42, 49)
_ORDER_RHYTHMS = (2, 3, 4)
_LOWSTART_MIN_DAYS = 28
_LATE_START_WEEKS = 3
_CALM_MARGIN_DAYS = 9


class _Random:
    """A small seeded generator, so the demo is the same on every run."""

    def __init__(self, seed: int) -> None:
        self._state = seed

    def next(self) -> float:
        """Return the next number in [0, 1)."""
        self._state = (self._state + 0x6D2B79F5) & _MASK
        mixed = self._state
        mixed = ((mixed ^ (mixed >> 15)) * (mixed | 1)) & _MASK
        mixed ^= (mixed + ((mixed ^ (mixed >> 7)) * (mixed | 61))) & _MASK
        return ((mixed ^ (mixed >> 14)) & _MASK) / (_MASK + 1)

    def pick[T](self, options: tuple[T, ...]) -> T:
        """Return one of ``options``."""
        return options[int(self.next() * len(options))]


@dataclass(frozen=True, slots=True)
class _Item:
    country_id: str
    material_id: str
    daily: float
    min_days: int
    max_days: int
    stock: float
    weekly: tuple[float, ...]
    orders: tuple[tuple[int, float, str], ...]


def _stage(week: int) -> str:
    return next((name for limit, name in _STAGES if week <= limit), _LATE_STAGE)


def _rounded(quantity: float) -> float:
    return float(round(quantity / _ROUND_TO) * _ROUND_TO)


@dataclass(frozen=True, slots=True)
class _Shape:
    """How one generated item behaves: its policy, its order rhythm, its trouble."""

    mode: str
    min_days: int
    max_days: int
    every: int
    first: int

    @property
    def start(self) -> int:
        """First order week. A late first delivery lets days on hand sink before it."""
        return self.first + _LATE_START_WEEKS if self.mode == "lowstart" else self.first


def _shape(random: _Random) -> _Shape:
    draw = random.next()
    mode = next(name for limit, name in _MODES if draw < limit)
    min_days = _LOWSTART_MIN_DAYS if mode == "lowstart" else random.pick(_MIN_DAY_CHOICES)
    every = random.pick(_ORDER_RHYTHMS)
    return _Shape(
        mode=mode,
        min_days=min_days,
        max_days=min_days + random.pick(_RANGE_CHOICES),
        every=every,
        first=int(random.next() * every),
    )


def _opening_stock(shape: _Shape, base: float) -> float:
    daily = base / DAYS_PER_WEEK
    if shape.mode == "lowstart":
        return daily * 4 + base * shape.start
    if shape.mode == "rich":
        return daily * (shape.max_days + 10)
    return daily * (shape.min_days + _CALM_MARGIN_DAYS) + base * (shape.first + 1)


def _order_factor(random: _Random, mode: str) -> float:
    """How much of the coming demand an order covers: too little, too much, or about right."""
    if mode == "thin":
        return 0.80 + 0.06 * random.next()
    if mode == "rich":
        return 1.12 + 0.1 * random.next()
    return 0.99 + 0.02 * random.next()


def _orders(
    random: _Random, shape: _Shape, weekly: tuple[float, ...], base: float
) -> tuple[tuple[int, float, str], ...]:
    gap_at = shape.first + shape.every * (1 + int(random.next() * 3)) if shape.mode == "gap" else -1
    orders = []
    for week in range(shape.start, _HORIZON_WEEKS, shape.every):
        covered = range(week + 1, week + shape.every + 1)
        need = sum(weekly[min(w, _HORIZON_WEEKS - 1)] for w in covered)
        if shape.mode == "lowstart" and week == shape.start:
            need += base / DAYS_PER_WEEK * (shape.min_days + 4)
        status = UNCONFIRMED if week == gap_at else _stage(week)
        orders.append((week, _rounded(need * _order_factor(random, shape.mode)), status))
    return tuple(orders)


def _generated(random: _Random, country_id: str, material_id: str, weekly_base: float) -> _Item:
    base = weekly_base * (0.85 + 0.3 * random.next())
    phase = random.next() * 6
    weekly = tuple(
        base * (1 + 0.04 * math.sin(week / 3 + phase) + (random.next() - 0.5) * 0.04)
        for week in range(_HORIZON_WEEKS)
    )
    shape = _shape(random)
    return _Item(
        country_id=country_id,
        material_id=material_id,
        daily=base / DAYS_PER_WEEK,
        min_days=shape.min_days,
        max_days=shape.max_days,
        stock=_rounded(_opening_stock(shape, base)),
        weekly=weekly,
        orders=_orders(random, shape, weekly, base),
    )


def _example(country_id: str, material_id: str) -> _Item:
    return _Item(
        country_id=country_id,
        material_id=material_id,
        daily=_EXAMPLE_DEMAND / DAYS_PER_WEEK,
        min_days=14,
        max_days=42,
        stock=_EXAMPLE_STOCK,
        weekly=(_EXAMPLE_DEMAND,) * _HORIZON_WEEKS,
        orders=tuple((week, float(qty), status) for week, qty, status in _EXAMPLE),
    )


def _items() -> list[_Item]:
    random = _Random(_SEED)
    items = []
    for c_index, (country, size) in enumerate(_COUNTRIES):
        for m_index, (text, _brand, share) in enumerate(_MATERIALS):
            country_id = f"C{c_index + 1:02d}"
            material_id = str(7001020 + m_index * 3)
            if country == "Germany" and text == "Wegovy 1 mg FlexTouch":
                items.append(_example(country_id, material_id))
            else:
                items.append(_generated(random, country_id, material_id, size * share * 1000))
    return items


class DemoDataSource:
    """Generated data in the shape of gold scct, anchored on this week."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._items = _items()

    def _monday(self) -> date:
        return period_start(today(self._clock), "Week")

    def entitlements(self, _caller: Caller, /) -> Entitlements:
        """Let every caller see every demo country."""
        countries = frozenset(f"C{index + 1:02d}" for index in range(len(_COUNTRIES)))
        return Entitlements(countries=countries, source="demo data")

    def dims(self, _caller: Caller, /) -> Dims:
        """Return the demo countries and materials."""
        countries = {
            f"C{index + 1:02d}": Country(
                country_id=f"C{index + 1:02d}",
                country=name,
                region="Region EUCAN",
                sales_area="Europe" if name != "Canada" else "Canada",
                country_cluster="Demo cluster",
                affiliate_type="Affiliate",
            )
            for index, (name, _size) in enumerate(_COUNTRIES)
        }
        materials = {
            str(7001020 + index * 3): Material(
                material_id=str(7001020 + index * 3),
                material_text=text,
                therapy="Obesity" if brand == "Wegovy" else "Diabetes",
                brand=brand,
                platform="FlexTouch",
                product=text.rsplit(" ", 1)[0],
            )
            for index, (text, brand, _share) in enumerate(_MATERIALS)
        }
        return Dims(countries=countries, materials=materials, segments={"A": "Segment A"})

    def versions(self, _caller: Caller, /) -> list[ForecastVersion]:
        """Return one forecast version for the current month."""
        month = today(self._clock).strftime("%Y%m")
        return [ForecastVersion(version=f"OMP-{month}-demo", strategy="Baseline")]

    def refresh_times(self, _caller: Caller, /) -> list[TableRefresh]:
        """Pretend every table was refreshed a few hours ago."""
        refreshed = self._clock.now() - timedelta(hours=3)
        labels = ("Order book", "Purchase requisitions", "Stock", "Inventory policy", "Forecast")
        return [TableRefresh(label=label, last_altered=refreshed) for label in labels]

    def stock(self, _caller: Caller, _uom: str, /) -> list[StockRow]:
        """Return yesterday's stock count for every demo item."""
        counted = today(self._clock) - timedelta(days=1)
        rows = []
        for item in self._items:
            for group, share in ((UNRESTRICTED, 1.0), ("QI", 0.08), ("Transit", 0.05)):
                rows.append(
                    StockRow(
                        country_id=item.country_id,
                        material_id=item.material_id,
                        stock_date=counted,
                        stock_group=group,
                        batch_id=None,
                        qty=_rounded(item.stock * share) if share < 1 else item.stock,
                    )
                )
        return rows

    def orders(self, _caller: Caller, _uom: str, /) -> list[OrderRow]:
        """Return the demo order book, each order arriving mid-week."""
        monday = self._monday()
        rows = []
        number = 4500100
        for item in self._items:
            for week, qty, status in item.orders:
                rows.append(
                    OrderRow(
                        key=f"{item.country_id}|{item.material_id}|{number}",
                        country_id=item.country_id,
                        material_id=item.material_id,
                        arrival_date=monday + timedelta(days=DAYS_PER_WEEK * week + 2),
                        order_id=str(number),
                        status_group=status,
                        status_detail=status,
                        from_location="DK01",
                        batch_id=None,
                        qty=qty,
                    )
                )
                number += 1
        return rows

    def purchase_reqs(self, _caller: Caller, _uom: str, /) -> list[PurchaseReq]:
        """Return no purchase requisitions: the demo plans with orders only."""
        return []

    def _weeks_in(self, period: date, gran: Gran) -> range:
        monday = self._monday()
        first = max(0, (period - monday).days // DAYS_PER_WEEK)
        last = (next_period(period, gran) - timedelta(days=1) - monday).days // DAYS_PER_WEEK
        return range(first, min(last, _HORIZON_WEEKS - 1) + 1)

    def forecast(
        self, _caller: Caller, _uom: str, _version: ForecastVersion, end: date, gran: Gran, /
    ) -> list[ForecastRow]:
        """Return a forecast equal to the demo demand."""
        day = today(self._clock)
        rows = []
        for item in self._items:
            for period in period_list(day, end, gran):
                full = sum(item.weekly[week] for week in self._weeks_in(period, gran))
                rows.append(
                    ForecastRow(
                        country_id=item.country_id,
                        material_id=item.material_id,
                        period=period,
                        fc_full=full,
                        fc_remaining=full,
                    )
                )
        return rows

    def policy(self, _caller: Caller, _uom: str, end: date, gran: Gran, /) -> list[PolicyRow]:
        """Return a policy whose daily demand follows the demo demand."""
        day = today(self._clock)
        rows = []
        for item in self._items:
            for period in period_list(day, end, gran):
                weeks = self._weeks_in(period, gran)
                daily = sum(item.weekly[week] for week in weeks) / (len(weeks) * DAYS_PER_WEEK)
                rows.append(
                    PolicyRow(
                        country_id=item.country_id,
                        material_id=item.material_id,
                        period=period,
                        dd=daily,
                        edd=daily,
                        ss=item.min_days * item.daily,
                        strat=0.0,
                        ls=(item.max_days - item.min_days) * item.daily,
                        segment_id="A",
                    )
                )
        return rows
