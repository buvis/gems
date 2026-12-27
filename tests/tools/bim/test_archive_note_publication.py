from __future__ import annotations

import errno
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import pytest
from bim.commands.archive_note import _exclusive_publish
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)

from tests.tools.bim.test_archive_note_safety import (
    _appended_edit,
    _at_source_removal,
    _move,
    _retained_claim,
    _same_size_edit,
)

# name: (title, type, publish)
_NOTES = {
    "first.md": ("First Title", "note", False),
    "second.md": ("Second Title", "project", True),
    "Žluťoučký kůň č. 3.md": ("Třetí poznámka", "note", True),
}
_NEIGHBOUR = b"A similar name does not occupy the destination."


def _folders(root: Path, undo: bool) -> tuple[Path, Path]:
    archive = root / "archive"
    zettelkasten = root / "zettelkasten"
    archive.mkdir(parents=True)
    zettelkasten.mkdir()
    return (archive, zettelkasten) if undo else (zettelkasten, archive)


def _write_note(path: Path, zettel: str, *, processed: bool) -> Path:
    title, note_type, publish = _NOTES[path.name]
    # A fixed id and date keep two moves of the same note byte-identical.
    content = (
        zettel.replace("title: Original Title", f"id: 20240115103000\ndate: 2024-01-15T10:30:00+00:00\ntitle: {title}")
        .replace("type: note", f"type: {note_type}")
        .replace("processed: false", f"processed: {str(processed).lower()}")
        .replace("publish: false", f"publish: {str(publish).lower()}")
    )
    path.write_text(f"{content}\n## Details\n\n- item of {title}\n\nLast line of {title}.\n", encoding="utf-8")
    return path


def _move_notes(root: Path, zettel: str, undo: bool) -> tuple[CommandResult, dict[str, bytes]]:
    """Move every note beside a similarly named file. Return the result and what the target folder holds."""
    source, target = _folders(root, undo)
    notes = [_write_note(source / name, zettel, processed=undo) for name in _NOTES]
    (target / "old-first.md").write_bytes(_NEIGHBOUR)
    result = _move(root, notes, undo, MarkdownZettelRepository())
    if result.success:
        assert list(source.iterdir()) == []
    return result, {path.name: path.read_bytes() for path in target.iterdir()}


def _assert_moves_without_hard_links(root: Path, zettel: str, undo: bool, code: int, action: str) -> None:
    _, expected = _move_notes(root / "with-links", zettel, undo)
    linked: list[Path] = []

    def unsupported_link(_src: object, dst: str | Path, **_kwargs: object) -> None:
        linked.append(Path(dst))
        raise OSError(code, "hard links unavailable")

    with patch.object(os, "link", new=unsupported_link):
        result, published = _move_notes(root / "without-links", zettel, undo)

    assert result.success is True
    assert result.warnings == []
    assert result.metadata["count"] == len(_NOTES)
    assert result.output == "\n".join(f"{action} {name}" for name in _NOTES)
    assert published == expected
    assert published.keys() == {*_NOTES, "old-first.md"}
    assert published["old-first.md"] == _NEIGHBOUR
    target = root / "without-links" / ("zettelkasten" if undo else "archive")
    assert {target / name for name in _NOTES} <= set(linked)
    for name, (title, note_type, publish) in _NOTES.items():
        metadata = MarkdownZettelRepository().find_by_location(str(target / name)).get_data().metadata
        assert (metadata["title"], metadata["type"], metadata["publish"]) == (title, note_type, publish)
        assert metadata["tags"] == ["alpha", "beta"]
        assert metadata["processed"] is not undo


@contextmanager
def _stale_checks(destination: Path) -> Iterator[None]:
    """Answer every stat of the destination as if it ran before another process created it."""

    def hide(real):
        def stat(path, *args, **kwargs):
            if isinstance(path, str | Path) and Path(path) == destination:
                raise FileNotFoundError(errno.ENOENT, "not created yet", str(path))
            return real(path, *args, **kwargs)

        return stat

    with patch.object(os, "stat", new=hide(os.stat)), patch.object(os, "lstat", new=hide(os.lstat)):
        yield


