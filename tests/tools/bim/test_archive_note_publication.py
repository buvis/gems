from __future__ import annotations

import errno
import os
from pathlib import Path
from unittest.mock import patch

import pytest
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)

from tests.tools.bim.test_archive_note_safety import _move

_NOTES = {"first.md": "First Title", "second.md": "Second Title"}


def _folders(root: Path, undo: bool) -> tuple[Path, Path]:
    archive = root / "archive"
    zettelkasten = root / "zettelkasten"
    archive.mkdir()
    zettelkasten.mkdir()
    return (archive, zettelkasten) if undo else (zettelkasten, archive)


def _write_note(path: Path, zettel: str, title: str, *, processed: bool) -> Path:
    state = f"processed: {str(processed).lower()}"
    content = zettel.replace("Original Title", title).replace("processed: false", state)
    path.write_text(f"{content}\nLast line of {title}.\n", encoding="utf-8")
    return path


def _move_without_hard_links(root: Path, zettel: str, undo: bool) -> CommandResult:
    """Move two notes while os.link is unsupported and check both published copies."""
    source, target = _folders(root, undo)
    notes = [_write_note(source / name, zettel, title, processed=undo) for name, title in _NOTES.items()]
    neighbour = target / "old-first.md"
    neighbour.write_bytes(b"A similar name does not occupy the destination.")
    linked: list[Path] = []

    def unsupported_link(_src: object, dst: str | Path, **_kwargs: object) -> None:
        linked.append(Path(dst))
        raise OSError(errno.ENOTSUP, "hard links unavailable")

    with patch.object(os, "link", new=unsupported_link):
        result = _move(root, notes, undo, MarkdownZettelRepository())

    assert {target / name for name in _NOTES} <= set(linked)
    assert list(source.iterdir()) == []
    assert sorted(p.name for p in target.iterdir()) == ["first.md", "old-first.md", "second.md"]
    assert neighbour.read_bytes() == b"A similar name does not occupy the destination."
    for name, title in _NOTES.items():
        metadata = MarkdownZettelRepository().find_by_location(str(target / name)).get_data().metadata
        assert metadata["title"] == title
        assert metadata["tags"] == ["alpha", "beta"]
        assert metadata["processed"] is not undo
        published = (target / name).read_text(encoding="utf-8")
        body = [line for line in published.splitlines() if line][-2:]
        assert body == ["Some body text.", f"Last line of {title}."]
    return result


class TestPublicationWithoutHardLinks:
    def test_archive_publishes_when_hard_links_are_unsupported(self, tmp_path: Path, minimal_zettel: str) -> None:
        result = _move_without_hard_links(tmp_path, minimal_zettel, undo=False)

        assert result.success is True
        assert result.warnings == []
        assert result.metadata["count"] == 2
        assert result.output == "Archived first.md\nArchived second.md"

    def test_undo_publishes_when_hard_links_are_unsupported(self, tmp_path: Path, minimal_zettel: str) -> None:
        result = _move_without_hard_links(tmp_path, minimal_zettel, undo=True)

        assert result.success is True
        assert result.warnings == []
        assert result.metadata["count"] == 2
        assert result.output == "Unarchived first.md\nUnarchived second.md"

    @pytest.mark.parametrize("undo", [False, True])
    @pytest.mark.parametrize("name", list(_NOTES))
    def test_fallback_publication_keeps_a_destination_created_during_publication(
        self, tmp_path: Path, minimal_zettel: str, undo: bool, name: str
    ) -> None:
        source, target = _folders(tmp_path, undo)
        note = _write_note(source / name, minimal_zettel, _NOTES[name], processed=undo)
        original = note.read_bytes()
        destination = target / name
        competitor = f"Another process published {name}.".encode()

        def occupy_then_fail(_src: object, dst: str | Path, **_kwargs: object) -> None:
            if Path(dst) == destination:
                destination.write_bytes(competitor)
            raise OSError(errno.ENOTSUP, "hard links unavailable")

        with patch.object(os, "link", new=occupy_then_fail):
            result = _move(tmp_path, [note], undo, MarkdownZettelRepository())

        assert result.success is False
        assert result.warnings == [f"{name}: destination already exists: {destination}"]
        assert result.error == result.warnings[0]
        assert note.read_bytes() == original
        assert destination.read_bytes() == competitor
        assert [p.name for p in target.iterdir()] == [name]
