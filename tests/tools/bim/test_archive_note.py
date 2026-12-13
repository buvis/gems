from __future__ import annotations

from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from bim.commands.archive_note.archive_note import CommandArchiveNote
from bim.params.archive_note import ArchiveNoteParams
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)
from buvis.pybase.zettel.naive_timezone import set_naive_timezone

from tests.tools.bim.date_range_cases import DATE_RANGE_THREE_ZONES, with_date
from tests.tools.bim.unreadable_note_helpers import MALFORMED_BYTES, fail_on_b, load_error

_LATE = "9999-12-31T23:59:59+00:00"
# One hour earlier is 9999-12-31T23:59:59+01:00 in Prague: the last representable second.
_NEAR = "9999-12-31T22:59:59+00:00"
_PRAGUE_RANGE_MESSAGE = "date 9999-12-31T23:59:59+00:00 is outside the calendar range of time zone Europe/Prague"


def _note(folder: Path, name: str, zettel: str, date: str, title: str = "Original Title") -> Path:
    path = folder / name
    path.write_text(with_date(zettel, date).replace("Original Title", title), encoding="utf-8")
    return path


def _archive(vault: Path, paths: list[Path]) -> CommandResult:
    return CommandArchiveNote(
        params=ArchiveNoteParams(paths=paths),
        path_archive=vault / "archive",
        path_zettelkasten=vault,
        repo=MarkdownZettelRepository(),
    ).execute()


def _archived(vault: Path) -> list[str]:
    archive = vault / "archive"
    return sorted(p.name for p in archive.iterdir()) if archive.exists() else []


@pytest.fixture
def zettel_file(tmp_path: Path) -> Path:
    p = tmp_path / "202401151030 Test note.md"
    p.write_text("# Test", encoding="utf-8")
    return p


@pytest.fixture
def repo_mocks() -> tuple[MagicMock, MagicMock, MagicMock]:
    data = MagicMock()
    data.metadata = {"type": "note"}
    data.file_path = "/tmp/source.md"
    zettel = MagicMock()
    zettel.get_data.return_value = data
    repo = MagicMock()
    repo.find_by_location.return_value = zettel
    return repo, zettel, data


class TestCommandArchiveNote:
    def test_archives_note(
        self,
        zettel_file: Path,
        tmp_path: Path,
        repo_mocks: tuple[MagicMock, MagicMock, MagicMock],
    ) -> None:
        repo, _zettel, data = repo_mocks
        data.file_path = str(zettel_file)
        archive_dir = tmp_path / "archive"
        cmd = CommandArchiveNote(
            params=ArchiveNoteParams(paths=[zettel_file]),
            path_archive=archive_dir,
            path_zettelkasten=tmp_path,
            repo=repo,
        )
        result = cmd.execute()
        assert result.success
        assert result.metadata["count"] == 1
        assert "Archived" in (result.output or "")
        assert data.metadata["processed"] is True

    def test_unarchives_project(
        self,
        zettel_file: Path,
        tmp_path: Path,
        repo_mocks: tuple[MagicMock, MagicMock, MagicMock],
    ) -> None:
        repo, _zettel, data = repo_mocks
        data.metadata = {"type": "project"}
        data.file_path = str(zettel_file)
        archive_dir = tmp_path / "archive"
        zettelkasten_dir = tmp_path / "zettelkasten"
        cmd = CommandArchiveNote(
            params=ArchiveNoteParams(paths=[zettel_file], undo=True),
            path_archive=archive_dir,
            path_zettelkasten=zettelkasten_dir,
            repo=repo,
        )
        result = cmd.execute()
        assert result.success
        assert result.metadata["count"] == 1
        assert "Unarchived" in (result.output or "")
        assert data.metadata["processed"] is False
        assert data.metadata["completed"] is False

    def test_missing_note_is_a_failed_result_not_an_exception(
        self,
        tmp_path: Path,
        repo_mocks: tuple[MagicMock, MagicMock, MagicMock],
    ) -> None:
        repo, _zettel, _data = repo_mocks
        missing = tmp_path / "202401151030 Gone.md"
        cmd = CommandArchiveNote(
            params=ArchiveNoteParams(paths=[missing]),
            path_archive=tmp_path / "archive",
            path_zettelkasten=tmp_path,
            repo=repo,
        )
        result = cmd.execute()
        assert not result.success
        assert result.error == f"{missing} doesn't exist"
        repo.find_by_location.assert_not_called()

    def test_missing_note_beside_a_real_one_is_a_warning(
        self,
        zettel_file: Path,
        tmp_path: Path,
        repo_mocks: tuple[MagicMock, MagicMock, MagicMock],
    ) -> None:
        repo, _zettel, data = repo_mocks
        data.file_path = str(zettel_file)
        missing = tmp_path / "202401151031 Gone.md"
        cmd = CommandArchiveNote(
            params=ArchiveNoteParams(paths=[zettel_file, missing]),
            path_archive=tmp_path / "archive",
            path_zettelkasten=tmp_path,
            repo=repo,
        )
        result = cmd.execute()
        assert result.success
        assert result.metadata["count"] == 1
        assert result.warnings == [f"{missing} doesn't exist"]


