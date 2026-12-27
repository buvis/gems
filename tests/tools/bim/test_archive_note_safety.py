from __future__ import annotations

import errno
import os
from pathlib import Path
from unittest.mock import patch

import pytest
from bim.commands.archive_note import _exclusive_publish
from bim.commands.archive_note.archive_note import CommandArchiveNote
from bim.params.archive_note import ArchiveNoteParams
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)


def _move(root: Path, sources: list[Path], undo: bool, repo: MarkdownZettelRepository) -> CommandResult:
    return CommandArchiveNote(
        params=ArchiveNoteParams(paths=sources, undo=undo),
        path_archive=root / "archive",
        path_zettelkasten=root / "zettelkasten",
        repo=repo,
    ).execute()


def _paths(root: Path, undo: bool, content: str) -> tuple[Path, Path]:
    archive = root / "archive"
    zettelkasten = root / "zettelkasten"
    archive.mkdir()
    zettelkasten.mkdir()
    source, target = (archive, zettelkasten) if undo else (zettelkasten, archive)
    note = source / "note.md"
    note.write_text(content, encoding="utf-8")
    return note, target / note.name


@pytest.mark.parametrize("undo", [False, True])
@pytest.mark.parametrize("concurrent", [False, True])
def test_occupied_destination_is_never_replaced(
    tmp_path: Path, minimal_zettel: str, undo: bool, concurrent: bool
) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    original = source.read_bytes()
    occupied = b"A different note owns this destination."
    repo = MarkdownZettelRepository()
    save = repo.save

    def create_competitor(zettel, *args, **kwargs):
        destination.write_bytes(occupied)
        return save(zettel, *args, **kwargs)

    if not concurrent:
        destination.write_bytes(occupied)
    with patch.object(repo, "save", side_effect=create_competitor if concurrent else save):
        result = _move(tmp_path, [source], undo, repo)

    assert result.success is False
    assert result.error
    assert source.read_bytes() == original
    assert destination.read_bytes() == occupied
    assert sorted(p.name for p in destination.parent.iterdir()) == [destination.name]


@pytest.mark.parametrize("undo", [False, True])
@pytest.mark.parametrize("code", [errno.EPERM, errno.ENOTSUP])
def test_unsupported_hard_links_keep_source_and_clean_staging(
    tmp_path: Path, minimal_zettel: str, undo: bool, code: int
) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    original = source.read_bytes()
    error = OSError(code, "hard links unavailable")
    with (
        patch("bim.commands.archive_note.archive_note.os.link", side_effect=error),
        patch(
            "bim.commands.archive_note._exclusive_publish._rename_exclusive",
            side_effect=OSError(errno.ENOSYS, "exclusive rename unavailable"),
        ),
    ):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert result.success is False
    assert result.warnings == [f"{source.name}: {error}"]
    assert source.read_bytes() == original
    assert not destination.exists()
    assert list(destination.parent.iterdir()) == []


@pytest.mark.parametrize("undo", [False, True])
@pytest.mark.parametrize("rollback", ["remove", "error", "replacement", "changed"])
def test_source_remove_failure_rolls_back_only_the_unchanged_published_copy(
    tmp_path: Path, minimal_zettel: str, undo: bool, rollback: str
) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    original = source.read_bytes()
    unlink = Path.unlink
    rename = Path.rename
    survivor = b""

    def fail_remove(path, *args, **kwargs):
        nonlocal survivor
        if path == source:
            survivor = b"!" + destination.read_bytes()[1:]
            if rollback == "replacement":
                replacement = tmp_path / "replacement.md"
                replacement.write_bytes(survivor)
                replacement.replace(destination)
            elif rollback == "changed":
                destination.write_bytes(survivor)
            raise OSError("source locked")
        return unlink(path, *args, **kwargs)

    def fail_rollback(path, *args, **kwargs):
        if path == destination and rollback == "error":
            raise OSError("rollback denied")
        return rename(path, *args, **kwargs)

    with patch.object(Path, "unlink", new=fail_remove), patch.object(Path, "rename", new=fail_rollback):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert result.success is False
    assert len(result.warnings) == 1
    assert result.warnings[0].startswith(f"{source.name}: source locked")
    assert "source locked" in result.error
    assert source.read_bytes() == original
    if rollback == "remove":
        assert result.warnings == [f"{source.name}: source locked"]
        assert not destination.exists()
    elif rollback == "error":
        assert "rollback denied" in result.error
        assert destination.exists()
    else:
        assert destination.read_bytes() == survivor
        if rollback == "changed":
            assert "published copy changed" in result.error
    assert sorted(p.name for p in destination.parent.iterdir()) == ([] if rollback == "remove" else [destination.name])


