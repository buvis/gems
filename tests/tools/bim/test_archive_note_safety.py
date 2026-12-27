from __future__ import annotations

import errno
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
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


def _same_size_edit(content: bytes) -> bytes:
    edited = content.replace(b"Some body text.", b"Edit body text.")
    assert edited != content
    assert len(edited) == len(content)
    return edited


def _appended_edit(content: bytes) -> bytes:
    return content + b"\nAppended while archiving.\n"


def _shrinking_edit(content: bytes) -> bytes:
    edited = content.replace(b"Some body text.", b"Cut.")
    assert len(edited) < len(content)
    return edited


@contextmanager
def _at_source_removal(source: Path, action: Callable[[], object], *, after_rename: bool = False) -> Iterator[None]:
    """Run action once, at the first rename (before or after it) or before the first unlink of source."""
    rename = Path.rename
    unlink = Path.unlink
    pending = [action]

    def run_once(path: Path) -> None:
        if path == source and pending:
            pending.pop()()

    def raced_rename(path, target):
        if not after_rename:
            run_once(path)
        renamed = rename(path, target)
        run_once(path)
        return renamed

    def raced_unlink(path, *args, **kwargs):
        run_once(path)
        return unlink(path, *args, **kwargs)

    with patch.object(Path, "rename", new=raced_rename), patch.object(Path, "unlink", new=raced_unlink):
        yield
    assert pending == [], "the source was never renamed or unlinked"


def _is_claim(path: Path, source: Path) -> bool:
    return path.parent == source.parent and path.name.startswith(".bim-claim-") and path.suffix == ".tmp"


def _retained_claim(source: Path) -> Path:
    """Return the only file left beside source, which must be the claim."""
    (claim,) = [path for path in source.parent.iterdir() if path != source]
    assert _is_claim(claim, source)
    return claim


@contextmanager
def _edited_before_the_claim_unlink(source: Path, latest: bytes, after_unlink: Callable[[], object]) -> Iterator[None]:
    """Write latest through an old handle just before the claim is unlinked, then run after_unlink once."""
    unlink = Path.unlink
    pending = [after_unlink]
    before = source.stat()
    with source.open("r+b", buffering=0) as handle:

        def edit_then_unlink(path, *args, **kwargs):
            if not (_is_claim(path, source) and pending):
                return unlink(path, *args, **kwargs)
            handle.write(latest)
            handle.truncate()
            # Equal times leave only the bytes to reveal an edit of the same size.
            os.utime(handle.fileno(), ns=(before.st_atime_ns, before.st_mtime_ns))
            unlink(path, *args, **kwargs)
            pending.pop()()

        with patch.object(Path, "unlink", new=edit_then_unlink):
            yield
    assert pending == [], "the claim was never unlinked"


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


@pytest.mark.parametrize("undo", [False, True])
@pytest.mark.parametrize("code", [errno.EPERM, errno.ENOTSUP])
def test_source_filesystem_without_exclusive_publication_leaves_the_source_untouched(
    tmp_path: Path, minimal_zettel: str, undo: bool, code: int
) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    original = source.read_bytes()
    inode = source.stat().st_ino
    error = OSError(code, "hard links unavailable")

    def refuse_beside_source(real, refusal):
        def publish(src, dst, **kwargs):
            if Path(dst).parent == source.parent:
                raise refusal
            return real(src, dst, **kwargs)

        return publish

    rename_error = OSError(errno.ENOSYS, "exclusive rename unavailable")
    rename_exclusive = _exclusive_publish._rename_exclusive
    with (
        patch.object(os, "link", new=refuse_beside_source(os.link, error)),
        patch.object(_exclusive_publish, "_rename_exclusive", new=refuse_beside_source(rename_exclusive, rename_error)),
    ):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert result.success is False
    assert result.warnings == [f"{source.name}: cannot remove {source}: {error}"]
    assert list(source.parent.iterdir()) == [source]
    assert source.read_bytes() == original
    assert source.stat().st_ino == inode
    assert list(destination.parent.iterdir()) == []


@pytest.mark.parametrize("undo", [False, True])
@pytest.mark.parametrize("edited", [False, True])
def test_relative_symlink_source_is_removed_only_when_its_target_is_unchanged(
    tmp_path: Path, minimal_zettel: str, undo: bool, edited: bool
) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    target = tmp_path / "shared" / "real.md"
    target.parent.mkdir()
    source.rename(target)
    link = Path("..") / "shared" / "real.md"
    source.symlink_to(link)
    original = target.read_bytes()
    latest = _same_size_edit(original) if edited else original

    with _at_source_removal(source, lambda: target.write_bytes(latest)):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert target.read_bytes() == latest
    assert list(target.parent.iterdir()) == [target]
    if edited:
        assert result.success is False
        assert result.warnings == [f"{source.name}: source changed before removal: {source}"]
        assert list(source.parent.iterdir()) == [source]
        assert source.readlink() == link
        assert list(destination.parent.iterdir()) == []
    else:
        assert result.success is True
        assert result.warnings == []
        assert list(source.parent.iterdir()) == []
        assert not destination.is_symlink()
        assert b"title: Original Title" in destination.read_bytes()


