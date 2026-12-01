"""Reads the projection's data from the gold layer (psq_supply_chain_gold.scct).

The queries are the ones the Streamlit stock projection simulator ran
(report_data.py), kept statement for statement so that both apps read the
same figures. Scope: finished goods only, 7-digit materials starting with 7.
"""

import logging
from datetime import UTC, date, datetime
from decimal import Decimal

from app.core.concurrency import gather
from app.core.identity import Caller
from app.core.warehouse import NoUserTokenError, Record, Warehouse, WarehouseError
from app.features.projection import rules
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
from app.features.projection.source import AccessError

logger = logging.getLogger(__name__)

# Gold tables behind the projection -> label shown in the app.
_REFRESH_TABLES = {
    "fact_order_book": "Order book",
    "fact_purchase_req": "Purchase requisitions",
    "fact_inventory": "Stock",
    "fact_inventory_policy": "Inventory policy",
    "fact_affiliate_forecast_budgeted": "Forecast",
    "dim_country": "Countries",
    "dim_material": "Materials",
}
# Tables that carry the country row filter, read when the caller may not call
# the row-filter function itself.
_RLS_TABLES = (
    "fact_inventory_metrics",
    "fact_open_affiliate_forecast",
    "fact_sales_realised",
    "fact_sales_budgeted",
)


def _sql(template: str) -> str:
    """Fill the names from rules.py into a statement.

    Only names that cannot be query parameters are substituted here: the
    catalog, the schema and the list of stock-count scenarios. Every other
    rule value reaches the warehouse as a named parameter (see ``_PARAMS``).
    """
    scenarios = ", ".join(str(number) for number in rules.STOCK_COUNT_SCENARIOS)
    return (
        template.replace("<CAT>", rules.GOLD_SCHEMA)
        .replace("<CATALOG>", rules.GOLD_CATALOG)
        .replace("<SCENARIOS>", scenarios)
    )


# The rule values the statements below refer to, by parameter name.
_PARAMS: dict[str, object] = {
    "fg": rules.FINISHED_GOODS_PATTERN,
    "window": rules.STOCK_WINDOW_DAYS,
    "rejected": rules.REJECTED_CATEGORY,
    "completed": rules.COMPLETED_CATEGORY,
    "months_back": -rules.FORECAST_MONTHS_BACK,
    "version_pattern": rules.FORECAST_VERSION_PATTERN,
    # SQL substr counts from 1 and takes a length; rules.py holds a Python slice.
    "month_at": rules.VERSION_MONTH.start + 1,
    "month_length": rules.VERSION_MONTH.stop - rules.VERSION_MONTH.start,
    "base_events": rules.FORECAST_BASE_EVENTS,
    "default_uom": rules.DEFAULT_UOM,
    "schema_name": rules.GOLD_SCHEMA_NAME,
}


def _params(*names: str, **extra: object) -> dict[str, object]:
    """Return the named rule parameters a statement uses, plus request values."""
    return {name: _PARAMS[name] for name in names} | extra


def _by_gran(template: str) -> dict[Gran, str]:
    """Return the weekly and the monthly form of a statement."""
    statement = _sql(template)
    return {
        "Week": statement.replace("<GRAN>", "WEEK"),
        "Month": statement.replace("<GRAN>", "MONTH"),
    }


_VERSIONS = _sql("""
select FK_version as version, FK_forecast_strategy as strategy
from <CAT>.fact_affiliate_forecast_budgeted
where FK_base_events = :base_events and FK_uom = :default_uom
  and FK_date = date_trunc('MONTH', current_date())
  and FK_version rlike :version_pattern
  and substr(FK_version, :month_at, :month_length) >= date_format(add_months(current_date(), :months_back), 'yyyyMM')
group by 1, 2
""")

_COUNTRIES = _sql("""
select PK_country_id as country_id, country_text as country, sales_region_text as region,
       sales_area_text as sales_area, ccf_text as country_cluster, affiliate_type
from <CAT>.dim_country
""")

_MATERIALS = _sql("""
select m.PK_material_id as material_id, m.material_text as material_text,
       pg.therapy_text_fixed as therapy, pg.brand_name_text as brand,
       pg.delivery_system_text as platform, pg.product_group as product
from <CAT>.dim_material m
left join <CAT>.dim_product_group pg on pg.PK_product_group_id = m.FK_product_group_id
where m.PK_material_id rlike :fg
""")

