from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest

from app.core import warehouse
from app.core.identity import Caller
from app.core.warehouse import (
    ConnectionRequest,
    DatabricksWarehouse,
    NoUserTokenError,
    WarehouseError,
)

USER = Caller("planner@example.com", "user-token")
NOBODY = Caller("local-developer", None)


class FakeCursor:
    description = (("country_id",), ("qty",))

    def __init__(self, log: list[dict[str, Any]]) -> None:
        self._log = log

    def execute(
        self, operation: str, parameters: object = None, *, query_tags: object = None
    ) -> None:
        self._log[-1].update(operation=operation, parameters=parameters, tags=query_tags)

    def fetchall(self) -> list[tuple[object, ...]]:
        return [("DE", 5), ("FR", 7)]


class FakeOpener:
    """Stands in for the Databricks SQL connector; fails for the identities it is told to."""

    def __init__(self, failing: tuple[str, ...] = ()) -> None:
        self.log: list[dict[str, Any]] = []
        self._failing = failing

    def __call__(self, request: ConnectionRequest) -> Any:
        identity = "user" if request.user_token else "app"
        self.log.append({"identity": identity, "warehouse": request.warehouse_id})
        if identity in self._failing:
            raise RuntimeError(f"{identity} may not query")
        return self._connection()

    @contextmanager
    def _connection(self) -> Iterator[Any]:
        yield self

    @contextmanager
    def cursor(self) -> Iterator[FakeCursor]:
        yield FakeCursor(self.log)


def test_a_query_runs_as_the_user_and_returns_records() -> None:
    opener = FakeOpener()

    rows = DatabricksWarehouse("wh-1", opener).query("select 1", {"u": "u1"}, USER)

    assert rows == [{"country_id": "DE", "qty": 5}, {"country_id": "FR", "qty": 7}]
    assert opener.log == [
        {
            "identity": "user",
            "warehouse": "wh-1",
            "operation": "select 1",
            "parameters": {"u": "u1"},
            "tags": None,
        }
    ]


def test_without_a_user_token_a_query_runs_as_the_app() -> None:
    opener = FakeOpener()

    DatabricksWarehouse("wh-1", opener).query("select 1", None, NOBODY)

    assert [entry["identity"] for entry in opener.log] == ["app"]


def test_a_query_that_fails_as_the_user_is_retried_as_the_app() -> None:
    opener = FakeOpener(failing=("user",))

    rows = DatabricksWarehouse("wh-1", opener).query("select 1", None, USER)

    assert len(rows) == 2
    assert [entry["identity"] for entry in opener.log] == ["user", "app"]


def test_a_query_that_fails_for_both_identities_is_a_warehouse_error() -> None:
    opener = FakeOpener(failing=("user", "app"))

    with pytest.raises(WarehouseError, match="as your user"):
        DatabricksWarehouse("wh-1", opener).query("select 1", None, USER)


def test_a_user_only_query_never_falls_back_to_the_app() -> None:
    opener = FakeOpener(failing=("user",))

    with pytest.raises(WarehouseError):
        DatabricksWarehouse("wh-1", opener).query_as_user("select 1", None, USER)

    assert [entry["identity"] for entry in opener.log] == ["user"]


def test_a_user_only_query_needs_a_user_token() -> None:
    with pytest.raises(NoUserTokenError):
        DatabricksWarehouse("wh-1", FakeOpener()).query_as_user("select 1", None, NOBODY)


def test_a_user_only_query_tags_its_event() -> None:
    opener = FakeOpener()

    DatabricksWarehouse("wh-1", opener).query_as_user("select 1", None, USER, "session_start")

    assert opener.log[0]["tags"] == {"app": warehouse.APP_TAG, "event": "session_start"}


class FakeConfig:
    host = "https://adb-1.azuredatabricks.net/"

    def authenticate(self) -> dict[str, str]:
        return {}


@pytest.mark.parametrize(("token", "auth"), [("user-token", "user"), (None, "service_principal")])
def test_the_connector_is_opened_for_the_right_identity(
    monkeypatch: pytest.MonkeyPatch, token: str | None, auth: str
) -> None:
    seen: dict[str, Any] = {}
    monkeypatch.setattr(warehouse, "Config", FakeConfig)
    warehouse._workspace_config.cache_clear()
    monkeypatch.setattr(
        "databricks.sql.connect", lambda **kwargs: seen.update(kwargs) or "connection"
    )

    opened: object = warehouse.open_connection(
        ConnectionRequest(warehouse_id="wh-1", user_token=token)
    )

    assert opened == "connection"
    assert seen["server_hostname"] == "adb-1.azuredatabricks.net"
    assert seen["http_path"] == "/sql/1.0/warehouses/wh-1"
    assert seen["query_tags"] == {"app": warehouse.APP_TAG, "auth": auth}
    assert seen.get("access_token") == token
    assert ("credentials_provider" in seen) == (token is None)


def test_the_workspace_configuration_is_resolved_once(monkeypatch: pytest.MonkeyPatch) -> None:
    built: list[FakeConfig] = []

    def config() -> FakeConfig:
        built.append(FakeConfig())
        return built[-1]

    monkeypatch.setattr(warehouse, "Config", config)
    warehouse._workspace_config.cache_clear()
    monkeypatch.setattr("databricks.sql.connect", lambda **_kwargs: "connection")

    for token in ("user-token", None, None):
        warehouse.open_connection(ConnectionRequest(warehouse_id="wh-1", user_token=token))

    assert len(built) == 1
    warehouse._workspace_config.cache_clear()
