from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def api_client() -> Iterator[TestClient]:
    """Client for the API running alone, as it does in local development."""
    with TestClient(create_app(Settings(version="1.2.3"))) as client:
        yield client


@pytest.fixture
def static_dir(tmp_path: Path) -> Path:
    """A minimal Vite build output: entry document, one hashed asset, one plain file."""
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>app</title>")
    (tmp_path / "assets" / "index-abc123.js").write_text("console.log('app')")
    (tmp_path / "favicon.svg").write_text("<svg/>")
    return tmp_path


@pytest.fixture
def spa_client(static_dir: Path) -> Iterator[TestClient]:
    """Client for the production shape: API and built frontend in one process."""
    with TestClient(create_app(Settings(static_dir=static_dir))) as client:
        yield client
