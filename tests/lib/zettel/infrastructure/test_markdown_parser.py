from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from buvis.pybase.zettel.infrastructure.formatting.markdown_zettel_formatter.helpers import format_reference
from buvis.pybase.zettel.infrastructure.persistence.file_parsers.parsers.markdown.back_matter_preprocessor import (
    ZettelParserMarkdownBackMatterPreprocessor,
)
from buvis.pybase.zettel.infrastructure.persistence.file_parsers.parsers.markdown.front_matter_preprocessor import (
    ZettelParserMarkdownFrontMatterPreprocessor,
)
from buvis.pybase.zettel.infrastructure.persistence.file_parsers.parsers.markdown.helpers import (
    localize_front_matter,
)
from buvis.pybase.zettel.infrastructure.persistence.file_parsers.parsers.markdown.markdown import (
    MarkdownZettelFileParser,
)
from buvis.pybase.zettel.infrastructure.persistence.file_parsers.zettel_file_parser import ZettelFileParser
from buvis.pybase.zettel.naive_timezone import CalendarDate, calendar_date, set_naive_timezone


class TestMarkdownPreprocessors:
    def test_front_matter_normalizes_tags(self) -> None:
        raw = "tags: #alpha, #beta"
        result = ZettelParserMarkdownFrontMatterPreprocessor.preprocess(raw)
        assert result == "tags: [alpha, beta]"

    def test_back_matter_fixes_dataview_and_quotes(self) -> None:
        raw = "source:: https://example.com:foo"
        result = ZettelParserMarkdownBackMatterPreprocessor.preprocess(raw)
        assert result == 'source: "https://example.com:foo"'


class TestMarkdownZettelFileParser:
    def test_parse_front_matter_and_sections(self) -> None:
        content = """\
---
title: Parser Test
type: note
tags: #alpha, #beta
processed: false
---

## Heading

Body text.
"""
        parsed = MarkdownZettelFileParser.parse(content)

        assert parsed.metadata["title"] == "Parser Test"
        assert parsed.metadata["type"] == "note"
        assert parsed.metadata["tags"] == ["alpha", "beta"]
        assert parsed.sections[0][0] == "## Heading"
        assert "Body text." in parsed.sections[0][1]

    def test_parse_with_back_matter(self) -> None:
        content = """\
---
title: Back Matter
---

## Content

Body.

---
- source:: https://example.com/one
- source:: https://example.com/two
- link: https://example.com/path:section
"""
        parsed = MarkdownZettelFileParser.parse(content)

        assert parsed.reference["source"] == [
            "https://example.com/one",
            "https://example.com/two",
        ]
        assert parsed.reference["link"] == "https://example.com/path:section"

    def test_missing_front_matter(self) -> None:
        content = """\
## Heading

Body without front matter.
"""
        parsed = MarkdownZettelFileParser.parse(content)

        assert parsed.metadata == {}
        assert parsed.reference == {}
        assert parsed.sections[0][0] == "## Heading"
        assert "Body without front matter." in parsed.sections[0][1]

    def test_malformed_front_matter_raises(self) -> None:
        content = """\
---
title: [unclosed
---

## Content
"""
        with pytest.raises(ValueError, match="Failed to parse metadata"):
            MarkdownZettelFileParser.parse(content)

    def test_project_note_resources_and_loops(self) -> None:
        content = """\
---
title: Project Alpha
type: project
resources:
  - https://example.com
loops:
  - weekly
---

## Status

In progress.
"""
        parsed = MarkdownZettelFileParser.parse(content)

        assert parsed.metadata["type"] == "project"
        assert parsed.metadata["resources"] == ["https://example.com"]
        assert parsed.metadata["loops"] == ["weekly"]

    def test_unicode_content(self) -> None:
        content = """\
---
title: Unicode Note
---

## Content

Café résumé.
"""
        parsed = MarkdownZettelFileParser.parse(content)

        assert "Café résumé." in parsed.sections[0][1]

    def test_empty_file(self) -> None:
        parsed = MarkdownZettelFileParser.parse("")

        assert parsed.metadata == {}
        assert parsed.reference == {}
        assert parsed.sections == [("", "")]


