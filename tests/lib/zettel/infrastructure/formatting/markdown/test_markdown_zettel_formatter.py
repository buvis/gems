from __future__ import annotations

import os
import time
from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData
from buvis.pybase.zettel.infrastructure.formatting.markdown_zettel_formatter import (
    MarkdownZettelFormatter,
)
from buvis.pybase.zettel.infrastructure.persistence.file_parsers.parsers.markdown.markdown import (
    MarkdownZettelFileParser,
)
from buvis.pybase.zettel.naive_timezone import calendar_date, set_naive_timezone


@pytest.fixture
def vault_timezone() -> Iterator[None]:
    """Run with the host zone set to Europe/Prague, so host and configured zone agree."""
    if not hasattr(time, "tzset"):
        pytest.skip("Controlled system timezone requires time.tzset")
    original = os.environ.get("TZ")
    os.environ["TZ"] = "Europe/Prague"
    time.tzset()
    try:
        yield
    finally:
        if original is None:
            del os.environ["TZ"]
        else:
            os.environ["TZ"] = original
        time.tzset()


class TestFormat:
    def test_stale_core_cannot_skip_backmatter_validation(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from buvis.pybase.zettel.infrastructure.formatting.markdown_zettel_formatter import markdown_zettel_formatter

        monkeypatch.setattr(markdown_zettel_formatter, "_HAS_RUST", True, raising=False)
        monkeypatch.setattr(markdown_zettel_formatter, "_core", object(), raising=False)

        ordinary = ZettelData(sections=[("# Body", "text --- text")])
        assert "text --- text" in MarkdownZettelFormatter.format(ordinary)
        with pytest.raises(ValueError, match="Rebuild"):
            MarkdownZettelFormatter.format(ZettelData(reference={"source": "link"}))

    def test_round_trip_preserves_nested_yaml_aliases(self) -> None:
        original = """---
title: Aliases
first:
  primary: &first [one, two]
  secondary: *first
second:
  primary: &second [three, four]
  secondary: *second
---

# Aliases
"""
        data = MarkdownZettelFileParser.parse(original)

        formatted = MarkdownZettelFormatter.format(data)
        reparsed = MarkdownZettelFileParser.parse(formatted)

        assert reparsed.metadata == data.metadata
        assert MarkdownZettelFormatter.format(reparsed) == formatted

    def test_round_trip_preserves_data(self):
        data = ZettelData(
            metadata={
                "id": 20240101120000,
                "title": "Round trip test",
                "date": datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc),
                "type": "note",
                "tags": ["alpha", "beta"],
                "publish": False,
                "processed": False,
            },
            sections=[("## Content", "Some body text.")],
            reference={"parent": "[[20231231]]"},
        )

        formatted = MarkdownZettelFormatter.format(data)
        parsed = MarkdownZettelFileParser.parse(formatted)

        assert parsed.metadata["id"] == 20240101120000
        assert parsed.metadata["title"] == "Round trip test"
        assert parsed.metadata["type"] == "note"
        assert parsed.metadata["tags"] == ["alpha", "beta"]
        assert parsed.metadata["publish"] is False
        assert parsed.metadata["processed"] is False
        assert parsed.reference["parent"] == "[[20231231]]"

    def test_empty_sections(self):
        data = ZettelData(
            metadata={"title": "No content"},
            sections=[],
            reference={},
        )

        formatted = MarkdownZettelFormatter.format(data)

        assert "---" in formatted
        assert "title: No content" in formatted

    def test_empty_metadata(self):
        data = ZettelData(
            metadata={},
            sections=[("## Heading", "Body")],
            reference={},
        )

        formatted = MarkdownZettelFormatter.format(data)

        assert "---\n{}\n---" in formatted
        assert "## Heading" in formatted

    def test_empty_reference(self):
        data = ZettelData(
            metadata={"title": "No refs"},
            sections=[("## Content", "Text")],
            reference={},
        )

        formatted = MarkdownZettelFormatter.format(data)
        assert formatted.endswith("Text\n")
        assert formatted.count("---") == 2

    def test_sections_ordering_preserved(self):
        data = ZettelData(
            metadata={"title": "Multi section"},
            sections=[
                ("## First", "First body"),
                ("## Second", "Second body"),
                ("## Third", "Third body"),
            ],
            reference={},
        )

        formatted = MarkdownZettelFormatter.format(data)
        first_pos = formatted.index("## First")
        second_pos = formatted.index("## Second")
        third_pos = formatted.index("## Third")
        assert first_pos < second_pos < third_pos

    def test_reference_keys_preserved(self):
        data = ZettelData(
            metadata={"title": "With refs"},
            sections=[],
            reference={
                "parent": "[[123]]",
                "source": "https://example.com",
                "empty_key": "",
            },
        )

        formatted = MarkdownZettelFormatter.format(data)

        assert "- parent:: [[123]]" in formatted
        assert "- source:: https://example.com" in formatted
        assert "- empty_key::" in formatted

    def test_metadata_key_ordering(self):
        data = ZettelData(
            metadata={
                "custom_field": "extra",
                "title": "Ordered",
                "id": 1,
                "type": "note",
                "tags": [],
                "publish": True,
                "processed": True,
                "date": datetime(2024, 6, 15, 10, 0, 0, tzinfo=timezone.utc),
            },
            sections=[],
            reference={},
        )

        formatted = MarkdownZettelFormatter.format(data)

        # TOP_KEYS should appear before custom_field
        id_pos = formatted.index("id:")
        title_pos = formatted.index("title:")
        custom_pos = formatted.index("custom_field:")
        assert id_pos < title_pos < custom_pos

    def test_multiple_references_round_trip(self):
        data = ZettelData(
            metadata={"title": "Multi ref"},
            sections=[("## Notes", "Content")],
            reference={
                "parent": "[[100]]",
                "related": "[[200]]",
            },
        )

        formatted = MarkdownZettelFormatter.format(data)
        parsed = MarkdownZettelFileParser.parse(formatted)

        assert parsed.reference["parent"] == "[[100]]"
        assert parsed.reference["related"] == "[[200]]"

    def test_reference_list_preserves_falsy_non_empty_values(self) -> None:
        data = ZettelData(
            metadata={"title": "Falsy values"},
            sections=[],
            reference={"flag": [0, False, "A"]},
        )

        formatted = MarkdownZettelFormatter.format(data)

        assert "- flag:: 0\n" in formatted
        assert "- flag:: False\n" in formatted
        assert "- flag:: A" in formatted
        assert "- flag::\n" not in formatted

        parsed = MarkdownZettelFileParser.parse(formatted)

        assert parsed.reference["flag"] == [0, False, "A"]

    def test_reference_lone_value_preserves_falsy_non_empty_values(self) -> None:
        data = ZettelData(
            metadata={"title": "Lone falsy values"},
            sections=[],
            reference={"count": 0, "flag": False, "ratio": 0.0, "empty": None},
        )

        formatted = MarkdownZettelFormatter.format(data)

        assert "- count:: 0\n" in formatted
        assert "- flag:: False\n" in formatted
        assert "- ratio:: 0.0\n" in formatted
        assert formatted.rstrip("\n").endswith("- empty::")

        parsed = MarkdownZettelFileParser.parse(formatted)

        assert parsed.reference["count"] == 0
        assert parsed.reference["count"] is not False
        assert parsed.reference["flag"] is False
        assert isinstance(parsed.reference["ratio"], float)
        assert parsed.reference["ratio"] == 0.0

    def test_reference_empty_list_still_writes_empty_slot(self) -> None:
        data = ZettelData(
            metadata={"title": "Empty list"},
            sections=[],
            reference={"related": []},
        )

        formatted = MarkdownZettelFormatter.format(data)

        assert "- related::\n" in formatted
        assert "[]" not in formatted

    def test_repeated_reference_key_round_trips_as_lines(self) -> None:
        note = "---\ntitle: P\n---\n\n# P\n\n---\n\n- us:: A\n- us:: B\n- psd::\n"
        parsed = MarkdownZettelFileParser.parse(note)

        formatted = MarkdownZettelFormatter.format(parsed)

        assert parsed.reference["us"] == ["A", "B"]
        assert "\n---\n\n- us:: A\n- us:: B\n- psd::" in formatted
        assert "['A', 'B']" not in formatted
        reparsed = MarkdownZettelFileParser.parse(formatted)
        assert reparsed.reference["us"] == ["A", "B"]
        assert MarkdownZettelFormatter.format(reparsed) == formatted

    @pytest.mark.parametrize(
        ("lines", "expected_reference"),
        [
            pytest.param(["- source:: X", "- source:: Y"], {"source": ["X", "Y"]}, id="another-key"),
            pytest.param(
                ["- us:: A", "- us:: B", "- us:: C", "- web:: W"],
                {"us": ["A", "B", "C"], "web": "W"},
                id="three-items-then-single",
            ),
            pytest.param(["- us:: B", "- us:: A"], {"us": ["B", "A"]}, id="reverse-order"),
            pytest.param(["- us:: A", "- us:: A"], {"us": ["A", "A"]}, id="duplicate-values"),
            pytest.param(
                ["- web:: W", "- us:: A", "- us:: B", "- src:: S"],
                {"web": "W", "us": ["A", "B"], "src": "S"},
                id="plain-key-first",
            ),
            pytest.param(
                ["- n:: 2", "- n:: 1", "- q:: it's", '- q:: say "hi"', "- s:: a', 'b", "- s:: c"],
                {"n": [2, 1], "q": ["it's", 'say "hi"'], "s": ["a', 'b", "c"]},
                id="numbers-and-quotes",
            ),
            pytest.param(["- web:: W", "- src:: S"], {"web": "W", "src": "S"}, id="no-repeated-key"),
        ],
    )
    def test_repeated_reference_keys_are_written_back_one_line_per_item_in_order(
        self, lines: list[str], expected_reference: dict[str, object]
    ) -> None:
        note = "---\ntitle: P\n---\n\n# P\n\n---\n\n" + "\n".join(lines) + "\n"
        parsed = MarkdownZettelFileParser.parse(note)
        assert parsed.reference == expected_reference
        assert list(parsed.reference) == list(expected_reference)

        formatted = MarkdownZettelFormatter.format(parsed)

        assert formatted.endswith("\n---\n\n" + "\n".join(lines) + "\n")
        reparsed = MarkdownZettelFileParser.parse(formatted)
        assert reparsed.reference == expected_reference
        assert MarkdownZettelFormatter.format(reparsed) == formatted

    @pytest.mark.parametrize(
        ("reference", "lines"),
        [
            pytest.param({"us": []}, ["- us::"], id="empty-list"),
            pytest.param({"us": ["A", None]}, ["- us:: A", "- us::"], id="none-item"),
            pytest.param({"us": ["", "B"]}, ["- us::", "- us:: B"], id="empty-string-item"),
            pytest.param({"one": ["solo"]}, ["- one:: solo"], id="one-item-list"),
            pytest.param({"n": [3, 1, 2], "m": 7}, ["- n:: 3", "- n:: 1", "- n:: 2", "- m:: 7"], id="integer-items"),
            pytest.param({"plain": None, "num": 7}, ["- plain::", "- num:: 7"], id="non-list-values"),
        ],
    )
    def test_list_reference_values_write_every_item_and_empty_items_as_bare_key(
        self, reference: dict[str, object], lines: list[str]
    ) -> None:
        formatted = MarkdownZettelFormatter.format(
            ZettelData(metadata={"title": "P"}, sections=[], reference=reference)
        )

        assert formatted.endswith("\n---\n\n" + "\n".join(lines) + "\n")


