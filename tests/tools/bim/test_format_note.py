from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from bim.commands.format_note.format_note import CommandFormatNote
from bim.dependencies import get_formatter
from bim.params.format_note import FormatNoteParams
from buvis.pybase.filesystem import atomic_write_text
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)
from buvis.pybase.zettel.naive_timezone import set_naive_timezone
from pytest_mock import MockerFixture

from tests.tools.bim.date_range_cases import DATE_RANGE_THREE_ZONES, with_date

_FORMAT_MODULE = "bim.commands.format_note.format_note"


@pytest.fixture
def zettel_file(tmp_path: Path, minimal_zettel: str) -> Path:
    p = tmp_path / "202401151030 Test note.md"
    p.write_text(minimal_zettel, encoding="utf-8")
    return p


@pytest.fixture
def format_note_dependencies():
    repo = MagicMock()
    formatter = MagicMock()
    note = MagicMock()
    with (
        patch("bim.commands.format_note.format_note.ReadZettelUseCase") as mock_reader_cls,
        patch("bim.commands.format_note.format_note.PrintZettelUseCase") as mock_printer_cls,
    ):
        reader = mock_reader_cls.return_value
        reader.execute.return_value = note
        printer = mock_printer_cls.return_value
        printer.execute.return_value = "formatted content"
        yield {
            "repo": repo,
            "formatter": formatter,
            "reader": reader,
            "printer": printer,
            "mock_reader_cls": mock_reader_cls,
            "mock_printer_cls": mock_printer_cls,
        }


