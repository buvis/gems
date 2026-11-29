from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from buvis.pybase.zettel.infrastructure.persistence.file_parsers.parsers.markdown.back_matter_preprocessor import (
    ZettelParserMarkdownBackMatterPreprocessor,
)
from buvis.pybase.zettel.infrastructure.persistence.file_parsers.parsers.markdown.front_matter_preprocessor import (
    ZettelParserMarkdownFrontMatterPreprocessor,
)
from buvis.pybase.zettel.infrastructure.persistence.file_parsers.parsers.markdown.markdown import (
    MarkdownZettelFileParser,
)
from buvis.pybase.zettel.infrastructure.persistence.file_parsers.zettel_file_parser import ZettelFileParser
from buvis.pybase.zettel.naive_timezone import set_naive_timezone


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

        set_naive_timezone("America/Chicago")
        chicago_unquoted = _front_matter("date: 2026-11-17 08:37:39")["date"]
        chicago_quoted = _front_matter('date: "2026-11-17 08:37:39"')["date"]

        assert _utc_instant(chicago_unquoted) == datetime(2026, 11, 17, 14, 37, 39, tzinfo=timezone.utc)
        assert getattr(chicago_unquoted.tzinfo, "key", None) == "America/Chicago"
        assert _utc_instant(chicago_quoted) == datetime(2026, 11, 17, 14, 37, 39, tzinfo=timezone.utc)

    @pytest.mark.parametrize(
        "raw",
        ["2026-12-01", '"2026-12-01"', "2026-12-01T", "'2026-12-01T'"],
        ids=["unquoted", "quoted", "truncated-iso", "quoted-truncated-iso"],
    )
    def test_naive_date_only_is_midnight_in_zone(self, raw: str) -> None:
        value = _front_matter(f"date: {raw}")["date"]

        assert isinstance(value, datetime)
        assert _utc_instant(value) == datetime(2026, 11, 30, 23, 0, 0, tzinfo=timezone.utc)
        assert value.utcoffset() == timedelta(hours=1)

        set_naive_timezone("America/Chicago")
        chicago = _front_matter(f"date: {raw}")["date"]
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

    def test_naive_dst_gap_uses_offset_before_gap(self) -> None:
        unquoted = _front_matter("date: 2026-03-29 02:30:00")["date"]
        quoted = _front_matter('date: "2026-03-29 02:30:00"')["date"]

        assert _utc_instant(unquoted) == datetime(2026, 3, 29, 1, 30, 0, tzinfo=timezone.utc)
        assert unquoted.utcoffset() == timedelta(hours=1)
        assert _utc_instant(quoted) == datetime(2026, 3, 29, 1, 30, 0, tzinfo=timezone.utc)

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