class TestZettelFileParser:
    def test_from_file_sets_date_and_title(self, tmp_path: Path) -> None:
        path = tmp_path / "202401151030 Project alpha.md"
        path.write_text("## Body\n\nText.", encoding="utf-8")

        parsed = ZettelFileParser.from_file(path)

        assert parsed.metadata["title"] == "Project alpha"
        assert parsed.metadata["date"] == datetime(2024, 1, 15, 10, 30, tzinfo=timezone.utc)

    def test_from_file_reads_naive_front_matter_in_configured_zone(self, tmp_path: Path) -> None:
        path = tmp_path / "Naive note.md"
        path.write_text("---\ntitle: Naive note\ndate: 2026-11-17 08:37:39\n---\n\n## Body\n\nText.", encoding="utf-8")

        parsed = ZettelFileParser.from_file(path)

        assert _utc_instant(parsed.metadata["date"]) == datetime(2026, 11, 17, 7, 37, 39, tzinfo=timezone.utc)
        set_naive_timezone("America/Chicago")
        chicago = ZettelFileParser.from_file(path)
        assert _utc_instant(chicago.metadata["date"]) == datetime(2026, 11, 17, 14, 37, 39, tzinfo=timezone.utc)


# "2026-12-01" written with Arabic-Indic digits (U+0660 to U+0669), which are not ASCII [0-9].
ARABIC_INDIC_DATE = "".join(chr(0x0660 + int(c)) if c.isdigit() else c for c in "2026-12-01")


def _utc_instant(value: object) -> datetime:
    """Assert ``value`` is an aware datetime and return its instant in UTC."""
    assert isinstance(value, datetime)
    assert value.tzinfo is not None
    assert value.utcoffset() is not None
    return value.astimezone(timezone.utc)


def _front_matter(body: str) -> dict:
    return MarkdownZettelFileParser.parse(f"---\n{body}\n---\n\n## Body\n\nText.\n").metadata


NESTED_NOTE = """\
---
title: Nested
date: 2026-11-17 08:37:39
log:
  - 2026-11-17 08:37:39
  - "2026-07-01 08:00:00"
  - 2026-12-01
meta:
  inner:
    at: 2026-11-17 08:37:39
    quoted: "2026-07-01 08:00:00"
    day: 2026-12-01
  aware: 2026-11-17T08:37:39+05:30
  aware-utc: 2026-11-17T08:37:39Z
---

## Body

Text.

---
- seen:: 2026-11-17 08:37:39
"""


def _nested_instants(metadata: dict) -> list[datetime]:
    """UTC instants of the three log items, then inner ``at``, ``quoted`` and ``day``."""
    inner = metadata["meta"]["inner"]
    return [_utc_instant(value) for value in (*metadata["log"], inner["at"], inner["quoted"], inner["day"])]


