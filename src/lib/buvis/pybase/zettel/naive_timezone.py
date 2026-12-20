"""Zone that naive datetimes in zettel data are read in, shared with the Rust core."""

from __future__ import annotations

import threading
from datetime import date, datetime, time, timezone
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

if TYPE_CHECKING:
    from collections.abc import Callable

__all__ = [
    "DEFAULT_NAIVE_TIMEZONE",
    "CalendarDate",
    "calendar_date",
    "get_naive_timezone",
    "localize",
    "set_naive_timezone",
    "to_naive_timezone",
]

DEFAULT_NAIVE_TIMEZONE = "Europe/Prague"

_lock = threading.Lock()
_zone_name: str = DEFAULT_NAIVE_TIMEZONE
_zone: ZoneInfo | None = None


def _load_core_setter() -> Callable[[str], None] | None:
    """Return the Rust core's zone setter, or None when the core is not installed.

    Raises:
        RuntimeError: The core imports but has no ``set_naive_timezone``.
    """
    try:
        from buvis.pybase.zettel import _core
    except ImportError:
        return None
    setter: Callable[[str], None] | None = getattr(_core, "set_naive_timezone", None)
    if setter is None:
        msg = "buvis.pybase.zettel._core is stale: rebuild it (no set_naive_timezone)"
        raise RuntimeError(msg)
    return setter


def set_naive_timezone(name: str) -> None:
    """Make ``name`` the zone for naive datetimes in Python and the Rust core.

    On any error the previous zone stays active.

    Args:
        name: IANA zone name, e.g. ``"Europe/Prague"``.

    Raises:
        ValueError: ``name`` is not a known zone (``"unknown timezone: <name>"``).
        RuntimeError: The Rust core is stale and must be rebuilt.
    """
    global _zone_name, _zone
    with _lock:
        try:
            zone = ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            raise ValueError(f"unknown timezone: {name}") from None
        setter = _load_core_setter()
        if setter is not None:
            setter(name)
        _zone_name = name
        _zone = zone


def get_naive_timezone() -> ZoneInfo:
    """Return the active zone, resolving the default on first use."""
    global _zone
    if _zone is None:
        _zone = ZoneInfo(_zone_name)
    return _zone


def localize(value: datetime) -> datetime:
    """Return an aware value unchanged; attach the active zone (fold 0) to a naive one."""
    if value.tzinfo is not None:
        return value
    return value.replace(tzinfo=get_naive_timezone(), fold=0)


def to_naive_timezone(value: datetime) -> datetime:
    """Show the instant of ``value`` in the active zone (naive values are localized first).

    Raises:
        ValueError: The instant falls outside years 1-9999 in the active zone.
    """
    zone = get_naive_timezone()
    try:
        return localize(value).astimezone(timezone.utc).astimezone(zone)
    except OverflowError as exc:
        msg = f"date {value.isoformat()} is outside the calendar range of time zone {zone.key}"
        raise ValueError(msg) from exc


class CalendarDate(datetime):
    """Local midnight read from date-only text; the formatter writes it back as a date."""


def calendar_date(day: date) -> CalendarDate:
    """Return local midnight of ``day`` in the active zone, marked as date-only."""
    aware = localize(datetime.combine(day, time()))
    return CalendarDate(aware.year, aware.month, aware.day, tzinfo=aware.tzinfo, fold=aware.fold)
