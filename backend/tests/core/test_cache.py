import threading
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


def test_misses_at_the_same_moment_wait_for_one_load(clock: FixedClock) -> None:
    cache = TtlCache(clock)
    started = threading.Event()
    release = threading.Event()
    calls = []

    def slow() -> str:
        calls.append(1)
        started.set()
        release.wait(timeout=5)
        return "value"

    first = threading.Thread(target=cache.get_or_load, args=("key", timedelta(minutes=30), slow))
    first.start()
    started.wait(timeout=5)
    results = []
    second = threading.Thread(
        target=lambda: results.append(cache.get_or_load("key", timedelta(minutes=30), slow))
    )
    second.start()
    release.set()
    first.join(timeout=5)
    second.join(timeout=5)

    assert results == ["value"]
    assert len(calls) == 1


def test_clear_can_forget_only_some_values(clock: FixedClock) -> None:
    cache = TtlCache(clock)
    cache.get_or_load(("ann", "base"), timedelta(minutes=30), lambda: "ann")
    cache.get_or_load(("bob", "base"), timedelta(minutes=30), lambda: "bob")

    cache.clear(lambda key: key == ("ann", "base"))

    assert cache.get_or_load(("ann", "base"), timedelta(minutes=30), lambda: "new") == "new"
    assert cache.get_or_load(("bob", "base"), timedelta(minutes=30), lambda: "new") == "bob"


def test_expired_values_are_let_go_when_another_is_stored(clock: FixedClock) -> None:
    cache = TtlCache(clock)
    cache.get_or_load("old", timedelta(minutes=1), lambda: "old")

    clock.moment += timedelta(minutes=2)
    cache.get_or_load("new", timedelta(minutes=30), lambda: "new")

    assert "old" not in cache._entries