class TestNaiveFrontMatter:
    def test_naive_date_read_in_configured_zone(self) -> None:
        unquoted = _front_matter("date: 2026-11-17 08:37:39")["date"]
        quoted = _front_matter('date: "2026-11-17 08:37:39"')["date"]
        summer = _front_matter("date: '2026-07-01 08:00:00'")["date"]

        assert _utc_instant(unquoted) == datetime(2026, 11, 17, 7, 37, 39, tzinfo=timezone.utc)
        assert unquoted.utcoffset() == timedelta(hours=1)
        assert getattr(unquoted.tzinfo, "key", None) == "Europe/Prague"
        assert _utc_instant(quoted) == datetime(2026, 11, 17, 7, 37, 39, tzinfo=timezone.utc)
        assert quoted.utcoffset() == timedelta(hours=1)
        assert _utc_instant(summer) == datetime(2026, 7, 1, 6, 0, 0, tzinfo=timezone.utc)
        assert summer.utcoffset() == timedelta(hours=2)
        other_year = _front_matter('date: "2019-03-04 10:00:00"')["date"]
        other_year_day = _front_matter('date: "2019-03-04"')["date"]
        assert _utc_instant(other_year) == datetime(2019, 3, 4, 9, 0, 0, tzinfo=timezone.utc)
        assert _utc_instant(other_year_day) == datetime(2019, 3, 3, 23, 0, 0, tzinfo=timezone.utc)
        assert isinstance(other_year_day, CalendarDate)

        set_naive_timezone("America/Chicago")
        chicago_unquoted = _front_matter("date: 2026-11-17 08:37:39")["date"]
        chicago_quoted = _front_matter('date: "2026-11-17 08:37:39"')["date"]

        assert _utc_instant(chicago_unquoted) == datetime(2026, 11, 17, 14, 37, 39, tzinfo=timezone.utc)
        assert getattr(chicago_unquoted.tzinfo, "key", None) == "America/Chicago"
        assert _utc_instant(chicago_quoted) == datetime(2026, 11, 17, 14, 37, 39, tzinfo=timezone.utc)
        for value in (unquoted, quoted, summer, other_year, chicago_unquoted, chicago_quoted):
            assert type(value) is datetime

    @pytest.mark.parametrize(
        "raw",
        ["2026-12-01", '"2026-12-01"', "2026-12-01T", "'2026-12-01T'"],
        ids=["unquoted", "quoted", "truncated-iso", "quoted-truncated-iso"],
    )
    def test_naive_date_only_is_midnight_in_zone(self, raw: str) -> None:
        value = _front_matter(f"date: {raw}")["date"]

        assert isinstance(value, CalendarDate)
        assert _utc_instant(value) == datetime(2026, 11, 30, 23, 0, 0, tzinfo=timezone.utc)
        assert value.utcoffset() == timedelta(hours=1)

        set_naive_timezone("America/Chicago")
        chicago = _front_matter(f"date: {raw}")["date"]
        assert isinstance(chicago, CalendarDate)
        assert _utc_instant(chicago) == datetime(2026, 12, 1, 6, 0, 0, tzinfo=timezone.utc)

    def test_naive_summer_date_only_uses_summer_offset(self) -> None:
        value = _front_matter("date: 2026-07-01")["date"]

        assert _utc_instant(value) == datetime(2026, 6, 30, 22, 0, 0, tzinfo=timezone.utc)

    def test_naive_dst_overlap_takes_first_occurrence(self) -> None:
        unquoted = _front_matter("date: 2026-10-25 02:30:00")["date"]
        quoted = _front_matter('date: "2026-10-25 02:30:00"')["date"]

        assert _utc_instant(unquoted) == datetime(2026, 10, 25, 0, 30, 0, tzinfo=timezone.utc)
        assert unquoted.utcoffset() == timedelta(hours=2)
        assert _utc_instant(quoted) == datetime(2026, 10, 25, 0, 30, 0, tzinfo=timezone.utc)
        assert type(unquoted) is datetime
        assert type(quoted) is datetime

    def test_naive_dst_gap_uses_offset_before_gap(self) -> None:
        unquoted = _front_matter("date: 2026-03-29 02:30:00")["date"]
        quoted = _front_matter('date: "2026-03-29 02:30:00"')["date"]

        assert _utc_instant(unquoted) == datetime(2026, 3, 29, 1, 30, 0, tzinfo=timezone.utc)
        assert unquoted.utcoffset() == timedelta(hours=1)
        assert _utc_instant(quoted) == datetime(2026, 3, 29, 1, 30, 0, tzinfo=timezone.utc)
        assert type(unquoted) is datetime
        assert type(quoted) is datetime

    def test_nested_naive_front_matter_preserves_reference_parsing(self) -> None:
        parsed = MarkdownZettelFileParser.parse(NESTED_NOTE)
        log = parsed.metadata["log"]
        meta = parsed.metadata["meta"]

        assert len(log) == 3
        assert _nested_instants(parsed.metadata) == [
            datetime(2026, 11, 17, 7, 37, 39, tzinfo=timezone.utc),
            datetime(2026, 7, 1, 6, 0, 0, tzinfo=timezone.utc),
            datetime(2026, 11, 30, 23, 0, 0, tzinfo=timezone.utc),
            datetime(2026, 11, 17, 7, 37, 39, tzinfo=timezone.utc),
            datetime(2026, 7, 1, 6, 0, 0, tzinfo=timezone.utc),
            datetime(2026, 11, 30, 23, 0, 0, tzinfo=timezone.utc),
        ]
        for value in (log[0], log[1], meta["inner"]["at"], meta["inner"]["quoted"]):
            assert type(value) is datetime
        assert isinstance(log[2], CalendarDate)
        assert isinstance(meta["inner"]["day"], CalendarDate)
        assert meta["aware"] == datetime(2026, 11, 17, 8, 37, 39, tzinfo=timezone(timedelta(hours=5, minutes=30)))
        assert meta["aware"].utcoffset() == timedelta(hours=5, minutes=30)
        assert meta["aware-utc"] == datetime(2026, 11, 17, 8, 37, 39, tzinfo=timezone.utc)
        assert meta["aware-utc"].utcoffset() == timedelta(0)
        assert parsed.reference == {"seen": "2026-11-17 08:37:39"}

        set_naive_timezone("America/Chicago")
        chicago = MarkdownZettelFileParser.parse(NESTED_NOTE)

        assert _nested_instants(chicago.metadata) == [
            datetime(2026, 11, 17, 14, 37, 39, tzinfo=timezone.utc),
            datetime(2026, 7, 1, 13, 0, 0, tzinfo=timezone.utc),
            datetime(2026, 12, 1, 6, 0, 0, tzinfo=timezone.utc),
            datetime(2026, 11, 17, 14, 37, 39, tzinfo=timezone.utc),
            datetime(2026, 7, 1, 13, 0, 0, tzinfo=timezone.utc),
            datetime(2026, 12, 1, 6, 0, 0, tzinfo=timezone.utc),
        ]
        assert chicago.metadata["meta"]["aware"].utcoffset() == timedelta(hours=5, minutes=30)
        assert chicago.reference == {"seen": "2026-11-17 08:37:39"}

    def test_non_matching_front_matter_values_stay_unchanged(self) -> None:
        metadata = _front_matter(
            "unpadded: 2026-1-5\n"
            "double-t: 2026-12-01TT\n"
            "words: 2026 plans\n"
            "suffix: 2026-11-17 08:37:39 CET\n"
            "prefix: x2026-12-01\n"
            "iso-string: '2026-11-17T08:37:39'\n"
            "iso-t: 2026-11-17T08:37:39\n"
            "bad-day: 2026-02-30\n"
            f"arabic-digits: '{ARABIC_INDIC_DATE}'\n"
            "count: 7\n"
            "flag: true\n"
            "nothing: null\n"
            "empty-list: []\n"
            "empty-map: {}"
        )

        assert metadata == {
            "unpadded": "2026-1-5",
            "double-t": "2026-12-01TT",
            "words": "2026 plans",
            "suffix": "2026-11-17 08:37:39 CET",
            "prefix": "x2026-12-01",
            "iso-string": "2026-11-17T08:37:39",
            "iso-t": "2026-11-17T08:37:39",
            "bad-day": "2026-02-30",
            "arabic-digits": ARABIC_INDIC_DATE,
            "count": 7,
            "flag": True,
            "nothing": None,
            "empty-list": [],
            "empty-map": {},
        }
        assert metadata["flag"] is True

    @pytest.mark.parametrize(
        "raw",
        ['"2026-02-30 08:00:00"', '"2026-11-17 25:00:00"', '"2026-13-01"', "'2026-02-30T'"],
        ids=["no-february-30", "hour-25", "month-13", "truncated-february-30"],
    )
    def test_matching_string_rejected_by_strptime_stays_string(self, raw: str) -> None:
        value = _front_matter(f"date: {raw}")["date"]

        assert value == raw.strip("\"'")
        assert not isinstance(value, (date, datetime))

    def test_date_only_text_reads_as_calendar_date(self) -> None:
        metadata = _front_matter(
            "due: 2026-12-01\n"
            'quoted: "2026-12-01"\n'
            "truncated: 2026-12-01T\n"
            "summer: '2026-07-01'\n"
            "days: [2026-12-01, 2026-07-01T]\n"
            "none: []\n"
            "meta:\n  inner:\n    day: 2026-07-01\n"
            "bad-day: '2026-02-30'\n"
            "near: 2026-12-01TT"
        )
        december = calendar_date(date(2026, 12, 1))
        july = calendar_date(date(2026, 7, 1))
        assert _utc_instant(december) == _utc(2026, 11, 30, 23)
        assert _utc_instant(july) == _utc(2026, 6, 30, 22)

        expected = [(metadata["due"], december), (metadata["quoted"], december), (metadata["truncated"], december)]
        expected += [(metadata["summer"], july), (metadata["meta"]["inner"]["day"], july)]
        expected += list(zip(metadata["days"], [december, july], strict=True))
        for value, day in expected:
            assert isinstance(value, CalendarDate)
            assert value == day
            assert value.utcoffset() == day.utcoffset()
            assert getattr(value.tzinfo, "key", None) == "Europe/Prague"
        assert metadata["none"] == []
        assert metadata["bad-day"] == "2026-02-30"
        assert metadata["near"] == "2026-12-01TT"

        aware = _front_matter("start: 2026-12-01T00:00:00+01:00")["start"]
        naive = _front_matter('start: "2026-12-01 00:00:00"')["start"]
        for value in (aware, naive):
            assert type(value) is datetime
            assert not isinstance(value, CalendarDate)
            assert _utc_instant(value) == _utc(2026, 11, 30, 23)

        set_naive_timezone("America/Chicago")
        chicago = _front_matter("due: 2026-12-01")["due"]
        assert isinstance(chicago, CalendarDate)
        assert _utc_instant(chicago) == _utc(2026, 12, 1, 6)
        assert chicago == calendar_date(date(2026, 12, 1))

    def test_date_only_text_at_ambiguous_midnight_takes_first_occurrence(self) -> None:
        # Havana falls back at 01:00 on 2026-11-01, so local midnight happens twice.
        set_naive_timezone("America/Havana")
        value = _front_matter("due: 2026-11-01")["due"]
        first = calendar_date(date(2026, 11, 1))

        assert isinstance(value, CalendarDate)
        assert _utc_instant(value) == _utc_instant(first) == _utc(2026, 11, 1, 4)
        assert value.utcoffset() == first.utcoffset() == timedelta(hours=-4)

    def test_date_and_naive_datetime_objects_localize_into_zone(self) -> None:
        result = localize_front_matter({"d": date(2026, 12, 1), "n": datetime(2026, 11, 17, 8, 37, 39)})

        assert isinstance(result["d"], CalendarDate)
        assert result["d"] == calendar_date(date(2026, 12, 1))
        assert _utc_instant(result["d"]) == _utc(2026, 11, 30, 23)
        assert type(result["n"]) is datetime
        assert _utc_instant(result["n"]) == _utc(2026, 11, 17, 7, 37, 39)
        assert getattr(result["n"].tzinfo, "key", None) == "Europe/Prague"


