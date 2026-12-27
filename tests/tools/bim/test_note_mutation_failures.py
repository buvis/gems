from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from bim.commands.archive_note.archive_note import CommandArchiveNote
from bim.commands.delete_note.delete_note import CommandDeleteNote
from bim.commands.edit_note.edit_note import CommandEditNote
from bim.params.archive_note import ArchiveNoteParams
from bim.params.delete_note import DeleteNoteParams
from bim.params.edit_note import EditNoteParams
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)


def _execute(action: str, root: Path, paths: list[Path], repo: MarkdownZettelRepository) -> CommandResult:
    if action == "edit":
        return CommandEditNote(
            params=EditNoteParams(paths=paths, changes={"title": "Changed title"}), repo=repo
        ).execute()
    if action == "delete":
        return CommandDeleteNote(params=DeleteNoteParams(paths=paths), repo=repo).execute()
    return CommandArchiveNote(
        params=ArchiveNoteParams(paths=paths, undo=action == "undo"),
        path_archive=root / "archive",
        path_zettelkasten=root / "zettelkasten",
        repo=repo,
    ).execute()


@pytest.mark.parametrize("action", ["edit", "delete", "archive", "undo"])
@pytest.mark.parametrize("message", ["disk full", "permission denied"])
@pytest.mark.parametrize("mixed", [False, True])
def test_io_failure_keeps_failed_note_and_continues_batch(
    tmp_path: Path, minimal_zettel: str, action: str, message: str, mixed: bool
) -> None:
    folder = tmp_path / ("archive" if action == "undo" else "zettelkasten")
    folder.mkdir()
    (tmp_path / ("zettelkasten" if action == "undo" else "archive")).mkdir()
    failed = folder / "same-prefix.md"
    good = folder / "same-prefix-extra.md"
    failed.write_text(minimal_zettel.replace("type: note", "type: project"), encoding="utf-8")
    good.write_text(
        minimal_zettel.replace("Original Title", "Another title").replace("processed: false", "processed: true"),
        encoding="utf-8",
    )
    original = failed.read_bytes()
    repo = MarkdownZettelRepository()
    method = "delete" if action == "delete" else "save"
    real_method = getattr(repo, method)

    def fail_one(zettel, *args, **kwargs):
        if zettel.get_data().metadata["type"] == "project":
            raise OSError(message)
        return real_method(zettel, *args, **kwargs)

    with patch.object(repo, method, side_effect=fail_one):
        result = _execute(action, tmp_path, [failed, good] if mixed else [failed], repo)

    assert result.success is mixed
    assert result.warnings == [f"{failed.name}: {message}"]
    assert failed.read_bytes() == original
    if not mixed:
        assert result.error == f"{failed.name}: {message}"
    else:
        count = {"edit": "updated_count", "delete": "deleted_count"}.get(action, "count")
        assert result.metadata[count] == 1
        if action == "edit":
            assert repo.find_by_location(str(good)).get_data().metadata["title"] == "Changed title"
        else:
            assert not good.exists()
            if action != "delete":
                target = tmp_path / ("zettelkasten" if action == "undo" else "archive") / good.name
                metadata = repo.find_by_location(str(target)).get_data().metadata
                assert metadata["title"] == "Another title"
                assert metadata["processed"] is (action != "undo")


@pytest.mark.parametrize("action", ["delete", "archive", "undo"])
@pytest.mark.parametrize("exc", [KeyboardInterrupt(), SystemExit(7)])
def test_remove_base_exception_escapes_and_keeps_source(
    tmp_path: Path, minimal_zettel: str, action: str, exc: BaseException
) -> None:
    folder = tmp_path / ("archive" if action == "undo" else "zettelkasten")
    folder.mkdir()
    (tmp_path / ("zettelkasten" if action == "undo" else "archive")).mkdir()
    source = folder / "note.md"
    source.write_text(minimal_zettel, encoding="utf-8")
    original = source.read_bytes()
    repo = MarkdownZettelRepository()

    with patch.object(repo, "delete", side_effect=exc), pytest.raises(type(exc)) as raised:
        _execute(action, tmp_path, [source], repo)

    assert raised.value is exc
    assert source.read_bytes() == original
