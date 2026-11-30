from typing import Annotated, cast

from fastapi import APIRouter, Depends, Request, Response

from app.core.clock import SystemClock
from app.core.identity import CallerDep
from app.features.projection.export import XLSX_MEDIA_TYPE
from app.features.projection.schemas import (
    ExploreQuery,
    ExploreView,
    ExportQuery,
    ItemQuery,
    ItemRef,
    ItemView,
    Overview,
    ProjectionContext,
    ProjectionQuery,
    Reloaded,
    SearchQuery,
)
from app.features.projection.service import ProjectionService

router = APIRouter(prefix="/projection", tags=["projection"])


def get_service(request: Request) -> ProjectionService:
    """Return the projection service the running application was created with."""
    # app.state is untyped by design in Starlette; create_app is the only writer.
    return cast("ProjectionService", request.app.state.projection)


ServiceDep = Annotated[ProjectionService, Depends(get_service)]

# The handlers are plain functions on purpose: the warehouse client blocks, so
# FastAPI runs them on its thread pool instead of on the event loop.


@router.get("/context")
def get_projection_context(service: ServiceDep, caller: CallerDep) -> ProjectionContext:
    """Return who is asking, what they may see, the rules and the filter options."""
    return service.context(caller)


@router.post("/overview")
def read_overview(query: ProjectionQuery, service: ServiceDep, caller: CallerDep) -> Overview:
    """Return the items in scope that need attention, most urgent first."""
    return service.overview(caller, query)


@router.post("/item")
def read_item(query: ItemQuery, service: ServiceDep, caller: CallerDep) -> ItemView:
    """Return one item's projection, with a what-if when one is sent along."""
    return service.item(caller, query)


@router.post("/explore")
def read_explore(query: ExploreQuery, service: ServiceDep, caller: CallerDep) -> ExploreView:
    """Return every item in scope as a table, by week or by month."""
    return service.explore(caller, query)


@router.post("/search")
def search_items(query: SearchQuery, service: ServiceDep, caller: CallerDep) -> list[ItemRef]:
    """Find items by country, material description or material number."""
    return service.search(caller, query)


@router.post("/reload")
def reload_data(service: ServiceDep) -> Reloaded:
    """Drop cached data, so the next request re-reads the gold layer."""
    service.reload()
    return Reloaded(reloaded_at=SystemClock().now())


@router.post(
    "/export",
    response_class=Response,
    responses={
        200: {"content": {XLSX_MEDIA_TYPE: {"schema": {"type": "string", "format": "binary"}}}}
    },
)
def export_projection(query: ExportQuery, service: ServiceDep, caller: CallerDep) -> Response:
    """Return the scope, or one item with its what-if, as an Excel workbook."""
    return Response(
        content=service.export(caller, query),
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": 'attachment; filename="stock-projection.xlsx"'},
    )