def _utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0, second: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc)


WINTER = timedelta(hours=1)
SUMMER = timedelta(hours=2)
IST = timedelta(hours=5, minutes=30)

# Shared date-text rule, mirrored from the Rust tests (zone Europe/Prague):
# (text, UTC instant, offset the parsed value carries).
DATE_TEXT_ACCEPTS: list[tuple[str, datetime, timedelta]] = [
    ("2026-12-01", _utc(2026, 11, 30, 23), WINTER),
    ("2026-12-01T", _utc(2026, 11, 30, 23), WINTER),
    ("2026-11-17 08:37:39", _utc(2026, 11, 17, 7, 37, 39), WINTER),
    ("2026-07-01 08:00:00", _utc(2026, 7, 1, 6), SUMMER),
    ("2024-02-29", _utc(2024, 2, 28, 23), WINTER),
    ("2026-11-17T08:37:39+05:30", _utc(2026, 11, 17, 3, 7, 39), IST),
    ("2026-11-17t08:37:39z", _utc(2026, 11, 17, 8, 37, 39), timedelta(0)),
    ("2026-11-17 08:37:39+05:30", _utc(2026, 11, 17, 3, 7, 39), IST),
    ("2026-11-17 08:37:39 +0530", _utc(2026, 11, 17, 3, 7, 39), IST),
    ("2026-11-17T08:37:39.750+01:00", _utc(2026, 11, 17, 7, 37, 39), WINTER),
    ("2026-11-17 08:37:39Z", _utc(2026, 11, 17, 8, 37, 39), timedelta(0)),
    ("2026-11-17 08:37:39.5+01:00", _utc(2026, 11, 17, 7, 37, 39), WINTER),
    ("2026-11-17 08:37:39+0530", _utc(2026, 11, 17, 3, 7, 39), IST),
    ("2026-11-17 08:37:39 +05:30", _utc(2026, 11, 17, 3, 7, 39), IST),
    ("2026-11-17T08:37:39-05:00", _utc(2026, 11, 17, 13, 37, 39), timedelta(hours=-5)),
    ("2026-11-17T08:37:39-00:00", _utc(2026, 11, 17, 8, 37, 39), timedelta(0)),
    ("2026-11-17T08:37:39.1234567890123+01:00", _utc(2026, 11, 17, 7, 37, 39), WINTER),
    ("0001-01-01T00:00:00Z", _utc(1, 1, 1), timedelta(0)),
    ("0001-06-01T12:00:00+05:00", _utc(1, 6, 1, 7), timedelta(hours=5)),
    ("9999-01-01T00:00:00-05:00", _utc(9999, 1, 1, 5), timedelta(hours=-5)),
    ("9999-12-31T23:59:59Z", _utc(9999, 12, 31, 23, 59, 59), timedelta(0)),
    ("9999-12-31", _utc(9999, 12, 30, 23), WINTER),
]