VAULT_STYLE_NOTE = """---
id: 20260105093012
title: Sourdough starter care
date: 2026-01-05T09:30:12+01:00
tags: [cooking, bread, lang/rust]
type: note
publish: false
processed: false
summary: Feed it daily
---

# Sourdough starter care

Body in Markdown.

---

- web:: [Starter basics](https://example.com/starter)
"""


class TestVaultTagShape:
    def test_writes_tags_as_flow_list_before_type(self) -> None:
        data = ZettelData(
            metadata={
                "id": 1,
                "title": "Probe",
                "date": datetime(2024, 6, 15, 10, 0, 0, tzinfo=timezone.utc),
                "type": "note",
                "tags": ["zebra", "alpha"],
                "publish": False,
                "processed": False,
            },
            sections=[("# Probe", "")],
        )
        lines = MarkdownZettelFormatter.format(data).splitlines()
        assert "tags: [zebra, alpha]" in lines
        assert lines.index("tags: [zebra, alpha]") < lines.index("type: note")

    def test_writes_no_tags_as_empty_flow_list(self) -> None:
        data = ZettelData(metadata={"title": "Probe", "tags": []}, sections=[("# Probe", "")])
        assert "tags: []" in MarkdownZettelFormatter.format(data).splitlines()

    def test_keeps_a_long_tag_list_on_one_line(self) -> None:
        tags = [f"area/long-tag-name-{n}" for n in range(12)]
        data = ZettelData(metadata={"title": "Probe", "tags": tags}, sections=[("# Probe", "")])
        assert f"tags: [{', '.join(tags)}]" in MarkdownZettelFormatter.format(data).splitlines()

    @pytest.mark.usefixtures("vault_timezone")
    def test_vault_style_note_round_trips_unchanged(self) -> None:
        assert MarkdownZettelFormatter.format(MarkdownZettelFileParser.parse(VAULT_STYLE_NOTE)) == VAULT_STYLE_NOTE


