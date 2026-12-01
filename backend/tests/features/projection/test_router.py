from datetime import date, timedelta
from io import BytesIO
from typing import Any, ClassVar

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.core.config import Settings
from app.core.identity import Caller
from app.core.warehouse import WarehouseError
from app.features.projection import rules
from app.features.projection.demo import DemoDataSource
from app.features.projection.model import ForecastRow, ForecastVersion, Gran, TableRefresh
from app.features.projection.service import ProjectionService
from app.features.projection.source import AccessError
from app.main import create_app
from tests.conftest import FixedClock

API = "/api/v1/projection"
STANDARD = {"scope": {"filters": {"region": ["Region EUCAN"], "brand": ["Wegovy"]}}}


def post(client: TestClient, path: str, body: dict[str, Any]) -> Any:
    response = client.post(f"{API}/{path}", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def example(client: TestClient) -> dict[str, Any]:
    """The hand-made demo item: Germany, Wegovy 1 mg."""
    items = post(client, "overview", STANDARD)["items"]
    hit = next(i for i in items if i["country"] == "Germany" and "1 mg" in i["material_text"])
    return {**STANDARD, "country_id": hit["country_id"], "material_id": hit["material_id"]}


def test_context_states_the_rules_the_access_and_the_standard_view(demo_client: TestClient) -> None:
    context = demo_client.get(f"{API}/context").json()

    assert context["data_source"] == "demo"
    assert context["today"] == "2026-11-30"
    assert context["access"] == {
        "email": "local-developer",
        "countries": 10,
        "source": "demo data",
        "querying_as": "demo",
    }
    assert context["rules"]["critical_weeks"] == rules.CRITICAL_WEEKS
    assert context["rules"]["refresh_minutes"] == 30
    assert context["standard"]["filters"] == STANDARD["scope"]["filters"]
    assert context["standard"]["statuses"] == list(rules.DEFAULT_GROUPS)
    assert (context["standard"]["weeks"], context["standard"]["uom"]) == (26, "u1")
    assert context["dimensions"]["brand"] == ["Ozempic", "Wegovy"]
    assert context["dimensions"]["segment"] == ["Segment A"]
    assert [g["name"] for g in context["status_groups"] if not g["counted_by_default"]] == [
        rules.UNCONFIRMED,
        rules.OTHER,
    ]
    assert context["versions"][0]["label"] == "202611 (demo) + Baseline"
    assert len(context["freshness"]["tables"]) == 5


def test_context_names_every_alert_and_dimension(demo_client: TestClient) -> None:
    context = demo_client.get(f"{API}/context").json()

    assert [(a["code"], a["key"]) for a in context["alerts"]] == [
        (rules.ALERT_NONE, "none"),
        (rules.ALERT_ABOVE, "above"),
        (rules.ALERT_BELOW, "below"),
        (rules.ALERT_CRITICAL, "critical"),
        (rules.ALERT_STOCKOUT, "stockout"),
    ]
    critical = context["alerts"][rules.ALERT_CRITICAL]
    assert critical["label"] == "Critically low"
    assert critical["description"] == "Under 50% of the minimum days on hand for 2+ weeks"
    assert context["dimension_labels"]["sales_area"] == "Sales area"
    assert context["rules"]["group_by_choices"][0] == "country"


def test_overview_lists_what_needs_attention_most_urgent_first(demo_client: TestClient) -> None:
    overview = post(demo_client, "overview", STANDARD)

    assert overview["total_items"] == 50
    assert sum(overview["counts"]) == 50
    assert len(overview["weeks"]) == rules.DEFAULT_WEEKS
    assert overview["latest_stock_date"] == "2026-11-29"
    worst = [item["worst"] for item in overview["items"]]
    assert worst == sorted(worst, reverse=True)
    assert len(worst) == 50 - overview["counts"][rules.ALERT_NONE]
    first = overview["items"][0]
    assert (first["country"], first["worst"], first["first_week"]) == ("Germany", 4, 5)
    assert first["strip"][first["first_week"]] == rules.ALERT_STOCKOUT


def test_overview_respects_the_scope(demo_client: TestClient) -> None:
    everything = post(demo_client, "overview", {})
    one_brand = post(
        demo_client, "overview", {"scope": {"filters": {"brand": ["Ozempic"]}, "weeks": 13}}
    )
    nothing = post(demo_client, "overview", {"scope": {"filters": {"brand": ["Unknown"]}}})

    assert (everything["total_items"], one_brand["total_items"]) == (60, 10)
    assert len(one_brand["weeks"]) == 13
    assert (nothing["total_items"], nothing["weeks"], nothing["latest_stock_date"]) == (0, [], None)


def test_an_item_shows_its_projection_orders_and_stock(demo_client: TestClient) -> None:
    item = post(demo_client, "item", example(demo_client))

    assert item["header"]["unrestricted"] == 70000.0
    assert item["header"]["stock"]["QI"] == 5500.0
    assert item["what_if"] is None
    closing = [round(cell["closing"]) for cell in item["baseline"]["cells"][:9]]
    assert closing == [46000, 52000, 28000, 32000, 8000, -16000, -40000, -64000, 92000]
    assert item["baseline"]["summary"]["headline"] == "Projected to run out in the week of 4 Jan"
    unconfirmed = next(o for o in item["orders"] if o["status_group"] == rules.UNCONFIRMED)
    assert (unconfirmed["counted"], unconfirmed["reason"]) == (False, rules.REASON_STATUS)
    assert item["baseline"]["cells"][5]["not_counted"] == 60000.0


def test_a_what_if_is_projected_next_to_live_data(demo_client: TestClient) -> None:
    query = example(demo_client)
    live = post(demo_client, "item", query)
    unconfirmed = next(o for o in live["orders"] if o["status_group"] == rules.UNCONFIRMED)
    scenario = {
        "demand_pct": -10,
        "orders": [{"key": unconfirmed["key"], "include": True}],
        "supply": [{"week": "2026-12-14", "qty": 20000}],
        "demand": [{"week": "2026-12-07", "qty": 10000}],
    }

    item = post(demo_client, "item", {**query, "scenario": scenario})

    assert item["baseline"] == live["baseline"]
    changed = next(o for o in item["orders"] if o["key"] == unconfirmed["key"])
    assert (changed["counted"], changed["what_if_counted"]) == (False, True)
    cells = item["what_if"]["cells"]
    assert cells[1]["demand"] == 10000.0
    assert cells[2]["supply"] == 20000.0
    assert cells[5]["supply"] == 60000.0
    assert item["what_if"]["summary"]["worst"] < live["baseline"]["summary"]["worst"]


def test_an_unknown_item_is_not_found(demo_client: TestClient) -> None:
    response = demo_client.post(f"{API}/item", json={"country_id": "XX", "material_id": "1"})

    assert response.status_code == 404
    assert response.json() == {"detail": "This item is not in your data."}


@pytest.mark.parametrize(("period", "columns"), [("week", 26), ("month", 7)])
def test_explore_groups_everything_in_scope(
    demo_client: TestClient, period: str, columns: int
) -> None:
    view = post(demo_client, "explore", {**STANDARD, "period": period})

    assert (view["total_items"], len(view["periods"]), len(view["groups"])) == (50, columns, 10)
    germany = next(g for g in view["groups"] if g["name"] == "Germany")
    assert len(germany["items"]) == 5
    assert germany["attention"] >= 1
    first = germany["cells"][0]
    assert first["closing"] == sum(item["cells"][0]["closing"] for item in germany["items"])
    assert first["status"] == max(item["cells"][0]["status"] for item in germany["items"])
    assert first["doh"] is not None


def test_explore_can_regroup_and_keep_only_what_needs_attention(demo_client: TestClient) -> None:
    view = post(
        demo_client, "explore", {"group_by": "brand", "only_attention": True, "period": "week"}
    )
    empty = post(
        demo_client, "explore", {"scope": {"filters": {"brand": ["Unknown"]}}, "period": "week"}
    )

    assert [g["name"] for g in view["groups"]] == ["Ozempic", "Wegovy"]
    assert all(item["worst"] > 0 for g in view["groups"] for item in g["items"])
    assert (empty["periods"], empty["groups"]) == ([], [])


def test_search_finds_items_by_country_or_material(demo_client: TestClient) -> None:
    by_country = post(demo_client, "search", {"text": " germ "})
    by_number = post(demo_client, "search", {"text": "7001026"})

    assert len(by_country) == 6
    assert {hit["country"] for hit in by_country} == {"Germany"}
    assert len(by_number) == 10
    assert demo_client.post(f"{API}/search", json={"text": ""}).status_code == 422


def test_reload_drops_cached_data(demo_client: TestClient, clock: FixedClock) -> None:
    before = post(demo_client, "overview", STANDARD)["read_at"]
    clock.moment = clock.moment.replace(minute=50)

    assert post(demo_client, "overview", STANDARD)["read_at"] == before
    assert "reloaded_at" in post(demo_client, "reload", {})
    assert post(demo_client, "overview", STANDARD)["read_at"] != before


def sheet_rows(response_content: bytes, sheet: str) -> list[tuple[Any, ...]]:
    return list(load_workbook(BytesIO(response_content))[sheet].iter_rows(values_only=True))


def test_the_scope_exports_to_excel(demo_client: TestClient) -> None:
    response = demo_client.post(
        f"{API}/export", json={"scope": {"filters": {"country": ["Denmark"]}}}
    )

    assert response.status_code == 200
    assert response.headers["content-disposition"] == 'attachment; filename="stock-projection.xlsx"'
    rows = sheet_rows(response.content, "Projection")
    assert rows[0][:6] == (
        "Country",
        "Material",
        "Description",
        "Case",
        "Key figure",
        "Week of 30 Nov",
    )
    assert len(rows) == 1 + 6 * 9
    assert ("Filter: country", "Denmark") in sheet_rows(response.content, "Settings")


def test_an_item_exports_with_its_what_if(demo_client: TestClient) -> None:
    query = {**example(demo_client), "scenario": {"demand_pct": 20}}

    response = demo_client.post(f"{API}/export", json=query)

    rows = sheet_rows(response.content, "Projection")
    assert [row[3] for row in rows[1:]] == ["Live data"] * 9 + ["What-if"] * 9
    assert ("What-if: demand change %", "20") in sheet_rows(response.content, "Settings")
    without = demo_client.post(f"{API}/export", json=example(demo_client))
    assert len(sheet_rows(without.content, "Projection")) == 1 + 9


# ------------------------------------------------------------ failures


class NoVersions(DemoDataSource):
    def versions(self, _caller: Caller, /) -> list[ForecastVersion]:
        return []


class NoAccess(DemoDataSource):
    def entitlements(self, _caller: Caller, /) -> Any:
        raise AccessError("no token")


class BrokenWarehouse(DemoDataSource):
    def refresh_times(self, _caller: Caller, /) -> list[TableRefresh]:
        raise WarehouseError("information_schema is not readable")

    def stock(self, _caller: Caller, _uom: str, /) -> Any:
        raise WarehouseError("warehouse is stopped")


def client_on(source_type: type[DemoDataSource], clock: FixedClock) -> TestClient:
    app = create_app(Settings(), clock=clock)
    app.state.projection = ProjectionService(source_type(clock), clock, "databricks")
    return TestClient(app)


def test_without_a_forecast_version_no_projection_is_made(clock: FixedClock) -> None:
    response = client_on(NoVersions, clock).post(f"{API}/overview", json={})

    assert response.status_code == 409


def test_access_that_cannot_be_checked_is_forbidden(clock: FixedClock) -> None:
    response = client_on(NoAccess, clock).get(f"{API}/context")

    assert response.status_code == 403
    assert response.json() == {"detail": "Your data access could not be established."}


def test_a_warehouse_failure_is_reported_without_its_detail(clock: FixedClock) -> None:
    client = client_on(BrokenWarehouse, clock)

    context = client.get(f"{API}/context", headers={"X-Forwarded-Access-Token": "t"}).json()
    response = client.post(f"{API}/overview", json={})

    assert context["freshness"]["tables"] == []
    assert context["access"]["querying_as"] == "user"
    assert client.get(f"{API}/context").json()["access"]["querying_as"] == "service principal"
    assert response.status_code == 502
    assert "stopped" not in response.text


def test_a_configured_warehouse_selects_the_gold_data_source() -> None:
    app = create_app(Settings(warehouse_id="wh-1"))

    assert app.state.projection._kind == "databricks"


def test_the_demo_forecast_can_drive_demand(demo_client: TestClient) -> None:
    query = {
        **example(demo_client),
        "assumptions": {"demand_basis": "forecast", "statuses": [rules.UNCONFIRMED]},
    }

    item = post(demo_client, "item", query)

    assert item["baseline"]["cells"][0]["demand"] == 24000.0
    assert [o["counted"] for o in item["orders"]].count(True) == 1
    assert date.fromisoformat(item["weeks"][0]) == date(2026, 11, 30)


class CountingSource(DemoDataSource):
    """Demo data that counts how often forecast and policy are read."""

    reads: ClassVar[list[str]] = []

    def forecast(
        self, caller: Caller, uom: str, version: ForecastVersion, end: date, gran: Gran, /
    ) -> list[ForecastRow]:
        CountingSource.reads.append(f"forecast {gran}")
        return super().forecast(caller, uom, version, end, gran)


def test_changing_the_horizon_reads_forecast_and_policy_once(clock: FixedClock) -> None:
    CountingSource.reads.clear()
    client = client_on(CountingSource, clock)

    weeks = [
        len(post(client, "overview", {"scope": {"weeks": horizon}})["weeks"])
        for horizon in rules.HORIZON_CHOICES
    ]
    post(client, "explore", {"period": "week", "scope": {"weeks": 26}})
    post(client, "explore", {"period": "month", "scope": {"weeks": 26}})

    assert weeks == list(rules.HORIZON_CHOICES)
    assert CountingSource.reads == ["forecast Week", "forecast Month"]


def test_a_horizon_past_the_offered_ones_reads_further(clock: FixedClock) -> None:
    CountingSource.reads.clear()
    client = client_on(CountingSource, clock)

    overview = post(client, "overview", {"scope": {"weeks": rules.MAX_WEEKS}})

    assert len(overview["weeks"]) == rules.MAX_WEEKS
    assert CountingSource.reads == ["forecast Week"]


def test_a_reload_drops_only_the_callers_own_data(
    demo_client: TestClient, clock: FixedClock
) -> None:
    ann = {"X-Forwarded-Email": "ann@example.com"}
    bob = {"X-Forwarded-Email": "bob@example.com"}

    def read_at(headers: dict[str, str]) -> str:
        response = demo_client.post(f"{API}/overview", json=STANDARD, headers=headers)
        return str(response.json()["read_at"])

    before = (read_at(ann), read_at(bob))
    clock.moment = clock.moment.replace(minute=50)

    reloaded = demo_client.post(f"{API}/reload", json={}, headers=ann).json()

    assert reloaded["reloaded_at"].startswith("2026-11-30T08:50")
    assert read_at(ann) != before[0]
    assert read_at(bob) == before[1]


def test_a_what_if_can_count_other_statuses(demo_client: TestClient) -> None:
    query = example(demo_client)

    item = post(demo_client, "item", {**query, "scenario": {"statuses": [rules.UNCONFIRMED]}})

    unconfirmed = [o for o in item["orders"] if o["status_group"] == rules.UNCONFIRMED]
    assert unconfirmed
    assert all(o["what_if_counted"] for o in unconfirmed)
    assert item["what_if"]["cells"][0]["counted"] == item["what_if"]["cells"][0]["supply"]


def test_explore_can_group_by_segment(demo_client: TestClient) -> None:
    view = post(demo_client, "explore", {**STANDARD, "group_by": "segment"})

    assert [group["name"] for group in view["groups"]] == ["Segment A"]


def test_a_projection_is_worked_out_again_after_midnight(
    demo_client: TestClient, clock: FixedClock
) -> None:
    clock.moment = clock.moment.replace(hour=23, minute=50)
    query = example(demo_client)
    monday = post(demo_client, "item", query)["baseline"]["cells"][0]["demand"]

    clock.moment += timedelta(minutes=15)
    tuesday = post(demo_client, "item", query)["baseline"]["cells"][0]["demand"]

    # Same data, still inside its cache time; one day less of this week is left.
    assert tuesday == pytest.approx(monday * 6 / 7)
