from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from bim.commands.import_note.import_note import CommandImportNote
from bim.dependencies import get_formatter
from bim.params.import_note import ImportNoteParams
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)
from buvis.pybase.zettel.naive_timezone import set_naive_timezone

from tests.tools.bim.date_range_cases import DATE_RANGE_THREE_ZONES, with_date
from tests.tools.bim.unreadable_note_helpers import fail_on_b

_IMPORT_MODULE = "bim.commands.import_note.import_note"


def _make_note(note_id: str | None = "202401151030") -> MagicMock:
    note = MagicMock()
    note.type = "note"
    note.id = note_id
    note.tags = ["test"]
    note.data = MagicMock()
    note.data.metadata = {}
    note.get_data.return_value = MagicMock()
    return note


@pytest.fixture
def note_file(tmp_path: Path) -> Path:
    path = tmp_path / "note.md"
    path.write_text("# Test", encoding="utf-8")
    return path


@pytest.fixture
def zettelkasten_dir(tmp_path: Path) -> Path:
    path = tmp_path / "zettelkasten"
    path.mkdir()
    return path


@pytest.fixture
def deps() -> tuple[MagicMock, MagicMock]:
    return MagicMock(), MagicMock()


class TestCommandImportNote:
    def test_missing_zettelkasten_raises(self, tmp_path: Path, deps: tuple[MagicMock, MagicMock]) -> None:
        repo, formatter = deps
        note = tmp_path / "note.md"
        note.write_text("# Test", encoding="utf-8")
        missing_dir = tmp_path / "missing"

        with pytest.raises(FileNotFoundError):
            params = ImportNoteParams(paths=[note])
            CommandImportNote(
                params=params,
                path_zettelkasten=missing_dir,
                repo=repo,
                formatter=formatter,
            )

    def test_imports_note(
        self,
        note_file: Path,
        zettelkasten_dir: Path,
        deps: tuple[MagicMock, MagicMock],
    ) -> None:
        repo, formatter = deps
        note = _make_note()

        with (
            patch("bim.commands.import_note.import_note.ReadZettelUseCase") as mock_reader,
            patch("bim.commands.import_note.import_note.PrintZettelUseCase") as mock_formatter,
        ):
            mock_reader.return_value.execute.return_value = note
            mock_formatter.return_value.execute.return_value = "formatted content"

            params = ImportNoteParams(paths=[note_file])
            cmd = CommandImportNote(
                params=params,
                path_zettelkasten=zettelkasten_dir,
                repo=repo,
                formatter=formatter,
            )
            result = cmd.execute()

        output_path = zettelkasten_dir / f"{note.id}.md"
        assert result.success
        assert result.metadata["imported_count"] == 1
        assert output_path.is_file()
        assert output_path.read_text(encoding="utf-8") == "formatted content"

    def test_imports_project_sets_resources(
        self,
        note_file: Path,
        zettelkasten_dir: Path,
        deps: tuple[MagicMock, MagicMock],
    ) -> None:
        repo, formatter = deps
        note = _make_note()
        note.type = "project"

        with (
            patch("bim.commands.import_note.import_note.ReadZettelUseCase") as mock_reader,
            patch("bim.commands.import_note.import_note.PrintZettelUseCase") as mock_formatter,
        ):
            mock_reader.return_value.execute.return_value = note
            mock_formatter.return_value.execute.return_value = "formatted content"

            params = ImportNoteParams(paths=[note_file])
            cmd = CommandImportNote(
                params=params,
                path_zettelkasten=zettelkasten_dir,
                repo=repo,
                formatter=formatter,
            )
            cmd.execute()

        assert "project resources" in note.data.metadata["resources"]
        assert note_file.parent.resolve().as_uri() in note.data.metadata["resources"]

    def test_sets_tags(
        self,
        note_file: Path,
        zettelkasten_dir: Path,
        deps: tuple[MagicMock, MagicMock],
    ) -> None:
        repo, formatter = deps
        note = _make_note()

        with (
            patch("bim.commands.import_note.import_note.ReadZettelUseCase") as mock_reader,
            patch("bim.commands.import_note.import_note.PrintZettelUseCase") as mock_formatter,
        ):
            mock_reader.return_value.execute.return_value = note
            mock_formatter.return_value.execute.return_value = "formatted content"

            params = ImportNoteParams(paths=[note_file], tags=["new"])
            cmd = CommandImportNote(
                params=params,
                path_zettelkasten=zettelkasten_dir,
                repo=repo,
                formatter=formatter,
            )
            cmd.execute()

        assert note.tags == ["new"]

    def test_missing_file(
        self,
        tmp_path: Path,
        zettelkasten_dir: Path,
        deps: tuple[MagicMock, MagicMock],
    ) -> None:
        repo, formatter = deps
        missing = tmp_path / "missing.md"

        params = ImportNoteParams(paths=[missing])
        cmd = CommandImportNote(
            params=params,
            path_zettelkasten=zettelkasten_dir,
            repo=repo,
            formatter=formatter,
        )
        result = cmd.execute()

        assert not result.success
        assert f"{missing} doesn't exist" in result.warnings

    def test_missing_id(
        self,
        note_file: Path,
        zettelkasten_dir: Path,
        deps: tuple[MagicMock, MagicMock],
    ) -> None:
        repo, formatter = deps
        note = _make_note(note_id=None)

        with (
            patch("bim.commands.import_note.import_note.ReadZettelUseCase") as mock_reader,
            patch("bim.commands.import_note.import_note.PrintZettelUseCase") as mock_formatter,
        ):
            mock_reader.return_value.execute.return_value = note

            params = ImportNoteParams(paths=[note_file])
            cmd = CommandImportNote(
                params=params,
                path_zettelkasten=zettelkasten_dir,
                repo=repo,
                formatter=formatter,
            )
            result = cmd.execute()

        assert not result.success
        assert f"Note at {note_file} has no ID, skipping" in result.warnings
        assert list(zettelkasten_dir.iterdir()) == []
        mock_formatter.assert_not_called()

    def test_force_overwrites(
        self,
        note_file: Path,
        zettelkasten_dir: Path,
        deps: tuple[MagicMock, MagicMock],
    ) -> None:
        repo, formatter = deps
        note = _make_note()
        output_path = zettelkasten_dir / f"{note.id}.md"
        output_path.write_text("old", encoding="utf-8")

        with (
            patch("bim.commands.import_note.import_note.ReadZettelUseCase") as mock_reader,
            patch("bim.commands.import_note.import_note.PrintZettelUseCase") as mock_formatter,
        ):
            mock_reader.return_value.execute.return_value = note
            mock_formatter.return_value.execute.return_value = "formatted content"

            params = ImportNoteParams(paths=[note_file], force=True)
            cmd = CommandImportNote(
                params=params,
                path_zettelkasten=zettelkasten_dir,
                repo=repo,
                formatter=formatter,
            )
            result = cmd.execute()

        assert result.success
        assert output_path.read_text(encoding="utf-8") == "formatted content"

    def test_raises_without_force(
        self,
        note_file: Path,
        zettelkasten_dir: Path,
        deps: tuple[MagicMock, MagicMock],
    ) -> None:
        repo, formatter = deps
        note = _make_note()
        output_path = zettelkasten_dir / f"{note.id}.md"
        output_path.write_text("old", encoding="utf-8")

        with patch("bim.commands.import_note.import_note.ReadZettelUseCase") as mock_reader:
            mock_reader.return_value.execute.return_value = note

            params = ImportNoteParams(paths=[note_file])
            cmd = CommandImportNote(
                params=params,
                path_zettelkasten=zettelkasten_dir,
                repo=repo,
                formatter=formatter,
            )
            result = cmd.execute()

        assert not result.success
        assert f"{output_path} already exists" in result.warnings
        assert output_path.read_text(encoding="utf-8") == "old"

    def test_removes_original(
        self,
        note_file: Path,
        zettelkasten_dir: Path,
        deps: tuple[MagicMock, MagicMock],
    ) -> None:
        repo, formatter = deps
        note = _make_note()

        with (
            patch("bim.commands.import_note.import_note.ReadZettelUseCase") as mock_reader,
            patch("bim.commands.import_note.import_note.PrintZettelUseCase") as mock_formatter,
        ):
            mock_reader.return_value.execute.return_value = note
            mock_formatter.return_value.execute.return_value = "formatted content"

            params = ImportNoteParams(paths=[note_file], remove_original=True)
            cmd = CommandImportNote(
                params=params,
                path_zettelkasten=zettelkasten_dir,
                repo=repo,
                formatter=formatter,
            )
            result = cmd.execute()

        assert result.success
        assert not note_file.exists()

    def test_batch_imports_all(
        self,
        tmp_path: Path,
        zettelkasten_dir: Path,
        deps: tuple[MagicMock, MagicMock],
    ) -> None:
        repo, formatter = deps
        a = tmp_path / "a.md"
        b = tmp_path / "b.md"
        a.write_text("# A", encoding="utf-8")
        b.write_text("# B", encoding="utf-8")
        note_a = _make_note(note_id="1")
        note_b = _make_note(note_id="2")

        with (
            patch("bim.commands.import_note.import_note.ReadZettelUseCase") as mock_reader,
            patch("bim.commands.import_note.import_note.PrintZettelUseCase") as mock_formatter,
        ):
            mock_reader.return_value.execute.side_effect = [note_a, note_b]
            mock_formatter.return_value.execute.return_value = "formatted content"

            params = ImportNoteParams(paths=[a, b])
            cmd = CommandImportNote(
                params=params,
                path_zettelkasten=zettelkasten_dir,
                repo=repo,
                formatter=formatter,
            )
            result = cmd.execute()

        assert result.success
        assert result.metadata["imported_count"] == 2
        assert (zettelkasten_dir / "1.md").is_file()
        assert (zettelkasten_dir / "2.md").is_file()

    def test_force_overwrite_write_failure_leaves_existing_note_untouched(
        self,
        note_file: Path,
        zettelkasten_dir: Path,
        deps: tuple[MagicMock, MagicMock],
    ) -> None:
        """os.replace failure during the atomic write leaves the pre-existing note byte-for-byte intact."""
        repo, formatter = deps
        note = _make_note()
        output_path = zettelkasten_dir / f"{note.id}.md"
        output_path.write_text("old", encoding="utf-8")

        with (
            patch("bim.commands.import_note.import_note.ReadZettelUseCase") as mock_reader,
            patch("bim.commands.import_note.import_note.PrintZettelUseCase") as mock_formatter,
            patch(
                "buvis.pybase.filesystem.atomic_write.os.replace",
                side_effect=OSError("disk full"),
            ),
        ):
            mock_reader.return_value.execute.return_value = note
            mock_formatter.return_value.execute.return_value = "formatted content"

            params = ImportNoteParams(paths=[note_file], force=True)
            cmd = CommandImportNote(
                params=params,
                path_zettelkasten=zettelkasten_dir,
                repo=repo,
                formatter=formatter,
            )

            with pytest.raises(OSError):
                cmd.execute()

        assert output_path.read_text(encoding="utf-8") == "old"


