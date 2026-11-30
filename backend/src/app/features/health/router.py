from fastapi import APIRouter

from app.core.config import SettingsDep
from app.features.health.schemas import HealthStatus

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
async def get_health(settings: SettingsDep) -> HealthStatus:
    """Report that the process is serving requests, and which build it is."""
    return HealthStatus(status="ok", version=settings.version)