MEETING_NOTE = """---
id: 20260512090000
title: 2026-05-12 | Weekly sync meeting minutes
date: 2026-05-12T09:00:00+02:00
tags: []
type: meeting-minutes
publish: false
processed: false
location: teams
start: 09:00
end: '10:00'
organizer: Ada Lovelace
attendees:
- Ada Lovelace
summary: ''
---

# 2026-05-12 | Weekly sync meeting minutes

## Log

- agreed on the plan
"""


class TestKeyOrder:
    def test_keeps_keys_after_processed_in_written_order(self) -> None:
        data = ZettelData(
            metadata={"title": "Probe", "processed": False, "location": "teams", "end": "x", "attendees": []},
            sections=[("# Probe", "")],
        )
        lines = MarkdownZettelFormatter.format(data).splitlines()
        after_processed = lines[lines.index("processed: false") + 1 :]
        assert [line.split(":")[0] for line in after_processed[:3]] == ["location", "end", "attendees"]

    @pytest.mark.usefixtures("vault_timezone")
    def test_meeting_note_round_trips_unchanged(self) -> None:
        assert MarkdownZettelFormatter.format(MarkdownZettelFileParser.parse(MEETING_NOTE)) == MEETING_NOTE


class TestStableBodyFormatting:
    def test_empty_backmatter_round_trip_is_stable(self) -> None:
        data = ZettelData(metadata={"title": "Probe"}, sections=[("# Probe", "Text")])
        formatted = MarkdownZettelFormatter.format(data)
        assert formatted.endswith("Text\n")
        assert formatted.count("---") == 2
        assert MarkdownZettelFormatter.format(MarkdownZettelFileParser.parse(formatted)) == formatted

    def test_explicit_breaks_and_fenced_code_are_preserved(self) -> None:
        body = 'Line  \nNext\n\n```json\n{\n  "value": 1\n}\n```'
        data = ZettelData(metadata={"title": "Probe"}, sections=[("# Probe", body)])
        formatted = MarkdownZettelFormatter.format(data)
        assert f"# Probe\n\n{body}\n" in formatted
        assert MarkdownZettelFormatter.format(MarkdownZettelFileParser.parse(formatted)) == formatted