_SEGMENTS = _sql("""
select cast(PK_segment_id as string) as segment_id, segment_text as segment
from <CAT>.dim_segmentation
""")

_ENTITLED = _sql("""
select cast(PK_country_id as string) as country_id from <CAT>.dim_country
where <CAT>.rls_country(PK_country_id)
""")

_ENTITLED_FALLBACK = " union ".join(
    _sql("select distinct cast(FK_country_id as string) as country_id from <CAT>.<TABLE>").replace(
        "<TABLE>", table
    )
    for table in _RLS_TABLES
)

_REFRESH = _sql("""
select table_name, last_altered from <CATALOG>.information_schema.tables
where table_schema = :schema_name and table_name in (<NAMES>)
""").replace("<NAMES>", ", ".join(f"'{name}'" for name in _REFRESH_TABLES))

# Latest realised stock count per item: one date and one scenario per item.
_STOCK = _sql("""
with r as (
  select FK_country_id c, FK_material_id m, FK_date d, FK_scenario_id s,
    row_number() over (partition by FK_country_id, FK_material_id
                       order by FK_date desc, FK_scenario_id desc) rn
  from (select distinct FK_country_id, FK_material_id, FK_date, FK_scenario_id
        from <CAT>.fact_inventory
        where FK_uom = :u and FK_scenario_id in (<SCENARIOS>)
          and FK_date >= date_sub(current_date(), :window)
          and FK_material_id rlike :fg))
select i.FK_country_id as country_id, i.FK_material_id as material_id, r.d as stock_date,
       i.FK_stock_type_id as stock_type_id, i.batch_id, sum(i.inventory) as qty
from <CAT>.fact_inventory i
join r on i.FK_country_id = r.c and i.FK_material_id = r.m and i.FK_date = r.d
      and i.FK_scenario_id = r.s and r.rn = 1
where i.FK_uom = :u
group by all
""")

# Rejected orders are never read; completed ones only when they arrived inside
# the stock window.
_ORDERS = _sql("""
select o.FK_country_id as country_id, o.FK_material_id as material_id,
       cast(o.FK_date as date) as arrival_date,
       concat_ws('-', o.original_document, o.original_document_item) as order_id,
       cast(o.FK_order_category as int) as cat_id,
       coalesce(c.category_detailed, 'Unknown') as status_detail,
       o.FK_location_id as from_location, o.batch_id, o.sales_order_quantity as qty
from <CAT>.fact_order_book o
left join <CAT>.dim_order_category c on c.PK_order_category = o.FK_order_category
where o.FK_uom = :u and o.FK_material_id rlike :fg and o.FK_country_id is not null
  and coalesce(o.FK_order_category, -1) <> :rejected
  and (coalesce(o.FK_order_category, -1) <> :completed
       or cast(o.FK_date as date) >= date_sub(current_date(), :window))
""")

_PURCHASE_REQS = _sql("""
select FK_country_id as country_id, FK_material_id as material_id,
       cast(coalesce(expected_av_date, FK_date) as date) as arrival_date,
       order_quantity as qty
from <CAT>.fact_purchase_req
where FK_uom = upper(:u) and FK_country_id is not null and FK_material_id rlike :fg
  and coalesce(expected_av_date, FK_date) >= current_date()
""")

# Forecast per period: a month's value is spread evenly over its days.
_FORECAST = _by_gran("""
with f as (
  select FK_country_id c, FK_material_id m, FK_date ms, sum(value_monthly) vm
  from <CAT>.fact_affiliate_forecast_budgeted
  where FK_version = :v and FK_forecast_strategy = :s and FK_base_events = :base_events
    and FK_uom = :u
    and FK_material_id rlike :fg
    and FK_date between date_trunc('MONTH', date_trunc('<GRAN>', current_date())) and :end
  group by 1, 2, 3),
d as (select c, m, ms, vm, explode(sequence(ms, last_day(ms))) dt from f)
select c as country_id, m as material_id, cast(date_trunc('<GRAN>', dt) as date) as period,
       sum(vm / day(last_day(ms))) as fc_full,
       sum(case when dt >= current_date() then vm / day(last_day(ms)) else 0 end) as fc_remaining
from d where dt >= date_trunc('<GRAN>', current_date()) and dt <= :end
group by all
""")

