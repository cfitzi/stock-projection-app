from datetime import UTC, date, datetime
from typing import Protocol


class Clock(Protocol):
    """Source of the current time, so tests and demo data can fix it."""

    def now(self) -> datetime:
        """Return the current moment, timezone-aware."""
        ...


class SystemClock:
    """The real clock. Databricks Apps run in UTC, which gold scct also uses."""

    def now(self) -> datetime:
        """Return the current moment in UTC."""
        return datetime.now(tz=UTC)


def today(clock: Clock) -> date:
    """Return the business date the projection starts from."""
    return clock.now().date()
