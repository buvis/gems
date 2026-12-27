from __future__ import annotations

import errno
import os
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import pytest
from bim.commands.archive_note import _source_claim
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)

from tests.tools.bim.test_archive_note_safety import (
    _at_source_removal,
    _edited_before_the_claim_unlink,
    _is_claim,
    _move,
    _paths,
    _retained_claim,
    _same_size_edit,
)


@pytest.fixture
def large_zettel(minimal_zettel: str) -> str:
    content = minimal_zettel + "\n" + "One of many lines in a large note.\n" * 32_000 + "The last line.\n"
    assert len(content) > 1024 * 1024
    return content


def _tail_edit(content: bytes) -> bytes:
    """Change only the last bytes, at the same size."""
    edited = content[:-6] + b"Edit!\n"
    assert edited != content
    assert len(edited) == len(content)
    return edited


def _edit_tail_in_place(path: Path) -> bytes:
    """Change the last bytes of path, keeping its inode, size and times. Return the new content."""
    before = path.stat()
    latest = _tail_edit(path.read_bytes())
    path.write_bytes(latest)
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    return latest


@contextmanager
def _at_claim_unlink(source: Path, action: Callable[[], object]) -> Iterator[None]:
    """Run action once, just before the claim is unlinked."""
    unlink = Path.unlink
    pending = [action]

    def raced_unlink(path, *args, **kwargs):
        if _is_claim(path, source) and pending:
            pending.pop()()
        return unlink(path, *args, **kwargs)

    with patch.object(Path, "unlink", new=raced_unlink):
        yield
    assert pending == [], "the claim was never unlinked"


@pytest.mark.parametrize("undo", [False, True])
def test_edit_at_the_end_of_a_large_source_is_kept(tmp_path: Path, large_zettel: str, undo: bool) -> None:
    source, destination = _paths(tmp_path, undo, large_zettel)
    latest = _tail_edit(source.read_bytes())

    with _at_source_removal(source, lambda: _edit_tail_in_place(source)):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert result.success is False
    assert result.warnings == [f"{source.name}: source changed before removal: {source}"]
    assert list(source.parent.iterdir()) == [source]
    assert source.read_bytes() == latest
    assert list(destination.parent.iterdir()) == []


@pytest.mark.parametrize("undo", [False, True])
def test_edit_at_the_end_of_a_large_note_through_an_old_handle_is_rescued(
    tmp_path: Path, large_zettel: str, undo: bool
) -> None:
    source, destination = _paths(tmp_path, undo, large_zettel)
    latest = _tail_edit(source.read_bytes())

    with _edited_before_the_claim_unlink(source, latest, lambda: None):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert result.success is False
    (warning,) = result.warnings
    rescued = f"source changed during removal: {source} holds the latest version, {destination} the earlier one"
    assert rescued in warning
    assert list(source.parent.iterdir()) == [source]
    assert source.read_bytes() == latest
    assert list(destination.parent.iterdir()) == [destination]


@pytest.mark.parametrize("undo", [False, True])
def test_edit_at_the_end_of_a_large_destination_survives_the_rollback(
    tmp_path: Path, large_zettel: str, undo: bool
) -> None:
    source, destination = _paths(tmp_path, undo, large_zettel)
    original = source.read_bytes()
    survivors: list[bytes] = []
    unlink = Path.unlink

    def fail_remove(path, *args, **kwargs):
        if path == source:
            survivors.append(_edit_tail_in_place(destination))
            raise OSError("source locked")
        return unlink(path, *args, **kwargs)

    with patch.object(Path, "unlink", new=fail_remove):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert result.success is False
    (warning,) = result.warnings
    assert warning.startswith(f"{source.name}: source locked")
    assert "published copy changed" in warning
    assert source.read_bytes() == original
    assert [destination.read_bytes()] == survivors
    assert list(destination.parent.iterdir()) == [destination]


@pytest.mark.parametrize("undo", [False, True])
def test_edit_is_rescued_when_the_claim_unlink_removes_the_file_and_raises(
    tmp_path: Path, minimal_zettel: str, undo: bool
) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    latest = _same_size_edit(source.read_bytes())

    def lose_connection() -> None:
        raise OSError(errno.EIO, "connection lost after the removal")

    with _edited_before_the_claim_unlink(source, latest, lose_connection):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert result.success is False
    (warning,) = result.warnings
    rescued = f"source changed during removal: {source} holds the latest version, {destination} the earlier one"
    assert rescued in warning
    assert list(source.parent.iterdir()) == [source]
    assert source.read_bytes() == latest
    assert list(destination.parent.iterdir()) == [destination]
    assert b"Some body text." in destination.read_bytes()


@pytest.mark.parametrize("undo", [False, True])
@pytest.mark.parametrize("fault", ["source-edited", "path-taken", "claim-locked"])
@pytest.mark.parametrize("change", ["replaced", "edited"])
def test_failed_removal_keeps_another_version_at_the_destination(
    tmp_path: Path, minimal_zettel: str, undo: bool, fault: str, change: str
) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    original = source.read_bytes()
    latest = original if fault == "claim-locked" else _same_size_edit(original)
    survivors: list[bytes] = []

    def race() -> None:
        if change == "replaced":
            replacement = tmp_path / "replacement.md"
            replacement.write_bytes(destination.read_bytes())
            replacement.replace(destination)
        survivors.append(_edit_tail_in_place(destination))
        if fault == "claim-locked":
            raise OSError("claim locked")
        source.write_bytes(latest)

    faults = {
        "source-edited": _at_source_removal(source, race),
        "path-taken": _at_source_removal(source, race, after_rename=True),
        "claim-locked": _at_claim_unlink(source, race),
    }
    with faults[fault]:
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert result.success is False
    (warning,) = result.warnings
    reason = "claim locked" if fault == "claim-locked" else f"source changed before removal: {source}"
    assert warning.startswith(f"{source.name}: {reason}")
    assert ("published copy changed" in warning) is (change == "edited")
    assert [destination.read_bytes()] == survivors
    assert list(destination.parent.iterdir()) == [destination]
    assert source.read_bytes() == latest
    if fault == "path-taken":
        assert _retained_claim(source).read_bytes() == original
    else:
        assert list(source.parent.iterdir()) == [source]


