from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from app.core.identity import Caller
from app.core.warehouse import NoUserTokenError, Params, Record, WarehouseError
from app.features.projection import rules
from app.features.projection.gold import GoldDataSource
from app.features.projection.model import ForecastVersion
from app.features.projection.source import AccessError

USER = Caller("planner@example.com", "user-token")


class FakeWarehouse:
    """Answers each statement by the table it reads from, and records what it was asked."""

    def __init__(
        self, tables: dict[str, list[Record]], user_errors: list[Exception] | None = None
    ) -> None:
        self._tables = tables
        self._user_errors = user_errors or []
        self.asked: list[tuple[str, dict[str, object], str | None]] = []

    def _answer(self, statement: str, params: Params | None, event: str | None) -> list[Record]:
        self.asked.append((statement, dict(params or {}), event))
        return next(rows for table, rows in self._tables.items() if f".{table}" in statement)

    def query(self, statement: str, params: Params | None, caller: Caller) -> list[Record]:
        return self._answer(statement, params, None)

    def query_as_user(
        self, statement: str, params: Params | None, caller: Caller, event: str | None = None
    ) -> list[Record]:
        if self._user_errors:
            raise self._user_errors.pop(0)
        return self._answer(statement, params, event)


def test_entitlements_come_from_the_row_filter_function_as_the_user() -> None:
    warehouse = FakeWarehouse({"rls_country": [{"country_id": "DE"}, {"country_id": None}]})

    access = GoldDataSource(warehouse).entitlements(USER)

    assert access.countries == frozenset({"DE"})
    assert access.source == "scct.rls_country"
    assert warehouse.asked[0][2] == "session_start"


def test_entitlements_fall_back_to_the_row_filtered_tables() -> None:
    warehouse = FakeWarehouse(
        {"fact_sales_realised": [{"country_id": "FR"}]}, user_errors=[WarehouseError("no execute")]
    )

    access = GoldDataSource(warehouse).entitlements(USER)

    assert access.countries == frozenset({"FR"})
    assert access.source == "row-filtered scct tables"


@pytest.mark.parametrize(
    "errors",
    [[NoUserTokenError("no token")], [WarehouseError("first"), WarehouseError("second")]],
)
def test_entitlements_that_cannot_be_checked_are_an_access_error(errors: list[Exception]) -> None:
    with pytest.raises(AccessError):
        GoldDataSource(FakeWarehouse({}, user_errors=errors)).entitlements(USER)


def test_dims_are_keyed_by_id_and_missing_names_are_not_assigned() -> None:
    warehouse = FakeWarehouse(
        {
            "dim_country": [
                {
                    "country_id": "DE",
                    "country": "Germany",
                    "region": "Region EUCAN",
                    "sales_area": None,
                    "country_cluster": "DACH",
                    "affiliate_type": "Affiliate",
                }
            ],
            "dim_material": [
                {
                    "material_id": "7000001",
                    "material_text": "Wegovy 1 mg",
                    "therapy": "Obesity",
                    "brand": "Wegovy",
                    "platform": "FlexTouch",
                    "product": None,
                }
            ],
            "dim_segmentation": [{"segment_id": "1", "segment": "A"}],
        }
    )

    dims = GoldDataSource(warehouse).dims(USER)

    assert dims.countries["DE"].sales_area == rules.NOT_ASSIGNED
    assert dims.materials["7000001"].brand == "Wegovy"
    assert dims.segments == {"1": "A"}
    materials = next(
        params for statement, params, _ in warehouse.asked if "dim_material" in statement
    )
    assert materials == {"fg": rules.FINISHED_GOODS_PATTERN}


def test_versions_and_refresh_times_are_read_with_the_rules_as_parameters() -> None:
    altered = datetime.fromisoformat("2026-11-30T06:12:00")  # no timezone, as gold returns it
    warehouse = FakeWarehouse(
        {
            "fact_affiliate_forecast_budgeted": [
                {"version": "OMP-202611-local", "strategy": "Base"}
            ],
            "information_schema": [
                {"table_name": "fact_inventory", "last_altered": altered},
                {"table_name": "fact_order_book", "last_altered": "2026-11-30T06:00:00+00:00"},
            ],
        }
    )
    source = GoldDataSource(warehouse)

    assert source.versions(USER) == [ForecastVersion("OMP-202611-local", "Base")]
    refreshed = source.refresh_times(USER)

    assert [(r.label, r.last_altered.tzinfo) for r in refreshed] == [
        ("Order book", UTC),
        ("Stock", UTC),
    ]
    assert warehouse.asked[0][1]["months_back"] == -rules.FORECAST_MONTHS_BACK
    assert warehouse.asked[1][1] == {"schema_name": rules.GOLD_SCHEMA_NAME}


