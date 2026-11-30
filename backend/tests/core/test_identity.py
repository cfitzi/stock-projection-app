from datetime import UTC

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.clock import SystemClock, today
from app.core.identity import CallerDep


def _client() -> TestClient:
    app = FastAPI()

    @app.get("/who")
    def who(caller: CallerDep) -> dict[str, object]:
        return {"email": caller.email, "signed_in": caller.signed_in}

    return TestClient(app)


def test_the_caller_comes_from_the_proxy_headers() -> None:
    headers = {"X-Forwarded-Email": "planner@example.com", "X-Forwarded-Access-Token": "t"}

    assert _client().get("/who", headers=headers).json() == {
        "email": "planner@example.com",
        "signed_in": True,
    }


def test_without_the_proxy_the_caller_is_a_local_developer() -> None:
    assert _client().get("/who").json() == {"email": "local-developer", "signed_in": False}


def test_the_system_clock_tells_utc_time() -> None:
    clock = SystemClock()

    assert clock.now().tzinfo is UTC
    assert today(clock) == clock.now().date()
