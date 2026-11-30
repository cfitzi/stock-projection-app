"""What can go wrong for a caller, and the HTTP answer for each."""

import logging

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.core.warehouse import WarehouseError
from app.features.projection.source import AccessError

logger = logging.getLogger(__name__)


class NoForecastError(Exception):
    """No forecast version is on offer, so no projection can be made."""


class ItemNotFoundError(Exception):
    """The country and material asked for are not in the caller's data."""


_ANSWERS: dict[type[Exception], tuple[int, str]] = {
    AccessError: (status.HTTP_403_FORBIDDEN, "Your data access could not be established."),
    NoForecastError: (status.HTTP_409_CONFLICT, "No forecast version was found for this month."),
    ItemNotFoundError: (status.HTTP_404_NOT_FOUND, "This item is not in your data."),
    WarehouseError: (status.HTTP_502_BAD_GATEWAY, "The data could not be read from Databricks."),
}


def install_error_handlers(app: FastAPI) -> None:
    """Answer the projection's own errors with a status and a plain message.

    The detail of a failure goes to the log, not to the browser: a warehouse
    error can quote table names and statements.
    """
    for error_type, (code, message) in _ANSWERS.items():

        def handler(
            _request: Request, error: Exception, code: int = code, message: str = message
        ) -> JSONResponse:
            logger.warning("%s %r", message, error)
            return JSONResponse(status_code=code, content={"detail": message})

        app.add_exception_handler(error_type, handler)
