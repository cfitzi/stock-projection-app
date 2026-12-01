"""Read access to a Databricks SQL warehouse.

Queries run as the signed-in user, so Unity Catalog row filters apply to what
each person sees. When no user token reached the app, or the user's query
fails, the app's own service principal is used instead, which is what the
Streamlit app this replaces did. The one exception is the access check: it
must never run as the service principal (see ``query_as_user``).
"""

import logging
from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from functools import cache
from typing import Protocol, cast

from databricks import sql
from databricks.sdk.core import Config

from app.core.identity import Caller

logger = logging.getLogger(__name__)

# Every query the app sends is tagged, so usage can be read from
# system.query.history.query_tags.
APP_TAG = "stock-projection-app"

Params = Mapping[str, object]
Record = dict[str, object]


class WarehouseError(RuntimeError):
    """A query could not be answered by the warehouse."""


class NoUserTokenError(WarehouseError):
    """A query that must run as the user was asked for without a user token."""


class Warehouse(Protocol):
    """What the features need from a SQL warehouse."""

    def query(self, statement: str, params: Params | None, caller: Caller) -> list[Record]:
        """Run a query as the caller, falling back to the app service principal."""
        ...

    def query_as_user(
        self, statement: str, params: Params | None, caller: Caller, event: str | None = None
    ) -> list[Record]:
        """Run a query as the caller only; fail when that is not possible."""
        ...


class _Cursor(Protocol):
    @property
    def description(self) -> Sequence[Sequence[object]] | None: ...

    def execute(
        self,
        operation: str,
        parameters: dict[str, object] | None = None,
        *,
        query_tags: dict[str, str | None] | None = None,
    ) -> object: ...

    def fetchall(self) -> Sequence[Sequence[object]]: ...


class _Connection(Protocol):
    def cursor(self) -> AbstractContextManager[_Cursor]: ...


@dataclass(frozen=True, slots=True)
class ConnectionRequest:
    """Which identity to open a warehouse connection with.

    Attributes:
        warehouse_id: The SQL warehouse to connect to.
        user_token: The signed-in user's token, or ``None`` to connect as the
            app service principal.
    """

    warehouse_id: str
    user_token: str | None


Opener = Callable[[ConnectionRequest], AbstractContextManager[_Connection]]


@cache
def _workspace_config() -> Config:
    """Return the SDK configuration, resolved once per process.

    Resolving it reads the environment and sets up the service principal's
    OAuth token source; reusing it keeps that token between queries instead of
    fetching a new one for every statement.
    """
    return Config()


def open_connection(request: ConnectionRequest) -> AbstractContextManager[_Connection]:
    """Open a connection with the Databricks SQL connector.

    The workspace host and the service principal's credentials come from the
    environment Databricks Apps provide, through the SDK's ``Config``.
    """
    config = _workspace_config()
    host = str(config.host).removeprefix("https://").rstrip("/")
    http_path = f"/sql/1.0/warehouses/{request.warehouse_id}"
    as_user = request.user_token is not None
    tags = {"app": APP_TAG, "auth": "user" if as_user else "service_principal"}
    if as_user:
        connection = sql.connect(
            server_hostname=host,
            http_path=http_path,
            access_token=request.user_token,
            query_tags=tags,
        )
    else:
        connection = sql.connect(
            server_hostname=host,
            http_path=http_path,
            credentials_provider=lambda: config.authenticate,
            query_tags=tags,
        )
    # The connector's own signatures are wider than the few calls made here;
    # the protocols above name exactly what this module relies on.
    return cast("AbstractContextManager[_Connection]", connection)


class DatabricksWarehouse:
    """A SQL warehouse reached with the Databricks SQL connector."""

    def __init__(self, warehouse_id: str, opener: Opener = open_connection) -> None:
        self._warehouse_id = warehouse_id
        self._opener = opener

    def query(self, statement: str, params: Params | None, caller: Caller) -> list[Record]:
        """Run a query as the caller, falling back to the app service principal.

        Raises:
            WarehouseError: If neither identity could run the query.
        """
        if caller.token is None:
            return self._run(statement, params, None, None)
        try:
            return self._run(statement, params, caller.token, None)
        except Exception as user_error:
            # The connector raises several unrelated error types; whatever went
            # wrong as the user, the service principal is the next thing to try.
            logger.warning("query as user failed, retrying as service principal: %r", user_error)
            try:
                return self._run(statement, params, None, None)
            except Exception as app_error:
                raise WarehouseError(
                    f"The query failed as your user ({user_error}) and as the app "
                    f"service principal ({app_error})."
                ) from app_error

    def query_as_user(
        self, statement: str, params: Params | None, caller: Caller, event: str | None = None
    ) -> list[Record]:
        """Run a query as the caller only.

        Raises:
            NoUserTokenError: If no user token reached the app.
            WarehouseError: If the query failed.
        """
        if caller.token is None:
            raise NoUserTokenError("No signed-in user token reached the app.")
        try:
            return self._run(statement, params, caller.token, event)
        except Exception as error:
            raise WarehouseError(str(error)) from error

    def _run(
        self, statement: str, params: Params | None, token: str | None, event: str | None
    ) -> list[Record]:
        request = ConnectionRequest(warehouse_id=self._warehouse_id, user_token=token)
        tags: dict[str, str | None] | None = {"app": APP_TAG, "event": event} if event else None
        with self._opener(request) as connection, connection.cursor() as cursor:
            cursor.execute(statement, dict(params or {}), query_tags=tags)
            names = [str(column[0]) for column in cursor.description or ()]
            return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]