class TestCommandFormatNote:
    def test_missing_file_reports_failure(self, tmp_path: Path) -> None:
        missing = tmp_path / "missing.md"
        cmd = CommandFormatNote(
            params=FormatNoteParams(paths=[missing]),
            repo=MagicMock(),
            formatter=MagicMock(),
        )
        result = cmd.execute()
        assert result.success is False
        assert result.error == f"{missing} doesn't exist"

    def test_writes_to_output_file(
        self,
        zettel_file: Path,
        tmp_path: Path,
        format_note_dependencies,
    ) -> None:
        output_path = tmp_path / "formatted.md"
        cmd = CommandFormatNote(
            params=FormatNoteParams(paths=[zettel_file], path_output=output_path),
            repo=format_note_dependencies["repo"],
            formatter=format_note_dependencies["formatter"],
        )
        result = cmd.execute()

        assert result.success is True
        assert result.metadata["written_to"] == str(output_path)
        assert output_path.read_text(encoding="utf-8") == "formatted content"

    def test_batch_formats_all(
        self,
        tmp_path: Path,
        minimal_zettel: str,
        format_note_dependencies,
    ) -> None:
        a = tmp_path / "a.md"
        b = tmp_path / "b.md"
        a.write_text(minimal_zettel, encoding="utf-8")
        b.write_text(minimal_zettel, encoding="utf-8")

        cmd = CommandFormatNote(
            params=FormatNoteParams(paths=[a, b]),
            repo=format_note_dependencies["repo"],
            formatter=format_note_dependencies["formatter"],
        )
        result = cmd.execute()
        assert result.success is True
        assert result.metadata["formatted_count"] == 2
        assert a.read_text(encoding="utf-8") == "formatted content"
        assert b.read_text(encoding="utf-8") == "formatted content"

    def test_batch_skips_missing(
        self,
        tmp_path: Path,
        minimal_zettel: str,
        format_note_dependencies,
    ) -> None:
        exists = tmp_path / "exists.md"
        exists.write_text(minimal_zettel, encoding="utf-8")
        missing = tmp_path / "missing.md"

        cmd = CommandFormatNote(
            params=FormatNoteParams(paths=[missing, exists]),
            repo=format_note_dependencies["repo"],
            formatter=format_note_dependencies["formatter"],
        )
        result = cmd.execute()
        assert result.success is True
        assert result.metadata["formatted_count"] == 1
        assert result.warnings == [f"{missing} doesn't exist"]
        assert exists.read_text(encoding="utf-8") == "formatted content"

    def test_batch_write_failure_leaves_existing_file_untouched(
        self,
        tmp_path: Path,
        minimal_zettel: str,
        format_note_dependencies,
        mocker: MockerFixture,
    ) -> None:
        """os.replace failure during the atomic write propagates and leaves the file byte-for-byte intact."""
        a = tmp_path / "a.md"
        b = tmp_path / "b.md"
        a.write_text(minimal_zettel, encoding="utf-8")
        b.write_text(minimal_zettel, encoding="utf-8")
        original_a = a.read_text(encoding="utf-8")

        mocker.patch(
            "buvis.pybase.filesystem.atomic_write.os.replace",
            side_effect=OSError("disk full"),
        )

        cmd = CommandFormatNote(
            params=FormatNoteParams(paths=[a, b]),
            repo=format_note_dependencies["repo"],
            formatter=format_note_dependencies["formatter"],
        )

        with pytest.raises(OSError):
            cmd.execute()

        assert a.read_text(encoding="utf-8") == original_a

    def test_single_write_failure_leaves_existing_file_untouched(
        self,
        zettel_file: Path,
        tmp_path: Path,
        format_note_dependencies,
        mocker: MockerFixture,
    ) -> None:
        """os.replace failure writing path_output returns failure and leaves the file byte-for-byte intact."""
        output_path = tmp_path / "formatted.md"
        output_path.write_text("original content", encoding="utf-8")

        mocker.patch(
            "buvis.pybase.filesystem.atomic_write.os.replace",
            side_effect=OSError("disk full"),
        )

        cmd = CommandFormatNote(
            params=FormatNoteParams(paths=[zettel_file], path_output=output_path),
            repo=format_note_dependencies["repo"],
            formatter=format_note_dependencies["formatter"],
        )
        result = cmd.execute()

        assert result.success is False
        assert output_path.read_text(encoding="utf-8") == "original content"

    def test_single_returns_content(
        self,
        zettel_file: Path,
        format_note_dependencies,
    ) -> None:
        cmd = CommandFormatNote(
            params=FormatNoteParams(paths=[zettel_file]),
            repo=format_note_dependencies["repo"],
            formatter=format_note_dependencies["formatter"],
        )
        result = cmd.execute()

        assert result.success is True
        assert result.output == "formatted content"

    def test_single_includes_original(
        self,
        zettel_file: Path,
        format_note_dependencies,
    ) -> None:
        original = zettel_file.read_text(encoding="utf-8")
        cmd = CommandFormatNote(
            params=FormatNoteParams(paths=[zettel_file]),
            repo=format_note_dependencies["repo"],
            formatter=format_note_dependencies["formatter"],
        )
        result = cmd.execute()

        assert result.success is True
        assert result.metadata["original"] == original

    def test_write_os_error(
        self,
        zettel_file: Path,
        tmp_path: Path,
    ) -> None:
        """OSError writing output file returns failure."""
        output_path = tmp_path / "nonexistent_dir" / "out.md"
        with (
            patch("bim.commands.format_note.format_note.ReadZettelUseCase") as mock_reader_cls,
            patch("bim.commands.format_note.format_note.PrintZettelUseCase") as mock_printer_cls,
        ):
            note = MagicMock()
            mock_reader_cls.return_value.execute.return_value = note
            mock_printer_cls.return_value.execute.return_value = "formatted"

            cmd = CommandFormatNote(
                params=FormatNoteParams(paths=[zettel_file], path_output=output_path),
                repo=MagicMock(),
                formatter=MagicMock(),
            )
            result = cmd.execute()

        assert result.success is False
        assert "error occurred while writing" in result.error

    def test_write_unicode_encode_error(
        self,
        zettel_file: Path,
        tmp_path: Path,
    ) -> None:
        """UnicodeEncodeError writing output file returns failure."""
        output_path = tmp_path / "out.md"

        with (
            patch("bim.commands.format_note.format_note.ReadZettelUseCase") as mock_reader_cls,
            patch("bim.commands.format_note.format_note.PrintZettelUseCase") as mock_printer_cls,
        ):
            note = MagicMock()
            mock_reader_cls.return_value.execute.return_value = note
            # A lone surrogate cannot be encoded as UTF-8, so the real encoder
            # raises UnicodeEncodeError naturally during the write.
            mock_printer_cls.return_value.execute.return_value = "\ud800"

            cmd = CommandFormatNote(
                params=FormatNoteParams(paths=[zettel_file], path_output=output_path),
                repo=MagicMock(),
                formatter=MagicMock(),
            )

            result = cmd.execute()

        assert result.success is False
        assert "could not be encoded" in result.error

    def test_path_output_none_resolves_to_none(
        self,
        zettel_file: Path,
        format_note_dependencies,
    ) -> None:
        """When path_output is None, the output content is returned directly."""
        cmd = CommandFormatNote(
            params=FormatNoteParams(paths=[zettel_file], path_output=None),
            repo=format_note_dependencies["repo"],
            formatter=format_note_dependencies["formatter"],
        )
        result = cmd.execute()

        assert result.success is True
        assert result.output == "formatted content"
        assert "written_to" not in result.metadata