@pytest.mark.parametrize("undo", [False, True])
@pytest.mark.parametrize("same_bytes", [False, True], ids=["appended-line", "same-bytes"])
def test_file_created_at_the_claimed_path_keeps_both_versions(
    tmp_path: Path, minimal_zettel: str, undo: bool, same_bytes: bool
) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    original = source.read_bytes()
    late = original if same_bytes else b"- line appended by path\n"

    def append_by_path() -> None:
        with source.open("ab") as handle:
            handle.write(late)

    with _at_source_removal(source, append_by_path, after_rename=True):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    claim = _retained_claim(source)
    assert result.success is False
    (warning,) = result.warnings
    changed = f"{source.name}: source changed before removal: {source}"
    assert warning.startswith(f"{changed}. Source version retained at {claim}: ")
    assert source.read_bytes() == late
    assert claim.read_bytes() == original
    assert list(destination.parent.iterdir()) == []


@pytest.mark.parametrize("undo", [False, True])
@pytest.mark.parametrize("persistent", [False, True], ids=["once", "every-time"])
def test_claim_unlink_failure_restores_the_source_and_rolls_back_the_copy(
    tmp_path: Path, minimal_zettel: str, undo: bool, persistent: bool
) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    original = source.read_bytes()
    unlink = Path.unlink
    refused: list[Path] = []

    def refuse_claim(path, *args, **kwargs):
        if _is_claim(path, source) and (persistent or not refused):
            refused.append(path)
            raise OSError("claim locked")
        return unlink(path, *args, **kwargs)

    with patch.object(Path, "unlink", new=refuse_claim):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert result.success is False
    assert source.read_bytes() == original
    assert list(destination.parent.iterdir()) == []
    (warning,) = result.warnings
    if persistent:
        claim = _retained_claim(source)
        assert claim.read_bytes() == original
        assert warning.startswith(f"{source.name}: claim locked")
        assert f"leftover copy at {claim}" in warning
    else:
        assert warning == f"{source.name}: claim locked"
        assert list(source.parent.iterdir()) == [source]


@pytest.mark.parametrize("undo", [False, True])
def test_claim_unlink_that_removes_the_file_and_raises_keeps_the_moved_copy(
    tmp_path: Path, minimal_zettel: str, undo: bool
) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    unlink = Path.unlink
    raised: list[Path] = []

    def remove_then_raise(path, *args, **kwargs):
        unlink(path, *args, **kwargs)
        if _is_claim(path, source):
            raised.append(path)
            raise OSError(errno.EIO, "connection lost after the removal")

    with patch.object(Path, "unlink", new=remove_then_raise):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert len(raised) == 1
    assert result.success is True
    assert result.warnings == []
    assert result.metadata["count"] == 1
    assert list(source.parent.iterdir()) == []
    assert list(destination.parent.iterdir()) == [destination]
    assert b"title: Original Title" in destination.read_bytes()


@pytest.mark.parametrize("undo", [False, True])
@pytest.mark.parametrize("edit", [_same_size_edit, _appended_edit, _shrinking_edit])
@pytest.mark.parametrize("mode", [0o600, 0o640, 0o644])
def test_write_through_an_old_handle_before_the_unlink_is_rescued_to_the_source(
    tmp_path: Path, minimal_zettel: str, undo: bool, edit: Callable[[bytes], bytes], mode: int
) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    source.chmod(mode)
    latest = edit(source.read_bytes())

    with _edited_before_the_claim_unlink(source, latest, lambda: None):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert result.success is False
    (warning,) = result.warnings
    rescued = f"source changed during removal: {source} holds the latest version, {destination} the earlier one"
    assert rescued in warning
    assert list(source.parent.iterdir()) == [source]
    assert source.read_bytes() == latest
    assert source.stat().st_mode & 0o777 == mode
    assert list(destination.parent.iterdir()) == [destination]
    earlier = destination.read_bytes()
    assert b"Some body text." in earlier
    assert b"Appended while archiving." not in earlier


@pytest.mark.parametrize("undo", [False, True])
def test_file_added_to_the_directory_holding_the_source_path_keeps_both_versions(
    tmp_path: Path, minimal_zettel: str, undo: bool
) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    original = source.read_bytes()
    stray = source / "stray.md"
    mkdir = Path.mkdir

    def fill_hold(path, *args, **kwargs):
        mkdir(path, *args, **kwargs)
        if path == source:
            stray.write_bytes(b"Saved into the hold.")

    with patch.object(Path, "mkdir", new=fill_hold):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    claim = _retained_claim(source)
    assert result.success is False
    (warning,) = result.warnings
    assert warning.startswith(f"{source.name}: ")
    assert f". Source version retained at {claim}: " in warning
    assert str(source) in warning
    assert claim.read_bytes() == original
    assert list(source.iterdir()) == [stray]
    assert stray.read_bytes() == b"Saved into the hold."
    assert list(destination.parent.iterdir()) == []


