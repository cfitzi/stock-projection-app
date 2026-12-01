import threading
from collections.abc import Callable, Hashable
from datetime import datetime, timedelta
from typing import cast

from app.core.clock import Clock


class TtlCache:
    """In-memory cache whose entries expire after a time to live.

    The app re-reads gold on a schedule instead of on every click. Entries are
    keyed by the caller as well as the query, because results depend on the
    caller's row-level security.
    """

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._entries: dict[Hashable, tuple[datetime, object]] = {}
        self._loading: dict[Hashable, threading.Lock] = {}

    def _fresh(self, key: Hashable) -> tuple[bool, object]:
        now = self._clock.now()
        with self._lock:
            entry = self._entries.get(key)
        if entry is not None and entry[0] > now:
            return True, entry[1]
        return False, None

    def get_or_load[T](self, key: Hashable, ttl: timedelta, load: Callable[[], T]) -> T:
        """Return the cached value for ``key``, loading it when missing or expired.

        Requests that miss the same key at the same moment wait for one load
        instead of each running the query.
        """
        found, value = self._fresh(key)
        if found:
            return cast("T", value)
        with self._lock:
            key_lock = self._loading.setdefault(key, threading.Lock())
        with key_lock:
            found, value = self._fresh(key)
            if found:
                return cast("T", value)
            loaded = load()
            now = self._clock.now()
            with self._lock:
                # Expired entries go on every write, so memory follows what is in use.
                self._entries = {k: e for k, e in self._entries.items() if e[0] > now}
                self._entries[key] = (now + ttl, loaded)
                self._loading = {
                    k: lock
                    for k, lock in self._loading.items()
                    if k in self._entries or lock.locked()
                }
            return loaded

    def clear(self, match: Callable[[Hashable], bool] | None = None) -> None:
        """Drop the entries whose key ``match`` accepts, or every entry without it."""
        with self._lock:
            if match is None:
                self._entries.clear()
            else:
                self._entries = {k: e for k, e in self._entries.items() if not match(k)}
