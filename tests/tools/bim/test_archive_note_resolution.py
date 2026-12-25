from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)

from tests.tools.bim.test_archive_note_safety import _move, _paths


@pytest.mark.parametrize("undo", [False, True])
def test_destination_symlink_loop_warns_and_continues_batch(tmp_path: Path, minimal_zettel: str, undo: bool) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    original = source.read_bytes()
    destination.symlink_to(destination.name)
    valid = source.with_name("note-valid.md")
    valid.write_text(minimal_zettel.replace("Original Title", "Valid Title"), encoding="utf-8")
    resolve = Path.resolve
    error = f"Symlink loop from '{destination}'"

    def resolve_like_python312(path, *args, **kwargs):
        if path == destination:
            raise RuntimeError(error)
        return resolve(path, *args, **kwargs)

    with patch.object(Path, "resolve", new=resolve_like_python312):
        result = _move(tmp_path, [source, valid], undo, MarkdownZettelRepository())

    assert result.success is True
    assert result.metadata["count"] == 1
    assert result.warnings == [f"{source.name}: {error}"]
    assert source.read_bytes() == original
    assert destination.is_symlink()
    assert destination.readlink() == Path(destination.name)
    assert not valid.exists()
    moved = destination.with_name(valid.name)
    assert "title: Valid Title" in moved.read_text(encoding="utf-8")
    assert sorted(p.name for p in destination.parent.iterdir()) == [valid.name, destination.name]


@pytest.mark.parametrize("undo", [False, True])
def test_unexpected_repository_runtime_error_escapes(tmp_path: Path, minimal_zettel: str, undo: bool) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    original = source.read_bytes()
    repo = MarkdownZettelRepository()
    error = RuntimeError("unexpected repository failure")

    with patch.object(repo, "find_by_location", side_effect=error), pytest.raises(RuntimeError) as caught:
        _move(tmp_path, [source], undo, repo)

    assert caught.value is error
    assert source.read_bytes() == original
    assert not destination.exists()