# Inventory policy per period: one row per day (highest scenario), daily
# demands averaged, quantities taken at period end.
_POLICY = _by_gran("""
with p as (
  select FK_country_id c, FK_material_id m, FK_date dt, daily_demand dd,
         effective_daily_demand edd, safety_stock ss, strategic_stock st, lot_size ls,
         FK_segment_id seg
  from <CAT>.fact_inventory_policy
  where FK_uom = :u and FK_material_id rlike :fg
    and FK_date between date_trunc('<GRAN>', current_date()) and :end
  qualify row_number() over (partition by FK_country_id, FK_material_id, FK_date
                             order by FK_scenario_id desc) = 1)
select c as country_id, m as material_id, cast(date_trunc('<GRAN>', dt) as date) as period,
       avg(dd) as dd, avg(edd) as edd, max_by(ss, dt) as ss, max_by(st, dt) as strat,
       max_by(ls, dt) as ls, cast(max_by(seg, dt) as string) as segment_id
from p group by all
""")


_VERSION_PARAMS = _params(
    "base_events", "default_uom", "version_pattern", "months_back", "month_at", "month_length"
)
_ORDER_PARAMS = _params("fg", "rejected", "completed", "window")


def _opt_text(value: object) -> str | None:
    return None if value is None else str(value)


def _text(value: object) -> str:
    return rules.NOT_ASSIGNED if value is None else str(value)


def _opt_number(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, int | float | Decimal):
        return float(value)
    return float(str(value))


def _number(value: object) -> float:
    return _opt_number(value) or 0.0