@pytest.mark.parametrize("undo", [False, True])
@pytest.mark.parametrize("rollback", ["remove", "replacement", "changed"])
def test_rollback_without_hard_links_loses_no_version(
    tmp_path: Path, minimal_zettel: str, undo: bool, rollback: str
) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    original = source.read_bytes()
    unlink = Path.unlink
    survivor = b""

    def fail_remove(path, *args, **kwargs):
        nonlocal survivor
        if path == source:
            survivor = b"!" + destination.read_bytes()[1:]
            if rollback == "replacement":
                replacement = tmp_path / "replacement.md"
                replacement.write_bytes(survivor)
                replacement.replace(destination)
            elif rollback == "changed":
                destination.write_bytes(survivor)
            raise OSError("source locked")
        return unlink(path, *args, **kwargs)

    unsupported = OSError(errno.ENOTSUP, "hard links unavailable")
    with patch.object(os, "link", side_effect=unsupported), patch.object(Path, "unlink", new=fail_remove):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert result.success is False
    (warning,) = result.warnings
    assert warning.startswith(f"{source.name}: source locked")
    assert source.read_bytes() == original
    left = [path for path in destination.parent.rglob("*") if path.is_file()]
    if rollback == "remove":
        assert warning == f"{source.name}: source locked"
        assert list(destination.parent.iterdir()) == []
    else:
        reported = [path for path in left if path == destination or str(path) in warning]
        assert survivor in [path.read_bytes() for path in reported]


@pytest.mark.parametrize("name", ["note.md", "Žluťoučký kůň.md"])
def test_fallback_renames_the_staged_file_without_an_overwriting_rename(tmp_path: Path, name: str) -> None:
    staged = tmp_path / "staging" / "note.tmp"
    destination = tmp_path / "archive" / name
    staged.parent.mkdir()
    destination.parent.mkdir()
    content = f"Complete note {name}".encode()
    staged.write_bytes(content)
    inode = staged.stat().st_ino
    competitor = b"Created just before the rename."
    overwritten: list[str] = []

    def race(real):
        def rename(src, dst, *args, **kwargs):
            if Path(dst) == destination:
                destination.write_bytes(competitor)
            real(src, dst, *args, **kwargs)
            if Path(dst) == destination and destination.read_bytes() != competitor:
                overwritten.append(real.__name__)

        return rename

    with (
        patch.object(os, "link", side_effect=OSError(errno.ENOTSUP, "hard links unavailable")),
        patch.object(os, "rename", new=race(os.rename)),
        patch.object(os, "replace", new=race(os.replace)),
    ):
        _exclusive_publish.publish_exclusive(staged, destination)

    assert overwritten == []
    assert destination.stat().st_ino == inode
    assert destination.read_bytes() == content
    assert not staged.exists()


@pytest.mark.parametrize("undo", [False, True])
@pytest.mark.parametrize("in_place", [False, True], ids=["new-inode", "same-inode"])
def test_replacement_source_survives_a_successful_destination_save(
    tmp_path: Path, minimal_zettel: str, undo: bool, in_place: bool
) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    repo = MarkdownZettelRepository()
    save = repo.save
    survivor = b"!" + source.read_bytes()[1:]

    def replace_source(zettel, *args, **kwargs):
        result = save(zettel, *args, **kwargs)
        if in_place:
            source.write_bytes(survivor)
            return result
        replacement = tmp_path / "replacement.md"
        replacement.write_bytes(survivor)
        replacement.replace(source)
        return result

    with patch.object(repo, "save", side_effect=replace_source):
        result = _move(tmp_path, [source], undo, repo)

    assert result.success is False
    assert result.error
    assert source.read_bytes() == survivor
    assert not destination.exists()


@pytest.mark.parametrize("undo", [False, True])
def test_resolved_same_destination_is_refused_before_loading(tmp_path: Path, minimal_zettel: str, undo: bool) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    source.unlink()
    destination.write_text(minimal_zettel, encoding="utf-8")
    alias = tmp_path / "alias"
    alias.symlink_to(destination.parent, target_is_directory=True)
    requested = alias / destination.name
    repo = MarkdownZettelRepository()

    with patch.object(repo, "find_by_location", side_effect=AssertionError("must refuse before loading")):
        result = _move(tmp_path, [requested], undo, repo)

    direction = "zettelkasten" if undo else "archive"
    assert result.success is False
    assert result.error == f"{requested} is already in the {direction}"
    assert destination.read_text(encoding="utf-8") == minimal_zettel