# Texts the shared rule rejects; each must stay the exact input string.
DATE_TEXT_REJECTS: list[str] = [
    "2026-1-5",
    "2026-1-5 08:37:39",
    "2026-11-17 8:37:39",
    "2026-1-5 8:7:9 +05:30",
    "2026-11-17T08:37:39",
    "2026-11-17 08:37:39.750",
    "2026-11-17  08:37:39",
    "2026-12-01TT",
    "2026-02-30",
    "2026-02-29",
    "0000-01-01",
    "2026-11-17T08:37:60Z",
    "2026-11-17T24:00:00Z",
    "2026-11-17T08:37:39+24:00",
    "2026-11-17T08:37:39+0530",
    "2026-11-17T08:37:39+05:60",
    "2026-11-17 08:37:39+0560",
    "2026-11-17 08:37:39 CET",
    "2026-11-17 08:37:39abc",
    "2026-12-01x",
    "x2026-12-01",
    "2026/12/01",
    "2026.11.17 08:37:39",
    "0001-01-01",
    "0001-01-01T00:00:00+05:00",
    "9999-12-31T23:00:00-05:00",
]

# Further texts in each accepted shape (zone Europe/Prague), so only a real parser passes.
DATE_TEXT_MORE_ACCEPTS: list[tuple[str, datetime, timedelta]] = [
    ("2025-03-04", _utc(2025, 3, 3, 23), WINTER),
    ("2026-07-01", _utc(2026, 6, 30, 22), SUMMER),
    ("2000-02-29", _utc(2000, 2, 28, 23), WINTER),
    ("2030-10-09T", _utc(2030, 10, 8, 22), SUMMER),
    ("2030-10-09 23:59:59", _utc(2030, 10, 9, 21, 59, 59), SUMMER),
    ("1999-12-31T00:00:00+14:00", _utc(1999, 12, 30, 10), timedelta(hours=14)),
    ("2026-11-17T08:37:39-03:30", _utc(2026, 11, 17, 12, 7, 39), -timedelta(hours=3, minutes=30)),
    ("2031-05-06t17:45:12.25-07:00", _utc(2031, 5, 7, 0, 45, 12), timedelta(hours=-7)),
    ("2012-08-15 06:05:04z", _utc(2012, 8, 15, 6, 5, 4), timedelta(0)),
    ("2004-01-02T03:04:05.000000001Z", _utc(2004, 1, 2, 3, 4, 5), timedelta(0)),
    ("2019-06-07 13:14:15 -0945", _utc(2019, 6, 7, 22, 59, 15), -timedelta(hours=9, minutes=45)),
    ("2019-06-07 13:14:15 +12:15", _utc(2019, 6, 7, 0, 59, 15), timedelta(hours=12, minutes=15)),
]