def _tiromex_concept(concept_type: str, unknown: str, relation: str) -> str:
    return (
        "---\n"
        "id: 20260411145300\n"
        "title: Knowledge is justified belief\n"
        "date: 2026-04-11T14:53:00+02:00\n"
        "tags: []\n"
        "type: note\n"
        "publish: false\n"
        "processed: false\n"
        f"concept-type: {concept_type}\n"
        "assent: tentative\n"
        "lifecycle: fleeting\n"
        "claims:\n"
        "  - id: c1\n"
        "    statement: Knowledge is justified belief\n"
        f"{unknown}\n"
        "---\n"
        "\n"
        "# Knowledge is justified belief\n"
        "\n"
        "The claim holds for ordinary cases.\n"
        "\n"
        "---\n"
        "\n"
        "- parent:: [[notes/tiromex/20260411140000|§ Epistemology]]\n"
        f"{relation}\n"
    )


class TestFormatTiromexConceptNote:
    @pytest.mark.parametrize(
        ("concept_type", "unknown", "relation"),
        [
            ("thesis", "x-reviewer: alice", "- supports:: [[notes/tiromex/20260412090000|Belief needs grounds]]"),
            ("observation", "source-note: kept", "- contradicts:: [[notes/tiromex/20260413100000|Luck defeats it]]"),
        ],
    )
    def test_keeps_concept_fields_and_relations_and_is_idempotent(
        self, tmp_path: Path, concept_type: str, unknown: str, relation: str
    ) -> None:
        from bim.dependencies import get_formatter, get_repo

        note = tmp_path / "20260411145300.md"
        note.write_text(_tiromex_concept(concept_type, unknown, relation), encoding="utf-8")
        first, second = tmp_path / "first.md", tmp_path / "second.md"

        for source, target in ((note, first), (first, second)):
            params = FormatNoteParams(paths=[source], path_output=target)
            result = CommandFormatNote(params=params, repo=get_repo(), formatter=get_formatter()).execute()
            assert result.success is True

        lines = first.read_text(encoding="utf-8").splitlines()
        for expected in (
            f"concept-type: {concept_type}",
            "assent: tentative",
            "lifecycle: fleeting",
            unknown,
            "The claim holds for ordinary cases.",
            "- parent:: [[notes/tiromex/20260411140000|§ Epistemology]]",
            relation,
        ):
            assert expected in lines
        assert any("Knowledge is justified belief" in line and "statement" in line for line in lines)
        assert [line for line in lines if line.startswith("# ")] == ["# Knowledge is justified belief"]
        assert second.read_bytes() == first.read_bytes()