def _write_dated_note(path: Path, zettel: str, title: str, when: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(with_date(zettel, when).replace("Original Title", title), encoding="utf-8")
    return path


def _import(paths: list[Path], zettelkasten: Path, *, remove_original: bool = True):
    return CommandImportNote(
        params=ImportNoteParams(paths=paths, remove_original=remove_original),
        path_zettelkasten=zettelkasten,
        repo=MarkdownZettelRepository(),
        formatter=get_formatter(),
    ).execute()


class TestCommandImportNoteDateRange:
    @DATE_RANGE_THREE_ZONES
    def test_import_date_range_warns_keeps_original_and_imports_the_rest(
        self, tmp_path: Path, minimal_zettel: str, zettelkasten_dir: Path, zone, other_zone, value, near, message
    ) -> None:
        set_naive_timezone(zone)
        inbox = tmp_path / "inbox"
        bad = _write_dated_note(inbox / "note.md", minimal_zettel, "Far Title", value.isoformat())
        missing = inbox / "missing.md"
        good = _write_dated_note(inbox / "note-ok.md", minimal_zettel, "Near Title", near.isoformat())
        bad_other = _write_dated_note(inbox / "other.md", minimal_zettel, "Other Title", value.isoformat())
        bad_bytes, bad_other_bytes = bad.read_bytes(), bad_other.read_bytes()

        result = _import([bad, missing, good, bad_other], zettelkasten_dir)

        imported = list(zettelkasten_dir.iterdir())
        assert len(imported) == 1
        assert "Near Title" in imported[0].read_text(encoding="utf-8")
        assert result.success is True
        assert result.metadata == {"imported_count": 1}
        assert result.output == f"Imported note-ok.md as {imported[0].name}\nRemoved {good}"
        assert result.warnings == [
            f"note.md: {message}",
            f"{missing} doesn't exist",
            f"other.md: {message}",
        ]
        assert not good.exists()
        assert bad.read_bytes() == bad_bytes
        assert bad_other.read_bytes() == bad_other_bytes
        assert sorted(p.name for p in inbox.iterdir()) == ["note.md", "other.md"]

    @DATE_RANGE_THREE_ZONES
    def test_import_date_range_single_failing_note_reports_failure_and_keeps_original(
        self, tmp_path: Path, minimal_zettel: str, zettelkasten_dir: Path, zone, other_zone, value, near, message
    ) -> None:
        set_naive_timezone(zone)
        note = _write_dated_note(tmp_path / "inbox" / "note.md", minimal_zettel, "Far Title", value.isoformat())
        original = note.read_bytes()

        result = _import([note], zettelkasten_dir)

        assert result.success is False
        assert result.error == f"note.md: {message}"
        assert result.warnings == [f"note.md: {message}"]
        assert list(zettelkasten_dir.iterdir()) == []
        assert note.read_bytes() == original
        assert sorted(p.name for p in note.parent.iterdir()) == ["note.md"]

        # Same note, a zone where the instant fits: the configured zone decides the outcome.
        set_naive_timezone(other_zone)
        accepted = _import([note], zettelkasten_dir)

        imported = list(zettelkasten_dir.iterdir())
        assert accepted.success is True
        assert accepted.metadata == {"imported_count": 1}
        assert accepted.output == f"Imported note.md as {imported[0].name}\nRemoved {note}"
        assert len(imported) == 1
        assert not note.exists()

    @pytest.mark.parametrize(
        "write_error",
        [OSError("disk full"), UnicodeEncodeError("utf-8", "x", 0, 1, "surrogate")],
        ids=["oserror", "unicode-encode-error"],
    )
    def test_import_date_range_write_error_propagates(
        self, tmp_path: Path, minimal_zettel: str, zettelkasten_dir: Path, write_error: Exception
    ) -> None:
        inbox = tmp_path / "inbox"
        bad = _write_dated_note(inbox / "note.md", minimal_zettel, "Far Title", "9999-12-31T23:59:59+00:00")
        good = _write_dated_note(inbox / "note-ok.md", minimal_zettel, "Near Title", "9999-12-31T22:59:59+00:00")
        bad_bytes, good_bytes = bad.read_bytes(), good.read_bytes()

        with (
            patch(f"{_IMPORT_MODULE}.atomic_write_text", side_effect=write_error),
            pytest.raises(type(write_error)) as excinfo,
        ):
            _import([bad, good], zettelkasten_dir)

        assert excinfo.value is write_error
        assert (bad.read_bytes(), good.read_bytes()) == (bad_bytes, good_bytes)
        assert list(zettelkasten_dir.iterdir()) == []

    @pytest.mark.parametrize("probe_type", [RuntimeError, TypeError, KeyError, AttributeError])
    def test_import_date_range_guard_lets_runtime_error_propagate(
        self, tmp_path: Path, minimal_zettel: str, zettelkasten_dir: Path, probe_type: type[Exception]
    ) -> None:
        inbox = tmp_path / "inbox"
        a = _write_dated_note(inbox / "a.md", minimal_zettel, "A Title", "2024-01-15T10:30:00+00:00")
        b = _write_dated_note(inbox / "b.md", minimal_zettel, "B Title", "2024-01-16T10:30:00+00:00")
        a_bytes, b_bytes = a.read_bytes(), b.read_bytes()
        probe = probe_type("x")

        with (
            patch(f"{_IMPORT_MODULE}.PrintZettelUseCase") as mock_printer,
            pytest.raises(probe_type) as excinfo,
        ):
            mock_printer.return_value.execute.side_effect = [ValueError("out of range"), probe]
            _import([a, b], zettelkasten_dir)

        assert excinfo.value is probe
        assert (a.read_bytes(), b.read_bytes()) == (a_bytes, b_bytes)
        assert list(zettelkasten_dir.iterdir()) == []

    # Unreadable loads now warn and skip; save failures still propagate.
    @pytest.mark.parametrize("message", ["bad yaml", "Failed to parse metadata: bad id"])
    def test_import_date_range_guard_skips_note_whose_load_raises_value_error_with_a_warning(
        self, tmp_path: Path, minimal_zettel: str, zettelkasten_dir: Path, message: str
    ) -> None:
        inbox = tmp_path / "inbox"
        good = _write_dated_note(inbox / "a.md", minimal_zettel, "A Title", "2024-01-15T10:30:00+00:00")
        note = _write_dated_note(inbox / "b.md", minimal_zettel, "B Title", "2024-01-16T10:30:00+00:00")
        original = note.read_bytes()

        with patch.object(MarkdownZettelRepository, "find_by_location", fail_on_b(ValueError(message))):
            alone = _import([note], zettelkasten_dir)
            assert list(zettelkasten_dir.iterdir()) == []
            mixed = _import([good, note], zettelkasten_dir)

        assert alone.success is False
        assert alone.error == f"b.md: {message}"
        assert alone.warnings == [f"b.md: {message}"]
        assert mixed.success is True
        assert mixed.metadata == {"imported_count": 1}
        assert mixed.warnings == [f"b.md: {message}"]
        assert note.read_bytes() == original
        assert sorted(p.name for p in inbox.iterdir()) == ["b.md"]
        imported = list(zettelkasten_dir.iterdir())
        assert len(imported) == 1
        assert "A Title" in imported[0].read_text(encoding="utf-8")
