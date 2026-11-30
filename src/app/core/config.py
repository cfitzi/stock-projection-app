from pathlib import Path
from typing import Annotated, cast

from fastapi import Depends, Request
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Process configuration, parsed once from ``APP_*`` environment variables.

    Attributes:
        version: Build identifier reported by the health endpoint. The image
            build sets it; the default marks an unreleased local build.
        static_dir: Directory holding the built frontend. ``None`` means the
            API runs alone, which is the case in local development where Vite
            serves the frontend.
        warehouse_id: The Databricks SQL warehouse the gold layer is read
            through. ``None`` means no warehouse: the app then shows demo
            data and says so, which is the case in local development.
    """

    model_config = SettingsConfigDict(env_prefix="APP_", frozen=True)

    version: str = "0.0.0-dev"
    static_dir: Path | None = None
    warehouse_id: str | None = None


def get_settings(request: Request) -> Settings:
    """Return the settings the running application was created with."""
    # app.state is untyped by design in Starlette; create_app is the only
    # writer, so the cast records an invariant rather than hoping for one.
    return cast("Settings", request.app.state.settings)


SettingsDep = Annotated[Settings, Depends(get_settings)]