class TestPublicationWithoutHardLinks:
    @pytest.mark.parametrize("code", [errno.EPERM, errno.ENOTSUP])
    def test_archive_publishes_when_hard_links_are_unsupported(
        self, tmp_path: Path, minimal_zettel: str, code: int
    ) -> None:
        _assert_moves_without_hard_links(tmp_path, minimal_zettel, undo=False, code=code, action="Archived")

    @pytest.mark.parametrize("code", [errno.EPERM, errno.ENOTSUP])
    def test_undo_publishes_when_hard_links_are_unsupported(
        self, tmp_path: Path, minimal_zettel: str, code: int
    ) -> None:
        _assert_moves_without_hard_links(tmp_path, minimal_zettel, undo=True, code=code, action="Unarchived")

    @pytest.mark.parametrize("undo", [False, True])
    @pytest.mark.parametrize("name", list(_NOTES))
    @pytest.mark.parametrize("after_checks", [False, True], ids=["during-link", "after-existence-checks"])
    @pytest.mark.parametrize("competitor", [b"Another process owns this.", "missing.md"], ids=["file", "dangling-link"])
    def test_fallback_publication_keeps_a_destination_created_during_publication(
        self, tmp_path: Path, minimal_zettel: str, undo: bool, name: str, after_checks: bool, competitor: bytes | str
    ) -> None:
        source, target = _folders(tmp_path, undo)
        note = _write_note(source / name, minimal_zettel, processed=undo)
        original = note.read_bytes()
        destination = target / name
        rename_exclusive = _exclusive_publish._rename_exclusive

        def compete() -> None:
            if isinstance(competitor, bytes):
                destination.write_bytes(competitor)
            else:
                destination.symlink_to(competitor)

        def failing_link(_src: object, dst: str | Path, **_kwargs: object) -> None:
            if Path(dst) == destination and not after_checks:
                compete()
            raise OSError(errno.ENOTSUP, "hard links unavailable")

        def raced_rename(staged: Path, dest: Path) -> None:
            if not after_checks:
                return rename_exclusive(staged, dest)
            compete()
            with _stale_checks(destination):
                return rename_exclusive(staged, dest)

        with (
            patch.object(os, "link", new=failing_link),
            patch.object(_exclusive_publish, "_rename_exclusive", new=raced_rename),
        ):
            result = _move(tmp_path, [note], undo, MarkdownZettelRepository())

        assert result.success is False
        assert result.warnings == [f"{name}: destination already exists: {destination}"]
        assert result.error == result.warnings[0]
        assert note.read_bytes() == original
        survivor = os.readlink(destination) if destination.is_symlink() else destination.read_bytes()
        assert survivor == competitor
        assert [p.name for p in target.iterdir()] == [name]


class TestSourceEditsSurviveArchive:
    @pytest.mark.parametrize("undo", [False, True])
    @pytest.mark.parametrize("name", list(_NOTES))
    @pytest.mark.parametrize("edit", [_same_size_edit, _appended_edit])
    def test_archive_keeps_a_source_replaced_after_it_was_read(
        self, tmp_path: Path, minimal_zettel: str, undo: bool, name: str, edit: Callable[[bytes], bytes]
    ) -> None:
        source, target = _folders(tmp_path, undo)
        note = _write_note(source / name, minimal_zettel, processed=undo)
        before = note.stat()
        latest = edit(note.read_bytes())
        sibling = source / "editor-save.tmp"
        sibling.write_bytes(latest)
        # Equal times leave only the file identity and its bytes to reveal the edit.
        os.utime(sibling, ns=(before.st_atime_ns, before.st_mtime_ns))

        with _at_source_removal(note, lambda: os.replace(sibling, note)):
            result = _move(tmp_path, [note], undo, MarkdownZettelRepository())

        assert result.success is False
        assert result.warnings == [f"{name}: source changed before removal: {note}"]
        assert result.error == result.warnings[0]
        assert list(source.iterdir()) == [note]
        assert note.read_bytes() == latest
        assert list(target.iterdir()) == []

    @pytest.mark.parametrize("undo", [False, True])
    @pytest.mark.parametrize("name", list(_NOTES))
    @pytest.mark.parametrize("edit", [_same_size_edit, _appended_edit])
    def test_archive_keeps_a_source_edited_in_place_after_it_was_read(
        self, tmp_path: Path, minimal_zettel: str, undo: bool, name: str, edit: Callable[[bytes], bytes]
    ) -> None:
        source, target = _folders(tmp_path, undo)
        note = _write_note(source / name, minimal_zettel, processed=undo)
        before = note.stat()
        latest = edit(note.read_bytes())

        with note.open("r+b", buffering=0) as handle:

            def save_in_place() -> None:
                handle.write(latest)
                os.utime(handle.fileno(), ns=(before.st_atime_ns, before.st_mtime_ns))

            with _at_source_removal(note, save_in_place):
                result = _move(tmp_path, [note], undo, MarkdownZettelRepository())

        assert result.success is False
        assert result.warnings == [f"{name}: source changed before removal: {note}"]
        assert result.error == result.warnings[0]
        assert list(source.iterdir()) == [note]
        assert note.read_bytes() == latest
        assert note.stat().st_ino == before.st_ino
        assert list(target.iterdir()) == []

    @pytest.mark.parametrize("undo", [False, True])
    @pytest.mark.parametrize("conflict", list(_NOTES)[:2])
    def test_conflict_in_a_batch_lets_later_notes_succeed(
        self, tmp_path: Path, minimal_zettel: str, undo: bool, conflict: str
    ) -> None:
        source, target = _folders(tmp_path, undo)
        notes = [_write_note(source / name, minimal_zettel, processed=undo) for name in _NOTES]
        contested = source / conflict
        original = contested.read_bytes()
        latest = b"A new file took the path of " + conflict.encode()

        with _at_source_removal(contested, lambda: contested.write_bytes(latest), after_rename=True):
            result = _move(tmp_path, notes, undo, MarkdownZettelRepository())

        moved = [name for name in _NOTES if name != conflict]
        action = "Unarchived" if undo else "Archived"
        assert result.success is True
        assert result.metadata["count"] == len(moved)
        assert result.output == "\n".join(f"{action} {name}" for name in moved)
        (warning,) = result.warnings
        assert warning.startswith(f"{conflict}: source changed before removal: {contested}")
        assert contested.read_bytes() == latest
        claim = _retained_claim(contested)
        assert claim.read_bytes() == original
        assert str(claim) in warning
        assert {path.name for path in target.iterdir()} == set(moved)
        for name in moved:
            assert _NOTES[name][0].encode() in (target / name).read_bytes()
