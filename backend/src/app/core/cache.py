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

    def get_or_load[T](self, key: Hashable, ttl: timedelta, load: Callable[[], T]) -> T:
        """Return the cached value for ``key``, loading it when missing or expired.

        Two requests that miss at the same moment may both load; the later
        result wins. That costs a duplicate query and nothing else.
        """
        now = self._clock.now()
        with self._lock:
            entry = self._entries.get(key)
        if entry is not None and entry[0] > now:
            return cast("T", entry[1])
        value = load()
        with self._lock:
            self._entries[key] = (now + ttl, value)
        return value

    def clear(self) -> None:
        """Drop every entry, so the next request re-reads its data."""
        with self._lock:
            self._entries.clear()
