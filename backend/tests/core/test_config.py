from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_defaults_describe_a_local_api_without_a_frontend(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("APP_VERSION", "APP_STATIC_DIR"):
        monkeypatch.delenv(name, raising=False)

    settings = Settings()

    assert settings.version == "0.0.0-dev"
    assert settings.static_dir is None


def test_values_are_read_from_prefixed_environment_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_VERSION", "2.0.0")
    monkeypatch.setenv("APP_STATIC_DIR", "/srv/static")

    settings = Settings()

    assert settings.version == "2.0.0"
    assert settings.static_dir == Path("/srv/static")


def test_unprefixed_variables_are_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_VERSION", raising=False)
    monkeypatch.setenv("VERSION", "from-some-other-tool")

    assert Settings().version == "0.0.0-dev"


def test_settings_cannot_be_mutated_after_parsing() -> None:
    settings = Settings()

    with pytest.raises(ValidationError, match="frozen"):
        settings.version = "tampered"  # type: ignore[misc]  # the write under test is what mypy forbids