def test_stock_rows_are_grouped_by_stock_type() -> None:
    warehouse = FakeWarehouse(
        {
            "fact_inventory": [
                {
                    "country_id": "DE",
                    "material_id": "7000001",
                    "stock_date": date(2026, 11, 29),
                    "stock_type_id": "A",
                    "batch_id": "B1",
                    "qty": Decimal("120.5"),
                },
                {
                    "country_id": "DE",
                    "material_id": "7000001",
                    "stock_date": datetime.fromisoformat("2026-11-29T00:00:00"),
                    "stock_type_id": "Z",
                    "batch_id": None,
                    "qty": None,
                },
            ]
        }
    )

    rows = GoldDataSource(warehouse).stock(USER, "u1")

    assert [(r.stock_group, r.qty, r.batch_id) for r in rows] == [
        (rules.UNRESTRICTED, 120.5, "B1"),
        (rules.OTHER, 0.0, None),
    ]
    assert rows[1].stock_date == date(2026, 11, 29)
    assert warehouse.asked[0][1] == {
        "fg": rules.FINISHED_GOODS_PATTERN,
        "window": rules.STOCK_WINDOW_DAYS,
        "u": "u1",
    }


def test_orders_get_a_status_group_and_a_key_that_is_unique_per_line() -> None:
    line = {
        "country_id": "DE",
        "material_id": "7000001",
        "arrival_date": "2026-12-09",
        "order_id": "450-10",
        "cat_id": 10,
        "status_detail": "In transit",
        "from_location": "DK01",
        "batch_id": None,
        "qty": 100,
    }
    warehouse = FakeWarehouse(
        {"fact_order_book": [line, dict(line), {**line, "cat_id": None, "order_id": None}]}
    )

    rows = GoldDataSource(warehouse).orders(USER, "u1")

    assert [r.key for r in rows] == [
        "DE|7000001|||0",
        "DE|7000001|450-10||0",
        "DE|7000001|450-10||1",
    ]
    assert [r.status_group for r in rows] == [rules.OTHER, "In transit (50)", "In transit (50)"]
    assert rows[1].arrival_date == date(2026, 12, 9)
    assert warehouse.asked[0][1]["rejected"] == rules.REJECTED_CATEGORY


def test_purchase_requisitions_forecast_and_policy_become_rows() -> None:
    warehouse = FakeWarehouse(
        {
            "fact_purchase_req": [
                {
                    "country_id": "DE",
                    "material_id": "7000001",
                    "arrival_date": date(2026, 12, 9),
                    "qty": 5.0,
                }
            ],
            "fact_affiliate_forecast_budgeted": [
                {
                    "country_id": "DE",
                    "material_id": "7000001",
                    "period": date(2026, 11, 30),
                    "fc_full": 70.0,
                    "fc_remaining": "40",
                }
            ],
            "fact_inventory_policy": [
                {
                    "country_id": "DE",
                    "material_id": "7000001",
                    "period": date(2026, 11, 30),
                    "dd": 9.0,
                    "edd": 10.0,
                    "ss": None,
                    "strat": 0.0,
                    "ls": 280.0,
                    "segment_id": None,
                }
            ],
        }
    )
    source = GoldDataSource(warehouse)
    end = date(2027, 5, 30)

    assert source.purchase_reqs(USER, "u1")[0].qty == 5.0
    forecast = source.forecast(USER, "u1", ForecastVersion("OMP-202611-local", "Base"), end, "Week")
    policy = source.policy(USER, "u1", end, "Month")

    assert forecast[0].fc_remaining == 40.0
    assert (policy[0].ss, policy[0].segment_id) == (None, None)
    assert "date_trunc('WEEK'" in warehouse.asked[1][0]
    assert "date_trunc('MONTH'" in warehouse.asked[2][0]
    assert warehouse.asked[1][1]["v"] == "OMP-202611-local"
