from fastapi.testclient import TestClient


def test_list_returns_every_built_in_quote(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/quotes")

    assert response.status_code == 200
    quotes = response.json()
    assert [quote["id"] for quote in quotes] == [1, 2, 3]
    assert quotes[0] == {
        "id": 1,
        "text": "Simplicity is prerequisite for reliability.",
        "author": "Edsger W. Dijkstra",
    }


def test_get_returns_the_quote_with_that_id(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/quotes/2")

    assert response.status_code == 200
    assert response.json()["author"] == "Donald Knuth"


def test_get_answers_404_for_an_unknown_id(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/quotes/999")

    assert response.status_code == 404
    assert response.json() == {"detail": "Quote not found"}


def test_get_rejects_an_id_that_is_not_a_number(api_client: TestClient) -> None:
    assert api_client.get("/api/v1/quotes/first").status_code == 422