@pytest.mark.parametrize("undo", [False, True])
def test_interrupted_delete_restores_the_source_and_escapes(tmp_path: Path, minimal_zettel: str, undo: bool) -> None:
    source, _ = _paths(tmp_path, undo, minimal_zettel)
    original = source.read_bytes()
    inode = source.stat().st_ino
    interrupt = KeyboardInterrupt("stopped by the user")
    unlink = Path.unlink

    def interrupt_delete(path, *args, **kwargs):
        if path == source:
            raise interrupt
        return unlink(path, *args, **kwargs)

    with patch.object(Path, "unlink", new=interrupt_delete), pytest.raises(KeyboardInterrupt) as escaped:
        _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert escaped.value is interrupt
    assert list(source.parent.iterdir()) == [source]
    assert source.read_bytes() == original
    assert source.stat().st_ino == inode


@pytest.mark.parametrize("undo", [False, True])
def test_interrupted_delete_names_the_retained_claim_when_the_source_cannot_be_restored(
    tmp_path: Path, minimal_zettel: str, undo: bool
) -> None:
    source, _ = _paths(tmp_path, undo, minimal_zettel)
    original = source.read_bytes()
    stray = source / "stray.md"
    interrupt = KeyboardInterrupt("stopped by the user")
    unlink = Path.unlink

    def fill_hold_and_interrupt(path, *args, **kwargs):
        if path == source:
            stray.write_bytes(b"Saved into the hold.")
            raise interrupt
        return unlink(path, *args, **kwargs)

    with patch.object(Path, "unlink", new=fill_hold_and_interrupt), pytest.raises(KeyboardInterrupt) as escaped:
        _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert escaped.value is interrupt
    claim = _retained_claim(source)
    assert str(claim) in "\n".join(getattr(interrupt, "__notes__", []))
    assert claim.read_bytes() == original
    assert list(source.iterdir()) == [stray]
    assert stray.read_bytes() == b"Saved into the hold."


@pytest.mark.parametrize("undo", [False, True])
def test_source_rename_that_moves_the_file_and_raises_restores_the_source(
    tmp_path: Path, minimal_zettel: str, undo: bool
) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    original = source.read_bytes()
    inode = source.stat().st_ino
    error = OSError(errno.EIO, "connection lost after the rename")
    rename = Path.rename

    def move_then_raise(path, target):
        renamed = rename(path, target)
        if path == source:
            raise error
        return renamed

    with patch.object(Path, "rename", new=move_then_raise):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert result.success is False
    assert result.warnings == [f"{source.name}: cannot remove {source}: {error}"]
    assert list(source.parent.iterdir()) == [source]
    assert source.read_bytes() == original
    assert source.stat().st_ino == inode
    assert list(destination.parent.iterdir()) == []


@pytest.mark.parametrize("undo", [False, True])
def test_claim_deleted_by_another_process_keeps_the_last_copy(tmp_path: Path, minimal_zettel: str, undo: bool) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)

    with _at_source_removal(source, lambda: _retained_claim(source).unlink(), after_rename=True):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert result.success is False
    vanished = f"source vanished during removal: {source}; kept copy at {destination}"
    assert result.warnings == [f"{source.name}: {vanished}"]
    assert list(source.parent.iterdir()) == []
    assert list(destination.parent.iterdir()) == [destination]
    assert b"title: Original Title" in destination.read_bytes()
    assert b"Some body text." in destination.read_bytes()


@pytest.mark.parametrize("undo", [False, True])
@pytest.mark.parametrize("mode", [0o600, 0o640, 0o644])
def test_rescued_edit_is_kept_beside_a_newer_file_at_the_source(
    tmp_path: Path, minimal_zettel: str, undo: bool, mode: int
) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    source.chmod(mode)
    latest = _same_size_edit(source.read_bytes())
    newer = b"A newer file took the path."

    with _edited_before_the_claim_unlink(source, latest, lambda: source.write_bytes(newer)):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    rescued = _retained_claim(source)
    assert result.success is False
    (warning,) = result.warnings
    assert "source changed" in warning
    assert str(source) in warning
    assert f"{rescued} holds the latest version, {destination} the earlier one" in warning
    assert source.read_bytes() == newer
    assert rescued.read_bytes() == latest
    assert rescued.stat().st_mode & 0o777 == mode
    assert list(destination.parent.iterdir()) == [destination]
    assert b"Some body text." in destination.read_bytes()


@pytest.mark.parametrize("undo", [False, True])
def test_edit_that_cannot_be_rescued_is_reported_and_keeps_the_moved_copy(
    tmp_path: Path, minimal_zettel: str, undo: bool
) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    latest = _same_size_edit(source.read_bytes())

    # Without its folder no sibling of the source can be written, for any user.
    with _edited_before_the_claim_unlink(source, latest, source.parent.rmdir):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert result.success is False
    (warning,) = result.warnings
    assert "source changed" in warning
    assert str(source) in warning
    assert "the latest edit could not be saved" in warning
    assert str(destination) in warning
    assert not source.parent.exists()
    assert list(destination.parent.iterdir()) == [destination]
    assert b"Some body text." in destination.read_bytes()
