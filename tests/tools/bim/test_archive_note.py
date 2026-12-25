from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

import pytest
from bim.commands.archive_note.archive_note import CommandArchiveNote
from bim.params.archive_note import ArchiveNoteParams
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.domain.entities.zettel.zettel import Zettel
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


def _archive(vault: Path, paths: list[Path], *, undo: bool = False) -> CommandResult:
    return CommandArchiveNote(
        params=ArchiveNoteParams(paths=paths, undo=undo),
        path_archive=vault / "archive",
        path_zettelkasten=vault,
        repo=MarkdownZettelRepository(),
    ).execute()


def _archived(vault: Path) -> list[str]:
    archive = vault / "archive"
    return sorted(p.name for p in archive.iterdir()) if archive.exists() else []


def _fail_unlink(monkeypatch: pytest.MonkeyPatch, failures: dict[Path, OSError]) -> None:
    unlink = Path.unlink

    def unlink_note(path: Path, missing_ok: bool = False) -> None:
        if path in failures:
            raise failures[path]
        unlink(path, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink_note)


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
    repo.save.side_effect = lambda _: Path(data.file_path).write_text("# Test", encoding="utf-8")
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
        "exc",
        [KeyboardInterrupt(), RuntimeError("x")],
        ids=["save-keyboard-interrupt", "save-runtime-error"],
    )
    def test_archive_date_range_handling_lets_other_save_errors_escape(
        self, tmp_path: Path, minimal_zettel: str, exc: BaseException
    ) -> None:
        note = _note(tmp_path, "in-range.md", minimal_zettel, "2024-01-15T10:30:00+00:00")
        original = note.read_bytes()

        with patch.object(MarkdownZettelRepository, "save", side_effect=exc), pytest.raises(type(exc)) as raised:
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