def _day(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _moment(value: object) -> datetime:
    moment = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def _order_rows(records: list[Record]) -> list[OrderRow]:
    """Turn order-book records into rows with a key that is unique per line."""
    seen: dict[str, int] = {}
    rows = []
    for record in sorted(records, key=_order_sort_key):
        category = record["cat_id"]
        batch = _opt_text(record["batch_id"])
        order_id = _opt_text(record["order_id"]) or ""
        stem = "|".join(
            [str(record["country_id"]), str(record["material_id"]), order_id, batch or ""]
        )
        seen[stem] = seen.get(stem, -1) + 1
        rows.append(
            OrderRow(
                key=f"{stem}|{seen[stem]}",
                country_id=str(record["country_id"]),
                material_id=str(record["material_id"]),
                arrival_date=_day(record["arrival_date"]),
                order_id=order_id,
                status_group=rules.STATUS_GROUPS.get(_category_id(category), rules.OTHER),
                status_detail=str(record["status_detail"]),
                from_location=_opt_text(record["from_location"]),
                batch_id=batch,
                qty=_number(record["qty"]),
            )
        )
    return rows


def _category_id(value: object) -> int:
    return int(str(value)) if value is not None else -1


def _order_sort_key(record: Record) -> tuple[str, str, date, str]:
    return (
        str(record["country_id"]),
        str(record["material_id"]),
        _day(record["arrival_date"]),
        _opt_text(record["order_id"]) or "",
    )


class GoldDataSource:
    """The projection's data, read live from gold scct through a SQL warehouse."""

    def __init__(self, warehouse: Warehouse) -> None:
        self._warehouse = warehouse

    def entitlements(self, caller: Caller, /) -> Entitlements:
        """Return the countries the caller may see.

        Always runs as the caller, never as the app service principal: the
        answer is the caller's row-level security.

        Raises:
            AccessError: If the caller's access could not be established.
        """
        try:
            records = self._warehouse.query_as_user(_ENTITLED, None, caller, "session_start")
            source = "scct.rls_country"
        except NoUserTokenError as error:
            raise AccessError(
                "No signed-in user token reached the app, so your data access cannot be checked."
            ) from error
        except WarehouseError as first:
            logger.warning("rls_country call failed, reading row-filtered tables: %r", first)
            try:
                records = self._warehouse.query_as_user(
                    _ENTITLED_FALLBACK, None, caller, "session_start"
                )
            except WarehouseError as second:
                raise AccessError(f"Your data access could not be checked: {second}") from second
            source = "row-filtered scct tables"
        countries = frozenset(str(r["country_id"]) for r in records if r["country_id"] is not None)
        return Entitlements(countries=countries, source=source)

    def dims(self, caller: Caller, /) -> Dims:
        """Return countries, finished-goods materials and segments, read at the same time."""
        country_rows, material_rows, segment_rows = gather(
            lambda: self._warehouse.query(_COUNTRIES, None, caller),
            lambda: self._warehouse.query(_MATERIALS, _params("fg"), caller),
            lambda: self._warehouse.query(_SEGMENTS, None, caller),
        )
        countries = {
            str(r["country_id"]): Country(
                country_id=str(r["country_id"]),
                country=_text(r["country"]),
                region=_text(r["region"]),
                sales_area=_text(r["sales_area"]),
                country_cluster=_text(r["country_cluster"]),
                affiliate_type=_text(r["affiliate_type"]),
            )
            for r in country_rows
        }
        materials = {
            str(r["material_id"]): Material(
                material_id=str(r["material_id"]),
                material_text=_text(r["material_text"]),
                therapy=_text(r["therapy"]),
                brand=_text(r["brand"]),
                platform=_text(r["platform"]),
                product=_text(r["product"]),
            )
            for r in material_rows
        }
        segments = {str(r["segment_id"]): _text(r["segment"]) for r in segment_rows}
        return Dims(countries=countries, materials=materials, segments=segments)

    def versions(self, caller: Caller, /) -> list[ForecastVersion]:
        """Return the forecast versions on offer: OMP versions of the last three months."""
        return [
            ForecastVersion(version=str(r["version"]), strategy=str(r["strategy"]))
            for r in self._warehouse.query(_VERSIONS, _VERSION_PARAMS, caller)
        ]

    def refresh_times(self, caller: Caller, /) -> list[TableRefresh]:
        """Return when each gold table behind the projection was last refreshed."""
        found = {
            str(r["table_name"]): _moment(r["last_altered"])
            for r in self._warehouse.query(_REFRESH, _params("schema_name"), caller)
        }
        return [
            TableRefresh(label=label, last_altered=found[table])
            for table, label in _REFRESH_TABLES.items()
            if table in found
        ]

    def stock(self, caller: Caller, uom: str, /) -> list[StockRow]:
        """Return the latest realised stock count per item, at batch level."""
        return [
            StockRow(
                country_id=str(r["country_id"]),
                material_id=str(r["material_id"]),
                stock_date=_day(r["stock_date"]),
                stock_group=rules.STOCK_GROUPS.get(str(r["stock_type_id"]), rules.OTHER),
                batch_id=_opt_text(r["batch_id"]),
                qty=_number(r["qty"]),
            )
            for r in self._warehouse.query(_STOCK, _params("fg", "window", u=uom), caller)
        ]

    def orders(self, caller: Caller, uom: str, /) -> list[OrderRow]:
        """Return the order book lines that can be supply."""
        return _order_rows(self._warehouse.query(_ORDERS, _ORDER_PARAMS | {"u": uom}, caller))

    def purchase_reqs(self, caller: Caller, uom: str, /) -> list[PurchaseReq]:
        """Return open purchase requisitions on their expected availability date."""
        return [
            PurchaseReq(
                country_id=str(r["country_id"]),
                material_id=str(r["material_id"]),
                arrival_date=_day(r["arrival_date"]),
                qty=_number(r["qty"]),
            )
            for r in self._warehouse.query(_PURCHASE_REQS, _params("fg", u=uom), caller)
        ]

    def forecast(
        self, caller: Caller, uom: str, version: ForecastVersion, end: date, gran: Gran, /
    ) -> list[ForecastRow]:
        """Return the forecast per item and period up to ``end``."""
        params = _params("fg", "base_events", u=uom, v=version.version, s=version.strategy, end=end)
        return [
            ForecastRow(
                country_id=str(r["country_id"]),
                material_id=str(r["material_id"]),
                period=_day(r["period"]),
                fc_full=_number(r["fc_full"]),
                fc_remaining=_number(r["fc_remaining"]),
            )
            for r in self._warehouse.query(_FORECAST[gran], params, caller)
        ]

    def policy(self, caller: Caller, uom: str, end: date, gran: Gran, /) -> list[PolicyRow]:
        """Return the inventory policy per item and period up to ``end``."""
        return [
            PolicyRow(
                country_id=str(r["country_id"]),
                material_id=str(r["material_id"]),
                period=_day(r["period"]),
                dd=_opt_number(r["dd"]),
                edd=_opt_number(r["edd"]),
                ss=_opt_number(r["ss"]),
                strat=_opt_number(r["strat"]),
                ls=_opt_number(r["ls"]),
                segment_id=_opt_text(r["segment_id"]),
            )
            for r in self._warehouse.query(_POLICY[gran], _params("fg", u=uom, end=end), caller)
        ]