@pytest.fixture
def utc_host() -> Iterator[None]:
    """Run with the host zone set to UTC, so host-local output differs from the naive zone."""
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


NAIVE_NOTE = """---
title: Naive note
date: 2026-11-17 08:37:39
---

# Naive note

Body.
"""


def _date_line(formatted: str) -> str:
    return next(line for line in formatted.splitlines() if line.startswith("date: "))


def _format_date(value: datetime) -> str:
    data = ZettelData(metadata={"title": "Probe", "date": value}, sections=[("# Probe", "")])
    return _date_line(MarkdownZettelFormatter.format(data))


class TestNaiveDateOffset:
    @pytest.mark.usefixtures("utc_host")
    def test_naive_date_round_trips_with_offset(self) -> None:
        data = MarkdownZettelFileParser.parse(NAIVE_NOTE)
        data.metadata["title"] = "Edited title"

        formatted = MarkdownZettelFormatter.format(data)
        reparsed = MarkdownZettelFileParser.parse(formatted)

        assert _date_line(formatted) == "date: 2026-11-17T08:37:39+01:00"
        assert reparsed.metadata["title"] == "Edited title"
        assert reparsed.metadata["date"] == datetime(2026, 11, 17, 7, 37, 39, tzinfo=timezone.utc)
        assert reparsed.metadata["date"].utcoffset() == timedelta(hours=1)

        assert _format_date(datetime(2026, 7, 1, 8, 0, 0, 123456)) == "date: 2026-07-01T08:00:00+02:00"
        assert _format_date(datetime(2026, 7, 1, 8, 0, 0, 999999)) == "date: 2026-07-01T08:00:00+02:00"
        assert _format_date(datetime(2026, 11, 17, 8, 37, 39)) == "date: 2026-11-17T08:37:39+01:00"
        other_key = MarkdownZettelFormatter.format(
            ZettelData(metadata={"title": "Probe", "modified": datetime(2026, 11, 17, 8, 37, 39)}, sections=[])
        )
        assert "modified: 2026-11-17T08:37:39+01:00" in other_key.splitlines()
        assert _format_date(datetime(2026, 11, 17, 8, 37, 39, tzinfo=timezone(timedelta(hours=5, minutes=30)))) == (
            "date: 2026-11-17T04:07:39+01:00"
        )

        lmt = MarkdownZettelFormatter.format(
            ZettelData(metadata={"title": "Old", "date": datetime(1880, 1, 1, 12, 0, 0)}, sections=[("# Old", "")])
        )
        assert _date_line(lmt) == "date: 1880-01-01T11:02:16+00:00"
        lmt_date = MarkdownZettelFileParser.parse(lmt).metadata["date"]
        assert isinstance(lmt_date, datetime)
        assert lmt_date == datetime(1880, 1, 1, 11, 2, 16, tzinfo=timezone.utc)

    @pytest.mark.usefixtures("utc_host")
    def test_naive_date_uses_configured_zone_when_formatting(self) -> None:
        set_naive_timezone("America/Chicago")

        assert _format_date(datetime(2026, 11, 17, 8, 37, 39)) == "date: 2026-11-17T08:37:39-06:00"
        assert _format_date(datetime(2026, 7, 1, 8, 0, 0)) == "date: 2026-07-01T08:00:00-05:00"

    @pytest.mark.usefixtures("utc_host")
    def test_save_writes_calendar_date_of_configured_zone(self) -> None:
        late = datetime(2026, 12, 1, 23, 30, tzinfo=timezone.utc)

        assert _format_date(late) == "date: 2026-12-02T00:30:00+01:00"
        assert _format_date(datetime(2026, 7, 1, 22, 30, tzinfo=timezone.utc)) == "date: 2026-07-02T00:30:00+02:00"

        set_naive_timezone("America/Chicago")
        assert _format_date(late) == "date: 2026-12-01T17:30:00-06:00"

    @pytest.mark.usefixtures("vault_timezone")
    def test_lmt_offset_with_seconds_is_written_as_utc(self) -> None:
        formatted = MarkdownZettelFormatter.format(
            ZettelData(metadata={"title": "Old", "date": datetime(1880, 1, 1, 12, 0, 0)}, sections=[("# Old", "")])
        )

        assert _date_line(formatted) == "date: 1880-01-01T11:02:16+00:00"
        reparsed = MarkdownZettelFileParser.parse(formatted).metadata["date"]
        assert isinstance(reparsed, datetime)
        assert reparsed == datetime(1880, 1, 1, 11, 2, 16, tzinfo=timezone.utc)
        assert _format_date(datetime(2026, 11, 17, 8, 37, 39)) == "date: 2026-11-17T08:37:39+01:00"
        assert _format_date(datetime(2026, 7, 1, 8, 0, 0)) == "date: 2026-07-01T08:00:00+02:00"

        set_naive_timezone("America/Chicago")
        assert _format_date(datetime(2026, 11, 17, 8, 37, 39)) == "date: 2026-11-17T08:37:39-06:00"
        assert _format_date(datetime(2026, 7, 1, 8, 0, 0)) == "date: 2026-07-01T08:00:00-05:00"

    @pytest.mark.usefixtures("vault_timezone")
    def test_date_only_value_stays_date_only_on_save(self) -> None:
        note = "---\ntitle: Due note\ndate: 2026-11-17 08:37:39\ndue: 2026-12-01\n---\n\n# Due note\n"

        lines = MarkdownZettelFormatter.format(MarkdownZettelFileParser.parse(note)).splitlines()

        assert "due: 2026-12-01" in lines
        assert "date: 2026-11-17T08:37:39+01:00" in lines
        prague = ZoneInfo("Europe/Prague")
        assert _format_date(datetime(2026, 12, 1, tzinfo=prague)) == "date: 2026-12-01T00:00:00+01:00"
        assert _format_date(datetime(2026, 12, 1, 0, 0, 1, tzinfo=prague)) == "date: 2026-12-01T00:00:01+01:00"
        assert _format_date(calendar_date(date(2026, 12, 1)).replace(hour=10)) == "date: 2026-12-01T10:00:00+01:00"
        assert _format_date(calendar_date(date(2026, 12, 1))) == "date: 2026-12-01"
        assert _format_date(calendar_date(date(2027, 7, 15))) == "date: 2027-07-15"

        set_naive_timezone("America/Chicago")
        assert _format_date(calendar_date(date(2026, 12, 1))) == "date: 2026-12-01"
        assert _format_date(calendar_date(date(2027, 7, 15))) == "date: 2027-07-15"

    @pytest.mark.usefixtures("vault_timezone")
    def test_calendar_date_off_local_midnight_is_saved_with_offset(self) -> None:
        day = calendar_date(date(2026, 12, 1))

        assert _format_date(day.replace(minute=30)) == "date: 2026-12-01T00:30:00+01:00"
        assert _format_date(day.replace(second=5)) == "date: 2026-12-01T00:00:05+01:00"
        assert _format_date(day.replace(microsecond=500000)) == "date: 2026-12-01T00:00:00+01:00"

        set_naive_timezone("America/Chicago")
        assert _format_date(day.replace(hour=10)) == "date: 2026-12-01T03:00:00-06:00"

    @pytest.mark.usefixtures("vault_timezone")
    def test_calendar_date_read_in_another_zone_keeps_its_instant(self) -> None:
        set_naive_timezone("Pacific/Honolulu")
        day = calendar_date(date(2026, 12, 1))

        set_naive_timezone("Asia/Tokyo")
        assert _format_date(day) == "date: 2026-12-01T19:00:00+09:00"
        set_naive_timezone("Europe/Prague")
        assert _format_date(day) == "date: 2026-12-01T11:00:00+01:00"

    @pytest.mark.usefixtures("vault_timezone")
    def test_calendar_date_on_a_day_without_midnight_is_saved_as_a_date(self) -> None:
        set_naive_timezone("America/Havana")
        havana = ZoneInfo("America/Havana")
        day = calendar_date(date(2026, 3, 8))
        start = day.astimezone(timezone.utc).astimezone(havana)
        assert (start.hour, start.utcoffset()) == (1, timedelta(hours=-4))

        note = "---\ntitle: Gap\ndue: 2026-03-08\n---\n\n# Gap\n"
        saved = MarkdownZettelFormatter.format(MarkdownZettelFileParser.parse(note)).splitlines()
        assert "due: 2026-03-08" in saved
        assert "due: 2026-03-08T01:00:00-04:00" not in saved

        assert _format_date(day) == "date: 2026-03-08"
        assert _format_date(day.astimezone(timezone.utc)) == "date: 2026-03-08"
        assert _format_date(calendar_date(date(2026, 3, 9))) == "date: 2026-03-09"

        assert _format_date(datetime(2026, 3, 8, 1, 0, tzinfo=havana)) == "date: 2026-03-08T01:00:00-04:00"
        assert _format_date(day.replace(hour=10)) == "date: 2026-03-08T10:00:00-04:00"
        assert _format_date(day.replace(minute=30)) == "date: 2026-03-08T01:30:00-04:00"

    @pytest.mark.usefixtures("vault_timezone")
    def test_calendar_date_on_a_second_day_without_midnight_is_saved_as_a_date(self) -> None:
        set_naive_timezone("America/Santiago")
        santiago = ZoneInfo("America/Santiago")
        day = calendar_date(date(2026, 9, 6))
        start = day.astimezone(timezone.utc).astimezone(santiago)
        assert (start.hour, start.utcoffset()) == (1, timedelta(hours=-3))

        assert _format_date(day) == "date: 2026-09-06"
        assert _format_date(day.astimezone(timezone.utc)) == "date: 2026-09-06"
        assert _format_date(calendar_date(date(2026, 9, 7))) == "date: 2026-09-07"

        assert _format_date(datetime(2026, 9, 6, 1, 0, tzinfo=santiago)) == "date: 2026-09-06T01:00:00-03:00"
        assert _format_date(day.replace(hour=10)) == "date: 2026-09-06T10:00:00-03:00"

    @pytest.mark.usefixtures("vault_timezone")
    def test_plain_midnight_is_saved_with_offset(self) -> None:
        assert _format_date(datetime(2026, 12, 1)) == "date: 2026-12-01T00:00:00+01:00"
        assert _format_date(datetime(2027, 7, 15)) == "date: 2027-07-15T00:00:00+02:00"
        assert _format_date(datetime(2026, 12, 1, tzinfo=timezone.utc)) == "date: 2026-12-01T01:00:00+01:00"
        tokyo = ZoneInfo("Asia/Tokyo")
        assert _format_date(datetime(2026, 12, 1, tzinfo=tokyo)) == "date: 2026-11-30T16:00:00+01:00"

    @pytest.mark.usefixtures("vault_timezone")
    def test_only_date_only_text_is_saved_as_a_date(self) -> None:
        note = (
            "---\ntitle: Origin note\ndue: 2026-12-01\nstart: 2026-12-01T00:00:00+01:00\n"
            "at: 2026-12-01 00:00:00\nreview: 2026-12-02\ndeadline: 2027-03-04\n---\n\n# Origin note\n"
        )

        saved = MarkdownZettelFormatter.format(MarkdownZettelFileParser.parse(note))
        lines = saved.splitlines()

        assert "due: 2026-12-01" in lines
        assert "review: 2026-12-02" in lines
        assert "deadline: 2027-03-04" in lines
        assert "start: 2026-12-01T00:00:00+01:00" in lines
        assert "at: 2026-12-01T00:00:00+01:00" in lines
        assert "start: 2026-12-01" not in lines
        assert "at: 2026-12-01" not in lines

        set_naive_timezone("America/Chicago")
        reparsed = MarkdownZettelFileParser.parse(saved)
        assert reparsed.metadata["start"] == datetime(2026, 11, 30, 23, 0, tzinfo=timezone.utc)
        assert reparsed.metadata["at"] == datetime(2026, 11, 30, 23, 0, tzinfo=timezone.utc)
        assert reparsed.metadata["due"] == datetime(2026, 12, 1, 6, 0, tzinfo=timezone.utc)
        resaved = MarkdownZettelFormatter.format(reparsed).splitlines()
        assert "due: 2026-12-01" in resaved
        assert "review: 2026-12-02" in resaved
        assert "deadline: 2027-03-04" in resaved
        assert "start: 2026-11-30T17:00:00-06:00" in resaved
        assert "at: 2026-11-30T17:00:00-06:00" in resaved

    @pytest.mark.usefixtures("vault_timezone")
    def test_naive_datetimes_nested_in_lists_and_mappings_are_saved_with_offset(self) -> None:
        metadata = {
            "title": "Nested",
            "events": [datetime(2026, 11, 17, 8, 37, 39), {"at": datetime(2026, 7, 1, 8, 0, 0), "label": "x"}],
            "deep": {"outer": [{"inner": [datetime(2026, 11, 18, 9, 15, 0)]}]},
        }

        formatted = MarkdownZettelFormatter.format(ZettelData(metadata=metadata, sections=[("# Nested", "")]))

        assert "2026-11-17T08:37:39+01:00" in formatted
        assert "2026-07-01T08:00:00+02:00" in formatted
        assert "2026-11-18T09:15:00+01:00" in formatted
        assert "2026-11-17 08:37:39\n" not in formatted
        assert "2026-07-01 08:00:00\n" not in formatted
        assert "2026-11-18 09:15:00\n" not in formatted

        for zone in ("Europe/Prague", "America/Chicago", "Asia/Tokyo"):
            set_naive_timezone(zone)
            reparsed = MarkdownZettelFileParser.parse(formatted).metadata
            first, second = reparsed["events"]
            prague = ZoneInfo("Europe/Prague")
            assert first == datetime(2026, 11, 17, 8, 37, 39, tzinfo=prague)
            assert second["at"] == datetime(2026, 7, 1, 8, 0, 0, tzinfo=prague)
            assert second["label"] == "x"
            assert reparsed["deep"]["outer"][0]["inner"][0] == datetime(2026, 11, 18, 9, 15, 0, tzinfo=prague)

    @pytest.mark.usefixtures("vault_timezone")
    def test_nested_naive_datetime_is_read_in_the_configured_zone(self) -> None:
        set_naive_timezone("America/Chicago")
        metadata = {"title": "Nested", "events": [datetime(2026, 11, 17, 8, 37, 39)]}

        formatted = MarkdownZettelFormatter.format(ZettelData(metadata=metadata, sections=[]))

        assert "2026-11-17T08:37:39-06:00" in formatted
        set_naive_timezone("Asia/Tokyo")
        reparsed = MarkdownZettelFileParser.parse(formatted).metadata["events"][0]
        assert reparsed == datetime(2026, 11, 17, 8, 37, 39, tzinfo=ZoneInfo("America/Chicago"))

    @pytest.mark.usefixtures("vault_timezone")
    def test_nested_values_are_saved_by_origin(self) -> None:
        metadata = {
            "title": "Nested",
            "days": [
                datetime(2026, 12, 1),
                {"due": datetime(2026, 12, 2)},
                datetime(2026, 12, 3, 0, 0, 1),
                calendar_date(date(2026, 12, 4)),
                {"due": calendar_date(date(2026, 12, 5))},
                calendar_date(date(2027, 7, 15)),
            ],
        }

        formatted = MarkdownZettelFormatter.format(ZettelData(metadata=metadata, sections=[]))

        assert "2026-12-01T00:00:00+01:00" in formatted
        assert "due: 2026-12-02T00:00:00+01:00\n" in formatted
        assert "2026-12-03T00:00:01+01:00" in formatted
        assert "- 2026-12-04\n" in formatted
        assert "due: 2026-12-05\n" in formatted
        assert "- 2027-07-15\n" in formatted
        assert "- 2026-12-01\n" not in formatted
        assert "due: 2026-12-02\n" not in formatted
        assert "2026-12-04T" not in formatted
        reparsed = MarkdownZettelFileParser.parse(formatted).metadata["days"]
        prague = ZoneInfo("Europe/Prague")
        assert reparsed[0] == datetime(2026, 12, 1, tzinfo=prague)
        assert reparsed[1]["due"] == datetime(2026, 12, 2, tzinfo=prague)
        assert reparsed[2] == datetime(2026, 12, 3, 0, 0, 1, tzinfo=prague)
        assert reparsed[3] == datetime(2026, 12, 4, tzinfo=prague)
        assert reparsed[4]["due"] == datetime(2026, 12, 5, tzinfo=prague)
        assert reparsed[5] == datetime(2027, 7, 15, tzinfo=prague)

    @pytest.mark.usefixtures("vault_timezone")
    def test_nested_aware_datetimes_keep_their_instant(self) -> None:
        ist = timezone(timedelta(hours=5, minutes=30))
        metadata = {
            "title": "Nested",
            "events": [
                datetime(2026, 11, 17, 8, 37, 39, tzinfo=ist),
                {"at": datetime(2026, 7, 1, 8, 0, tzinfo=timezone.utc)},
            ],
        }

        formatted = MarkdownZettelFormatter.format(ZettelData(metadata=metadata, sections=[]))

        set_naive_timezone("Asia/Tokyo")
        events = MarkdownZettelFileParser.parse(formatted).metadata["events"]
        assert events[0] == datetime(2026, 11, 17, 3, 7, 39, tzinfo=timezone.utc)
        assert events[1]["at"] == datetime(2026, 7, 1, 8, 0, tzinfo=timezone.utc)

    @pytest.mark.usefixtures("vault_timezone")
    def test_naive_datetime_shared_by_several_places_round_trips_in_each(self) -> None:
        shared = datetime(2026, 11, 17, 8, 37, 39)
        shared_list = [datetime(2026, 7, 1, 8, 0, 0)]
        metadata = {
            "title": "Shared",
            "date": shared,
            "events": [shared, {"again": shared}],
            "first": shared_list,
            "second": {"same": shared_list},
        }

        formatted = MarkdownZettelFormatter.format(ZettelData(metadata=metadata, sections=[]))

        set_naive_timezone("America/Chicago")
        reparsed = MarkdownZettelFileParser.parse(formatted).metadata
        prague = ZoneInfo("Europe/Prague")
        expected = datetime(2026, 11, 17, 8, 37, 39, tzinfo=prague)
        assert reparsed["date"] == expected
        assert reparsed["events"][0] == expected
        assert reparsed["events"][1]["again"] == expected
        assert reparsed["first"] == [datetime(2026, 7, 1, 8, 0, 0, tzinfo=prague)]
        assert reparsed["second"]["same"] == reparsed["first"]
        assert "2026-11-17 08:37:39\n" not in formatted
        assert "2026-07-01 08:00:00\n" not in formatted

    @pytest.mark.usefixtures("vault_timezone")
    def test_formatting_nested_datetimes_leaves_the_input_metadata_unchanged(self) -> None:
        naive = datetime(2026, 11, 17, 8, 37, 39)
        events = [naive, {"at": naive}]
        metadata = {"title": "Nested", "events": events}

        MarkdownZettelFormatter.format(ZettelData(metadata=metadata, sections=[]))

        assert metadata["events"] is events
        assert events[0].tzinfo is None
        assert events[1]["at"].tzinfo is None

    @pytest.mark.usefixtures("vault_timezone")
    def test_plain_datetime_on_the_first_day_of_year_one_is_saved_without_error(self) -> None:
        noon = datetime(1, 1, 1, 12, 0, tzinfo=timezone.utc)
        evening = datetime(1, 1, 1, 23, 0, tzinfo=timezone.utc)

        set_naive_timezone("Europe/Prague")
        assert _format_date(noon) == "date: 0001-01-01T12:00:00+00:00"
        assert _format_date(evening) == "date: 0001-01-01T23:00:00+00:00"

        set_naive_timezone("Asia/Tokyo")
        assert _format_date(noon) == "date: 0001-01-01T12:00:00+00:00"