DATE_TEXT_MORE_REJECTS: list[str] = [
    "2100-02-29",
    "1900-02-29",
    "2026-11-17T08:60:00Z",
    "2026-11-17 08:60:00",
]

DATE_TEXT_CASES: list[tuple[str, tuple[datetime, timedelta] | None]] = [
    *((text, (instant, offset)) for text, instant, offset in (*DATE_TEXT_ACCEPTS, *DATE_TEXT_MORE_ACCEPTS)),
    *((text, None) for text in (*DATE_TEXT_REJECTS, *DATE_TEXT_MORE_REJECTS)),
]

EST = timedelta(hours=-5)
EDT = timedelta(hours=-4)

# Naive texts read with the zone set to America/New_York; the aware text keeps its own offset.
NEW_YORK_ACCEPTS: list[tuple[str, datetime, timedelta]] = [
    ("2026-11-17 08:37:39", _utc(2026, 11, 17, 13, 37, 39), EST),
    ("2026-07-01 08:00:00", _utc(2026, 7, 1, 12), EDT),
    ("2026-12-01", _utc(2026, 12, 1, 5), EST),
    ("2026-12-01T", _utc(2026, 12, 1, 5), EST),
    ("2026-07-01", _utc(2026, 7, 1, 4), EDT),
    ("2026-11-17T08:37:39+05:30", _utc(2026, 11, 17, 3, 7, 39), IST),
]

