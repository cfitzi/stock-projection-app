"""How the API writes quantities and dates in its sentences and exports.

The frontend writes them the same way (frontend/src/lib/format.ts), so a
figure reads the same in the verdict, in the tiles and in the table.
"""

from datetime import date

_THOUSAND = 1_000.0
_MILLION = 1_000_000.0
MINUS = "\N{MINUS SIGN}"
"""The minus sign, not a hyphen."""


def day_label(day: date) -> str:
    """Format a date the way the app writes weeks: ``4 Jan``."""
    return f"{day.day} {day:%b}"


def _one_decimal(value: float) -> str:
    return f"{value:.1f}".removesuffix(".0")


def compact(value: float) -> str:
    """Format a quantity compactly: ``950``, ``12.4k``, ``3.1m``, ``-1.5k`` (with a minus sign)."""
    size = abs(value)
    sign = MINUS if value < 0 else ""
    if size >= _MILLION:
        return f"{sign}{_one_decimal(size / _MILLION)}m"
    if size >= _THOUSAND:
        return f"{sign}{_one_decimal(size / _THOUSAND)}k"
    return f"{sign}{size:.0f}"
