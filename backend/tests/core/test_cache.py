from datetime import timedelta

from app.core.cache import TtlCache
from tests.conftest import FixedClock


def test_a_value_is_loaded_once_while_it_is_fresh(clock: FixedClock) -> None:
    cache = TtlCache(clock)
    calls = []

    def load() -> int:
        calls.append(1)
        return len(calls)

    assert cache.get_or_load("key", timedelta(minutes=30), load) == 1
    assert cache.get_or_load("key", timedelta(minutes=30), load) == 1
    assert len(calls) == 1


def test_a_value_is_loaded_again_once_it_has_expired(clock: FixedClock) -> None:
    cache = TtlCache(clock)
    cache.get_or_load("key", timedelta(minutes=30), lambda: "old")

    clock.moment += timedelta(minutes=31)

    assert cache.get_or_load("key", timedelta(minutes=30), lambda: "new") == "new"


def test_clear_forgets_every_value(clock: FixedClock) -> None:
    cache = TtlCache(clock)
    cache.get_or_load("key", timedelta(minutes=30), lambda: "old")

    cache.clear()

    assert cache.get_or_load("key", timedelta(minutes=30), lambda: "new") == "new"
