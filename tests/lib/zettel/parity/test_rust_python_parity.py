"""Parity tests: parse fixtures with both Python and Rust, compare results."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from buvis.pybase.zettel.application.use_cases.update_zettel_use_case import UpdateZettelUseCase
from buvis.pybase.zettel.domain.entities.zettel.zettel import Zettel
from buvis.pybase.zettel.domain.services.zettel_factory import ZettelFactory
from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData
from buvis.pybase.zettel.infrastructure.formatting.markdown_zettel_formatter.markdown_zettel_formatter import (
    MarkdownZettelFormatter,
)
from buvis.pybase.zettel.infrastructure.persistence.file_parsers.zettel_file_parser import (
    ZettelFileParser,
)
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
    _rust_dict_to_zettel_data as repository_rust_dict_to_zettel_data,
)
from buvis.pybase.zettel.naive_timezone import CalendarDate, set_naive_timezone

try:
    from buvis.pybase.zettel._core import load_all, parse_file

    HAS_RUST = True
except ImportError:
    HAS_RUST = False

FIXTURES_DIR = Path(__file__).parent / "fixtures"

pytestmark = pytest.mark.skipif(not HAS_RUST, reason="Rust _core not available")


@pytest.fixture
def chicago_local_zone(monkeypatch: pytest.MonkeyPatch):
    """Force a non-UTC local zone for Python and Rust, then restore the old one."""
    if not hasattr(time, "tzset"):
        pytest.skip("time.tzset is not available on this platform")
    monkeypatch.setenv("TZ", "America/Chicago")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


@pytest.fixture
def utc_host_zone(monkeypatch: pytest.MonkeyPatch):
    """Force the host zone to UTC so it cannot mask the configured naive zone."""
    if not hasattr(time, "tzset"):
        pytest.skip("time.tzset is not available on this platform")
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


PRAGUE = "Europe/Prague"
CHICAGO = "America/Chicago"
# Front-matter lines, configured zone, expected id (None: compare the date type only).
NAIVE_ID_CASES = [
    pytest.param("date: 2026-11-17 08:37:39", PRAGUE, 20261117073739, id="datetime-winter"),
    pytest.param("date: 2026-07-01 08:00:00", PRAGUE, 20260701060000, id="datetime-summer"),
    pytest.param("date: 2026-12-01", PRAGUE, 20261130230000, id="date-only"),
    pytest.param('date: "2026-12-01"', PRAGUE, 20261130230000, id="quoted-date-only"),
    pytest.param("date: 2026-12-01T", PRAGUE, 20261130230000, id="date-trailing-t"),
    pytest.param('date: "2026-11-17 08:37:39"', PRAGUE, 20261117073739, id="quoted-datetime"),
    pytest.param("date: 2026-10-25 02:30:00", PRAGUE, 20261025003000, id="dst-overlap-first"),
    pytest.param("date: 2026-03-29 02:30:00", PRAGUE, 20260329013000, id="dst-gap-offset-before"),
    pytest.param("date: 2026-11-17 08:37:39", CHICAGO, 20261117143739, id="chicago-datetime"),
    pytest.param("date: 2026-12-01", CHICAGO, 20261201060000, id="chicago-date-only"),
    pytest.param("id: 20200101000000\ndate: 2026-11-17 08:37:39", PRAGUE, 20200101000000, id="stored-id-kept"),
    # A stored id keeps the id fixer away from the string date in both runtimes.
    pytest.param('id: 20200101000000\ndate: "2026-1-5"', PRAGUE, None, id="unpadded-string"),
    pytest.param('date: "2026-11-17T08:37:39+05:30"', PRAGUE, 20261117030739, id="quoted-aware"),
    pytest.param("date: 2026-11-17 08:37:39 +0530", PRAGUE, 20261117030739, id="space-offset-no-colon"),
    pytest.param("id: 20200101000000\ndate: 2026-1-5 08:37:39", PRAGUE, None, id="unquoted-unpadded-datetime"),
    pytest.param("id: 20200101000000\ndate: 2026-11-17T08:37:39", PRAGUE, None, id="iso-t-naive"),
    pytest.param("id: 20200101000000\ndate: 2026-11-17 08:37:39.750", PRAGUE, None, id="fraction-naive"),
]
# Unquoted front-matter texts that both runtimes read as a datetime.
DATE_TEXT_ACCEPTS = [
    "2026-12-01",
    "2026-12-01T",
    "2026-11-17 08:37:39",
    "2026-07-01 08:00:00",
    "2024-02-29",
    "2000-02-29",
    "2026-07-01",
    "2026-11-17T08:37:39+05:30",
    "2026-11-17t08:37:39z",
    "2026-11-17 08:37:39+05:30",
    "2026-11-17 08:37:39 +0530",
    "2026-11-17T08:37:39.750+01:00",
    "2026-11-17 08:37:39Z",
    "2026-11-17 08:37:39.5+01:00",
    "2026-11-17 08:37:39+0530",
    "2026-11-17 08:37:39 +05:30",
    "2026-11-17T08:37:39-05:00",
    "2026-11-17T08:37:39-00:00",
    "2026-11-17T08:37:39-03:30",
    "2019-06-07 13:14:15 -0945",
    "2026-11-17T08:37:39.1234567890123+01:00",
    "0001-01-01T00:00:00Z",
    "0001-06-01T12:00:00+05:00",
    "9999-01-01T00:00:00-05:00",
    "9999-12-31T23:59:59Z",
    "9999-12-31",
]
# Unquoted front-matter texts that both runtimes keep as the exact string.
DATE_TEXT_REJECTS = [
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
    "2100-02-29",
    "0000-01-01",
    "2026-11-17T08:37:60Z",
    "2026-11-17T08:60:00Z",
    "2026-11-17T24:00:00Z",
    "2026-11-17T08:37:39+24:00",
    "2026-11-17T08:37:39+0530",
    "2026-11-17T08:37:39+05:60",
    "2026-11-17 08:37:39 CET",
    "2026-11-17 08:37:39abc",
    "x2026-12-01",
    "2026/12/01",
    "0001-01-01",
    "0001-01-01T00:00:00+05:00",
    "9999-12-31T23:00:00-05:00",
]


def _rust_dict_to_zettel_data(raw: dict[str, Any]) -> ZettelData:
    data = ZettelData()
    data.metadata = dict(raw.get("metadata", {}))
    data.reference = dict(raw.get("reference", {}))
    data.sections = [(h, c) for h, c in raw.get("sections", [])]
    data.file_path = raw.get("file_path") or None
    return data


def _normalize_datetime(val: Any) -> Any:
    """Normalize datetime for comparison: the same instant in UTC, without microseconds.

    The Rust bridge hands aware dates to Python converted to UTC, and Python
    front-matter dates are now aware too, so both are converted. The naive branch
    remains only for back-matter and in-memory values, which it labels as UTC.
    """
    if isinstance(val, datetime):
        if val.tzinfo is None:
            return val.replace(microsecond=0, tzinfo=timezone.utc)
        return val.astimezone(timezone.utc).replace(microsecond=0)
    return val


def _compare_metadata(py_meta: dict, rust_meta: dict, skip_keys: set[str] | None = None) -> None:
    """Compare metadata dicts from Python and Rust parsers."""
    skip = skip_keys or set()
    all_keys = set(py_meta.keys()) | set(rust_meta.keys()) - skip

    for key in all_keys:
        if key in skip:
            continue
        py_val = _normalize_datetime(py_meta.get(key))
        rust_val = _normalize_datetime(rust_meta.get(key))
        assert py_val == rust_val, f"metadata[{key!r}]: Python={py_val!r} vs Rust={rust_val!r}"


def _compare_sections(py_sections: list, rust_sections: list) -> None:
    """Compare sections from Python and Rust parsers."""
    assert len(py_sections) == len(rust_sections), (
        f"section count: Python={len(py_sections)} vs Rust={len(rust_sections)}"
    )
    for i, (py_sec, rust_sec) in enumerate(zip(py_sections, rust_sections)):
        assert py_sec[0] == rust_sec[0], f"section[{i}] heading: Python={py_sec[0]!r} vs Rust={rust_sec[0]!r}"
        assert py_sec[1].strip() == rust_sec[1].strip(), (
            f"section[{i}] content: Python={py_sec[1]!r} vs Rust={rust_sec[1]!r}"
        )


class TestParseFileParity:
    """Compare parse_file output between Python and Rust for each fixture."""

    def _parse_both(self, fixture_name: str) -> tuple[ZettelData, ZettelData]:
        path = FIXTURES_DIR / fixture_name
        py_data = ZettelFileParser.from_file(path)
        # Apply full Python pipeline (same as repo load path)
        py_zettel = Zettel(py_data)
        py_zettel.ensure_consistency()
        py_zettel.migrate()
        py_zettel.ensure_consistency()
        py_data = py_zettel.get_data()

        rust_raw = parse_file(str(path))
        rust_data = _rust_dict_to_zettel_data(rust_raw)

        return py_data, rust_data

    def test_simple_note(self):
        py_data, rust_data = self._parse_both("simple_note.md")
        _compare_metadata(py_data.metadata, rust_data.metadata)
        _compare_sections(py_data.sections, rust_data.sections)
        assert py_data.reference == rust_data.reference

    def test_note_with_backmatter(self):
        py_data, rust_data = self._parse_both("note_with_backmatter.md")
        _compare_metadata(py_data.metadata, rust_data.metadata)
        _compare_sections(py_data.sections, rust_data.sections)
        assert py_data.reference == rust_data.reference

    def test_date_title_from_filename(self):
        py_data, rust_data = self._parse_both("202401151030 Note from filename.md")
        _compare_metadata(py_data.metadata, rust_data.metadata)
        _compare_sections(py_data.sections, rust_data.sections)
        # Both read the filename digits as UTC and derive the id from them.
        assert py_data.metadata["id"] == rust_data.metadata["id"] == 202401151030_00

    @pytest.mark.parametrize(
        ("date_text", "expected_id"),
        [
            ("2024-09-13T12:00:00+02:00", 20240913100000),
            ("2024-09-13T22:15:00-05:30", 20240914034500),
        ],
    )
    def test_rust_python_id_parity_utc(self, tmp_path: Path, date_text: str, expected_id: int):
        note = tmp_path / "offset-note.md"
        note.write_text(f"---\ntitle: Offset\ndate: {date_text}\n---\n\n# Offset\n", encoding="utf-8")

        py_zettel = Zettel(ZettelFileParser.from_file(note))
        py_zettel.ensure_consistency()
        rust_data = _rust_dict_to_zettel_data(parse_file(str(note)))

        assert py_zettel.get_data().metadata["id"] == expected_id
        assert rust_data.metadata["id"] == expected_id

    @pytest.mark.parametrize(("front", "zone", "expected_id"), NAIVE_ID_CASES)
    def test_rust_python_naive_id_parity(
        self, tmp_path: Path, utc_host_zone: None, front: str, zone: str, expected_id: int | None
    ):
        set_naive_timezone(zone)
        note = tmp_path / "note.md"
        note.write_text(f"---\ntitle: x\n{front}\n---\n\n# x\n", encoding="utf-8")

        py_zettel = Zettel(ZettelFileParser.from_file(note))
        py_zettel.ensure_consistency()
        py_zettel.migrate()
        py_zettel.ensure_consistency()
        py_meta = py_zettel.get_data().metadata
        rust_meta = parse_file(str(note))["metadata"]
        py_date, rust_date = py_meta["date"], rust_meta["date"]

        if expected_id is None:
            # An unpadded date string: both runtimes must give the same type and value.
            assert type(py_date) is type(rust_date), f"Python={py_date!r} vs Rust={rust_date!r}"
            assert py_date == rust_date
            return
        assert py_date.tzinfo is not None, f"Python date is naive: {py_date!r}"
        assert rust_date.tzinfo is not None, f"Rust date is naive: {rust_date!r}"
        assert py_date.astimezone(timezone.utc) == rust_date.astimezone(timezone.utc)
        assert py_meta["id"] == rust_meta["id"] == expected_id

    @pytest.mark.parametrize(
        ("file_name", "expected_date"),
        [
            ("20240115143022 Note.md", datetime(2024, 1, 15, 14, 30, 22, tzinfo=timezone.utc)),
            ("20240115143060 Note.md", datetime(2024, 1, 15, 14, 30, 59, tzinfo=timezone.utc)),
            (
                "".join(chr(0xFF10 + int(c)) for c in "20240115143022") + " Note.md",
                datetime(2024, 1, 15, 14, 30, 22, tzinfo=timezone.utc),
            ),
            (
                "202401151430" + chr(0x0662) * 2 + " Note.md",
                datetime(2024, 1, 15, 14, 30, 22, tzinfo=timezone.utc),
            ),
            (
                "202401151430" + chr(0x1D7DA) * 2 + " Note.md",
                datetime(2024, 1, 15, 14, 30, 22, tzinfo=timezone.utc),
            ),
        ],
    )
    def test_rust_filename_date_utc(
        self, tmp_path: Path, chicago_local_zone: None, file_name: str, expected_date: datetime
    ):
        # The forced local zone is in effect, so a local-time reading would shift the date.
        assert datetime(2024, 1, 15, 14, 30).astimezone().utcoffset() == timedelta(hours=-6)
        note = tmp_path / file_name
        note.write_text("---\ntitle: Note\n---\n\n# Note\n", encoding="utf-8")

        py_zettel = Zettel(ZettelFileParser.from_file(note))
        py_zettel.ensure_consistency()
        py_meta = py_zettel.get_data().metadata
        rust_meta = _rust_dict_to_zettel_data(parse_file(str(note))).metadata

        assert py_meta["date"].utcoffset() == timedelta(0)
        assert rust_meta["date"].utcoffset() == timedelta(0)
        assert py_meta["date"] == rust_meta["date"] == expected_date
        expected_id = int(expected_date.strftime("%Y%m%d%H%M%S"))
        assert py_meta["id"] == rust_meta["id"] == expected_id

    @pytest.mark.parametrize(
        ("stem", "expected_title"),
        [
            ("my-note-202401151430", "My note 202401151430"),
            ("note-202401151430-and-202401151431-x", "Note 202401151430 and 202401151431 x"),
            ("x20240115143022", "X20240115143022"),
            ("abc-12345678901234", "Abc 12345678901234"),
            ("20240115143022-my-note", "My note"),
            ("2024011514302-note", "2 note"),
        ],
    )
    def test_rust_python_title_from_filename_parity(self, tmp_path: Path, stem: str, expected_title: str):
        note = tmp_path / f"{stem}.md"
        note.write_text("---\ndate: 2026-11-17 08:37:39\n---\n\nbody\n", encoding="utf-8")

        py_title = ZettelFileParser.from_file(note).metadata["title"]
        rust_title = parse_file(str(note))["metadata"]["title"]

        assert py_title == rust_title == expected_title

    @pytest.mark.parametrize(
        ("tail", "key", "expected"),
        [
            ("empty:", "empty", None),
            ("parent:\n  child:", "parent", {"child": None}),
            ("note: |\n  ends with:", "note", "ends with:"),
            ("note: >\n  folded line", "note", "folded line"),
            ("note: |\n  two\n  lines", "note", "two\nlines"),
        ],
    )
    def test_rust_python_trailing_front_matter_parity(self, tmp_path: Path, tail: str, key: str, expected: object):
        note = tmp_path / "trailing.md"
        note.write_text(f"---\ntitle: x\nid: 20200101000000\n{tail}\n---\n\nbody\n", encoding="utf-8")

        py_value = ZettelFileParser.from_file(note).metadata[key]
        rust_value = parse_file(str(note))["metadata"][key]

        assert py_value == rust_value == expected

    def test_id_cut_from_the_file_creation_time_is_utc_digits(self, tmp_path: Path):
        """A note with no date anywhere takes the file's creation time, and its id is the UTC digits.

        The id does not follow the machine's zone. Runs in a fresh process started
        in a zone that is never UTC: the Rust
        side caches the zone, so switching TZ inside this process is not seen.
        """
        note = tmp_path / "third.md"
        note.write_text("# Third\n\nbody\n", encoding="utf-8")
        script = (
            "import sys\n"
            "from buvis.pybase.zettel._core import parse_file\n"
            "meta = parse_file(sys.argv[1])['metadata']\n"
            "print(meta['id'], meta['date'].isoformat())\n"
        )

        proc = subprocess.run(  # fixed argv, no shell, test-only
            [sys.executable, "-c", script, str(note)],
            env={**os.environ, "TZ": "Asia/Kolkata"},
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )

        note_id, date_iso = proc.stdout.split()
        assert int(note_id) == int(datetime.fromisoformat(date_iso).astimezone(timezone.utc).strftime("%Y%m%d%H%M%S"))

    def test_migration(self):
        py_data, rust_data = self._parse_both("needs_migration.md")
        # After migration: zkn-id → id, tag → tags, type zettel → note
        _compare_metadata(py_data.metadata, rust_data.metadata)
        assert "id" in rust_data.metadata
        assert rust_data.metadata.get("type") == "note"
        assert isinstance(rust_data.metadata.get("tags"), list)

    def test_duplicate_tags(self):
        py_data, rust_data = self._parse_both("duplicate_tags.md")
        _compare_metadata(py_data.metadata, rust_data.metadata)
        # Tags are deduplicated and keep their written order, like the vault's notes
        assert rust_data.metadata["tags"] == ["zebra", "alpha", "beta"]

    def test_multiple_sections(self):
        py_data, rust_data = self._parse_both("multiple_sections.md")
        _compare_metadata(py_data.metadata, rust_data.metadata)
        _compare_sections(py_data.sections, rust_data.sections)


class TestDateTextParity:
    """Both runtimes read a front-matter date text by the same rule and keep back matter as text."""

    @pytest.mark.parametrize(
        ("text", "accepted"),
        [(t, True) for t in DATE_TEXT_ACCEPTS] + [(t, False) for t in DATE_TEXT_REJECTS],
    )
    def test_rust_python_date_text_parity(self, tmp_path: Path, utc_host_zone: None, text: str, accepted: bool):
        set_naive_timezone(PRAGUE)
        note = tmp_path / "note.md"
        note.write_text(f"---\ntitle: x\nwhen: {text}\n---\n\n# x\n", encoding="utf-8")

        py = ZettelFileParser.from_file(note).metadata["when"]
        rust = parse_file(str(note))["metadata"]["when"]

        assert type(py) is type(rust), f"Python={py!r} vs Rust={rust!r}"
        assert _normalize_datetime(py) == _normalize_datetime(rust), f"Python={py!r} vs Rust={rust!r}"
        if accepted:
            assert isinstance(py, datetime), f"Python={py!r}"
            assert isinstance(rust, datetime), f"Rust={rust!r}"
        else:
            assert py == rust == text

    def test_rust_python_back_matter_keeps_text(self, tmp_path: Path, utc_host_zone: None):
        set_naive_timezone(PRAGUE)
        note = tmp_path / "note.md"
        note.write_text(
            "---\ntitle: x\n---\n\n## Body\n\nText.\n\n"
            "---\n- seen:: 2026-11-17 08:37:39\n- day:: 2026-11-17\n- count:: 7\n",
            encoding="utf-8",
        )

        py_reference = ZettelFileParser.from_file(note).reference
        rust_reference = parse_file(str(note))["reference"]

        assert py_reference == rust_reference
        assert py_reference == {"seen": "2026-11-17 08:37:39", "day": "2026-11-17", "count": 7}

    @pytest.mark.parametrize(
        "text", ["2026-02-30", "2026-11-17T08:37:39", "2026-1-5", "2026-11-17", "2026-11-17T08:37:39+05:30"]
    )
    def test_rust_python_tagged_timestamp_parity(self, tmp_path: Path, utc_host_zone: None, text: str):
        set_naive_timezone(PRAGUE)
        note = tmp_path / "note.md"
        note.write_text(f"---\ntitle: x\nwhen: !!timestamp {text}\n---\n\n# x\n", encoding="utf-8")

        py = ZettelFileParser.from_file(note).metadata["when"]
        rust = parse_file(str(note))["metadata"]["when"]

        assert type(py) is type(rust), f"Python={py!r} vs Rust={rust!r}"
        assert _normalize_datetime(py) == _normalize_datetime(rust), f"Python={py!r} vs Rust={rust!r}"

    def test_aware_midnight_keeps_its_offset_through_rust_read_and_save(self, tmp_path: Path, utc_host_zone: None):
        set_naive_timezone(PRAGUE)
        note = tmp_path / "note.md"
        note.write_text(
            "---\ntitle: x\ndue: 2026-12-01\nstart: 2026-12-01T00:00:00+01:00\n---\n\n# x\n",
            encoding="utf-8",
        )
        midnight_utc = datetime(2026, 11, 30, 23, tzinfo=timezone.utc)

        py_meta = ZettelFileParser.from_file(note).metadata
        rust_data = repository_rust_dict_to_zettel_data(parse_file(str(note)))
        for meta in (py_meta, rust_data.metadata):
            assert type(meta["due"]) is CalendarDate, f"due={meta['due']!r}"
            assert type(meta["start"]) is datetime, f"start={meta['start']!r}"
            assert meta["due"].astimezone(timezone.utc) == midnight_utc
            assert meta["start"].astimezone(timezone.utc) == midnight_utc

        lines = MarkdownZettelFormatter.format(rust_data).splitlines()
        assert "due: 2026-12-01" in lines
        start_lines = [line for line in lines if line.startswith("start: ")]
        assert len(start_lines) == 1, lines
        saved_start = datetime.fromisoformat(start_lines[0].removeprefix("start: "))
        assert saved_start.tzinfo is not None, start_lines[0]
        assert saved_start.astimezone(timezone.utc) == midnight_utc

    @pytest.mark.parametrize(
        ("zone", "midnight_utc"),
        [
            (PRAGUE, datetime(2026, 11, 30, 23, 0, tzinfo=timezone.utc)),
            (CHICAGO, datetime(2026, 12, 1, 6, 0, tzinfo=timezone.utc)),
        ],
    )
    def test_rust_bridge_hands_front_matter_dates_to_python_in_utc(
        self, tmp_path: Path, utc_host_zone: None, zone: str, midnight_utc: datetime
    ):
        set_naive_timezone(zone)
        note = tmp_path / "note.md"
        note.write_text(
            "---\ntitle: x\ndue: 2026-12-01\ndays: [2026-12-01]\nstart: 2026-12-01T10:30:00+01:00\n---\n\n# x\n",
            encoding="utf-8",
        )

        meta = parse_file(str(note))["metadata"]

        assert len(meta["days"]) == 1
        for label, value in (("due", meta["due"]), ("days[0]", meta["days"][0])):
            assert type(value) is CalendarDate, f"{label}={value!r}"
            assert value == midnight_utc, f"{label}={value!r}"
            assert value.tzinfo is timezone.utc, f"{label}={value!r}"
            assert value.microsecond == 0, f"{label}={value!r}"
        start = meta["start"]
        assert type(start) is datetime, f"start={start!r}"
        assert start == datetime(2026, 12, 1, 9, 30, tzinfo=timezone.utc)
        assert start.tzinfo is timezone.utc
        assert start.microsecond == 0


class TestStringDateWithoutIdParity:
    """A non-date `date` value must leave the id unset in both runtimes."""

    def test_string_date_without_id_loads_and_saves_in_both_runtimes(self, tmp_path: Path):
        note = tmp_path / "note.md"
        note.write_text("---\ntitle: x\ndate: someday\n---\n\n# x\n", encoding="utf-8")

        assert "id" not in parse_file(str(note))["metadata"]

        zettel = Zettel(ZettelFileParser.from_file(note))
        zettel.ensure_consistency()
        assert "id" not in zettel.get_data().metadata

        repo = MarkdownZettelRepository()
        UpdateZettelUseCase(repo).execute(repo.find_by_location(str(note)), {"title": "y"})

        lines = note.read_text(encoding="utf-8").splitlines()
        assert "date: someday" in lines
        assert not any(line.startswith("id:") for line in lines)


def _assert_loads_with_empty_front_matter(tmp_path: Path, content: str) -> None:
    """Both parsers load the note as if it had no front matter block, body intact."""
    from buvis.pybase.zettel.infrastructure.persistence.file_parsers.parsers.markdown.markdown import (
        MarkdownZettelFileParser,
    )

    note, control = tmp_path / "note.md", tmp_path / "control.md"
    note.write_text(content, encoding="utf-8")
    control.write_text("# X\n\nBody.\n", encoding="utf-8")

    assert MarkdownZettelFileParser.parse(content).metadata == {}
    py_data = ZettelFileParser.from_file(note)
    rust_raw = parse_file(str(note))
    # The block adds no key beyond the defaults a note without front matter gets.
    assert sorted(py_data.metadata) == sorted(ZettelFileParser.from_file(control).metadata), py_data.metadata
    assert sorted(rust_raw["metadata"]) == sorted(parse_file(str(control))["metadata"]), rust_raw["metadata"]
    assert [body for _, body in py_data.sections] == ["\nBody.\n"]
    assert [body for _, body in rust_raw["sections"]] == ["\nBody.\n"]


BACK_MATTER_HEAD = "---\ntitle: Note\n---\n\n## Body\n\nText.\n\n---\n"
BACK_MATTER_PREFIX = "Failed to parse reference: "


def _parse_errors(note: Path, content: str) -> tuple[str, str]:
    """Write the note; both parsers refuse it with ValueError. Return the Python and the Rust message."""
    note.write_bytes(content.encode())
    with pytest.raises(ValueError) as py_exc:
        ZettelFileParser.from_file(note)
    with pytest.raises(ValueError) as rust_exc:
        parse_file(str(note))
    return str(py_exc.value), str(rust_exc.value)


class TestMalformedFrontMatterParity:
    """Front matter that does not parse fails the same way in both parsers."""

    def test_rejects_unparseable_front_matter_with_value_error_in_both_parsers(self, tmp_path: Path):
        fixtures = {
            "b.md": "---\nid: [1\ntitle: x\n---\n\n# X\n\nBody.\n",
            "c.md": "---\ntitle: {x\nid: 2\n---\n\n# Y\n\nBody.\n",
        }
        py_messages, rust_messages = [], []
        for name, content in fixtures.items():
            note = tmp_path / name
            py_message, rust_message = _parse_errors(note, content)

            assert py_message.startswith("Failed to parse metadata: "), py_message
            assert rust_message.startswith("Failed to parse metadata: "), rust_message
            assert note.read_bytes() == content.encode()
            py_messages.append(py_message)
            rust_messages.append(rust_message)

        # Distinct inputs give distinct messages, so a hardcoded message cannot pass.
        assert py_messages[0] != py_messages[1], py_messages
        assert rust_messages[0] != rust_messages[1], rust_messages

    def test_rejects_missing_file_with_os_error_in_both_parsers(self, tmp_path: Path):
        missing = tmp_path / "missing.md"

        with pytest.raises(OSError):
            ZettelFileParser.from_file(missing)
        with pytest.raises(OSError):
            parse_file(str(missing))

    @pytest.mark.parametrize(
        "content",
        [
            pytest.param("# Head\n\nPara\n\n---\nMiddle prose here\n---\n\nEnd.\n", id="prose-between-rules"),
            pytest.param("---\n- a\n- b\n---\n\n# X\n", id="list-block"),
        ],
    )
    def test_rejects_non_mapping_front_matter_in_both_parsers(self, tmp_path: Path, content: str):
        prefix = "Failed to parse metadata: expected a mapping, got "

        py_message, rust_message = _parse_errors(tmp_path / "note.md", content)

        assert py_message.startswith(prefix), py_message
        assert rust_message.startswith(prefix), rust_message

    @pytest.mark.parametrize(
        "content",
        [
            pytest.param("---\n\n---\n\n# X\n\nBody.\n", id="blank-block"),
            pytest.param("---\n# c\n---\n\n# X\n\nBody.\n", id="comment-only-block"),
        ],
    )
    def test_accepts_empty_front_matter_block_in_both_parsers(self, tmp_path: Path, content: str):
        _assert_loads_with_empty_front_matter(tmp_path, content)

    @pytest.mark.parametrize("value", ["0", "false"])
    def test_zero_front_matter_loads_on_both_parsers(self, tmp_path: Path, value: str):
        _assert_loads_with_empty_front_matter(tmp_path, f"---\n{value}\n---\n\n# X\n\nBody.\n")

    def test_true_front_matter_raises_on_both_parsers(self, tmp_path: Path):
        py_message, rust_message = _parse_errors(tmp_path / "note.md", "---\ntrue\n---\n\n# X\n\nBody.\n")

        assert py_message.startswith("Failed to parse metadata: expected a mapping, got "), py_message
        assert rust_message == py_message

    def test_broken_back_matter_raises_on_both_parsers(self, tmp_path: Path):
        backs = ("- source: {x\n", "- link: ok\n- source: {y\n")
        first, second = (_parse_errors(tmp_path / "note.md", BACK_MATTER_HEAD + back) for back in backs)
        for message in first + second:
            assert message.startswith(BACK_MATTER_PREFIX), message
        assert first[0] != second[0], first
        assert first[1] != second[1], first

    @pytest.mark.parametrize(
        ("tail", "newline"),
        [
            pytest.param("- source: x\n\n---\n\nTail prose.\n", "\n", id="rule-after-list"),
            pytest.param("Middle prose.\n\n---\n- source: x\n", "\n", id="rule-before-list"),
            pytest.param("- source: x\n...\n- link: y\n", "\n", id="document-end-line"),
            pytest.param("- source: {x\n", "\r\n", id="crlf"),
            pytest.param("- source: {x\n", "\r", id="lone-cr"),
        ],
    )
    def test_broken_back_matter_stream_or_newline_raises_on_both_parsers(self, tmp_path: Path, tail: str, newline: str):
        for message in _parse_errors(tmp_path / "note.md", (BACK_MATTER_HEAD + tail).replace("\n", newline)):
            assert message.startswith(BACK_MATTER_PREFIX), message

    @pytest.mark.parametrize(
        ("tail", "reason"),
        [
            ("Some prose after a rule\n", "expected a list, got str"),
            ("key: value\n", "expected a list, got dict"),
            ("- a\n- b\n", "expected a mapping, got str"),
            ("- link: ok\n- just a loose item\n", "expected a mapping, got str"),
            ("- link: ok\n-\n", "expected a mapping, got NoneType"),
        ],
    )
    def test_broken_back_matter_shape_gives_the_same_message(self, tmp_path: Path, tail: str, reason: str):
        assert _parse_errors(tmp_path / "note.md", BACK_MATTER_HEAD + tail) == (BACK_MATTER_PREFIX + reason,) * 2

    @pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"])
    def test_note_without_broken_back_matter_loads_with_any_newline(self, tmp_path: Path, newline: str):
        note = tmp_path / "windows.md"  # not the title, which the filename would supply otherwise
        note.write_bytes((BACK_MATTER_HEAD + "- link: ok\n- source: x\n").replace("\n", newline).encode())

        py_data, rust_raw = ZettelFileParser.from_file(note), parse_file(str(note))

        assert py_data.metadata["title"] == rust_raw["metadata"]["title"] == "Note"
        assert py_data.reference == rust_raw["reference"] == {"link": "ok", "source": "x"}

    def test_accepts_valid_front_matter_and_reads_title_in_both_parsers(self, tmp_path: Path):
        note = tmp_path / "b.md"
        note.write_text("---\nid: 1\ntitle: x\n---\n\n# X\n\nBody.\n", encoding="utf-8")

        # Rust parse_file runs the consistency fixers, so Python runs them too.
        py_zettel = Zettel(ZettelFileParser.from_file(note))
        py_zettel.ensure_consistency()
        py_title = py_zettel.get_data().metadata["title"]
        rust_title = parse_file(str(note))["metadata"]["title"]

        assert py_title == rust_title == "X"


class TestReferenceOrderParity:
    """Verify Rust parser preserves reference key insertion order (IndexMap)."""

    def test_rust_preserves_reference_key_order(self):
        path = FIXTURES_DIR / "many_references.md"
        rust_raw = parse_file(str(path))
        rust_data = _rust_dict_to_zettel_data(rust_raw)

        expected_keys = [
            "zebra",
            "alpha",
            "middle",
            "beta",
            "source",
            "link",
            "parent",
            "category",
            "priority",
            "status",
        ]
        assert list(rust_data.reference.keys()) == expected_keys

    def test_rust_reference_order_matches_python(self):
        path = FIXTURES_DIR / "many_references.md"
        py_data = ZettelFileParser.from_file(path)
        rust_raw = parse_file(str(path))
        rust_data = _rust_dict_to_zettel_data(rust_raw)

        assert list(py_data.reference.keys()) == list(rust_data.reference.keys())

    def test_format_round_trip_preserves_reference_order(self):
        from buvis.pybase.zettel.infrastructure.formatting.markdown_zettel_formatter.markdown_zettel_formatter import (
            MarkdownZettelFormatter,
        )

        path = FIXTURES_DIR / "many_references.md"
        rust_raw = parse_file(str(path))
        rust_data = _rust_dict_to_zettel_data(rust_raw)

        formatted = MarkdownZettelFormatter.format(rust_data)

        # Re-parse the formatted output
        from buvis.pybase.zettel.infrastructure.persistence.file_parsers.parsers.markdown.markdown import (
            MarkdownZettelFileParser,
        )

        reparsed = MarkdownZettelFileParser.parse(formatted)
        assert list(reparsed.reference.keys()) == list(rust_data.reference.keys())


class TestLoadAllParity:
    """Test that load_all produces same results as parsing files individually."""

    @pytest.mark.parametrize(
        "stem",
        [
            "00000101000000",
            "000001010000",
            "\uff10\uff10\uff10\uff10\uff10\uff11\uff10\uff11\uff10\uff10\uff10\uff10\uff10\uff10",
        ],
        ids=["ascii-14", "ascii-12", "fullwidth-14"],
    )
    def test_year_zero_filename_uses_fallback_without_stopping_vault_load(self, tmp_path: Path, stem: str):
        invalid = tmp_path / f"{stem} Note.md"
        invalid.write_text("---\ntitle: Note\n---\n\n# Note\n", encoding="utf-8")
        valid = tmp_path / "20260101120000 Valid.md"
        valid.write_text("---\ntitle: Valid\n---\n\n# Valid\n", encoding="utf-8")

        py_date = ZettelFileParser.from_file(invalid).metadata["date"]
        rust_date = parse_file(str(invalid))["metadata"]["date"]

        assert isinstance(py_date, datetime)
        assert isinstance(rust_date, datetime)
        assert rust_date == py_date.replace(microsecond=0)
        notes, errors = load_all(str(tmp_path))
        assert errors == []
        assert {note["metadata"]["title"] for note in notes} == {"Note", "Valid"}
        valid_note = next(note for note in notes if note["metadata"]["title"] == "Valid")
        assert valid_note["metadata"]["date"] == datetime(2026, 1, 1, 12, tzinfo=timezone.utc)

    def test_load_all_matches_individual_parse(self):
        rust_bulk, _errors = load_all(str(FIXTURES_DIR))
        fixture_files = sorted(FIXTURES_DIR.glob("*.md"))

        assert len(rust_bulk) == len(fixture_files)

        bulk_by_path = {}
        for raw in rust_bulk:
            fp = raw.get("file_path", "")
            bulk_by_path[fp] = _rust_dict_to_zettel_data(raw)

        for f in fixture_files:
            single_raw = parse_file(str(f))
            single_data = _rust_dict_to_zettel_data(single_raw)
            bulk_data = bulk_by_path[str(f)]

            _compare_metadata(single_data.metadata, bulk_data.metadata)
            _compare_sections(single_data.sections, bulk_data.sections)
            assert single_data.reference == bulk_data.reference


class TestZettelFactoryFromRust:
    """Test that ZettelFactory correctly handles from_rust flag."""

    def test_factory_preserves_from_rust(self):
        rust_raw = parse_file(str(FIXTURES_DIR / "simple_note.md"))
        rust_data = _rust_dict_to_zettel_data(rust_raw)
        zettel = Zettel(rust_data, from_rust=True)
        result = ZettelFactory.create(zettel)
        assert result.title == "Simple test note"
        assert result.id == 42
