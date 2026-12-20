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

    def save(target, *args, **kwargs) -> None:
        Path(target.get_data().file_path).write_text("# Test", encoding="utf-8")

    repo.save.side_effect = save
    return repo, zettel, data


class TestCommandArchiveNote:
    @pytest.mark.parametrize("name", ["first.md", "second.md"])
    def test_refuses_to_archive_a_note_already_in_the_archive(self, tmp_path: Path, name: str) -> None:
        archive = tmp_path / "archive"
        archive.mkdir()
        note = archive / name
        note.write_text("keep this note", encoding="utf-8")
        repo = MagicMock()

        result = CommandArchiveNote(
            params=ArchiveNoteParams(paths=[note]), path_archive=archive, path_zettelkasten=tmp_path, repo=repo
        ).execute()

        assert result.success is False
        assert result.error == f"{note} is already in the archive"
        repo.find_by_location.assert_not_called()
        assert note.read_text(encoding="utf-8") == "keep this note"

    @pytest.mark.parametrize("name", ["first.md", "second.md"])
    def test_refuses_to_unarchive_a_note_already_in_the_zettelkasten(self, tmp_path: Path, name: str) -> None:
        note = tmp_path / name
        note.write_text("keep this note", encoding="utf-8")
        repo = MagicMock()

        result = CommandArchiveNote(
            params=ArchiveNoteParams(paths=[note], undo=True),
            path_archive=tmp_path / "archive",
            path_zettelkasten=tmp_path,
            repo=repo,
        ).execute()

        assert result.success is False
        assert result.error == f"{note} is already in the zettelkasten"
        repo.find_by_location.assert_not_called()
        assert note.read_text(encoding="utf-8") == "keep this note"

    @pytest.mark.parametrize("undo", [False, True])
    def test_already_archived_note_beside_a_real_one_is_a_warning(
        self, tmp_path: Path, minimal_zettel: str, undo: bool
    ) -> None:
        archive = tmp_path / "archive"
        archive.mkdir()
        source, target = (archive, tmp_path) if undo else (tmp_path, archive)
        refused = target / "first.md"
        valid = source / "second.md"
        refused.write_text(minimal_zettel, encoding="utf-8")
        valid.write_text(
            minimal_zettel.replace("Original Title", "Another title").replace("processed: false", "processed: true"),
            encoding="utf-8",
        )
        original = refused.read_bytes()

        result = CommandArchiveNote(
            params=ArchiveNoteParams(paths=[refused, valid], undo=undo),
            path_archive=archive,
            path_zettelkasten=tmp_path,
            repo=MarkdownZettelRepository(),
        ).execute()

        direction = "zettelkasten" if undo else "archive"
        assert result.success is True
        assert result.metadata["count"] == 1
        assert result.warnings == [f"{refused} is already in the {direction}"]
        assert refused.read_bytes() == original
        assert not valid.exists()
        metadata = MarkdownZettelRepository().find_by_location(str(target / valid.name)).get_data().metadata
        assert metadata["title"] == "Another title"
        assert metadata["processed"] is not undo

    @pytest.mark.parametrize("note_type", ["note", "project"])
    def test_archives_note(
        self,
        zettel_file: Path,
        tmp_path: Path,
        repo_mocks: tuple[MagicMock, MagicMock, MagicMock],
        note_type: str,
    ) -> None:
        repo, _zettel, data = repo_mocks
        data.metadata = {"type": note_type}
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
        if note_type == "project":
            assert data.metadata["completed"] is True

    def test_archives_two_notes_and_reports_both_in_order(self, tmp_path: Path, minimal_zettel: str) -> None:
        notes = [tmp_path / "a.md", tmp_path / "b.md"]
        for note in notes:
            note.write_text(minimal_zettel, encoding="utf-8")

        result = _archive(tmp_path, notes)

        assert result.success is True
        assert result.metadata["count"] == 2
        assert result.output == "Archived a.md\nArchived b.md"
        assert result.warnings == []
        assert _archived(tmp_path) == ["a.md", "b.md"]
        for note in notes:
            assert not note.exists()
            saved = MarkdownZettelRepository().find_by_location(str(tmp_path / "archive" / note.name)).get_data()
            metadata = saved.metadata
            assert metadata["title"] == "Original Title"
            assert metadata["processed"] is True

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
        zettelkasten_dir.mkdir()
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

    # Load ValueError now warns and skips; the batch regression covers that contract.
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

        # Save OSError is now a per-note failure; BaseException must still escape.
        if isinstance(exc, OSError):
            with patch.object(MarkdownZettelRepository, method, side_effect=exc):
                result = _archive(tmp_path, [note])
            assert result.success is False
            assert result.error == f"{note.name}: {exc}"
            assert result.warnings == [f"{note.name}: {exc}"]
            assert note.read_bytes() == original
            return

        with patch.object(MarkdownZettelRepository, method, side_effect=exc), pytest.raises(type(exc)) as raised:
            _archive(tmp_path, [note])

        assert raised.value is exc
        assert note.read_bytes() == original
        assert _archived(tmp_path) == []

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