@pytest.mark.parametrize("undo", [False, True])
def test_file_saved_while_the_source_is_restored_is_never_overwritten(
    tmp_path: Path, minimal_zettel: str, undo: bool
) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    original = source.read_bytes()
    newer = b"Saved just after the hold was removed."
    unlink = Path.unlink
    rmdir = Path.rmdir

    def fail_remove(path, *args, **kwargs):
        if path == source:
            raise OSError("source locked")
        return unlink(path, *args, **kwargs)

    def save_after_the_hold(path):
        rmdir(path)
        if path == source:
            source.write_bytes(newer)

    with patch.object(Path, "unlink", new=fail_remove), patch.object(Path, "rmdir", new=save_after_the_hold):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert result.success is False
    assert source.read_bytes() == newer
    claim = _retained_claim(source)
    assert claim.read_bytes() == original
    (warning,) = result.warnings
    assert warning.startswith(f"{source.name}: source locked. Source version retained at {claim}: ")
    assert list(destination.parent.iterdir()) == []


@pytest.mark.parametrize("undo", [False, True])
def test_file_saved_just_before_the_claim_unlink_is_reported(tmp_path: Path, minimal_zettel: str, undo: bool) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    newer = b"Saved after the hold was removed."

    with _at_claim_unlink(source, lambda: source.write_bytes(newer)):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert result.success is False
    (warning,) = result.warnings
    assert f"source changed during removal: {source} may hold a newer version, {destination}" in warning
    assert source.read_bytes() == newer
    assert b"Some body text." in destination.read_bytes()


@pytest.mark.parametrize("undo", [False, True])
def test_edit_is_rescued_when_the_removed_claim_cannot_be_statted_at_first(
    tmp_path: Path, minimal_zettel: str, undo: bool
) -> None:
    source, destination = _paths(tmp_path, undo, minimal_zettel)
    latest = _same_size_edit(source.read_bytes())
    lstat = Path.lstat
    failures: list[OSError] = []

    def flaky_lstat(path):
        if failures and _is_claim(path, source):
            raise failures.pop()
        return lstat(path)

    def lose_connection() -> None:
        failures.append(OSError(errno.EIO, "stat failed"))
        raise OSError(errno.EIO, "connection lost after the removal")

    with _edited_before_the_claim_unlink(source, latest, lose_connection), patch.object(Path, "lstat", new=flaky_lstat):
        result = _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert failures == []
    assert result.success is False
    (warning,) = result.warnings
    assert "source vanished during removal" in warning
    assert f"source changed during removal: {source} holds the latest version" in warning
    assert source.read_bytes() == latest
    assert list(destination.parent.iterdir()) == [destination]


def test_restore_names_the_claim_that_cannot_be_statted(tmp_path: Path) -> None:
    claim = tmp_path / ".bim-claim-x.tmp"
    claim.write_text("note")
    failure = OSError(errno.EIO, "read error")

    with (
        patch("os.lstat", side_effect=failure),
        patch.object(Path, "lstat", side_effect=failure),
        patch.object(_source_claim, "publish_exclusive", side_effect=failure),
        pytest.raises(OSError, match=re.escape(f"Source version retained at {claim}")),
    ):
        _source_claim.restore_source(OSError("first"), claim, tmp_path / "note.md", held=False)


def test_rescue_reports_a_failed_name_generation_instead_of_raising(tmp_path: Path) -> None:
    source, dest = tmp_path / "note.md", tmp_path / "archived.md"
    saved = tmp_path / "claim"
    saved.write_text("latest")

    with (
        saved.open("rb", buffering=0) as handle,
        patch.object(_source_claim, "new_sibling", side_effect=OSError("no entropy")),
    ):
        warning = _source_claim.rescue_late_edit(handle, b"digest of the earlier version", source, dest)

    assert warning is not None
    assert "the latest edit could not be saved: no entropy" in warning
    assert str(dest) in warning


@pytest.mark.parametrize("undo", [False, True])
@pytest.mark.parametrize("point", ["after-rename", "hold", "claim-unlink"])
def test_interrupt_at_any_removal_step_restores_the_source_and_escapes(
    tmp_path: Path, minimal_zettel: str, undo: bool, point: str
) -> None:
    source, _ = _paths(tmp_path, undo, minimal_zettel)
    original = source.read_bytes()
    interrupt = KeyboardInterrupt("stopped by the user")
    mkdir = Path.mkdir

    def stop() -> None:
        raise interrupt

    def stop_at_hold(path, *args, **kwargs):
        if path == source:
            stop()
        return mkdir(path, *args, **kwargs)

    points = {
        "after-rename": _at_source_removal(source, stop, after_rename=True),
        "hold": patch.object(Path, "mkdir", new=stop_at_hold),
        "claim-unlink": _at_claim_unlink(source, stop),
    }
    with points[point], pytest.raises(KeyboardInterrupt) as escaped:
        _move(tmp_path, [source], undo, MarkdownZettelRepository())

    assert escaped.value is interrupt
    assert list(source.parent.iterdir()) == [source]
    assert source.read_bytes() == original
