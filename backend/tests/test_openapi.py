from collections import Counter

from fastapi.testclient import TestClient

HTTP_METHODS = {"get", "put", "post", "delete", "patch", "options", "head", "trace"}


def _operation_ids(schema: dict[str, dict[str, dict[str, dict[str, str]]]]) -> list[str]:
    return [
        operation["operationId"]
        for path_item in schema["paths"].values()
        for method, operation in path_item.items()
        if method in HTTP_METHODS
    ]


def test_operation_ids_are_the_handler_names(api_client: TestClient) -> None:
    schema = api_client.get("/api/openapi.json").json()

    assert schema["paths"]["/api/v1/health"]["get"]["operationId"] == "get_health"


def test_operation_ids_are_unique(api_client: TestClient) -> None:
    # Operation ids become function names in the generated frontend client;
    # two handlers with the same name would silently overwrite each other.
    schema = api_client.get("/api/openapi.json").json()

    duplicates = [name for name, count in Counter(_operation_ids(schema)).items() if count > 1]

    assert duplicates == []


def test_interactive_docs_live_under_the_api_prefix(api_client: TestClient) -> None:
    assert api_client.get("/api/docs").status_code == 200
    assert api_client.get("/docs").status_code == 404