BACK_MATTER_NOTE = (
    "---\ntitle: x\n---\n\n## Body\n\nText.\n\n---\n"
    "- seen:: 2026-11-17 08:37:39\n- day:: 2026-11-17\n- stamp:: 2026-11-17T08:37:39Z\n- due:: 2026-12-01T\n"
)
BACK_MATTER_LINES = [
    "- seen:: 2026-11-17 08:37:39",
    "- day:: 2026-11-17",
    "- stamp:: 2026-11-17T08:37:39Z",
    "- due:: 2026-12-01T",
]


def _assert_date_type(text: str, value: object) -> None:
    """Date-only text (``YYYY-MM-DD`` or ``YYYY-MM-DDT``) is a CalendarDate; any other text is a plain datetime."""
    if len(text.rstrip("T")) == len("YYYY-MM-DD"):
        assert isinstance(value, CalendarDate)
    else:
        assert type(value) is datetime


class TestDateTextRule:
    @pytest.mark.parametrize("quote", ['"', ""], ids=["quoted", "unquoted"])
    @pytest.mark.parametrize(("text", "expected"), DATE_TEXT_CASES, ids=[text for text, _ in DATE_TEXT_CASES])
    def test_date_text_forms_match_rust(
        self, text: str, expected: tuple[datetime, timedelta] | None, quote: str
    ) -> None:
        scalar = f"{quote}{text}{quote}"
        metadata = _front_matter(
            f"title: Dates\nwhen: {scalar}\nlog:\n  - {scalar}\nmeta:\n  inner:\n    at: {scalar}\ncount: 7"
        )

        assert metadata["title"] == "Dates"
        assert metadata["count"] == 7
        assert len(metadata["log"]) == 1
        for value in (metadata["when"], metadata["log"][0], metadata["meta"]["inner"]["at"]):
            if expected is None:
                assert isinstance(value, str)
                assert value == text
                continue
            instant, offset = expected
            assert _utc_instant(value) == instant
            assert value.utcoffset() == offset
            assert value.microsecond == 0
            _assert_date_type(text, value)

    @pytest.mark.parametrize("quote", ['"', ""], ids=["quoted", "unquoted"])
    @pytest.mark.parametrize(("text", "instant", "offset"), NEW_YORK_ACCEPTS, ids=[t for t, _, _ in NEW_YORK_ACCEPTS])
    def test_date_text_follows_the_configured_zone(
        self, text: str, instant: datetime, offset: timedelta, quote: str
    ) -> None:
        set_naive_timezone("America/New_York")
        value = _front_matter(f"when: {quote}{text}{quote}")["when"]

        assert _utc_instant(value) == instant
        assert value.utcoffset() == offset
        _assert_date_type(text, value)

    def test_back_matter_values_keep_their_text(self) -> None:
        parsed = MarkdownZettelFileParser.parse(BACK_MATTER_NOTE)

        assert parsed.reference == {
            "seen": "2026-11-17 08:37:39",
            "day": "2026-11-17",
            "stamp": "2026-11-17T08:37:39Z",
            "due": "2026-12-01T",
        }
        assert all(isinstance(value, str) for value in parsed.reference.values())
        written = format_reference(parsed.reference).splitlines()
        assert [line for line in written if line in BACK_MATTER_LINES] == BACK_MATTER_LINES

    @pytest.mark.parametrize(("text", "expected"), DATE_TEXT_CASES, ids=[text for text, _ in DATE_TEXT_CASES])
    def test_explicit_timestamp_tag_follows_the_date_text_rule(
        self, text: str, expected: tuple[datetime, timedelta] | None
    ) -> None:
        value = _front_matter(f"when: !!timestamp {text}")["when"]

        if expected is None:
            assert isinstance(value, str)
            assert value == text
            return
        instant, offset = expected
        assert _utc_instant(value) == instant
        assert value.utcoffset() == offset
