from fastapi.testclient import TestClient


def test_health_reports_ok_and_the_configured_version(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "1.2.3"}


def test_health_rejects_methods_it_does_not_define(api_client: TestClient) -> None:
    response = api_client.post("/api/v1/health")

    assert response.status_code == 405
