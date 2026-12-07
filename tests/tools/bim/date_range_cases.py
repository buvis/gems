"""Shared cases and note builder for dates that fall outside years 1-9999 in the configured zone."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from buvis.pybase.zettel.domain.entities.zettel.zettel import Zettel
from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData

# Each case: the configured zone, a zone where the same instant still fits, the out-of-range
# instant, an in-range near miss in the configured zone, and the exact error text.
DATE_RANGE = pytest.mark.parametrize(
    ("zone", "other_zone", "value", "near", "message"),
    [
        (
            "Europe/Prague",
            "America/Chicago",
            datetime(9999, 12, 31, 23, 59, 59, tzinfo=timezone.utc),
            datetime(9999, 12, 31, 22, 0, tzinfo=timezone.utc),
            "date 9999-12-31T23:59:59+00:00 is outside the calendar range of time zone Europe/Prague",
        ),
        (
            "America/Chicago",
            "Europe/Prague",
            datetime(1, 1, 1, tzinfo=timezone.utc),
            datetime(1, 1, 1, 12, 0, tzinfo=timezone.utc),
            "date 0001-01-01T00:00:00+00:00 is outside the calendar range of time zone America/Chicago",
        ),
    ],
    ids=["prague-upper", "chicago-lower"],
)


def with_date(zettel: str, date: str) -> str:
    return zettel.replace("title: Original Title\n", f"title: Original Title\ndate: {date}\n", 1)


def date_zettel(title: str, when: datetime) -> Zettel:
    data = ZettelData()
    data.metadata.update({"id": title, "title": title, "date": when})
    data.file_path = f"/notes/{title}.md"
    return Zettel(data, from_rust=True)