def _write_dated_note(path: Path, zettel: str, title: str, when: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(with_date(zettel, when).replace("Original Title", title), encoding="utf-8")
    return path


def _listing(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def _format(paths: list[Path], path_output: Path | None = None):
    return CommandFormatNote(
        params=FormatNoteParams(paths=paths, path_output=path_output),
        repo=MarkdownZettelRepository(),
        formatter=get_formatter(),
    ).execute()


class TestCommandFormatNoteDateRange:
    @DATE_RANGE_THREE_ZONES
    @pytest.mark.parametrize("with_output", [False, True], ids=["stdout", "path-output"])
    def test_single_path_date_range_returns_bare_error_and_writes_nothing(
        self,
        tmp_path: Path,
        minimal_zettel: str,
        mocker: MockerFixture,
        zone,
        other_zone,
        value,
        near,
        message,
        with_output,
    ) -> None:
        set_naive_timezone(zone)
        note = _write_dated_note(tmp_path / "note.md", minimal_zettel, "Far Title", value.isoformat())
        original, stat_before = note.read_bytes(), note.stat()
        output_path = tmp_path / "out" / "formatted.md" if with_output else None
        if output_path is not None:
            output_path.parent.mkdir()
        write_spy = mocker.patch(f"{_FORMAT_MODULE}.atomic_write_text", wraps=atomic_write_text)

        result = _format([note], output_path)

        assert result.success is False
        assert result.error == message
        write_spy.assert_not_called()
        assert note.read_bytes() == original
        assert (note.stat().st_ino, note.stat().st_mtime_ns) == (stat_before.st_ino, stat_before.st_mtime_ns)
        assert sorted(p.name for p in tmp_path.rglob("*") if p.is_file()) == ["note.md"]

        # Same note, a zone where the instant fits: the configured zone decides the outcome.
        set_naive_timezone(other_zone)
        accepted = _format([note], output_path)

        assert accepted.success is True
        assert write_spy.call_count == (1 if output_path is not None else 0)
        if output_path is not None:
            assert accepted.metadata == {"written_to": str(output_path)}
            assert "Far Title" in output_path.read_text(encoding="utf-8")
        else:
            assert "Far Title" in accepted.output
        assert note.read_bytes() == original

    @DATE_RANGE_THREE_ZONES
    def test_multi_path_date_range_warns_per_failing_path_and_formats_the_rest(
        self, tmp_path: Path, minimal_zettel: str, zone, other_zone, value, near, message
    ) -> None:
        set_naive_timezone(zone)
        bad = _write_dated_note(tmp_path / "note.md", minimal_zettel, "Far Title", value.isoformat())
        missing = tmp_path / "missing.md"
        good = _write_dated_note(tmp_path / "note-ok.md", minimal_zettel, "Near Title", near.isoformat())
        bad_other = _write_dated_note(tmp_path / "other.md", minimal_zettel, "Other Title", value.isoformat())
        bad_bytes, bad_other_bytes = bad.read_bytes(), bad_other.read_bytes()
        reference = _write_dated_note(tmp_path / "ref" / "note-ok.md", minimal_zettel, "Near Title", near.isoformat())
        expected_good = _format([reference]).output
        assert expected_good != good.read_text(encoding="utf-8")

        result = _format([bad, missing, good, bad_other])

        assert result.success is True
        assert result.metadata == {"formatted_count": 1}
        assert result.warnings == [
            f"note.md: {message}",
            f"{missing} doesn't exist",
            f"other.md: {message}",
        ]
        assert good.read_text(encoding="utf-8") == expected_good
        assert bad.read_bytes() == bad_bytes
        assert bad_other.read_bytes() == bad_other_bytes
        assert not missing.exists()
        assert _listing(tmp_path) == ["note-ok.md", "note.md", "other.md", "ref/note-ok.md"]

    def test_multi_path_date_range_all_failing_counts_zero(self, tmp_path: Path, minimal_zettel: str) -> None:
        when = "9999-12-31T23:59:59+00:00"
        a = _write_dated_note(tmp_path / "a.md", minimal_zettel, "A Title", when)
        b = _write_dated_note(tmp_path / "b.md", minimal_zettel, "B Title", when)
        a_bytes, b_bytes = a.read_bytes(), b.read_bytes()
        message = "date 9999-12-31T23:59:59+00:00 is outside the calendar range of time zone Europe/Prague"

        result = _format([a, b])

        assert result.success is True
        assert result.metadata == {"formatted_count": 0}
        assert result.warnings == [f"a.md: {message}", f"b.md: {message}"]
        assert (a.read_bytes(), b.read_bytes()) == (a_bytes, b_bytes)
        assert _listing(tmp_path) == ["a.md", "b.md"]

    @pytest.mark.parametrize(
        "write_error",
        [OSError("disk full"), UnicodeEncodeError("utf-8", "x", 0, 1, "surrogate")],
        ids=["oserror", "unicode-encode-error"],
    )
    def test_multi_path_date_range_write_error_propagates(
        self, tmp_path: Path, minimal_zettel: str, mocker: MockerFixture, write_error: Exception
    ) -> None:
        bad = _write_dated_note(tmp_path / "note.md", minimal_zettel, "Far Title", "9999-12-31T23:59:59+00:00")
        good = _write_dated_note(tmp_path / "note-ok.md", minimal_zettel, "Near Title", "9999-12-31T22:59:59+00:00")
        bad_bytes, good_bytes = bad.read_bytes(), good.read_bytes()
        mocker.patch(f"{_FORMAT_MODULE}.atomic_write_text", side_effect=write_error)

        with pytest.raises(type(write_error)) as excinfo:
            _format([bad, good])

        assert excinfo.value is write_error
        assert (bad.read_bytes(), good.read_bytes()) == (bad_bytes, good_bytes)

    @pytest.mark.parametrize("count", [1, 2], ids=["single", "multi"])
    @pytest.mark.parametrize("probe_type", [RuntimeError, TypeError, KeyError, AttributeError])
    def test_date_range_guard_lets_runtime_error_propagate(
        self, tmp_path: Path, minimal_zettel: str, mocker: MockerFixture, count: int, probe_type: type[Exception]
    ) -> None:
        paths = [
            _write_dated_note(tmp_path / f"n{i}.md", minimal_zettel, f"Title {i}", "2024-01-15T10:30:00+00:00")
            for i in range(count)
        ]
        before = [p.read_bytes() for p in paths]
        probe = probe_type("x")
        printer_cls = mocker.patch(f"{_FORMAT_MODULE}.PrintZettelUseCase")
        printer_cls.return_value.execute.side_effect = [ValueError("out of range"), probe][-count:]

        with pytest.raises(probe_type) as excinfo:
            _format(paths)

        assert excinfo.value is probe
        assert [p.read_bytes() for p in paths] == before

    @pytest.mark.parametrize("count", [1, 2], ids=["single", "multi"])
    def test_date_range_guard_lets_load_value_error_propagate(
        self, tmp_path: Path, minimal_zettel: str, mocker: MockerFixture, count: int
    ) -> None:
        paths = [
            _write_dated_note(tmp_path / f"n{i}.md", minimal_zettel, f"Title {i}", "2024-01-15T10:30:00+00:00")
            for i in range(count)
        ]
        before = [p.read_bytes() for p in paths]
        bad_yaml = ValueError("bad yaml")
        reader_cls = mocker.patch(f"{_FORMAT_MODULE}.ReadZettelUseCase")
        reader_cls.return_value.execute.side_effect = bad_yaml
        write_spy = mocker.patch(f"{_FORMAT_MODULE}.atomic_write_text", wraps=atomic_write_text)

        with pytest.raises(ValueError) as excinfo:
            _format(paths)

        assert excinfo.value is bad_yaml
        write_spy.assert_not_called()
        assert [p.read_bytes() for p in paths] == before
        assert _listing(tmp_path) == [p.name for p in paths]
