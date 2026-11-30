from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

ENTRY_DOCUMENT = "<!doctype html><title>app</title>"


def test_root_serves_the_entry_document_and_asks_browsers_to_revalidate(
    spa_client: TestClient,
) -> None:
    response = spa_client.get("/")

    assert response.status_code == 200
    assert response.text == ENTRY_DOCUMENT
    assert response.headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("path", ["/dashboard", "/dashboard/settings", "/dashboard/", "/apiary"])
def test_client_side_routes_fall_back_to_the_entry_document(
    spa_client: TestClient, path: str
) -> None:
    response = spa_client.get(path)

    assert response.status_code == 200
    assert response.text == ENTRY_DOCUMENT
    assert response.headers["cache-control"] == "no-cache"


def test_hashed_assets_are_cached_forever(spa_client: TestClient) -> None:
    response = spa_client.get("/assets/index-abc123.js")

    assert response.status_code == 200
    assert response.text == "console.log('app')"
    assert response.headers["cache-control"] == "public, max-age=31536000, immutable"


def test_unhashed_files_are_revalidated(spa_client: TestClient) -> None:
    response = spa_client.get("/favicon.svg")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("path", ["/assets/index-stale.js", "/missing.png"])
def test_a_missing_file_is_a_404_not_the_entry_document(spa_client: TestClient, path: str) -> None:
    response = spa_client.get(path)

    assert response.status_code == 404
    assert ENTRY_DOCUMENT not in response.text


@pytest.mark.parametrize("path", ["/api", "/api/", "/api/v1/unknown", "/api/v1/health/"])
def test_an_unknown_api_path_is_a_404_not_the_entry_document(
    spa_client: TestClient, path: str
) -> None:
    response = spa_client.get(path)

    assert response.status_code == 404
    assert ENTRY_DOCUMENT not in response.text


def test_api_routes_still_win_over_the_frontend_mount(spa_client: TestClient) -> None:
    response = spa_client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_paths_cannot_escape_the_static_directory(spa_client: TestClient, static_dir: Path) -> None:
    (static_dir.parent / "secret.txt").write_text("do not serve")

    response = spa_client.get("/%2e%2e/secret.txt")

    assert response.status_code == 404
    assert "do not serve" not in response.text


def test_without_a_static_dir_only_the_api_is_served(api_client: TestClient) -> None:
    response = api_client.get("/")

    assert response.status_code == 404


def test_a_missing_static_dir_fails_at_startup(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="does not exist"):
        create_app(Settings(static_dir=tmp_path / "not-built"))