class TestArchiveNoteWriteFailures:
    @pytest.mark.parametrize(("undo", "action"), [(False, "Archived"), (True, "Unarchived")])
    def test_source_unlink_failure_rolls_back_copy_and_continues(
        self, tmp_path: Path, minimal_zettel: str, monkeypatch: pytest.MonkeyPatch, undo: bool, action: str
    ) -> None:
        archive = tmp_path / "archive"
        archive.mkdir()
        source, destination = (archive, tmp_path) if undo else (tmp_path, archive)
        first = _note(source, "a.md", minimal_zettel, "2024-01-15T10:30:00+00:00")
        blocked = _note(source, "b.md", minimal_zettel, "2024-01-16T10:30:00+00:00")
        last = _note(source, "c.md", minimal_zettel, "2024-01-17T10:30:00+00:00")
        original = blocked.read_bytes()
        _fail_unlink(monkeypatch, {blocked: PermissionError("source directory is read-only")})

        result = _archive(tmp_path, [first, blocked, last], undo=undo)

        assert result.success is True
        assert result.metadata["count"] == 2
        assert result.output == f"{action} a.md\n{action} c.md"
        assert result.warnings == ["b.md: source directory is read-only"]
        assert blocked.read_bytes() == original
        assert sorted(path.name for path in source.glob("*.md")) == ["b.md"]
        assert sorted(path.name for path in destination.glob("*.md")) == ["a.md", "c.md"]

    def test_archive_batch_with_every_remove_failed_returns_failed_result(
        self, tmp_path: Path, minimal_zettel: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        first = _note(tmp_path, "a.md", minimal_zettel, "2024-01-15T10:30:00+00:00")
        last = _note(tmp_path, "b.md", minimal_zettel, "2024-01-16T10:30:00+00:00")
        _fail_unlink(monkeypatch, {first: OSError("first unlink failed"), last: OSError("last unlink failed")})

        result = _archive(tmp_path, [first, last])

        assert result.success is False
        assert result.warnings == ["a.md: first unlink failed", "b.md: last unlink failed"]
        assert result.error == "\n".join(result.warnings)
        assert first.is_file()
        assert last.is_file()
        assert _archived(tmp_path) == []

    def test_archive_destination_mkdir_failure_returns_failed_result(self, tmp_path: Path, minimal_zettel: str) -> None:
        archive = tmp_path / "archive"
        archive.write_text("blocks directory creation", encoding="utf-8")
        note = _note(tmp_path, "a.md", minimal_zettel, "2024-01-15T10:30:00+00:00")
        original = note.read_bytes()
        with pytest.raises(FileExistsError) as mkdir_error:
            archive.mkdir(parents=True, exist_ok=True)

        result = _archive(tmp_path, [note])

        assert result.success is False
        assert result.warnings == [f"a.md: {mkdir_error.value}"]
        assert result.error == result.warnings[0]
        assert note.read_bytes() == original
        assert archive.read_text(encoding="utf-8") == "blocks directory creation"

    def test_archive_preserves_existing_destination_and_source(self, tmp_path: Path, minimal_zettel: str) -> None:
        archive = tmp_path / "archive"
        archive.mkdir()
        note = _note(tmp_path, "a.md", minimal_zettel, "2024-01-15T10:30:00+00:00")
        dest = _note(archive, "a.md", minimal_zettel, "2024-01-16T10:30:00+00:00", "Existing Title")
        source_bytes = note.read_bytes()
        destination_bytes = dest.read_bytes()

        result = _archive(tmp_path, [note])

        assert result.success is False
        (warning,) = result.warnings
        assert warning.startswith("a.md:")
        assert "destination already exists" in warning
        assert result.error == warning
        assert note.read_bytes() == source_bytes
        assert dest.read_bytes() == destination_bytes

    def test_archive_keeps_a_destination_published_during_save(
        self, tmp_path: Path, minimal_zettel: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        other_dir = tmp_path / "other"
        other_dir.mkdir()
        note = _note(tmp_path, "a.md", minimal_zettel, "2024-01-15T10:30:00+00:00")
        other = _note(other_dir, "a.md", minimal_zettel, "2024-01-16T10:30:00+00:00", "Other Title")
        original = note.read_bytes()
        save = MarkdownZettelRepository.save

        def save_after_other_move(repo: MarkdownZettelRepository, zettel: Zettel) -> None:
            with monkeypatch.context() as concurrent:
                concurrent.setattr(MarkdownZettelRepository, "save", save)
                assert _archive(tmp_path, [other]).success
            save(repo, zettel)

        monkeypatch.setattr(MarkdownZettelRepository, "save", save_after_other_move)

        result = _archive(tmp_path, [note])

        assert result.success is False
        assert "destination already exists" in result.warnings[0]
        assert note.read_bytes() == original
        assert not other.exists()
        dest = tmp_path / "archive" / "a.md"
        assert MarkdownZettelRepository().find_by_location(str(dest)).get_data().metadata["title"] == "Other Title"

    @pytest.mark.parametrize(
        "replace_after_check", [False, True], ids=["before-identity-check", "after-identity-check"]
    )
    def test_archive_rollback_keeps_a_replacement_destination(
        self, tmp_path: Path, minimal_zettel: str, monkeypatch: pytest.MonkeyPatch, replace_after_check: bool
    ) -> None:
        blocked_dir = tmp_path / "blocked"
        other_dir = tmp_path / "other"
        blocked_dir.mkdir()
        other_dir.mkdir()
        note = _note(blocked_dir, "a.md", minimal_zettel, "2024-01-15T10:30:00+00:00")
        other = _note(other_dir, "a.md", minimal_zettel, "2024-01-16T10:30:00+00:00", "Other Title")
        original = note.read_bytes()
        dest = tmp_path / "archive" / "a.md"
        unlink = Path.unlink
        samestat = os.path.samestat

        def rearchive() -> None:
            assert _archive(tmp_path, [dest], undo=True).success
            assert _archive(tmp_path, [other]).success

        def replace_then_fail(path: Path, missing_ok: bool = False) -> None:
            if path == note:
                if not replace_after_check:
                    rearchive()
                raise PermissionError("source unlink failed")
            unlink(path, missing_ok=missing_ok)

        def replace_after_stat(first: os.stat_result, second: os.stat_result) -> bool:
            matches = samestat(first, second)
            monkeypatch.setattr(os.path, "samestat", samestat)
            rearchive()
            return matches

        monkeypatch.setattr(Path, "unlink", replace_then_fail)
        if replace_after_check:
            monkeypatch.setattr(os.path, "samestat", replace_after_stat)

        result = _archive(tmp_path, [note])

        assert result.success is False
        assert result.warnings == ["a.md: source unlink failed"]
        assert note.read_bytes() == original
        assert not other.exists()
        assert MarkdownZettelRepository().find_by_location(str(dest)).get_data().metadata["title"] == "Other Title"

    def test_archives_long_valid_filename(self, tmp_path: Path, minimal_zettel: str) -> None:
        note = _note(tmp_path, "x" * 237 + ".md", minimal_zettel, "2024-01-15T10:30:00+00:00")

        result = _archive(tmp_path, [note])

        assert result.success is True
        assert not note.exists()
        assert _archived(tmp_path) == [note.name]

    @pytest.mark.parametrize("preserve_mtime", [False, True], ids=["append", "same-size-and-mtime"])
    def test_archive_rollback_keeps_in_place_edits_to_the_published_copy(
        self, tmp_path: Path, minimal_zettel: str, monkeypatch: pytest.MonkeyPatch, preserve_mtime: bool
    ) -> None:
        note = _note(tmp_path, "a.md", minimal_zettel, "2024-01-15T10:30:00+00:00")
        original = note.read_bytes()
        dest = tmp_path / "archive" / "a.md"
        unlink = Path.unlink

        def edit_then_fail(path: Path, missing_ok: bool = False) -> None:
            if path == note:
                if preserve_mtime:
                    before = dest.stat()
                    with dest.open("r+b") as stream:
                        edited = stream.read().replace(b"Some body text.", b"New! body text.")
                        stream.seek(0)
                        stream.write(edited)
                    os.utime(dest, ns=(before.st_atime_ns, before.st_mtime_ns))
                else:
                    with dest.open("ab") as stream:
                        stream.write(b"\nAdded after publish.\n")
                raise OSError("source unlink failed")
            unlink(path, missing_ok=missing_ok)

        monkeypatch.setattr(Path, "unlink", edit_then_fail)

        result = _archive(tmp_path, [note])

        assert result.success is False
        (warning,) = result.warnings
        assert warning.startswith("a.md: source unlink failed. Rollback failed")
        assert "published copy changed" in warning
        assert note.read_bytes() == original
        assert (b"New! body text." if preserve_mtime else b"Added after publish.") in dest.read_bytes()

    def test_archive_rollback_reports_where_it_preserved_a_replacement(
        self, tmp_path: Path, minimal_zettel: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        note = _note(tmp_path, "a.md", minimal_zettel, "2024-01-15T10:30:00+00:00")
        original = note.read_bytes()
        dest = tmp_path / "archive" / "a.md"
        _fail_unlink(monkeypatch, {note: OSError("source unlink failed")})
        rename = Path.rename

        def reoccupy_destination(path: Path, target: Path) -> Path:
            if path != dest:
                return rename(path, target)
            path.unlink()
            path.write_bytes(b"first replacement")
            moved = rename(path, target)
            path.write_bytes(b"second replacement")
            return moved

        monkeypatch.setattr(Path, "rename", reoccupy_destination)

        result = _archive(tmp_path, [note])

        assert result.success is False
        (warning,) = result.warnings
        assert warning.startswith("a.md: source unlink failed. Rollback failed")
        (recovered,) = dest.parent.glob(".bim-rollback-*/note.tmp")
        assert str(recovered) in warning
        assert recovered.read_bytes() == b"first replacement"
        assert dest.read_bytes() == b"second replacement"
        assert note.read_bytes() == original

    def test_archive_counts_move_when_staging_cleanup_fails(
        self, tmp_path: Path, minimal_zettel: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        class CleanupFails(TemporaryDirectory):
            def __exit__(self, *exc: object) -> None:
                self.cleanup()
                raise OSError("staging cleanup failed")

        monkeypatch.setattr("bim.commands.archive_note.archive_note.TemporaryDirectory", CleanupFails)
        note = _note(tmp_path, "a.md", minimal_zettel, "2024-01-15T10:30:00+00:00")

        result = _archive(tmp_path, [note])

        assert result.success is True
        assert result.metadata == {"count": 1}
        assert result.warnings == ["a.md: staging cleanup failed"]
        assert not note.exists()
        assert _archived(tmp_path) == ["a.md"]

    def test_archive_destination_save_failure_keeps_source_and_continues(
        self, tmp_path: Path, minimal_zettel: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        blocked = _note(tmp_path, "b.md", minimal_zettel, "2024-01-16T10:30:00+00:00", "Blocked Title")
        last = _note(tmp_path, "c.md", minimal_zettel, "2024-01-17T10:30:00+00:00")
        original = blocked.read_bytes()
        replace = os.replace

        def replace_note(source: Path, destination: Path) -> None:
            if "Blocked Title" in source.read_text(encoding="utf-8"):
                raise OSError("disk full")
            replace(source, destination)

        monkeypatch.setattr(os, "replace", replace_note)

        result = _archive(tmp_path, [blocked, last])

        assert result.success is True
        assert result.metadata["count"] == 1
        assert result.output == "Archived c.md"
        assert result.warnings == ["b.md: disk full"]
        assert blocked.read_bytes() == original
        assert not last.exists()
        assert _archived(tmp_path) == ["c.md"]

    @pytest.mark.parametrize("recovery_removed", [False, True], ids=["recovery-remains", "recovery-gone"])
    def test_archive_reports_source_and_rollback_errors_in_one_warning_and_continues(
        self, tmp_path: Path, minimal_zettel: str, monkeypatch: pytest.MonkeyPatch, recovery_removed: bool
    ) -> None:
        blocked = _note(tmp_path, "b.md", minimal_zettel, "2024-01-16T10:30:00+00:00")
        last = _note(tmp_path, "c.md", minimal_zettel, "2024-01-17T10:30:00+00:00")
        original = blocked.read_bytes()
        dest = tmp_path / "archive" / "b.md"
        _fail_unlink(monkeypatch, {blocked: OSError("source unlink failed")})
        rename = Path.rename

        def fail_rollback(path: Path, target: Path) -> Path:
            if path == dest:
                if recovery_removed:
                    target.parent.rmdir()
                raise OSError("destination removal failed")
            return rename(path, target)

        monkeypatch.setattr(Path, "rename", fail_rollback)

        result = _archive(tmp_path, [blocked, last])

        assert result.success is True
        assert result.metadata["count"] == 1
        assert result.output == "Archived c.md"
        (warning,) = result.warnings
        assert warning.startswith("b.md: source unlink failed")
        assert str(dest) in warning
        assert "destination removal failed" in warning
        assert blocked.read_bytes() == original
        assert not last.exists()
        assert _archived(tmp_path) == ["b.md", "c.md"]
