from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from bim.commands.delete_note.delete_note import CommandDeleteNote
from bim.params.delete_note import DeleteNoteParams
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)

from tests.tools.bim.unreadable_note_helpers import MALFORMED_BYTES, load_error


@pytest.fixture
def zettel_file(tmp_path: Path) -> Path:
    p = tmp_path / "202401151030 Test note.md"
    p.write_text("# Test", encoding="utf-8")
    return p


def _make_repo_for_delete(zettel_file: Path) -> MagicMock:
    data = MagicMock()
    data.file_path = str(zettel_file)
    zettel = MagicMock()
    zettel.get_data.return_value = data
    repo = MagicMock()
    repo.find_by_location.return_value = zettel

    def _delete(target) -> None:
        Path(target.get_data().file_path).unlink()

    repo.delete.side_effect = _delete
    return repo


class TestCommandDeleteNote:
    def test_deletes_file(self, zettel_file: Path) -> None:
        repo = _make_repo_for_delete(zettel_file)
        cmd = CommandDeleteNote(params=DeleteNoteParams(paths=[zettel_file]), repo=repo)
        result = cmd.execute()
        assert result.success
        assert result.metadata["deleted_count"] == 1
        assert not zettel_file.exists()

    def test_missing_file(self, tmp_path: Path) -> None:
        missing = tmp_path / "nope.md"
        repo = MagicMock()
        cmd = CommandDeleteNote(params=DeleteNoteParams(paths=[missing]), repo=repo)
        result = cmd.execute()
        assert not result.success
        assert f"{missing} doesn't exist" in result.warnings
        repo.find_by_location.assert_not_called()

    def test_malformed_front_matter_note_is_skipped_and_kept(self, tmp_path: Path, parser: str) -> None:
        good = tmp_path / "a.md"
        good.write_text("---\nid: 202401151030\ntitle: Good\n---\n\n# Good\n", encoding="utf-8")
        note = tmp_path / "b.md"
        note.write_bytes(MALFORMED_BYTES)
        message = load_error(note)

        alone = CommandDeleteNote(DeleteNoteParams(paths=[note], force=True), repo=MarkdownZettelRepository()).execute()
        mixed = CommandDeleteNote(
            DeleteNoteParams(paths=[good, note], force=True), repo=MarkdownZettelRepository()
        ).execute()

        assert alone.success is False
        assert alone.error == f"b.md: {message}"
        assert alone.warnings == [f"b.md: {message}"]
        assert mixed.success is True
        assert mixed.warnings == [f"b.md: {message}"]
        assert mixed.metadata["deleted_count"] == 1
        assert not good.exists()
        assert note.read_bytes() == MALFORMED_BYTES

    def test_delete_value_error_escapes(self, tmp_path: Path, parser: str) -> None:
        note = tmp_path / "a.md"
        note.write_text("---\nid: 202401151030\ntitle: Good\n---\n\n# Good\n", encoding="utf-8")
        original = note.read_bytes()

        exc = ValueError("delete refused")
        with (
            patch.object(MarkdownZettelRepository, "delete", side_effect=exc),
            pytest.raises(ValueError) as raised,
        ):
            CommandDeleteNote(DeleteNoteParams(paths=[note], force=True), repo=MarkdownZettelRepository()).execute()

        assert raised.value is exc
        assert note.read_bytes() == original

    @pytest.fixture
    def unremovable_note(self, tmp_path: Path, minimal_zettel: str, monkeypatch: pytest.MonkeyPatch) -> Path:
        blocked = tmp_path / "blocked"
        blocked.mkdir()
        note = blocked / "b.md"
        note.write_text(minimal_zettel, encoding="utf-8")
        unlink = Path.unlink

        def deny_unlink(path: Path, missing_ok: bool = False) -> None:
            if path.parent == blocked:
                raise PermissionError("delete denied")
            unlink(path, missing_ok=missing_ok)

        monkeypatch.setattr(Path, "unlink", deny_unlink)
        return note

    def test_batch_skips_unremovable_note_and_deletes_the_rest(
        self, tmp_path: Path, minimal_zettel: str, unremovable_note: Path
    ) -> None:
        first = tmp_path / "a.md"
        last = tmp_path / "c.md"
        first.write_text(minimal_zettel, encoding="utf-8")
        last.write_text(minimal_zettel, encoding="utf-8")
        original = unremovable_note.read_bytes()

        params = DeleteNoteParams(paths=[first, unremovable_note, last], force=True)
        result = CommandDeleteNote(params=params, repo=MarkdownZettelRepository()).execute()

        assert result.success is True
        assert result.metadata == {"deleted_count": 2}
        assert result.warnings == ["b.md: delete denied"]
        assert not first.exists()
        assert not last.exists()
        assert unremovable_note.read_bytes() == original

    def test_batch_fails_when_no_note_can_be_deleted(self, unremovable_note: Path) -> None:
        original = unremovable_note.read_bytes()
        params = DeleteNoteParams(paths=[unremovable_note], force=True)

        result = CommandDeleteNote(params=params, repo=MarkdownZettelRepository()).execute()

        assert result.success is False
        assert result.error == "b.md: delete denied"
        assert result.warnings == ["b.md: delete denied"]
        assert not (result.metadata or {}).get("deleted_count")
        assert unremovable_note.read_bytes() == original
