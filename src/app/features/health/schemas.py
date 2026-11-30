from typing import Literal

from pydantic import BaseModel


class HealthStatus(BaseModel):
    """Liveness report for the running process."""

    status: Literal["ok"]
    version: str
