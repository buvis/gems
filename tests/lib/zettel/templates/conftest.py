from __future__ import annotations

import os
import time
from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any

import pytest


class _FrozenClock(datetime):
    """``datetime`` whose ``now`` is 2026-11-30 23:30 UTC (2026-12-01 00:30 in Prague, 17:30 in Chicago)."""

    @classmethod
    def now(cls, tz: Any = None) -> datetime:
        instant = datetime(2026, 11, 30, 23, 30, tzinfo=timezone.utc)
        return instant.astimezone().replace(tzinfo=None) if tz is None else instant.astimezone(tz)


@pytest.fixture
def frozen_clock() -> type[datetime]:
    """The ``datetime`` class to patch into a template module."""
    return _FrozenClock


@pytest.fixture
def utc_host() -> Iterator[None]:
    """Run with the host zone set to UTC, so the host date differs from the configured zone's date."""
    if not hasattr(time, "tzset"):
        pytest.skip("Controlled system timezone requires time.tzset")
    original = os.environ.get("TZ")
    os.environ["TZ"] = "UTC"
    time.tzset()
    try:
        yield
    finally:
        if original is None:
            del os.environ["TZ"]
        else:
            os.environ["TZ"] = original
        time.tzset()
