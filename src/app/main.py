from fastapi import APIRouter, FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.routing import APIRoute

from app.core.clock import Clock, SystemClock
from app.core.config import Settings
from app.core.warehouse import DatabricksWarehouse
from app.features.health.router import router as health_router
from app.features.projection.demo import DemoDataSource
from app.features.projection.errors import install_error_handlers
from app.features.projection.gold import GoldDataSource
from app.features.projection.router import router as projection_router
from app.features.projection.service import ProjectionService
from app.spa import SpaStaticFiles

# Below this size the gzip header overhead outweighs the saving.
_GZIP_MINIMUM_BYTES = 1024


def _operation_id(route: APIRoute) -> str:
    """Use the handler name as the OpenAPI operation id.

    The frontend client is generated from the schema, and operation ids
    become its function names: ``get_health`` yields ``getHealth`` instead of
    FastAPI's default ``get_health_api_v1_health_get``. Handler names must
    therefore be unique across the app; a test enforces it.
    """
    return route.name


def _projection_service(settings: Settings, clock: Clock) -> ProjectionService:
    """Read gold through the configured warehouse, or serve demo data without one."""
    if settings.warehouse_id is None:
        return ProjectionService(DemoDataSource(clock), clock, "demo")
    source = GoldDataSource(DatabricksWarehouse(settings.warehouse_id))
    return ProjectionService(source, clock, "databricks")


def create_app(settings: Settings | None = None, clock: Clock | None = None) -> FastAPI:
    """Build the application.

    Args:
        settings: Configuration to run with. Read from the environment when
            omitted, which is what the server entrypoint relies on.
        clock: Source of the current time. The system clock when omitted;
            tests pass a fixed one.

    Returns:
        The API under ``/api``, plus the built frontend on every other path
        when ``settings.static_dir`` is set.

    Raises:
        RuntimeError: If ``settings.static_dir`` is set but does not exist. A
            deployment without its frontend should fail at startup, not on
            the first page view.
    """
    resolved = settings if settings is not None else Settings()

    # info.version is left at its default on purpose: tying it to the build
    # version would make the committed openapi.json differ on every release.
    app = FastAPI(
        title="App API",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        generate_unique_id_function=_operation_id,
    )
    app.state.settings = resolved
    app.state.projection = _projection_service(resolved, clock or SystemClock())
    install_error_handlers(app)
    app.add_middleware(GZipMiddleware, minimum_size=_GZIP_MINIMUM_BYTES)

    v1 = APIRouter(prefix="/api/v1")
    v1.include_router(health_router)
    v1.include_router(projection_router)
    app.include_router(v1)

    if resolved.static_dir is not None:
        # Last on purpose: this mount matches every path not claimed above.
        app.mount("/", SpaStaticFiles(directory=resolved.static_dir), name="spa")
    return app