class TestArchiveNoteDateRange:
    def test_archive_date_range_keeps_note_and_returns_failed_result(self, tmp_path: Path, minimal_zettel: str) -> None:
        late = _note(tmp_path, "202401151030 Late note.md", minimal_zettel, _LATE)
        original = late.read_bytes()

        result = _archive(tmp_path, [late])

        assert result.success is False
        assert result.error == f"{late.name}: {_PRAGUE_RANGE_MESSAGE}"
        assert result.warnings == [f"{late.name}: {_PRAGUE_RANGE_MESSAGE}"]
        assert late.read_bytes() == original
        assert _archived(tmp_path) == []

    def test_archive_date_range_skips_failing_path_and_archives_the_rest(
        self, tmp_path: Path, minimal_zettel: str
    ) -> None:
        late = _note(tmp_path, "202401151030 Late note.md", minimal_zettel, _LATE, "Late Title")
        original = late.read_bytes()
        edge = _note(tmp_path, "202401151031 Edge note.md", minimal_zettel, _NEAR, "Edge Title")

        result = _archive(tmp_path, [late, edge])

        assert result.success is True
        assert result.metadata["count"] == 1
        assert result.output == f"Archived {edge.name}"
        assert result.warnings == [f"{late.name}: {_PRAGUE_RANGE_MESSAGE}"]
        assert late.read_bytes() == original
        assert not edge.exists()
        assert _archived(tmp_path) == [edge.name]
        saved = MarkdownZettelRepository().find_by_location(str(tmp_path / "archive" / edge.name)).get_data()
        assert saved.metadata["title"] == "Edge Title"
        assert saved.metadata["processed"] is True

    def test_archive_date_range_near_miss_is_archived_without_warning(
        self, tmp_path: Path, minimal_zettel: str
    ) -> None:
        edge = _note(tmp_path, "202401151031 Edge note.md", minimal_zettel, _NEAR)

        result = _archive(tmp_path, [edge])

        assert result.success is True
        assert result.warnings == []
        assert result.metadata["count"] == 1
        assert not edge.exists()
        assert _archived(tmp_path) == [edge.name]

    def test_archive_date_range_error_joins_every_failure(self, tmp_path: Path, minimal_zettel: str) -> None:
        missing = tmp_path / "missing.md"
        prague = _note(tmp_path, "prague-edge.md", minimal_zettel, _LATE)
        late = _note(tmp_path, "half-hour-late.md", minimal_zettel, "9999-12-31T23:30:00+00:00")
        late_message = "date 9999-12-31T23:30:00+00:00 is outside the calendar range of time zone Europe/Prague"

        result = _archive(tmp_path, [missing, prague, late])

        assert result.success is False
        assert result.warnings == [
            f"{missing} doesn't exist",
            f"{prague.name}: {_PRAGUE_RANGE_MESSAGE}",
            f"{late.name}: {late_message}",
        ]
        assert result.error == "\n".join(result.warnings)
        assert prague.exists()
        assert late.exists()
        assert _archived(tmp_path) == []

    def test_archive_date_range_undo_keeps_note_in_archive_and_returns_failed_result(
        self, tmp_path: Path, minimal_zettel: str
    ) -> None:
        archive = tmp_path / "archive"
        archive.mkdir()
        zettelkasten = tmp_path / "zettelkasten"
        zettelkasten.mkdir()
        late = _note(archive, "202401151030 Late note.md", minimal_zettel, _LATE)
        original = late.read_bytes()

        result = CommandArchiveNote(
            params=ArchiveNoteParams(paths=[late], undo=True),
            path_archive=archive,
            path_zettelkasten=zettelkasten,
            repo=MarkdownZettelRepository(),
        ).execute()

        assert result.success is False
        assert result.error == f"{late.name}: {_PRAGUE_RANGE_MESSAGE}"
        assert result.warnings == [f"{late.name}: {_PRAGUE_RANGE_MESSAGE}"]
        assert late.read_bytes() == original
        assert list(zettelkasten.iterdir()) == []

    @DATE_RANGE_THREE_ZONES
    def test_archive_date_range_follows_configured_zone(
        self,
        tmp_path: Path,
        minimal_zettel: str,
        zone: str,
        other_zone: str,
        value: datetime,
        near: datetime,
        message: str,
    ) -> None:
        out = _note(tmp_path, "out-of-range.md", minimal_zettel, value.isoformat())
        original = out.read_bytes()
        edge = _note(tmp_path, "in-range.md", minimal_zettel, near.isoformat())
        set_naive_timezone(zone)

        result = _archive(tmp_path, [out, edge])

        assert result.success is True
        assert result.warnings == [f"{out.name}: {message}"]
        assert out.read_bytes() == original
        assert _archived(tmp_path) == [edge.name]

        set_naive_timezone(other_zone)
        moved = _archive(tmp_path, [out])

        assert moved.success is True
        assert moved.warnings == []
        assert not out.exists()
        assert _archived(tmp_path) == sorted([edge.name, out.name])

    @pytest.mark.parametrize(
        ("method", "exc"),
        [
            ("save", OSError("disk full")),
            ("save", KeyboardInterrupt()),
            ("save", RuntimeError("x")),
        ],
        ids=["save-os-error", "save-keyboard-interrupt", "save-runtime-error"],
    )
    def test_archive_date_range_handling_lets_other_save_errors_escape(
        self, tmp_path: Path, minimal_zettel: str, method: str, exc: BaseException
    ) -> None:
        note = _note(tmp_path, "in-range.md", minimal_zettel, "2024-01-15T10:30:00+00:00")
        original = note.read_bytes()

        with patch.object(MarkdownZettelRepository, method, side_effect=exc), pytest.raises(type(exc)) as raised:
            _archive(tmp_path, [note])

        assert raised.value is exc
        assert note.read_bytes() == original
        assert _archived(tmp_path) == []

    @pytest.mark.parametrize("message", ["broken front matter", "Failed to parse metadata: bad id"])
    def test_archive_load_value_error_is_skipped_with_a_warning(
        self, tmp_path: Path, minimal_zettel: str, message: str
    ) -> None:
        good = _note(tmp_path, "a.md", minimal_zettel, "2024-01-15T10:30:00+00:00")
        note = _note(tmp_path, "b.md", minimal_zettel, "2024-01-16T10:30:00+00:00")
        original = note.read_bytes()

        with patch.object(MarkdownZettelRepository, "find_by_location", fail_on_b(ValueError(message))):
            alone = _archive(tmp_path, [note])
            assert _archived(tmp_path) == []
            mixed = _archive(tmp_path, [good, note])

        assert alone.success is False
        assert alone.error == f"b.md: {message}"
        assert alone.warnings == [f"b.md: {message}"]
        assert mixed.success is True
        assert mixed.warnings == [f"b.md: {message}"]
        assert note.read_bytes() == original
        assert not good.exists()
        assert _archived(tmp_path) == ["a.md"]

    def test_archive_date_range_handling_lets_delete_value_error_escape(
        self, tmp_path: Path, minimal_zettel: str
    ) -> None:
        note = _note(tmp_path, "in-range.md", minimal_zettel, "2024-01-15T10:30:00+00:00")
        original = note.read_bytes()
        exc = ValueError("delete refused")

        with (
            patch.object(MarkdownZettelRepository, "delete", side_effect=exc),
            pytest.raises(ValueError) as raised,
        ):
            _archive(tmp_path, [note])

        assert raised.value is exc
        assert note.read_bytes() == original

    def test_unarchive_skips_malformed_note_and_keeps_it_in_the_archive(
        self, tmp_path: Path, minimal_zettel: str, parser: str
    ) -> None:
        archive, zettelkasten = tmp_path / "archive", tmp_path / "zettelkasten"
        archive.mkdir()
        zettelkasten.mkdir()
        good = _note(archive, "a.md", minimal_zettel, "2024-01-15T10:30:00+00:00")
        note = archive / "b.md"
        note.write_bytes(MALFORMED_BYTES)
        message = load_error(note)

        def unarchive(paths: list[Path]) -> CommandResult:
            params = ArchiveNoteParams(paths=paths, undo=True)
            return CommandArchiveNote(params, archive, zettelkasten, MarkdownZettelRepository()).execute()

        alone = unarchive([note])
        assert list(zettelkasten.iterdir()) == []
        mixed = unarchive([good, note])

        assert alone.success is False
        assert alone.error == f"b.md: {message}"
        assert alone.warnings == [f"b.md: {message}"]
        assert mixed.success is True
        assert mixed.warnings == [f"b.md: {message}"]
        assert mixed.output == "Unarchived a.md"
        assert note.read_bytes() == MALFORMED_BYTES
        assert sorted(p.name for p in zettelkasten.iterdir()) == ["a.md"]
        assert sorted(p.name for p in archive.iterdir()) == ["b.md"]
