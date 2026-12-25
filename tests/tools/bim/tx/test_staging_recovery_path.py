"""Delete recovery path in ``bim tx`` staging: a moved-aside target is journaled and kept to the end.

A crash after a delete moved its target aside must leave enough in the manifest for
``recover_interrupted`` to put the bytes back, and a writer that still holds a descriptor on
the moved file must never lose an edit it writes after the delete read the file.

The vault and the state home come from ``conftest.py``; every git repository lives under
``tmp_path``, and git never sees the host's config or a repository above ``tmp_path``.
"""

from __future__ import annotations

import hashlib
import json
import os
import posixpath
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from bim.commands.tx.shared import staging
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.staging import (
    ApplyError,
    ConcurrentChangeError,
    RecordUpdate,
    WriteSet,
    apply_and_commit,
    manifest_dir,
    recover_interrupted,
)
from bim.shared.git_commit import GitCommitError, GitIdentity

from tests.tools.bim.tx.fixtures.ingest import commit_file, git_env, head, init_git_vault

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.tools.bim.tx.conftest import TxVault

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
IDENTITY = GitIdentity(name="Tess Ingest", email="tess@example.org")
SUBJECT = "tx ingest: mirror:books/x.md"
TX_ID = "20261129120000a1b2c3d4-1"
CITATION = "mirror:books/x.md"
RECORD = RecordUpdate(citation=CITATION, sha256=hashlib.sha256(b"source x\n").hexdigest())
A_REL = "notes/tiromex/a.md"
D_REL = "notes/tiromex/d.md"
E_REL = "notes/tiromex/e.md"
D_TXT_REL = "notes/tiromex/d.txt"
RECREATED = b"d RECREATED by someone else\n"


class _Crash(BaseException):
    """A simulated hard stop (a SIGKILL) inside the apply."""


@pytest.fixture(autouse=True)
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in git_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    for name in IDENTITY_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


@pytest.fixture
def top(tx_vault: TxVault) -> Path:
    """A git vault with ``a.md``, ``d.md``, ``e.md`` and ``d.txt`` (no ``.md`` suffix) committed."""
    root = init_git_vault(tx_vault.root)
    commit_file(root, A_REL, "a old\n", "feat: a")
    commit_file(root, D_REL, "d old\n", "feat: d")
    commit_file(root, E_REL, "e old\n", "feat: e")
    commit_file(root, D_TXT_REL, "d old\n", "feat: d txt")
    return root


def _manifest(paths: TiromexPaths) -> Path:
    target = manifest_dir(paths) / f"{TX_ID}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _original(name: str) -> bytes:
    return f"{name[0]} old\n".encode()


def _write_set(top: Path, paths: TiromexPaths, delete: tuple[str, ...]) -> WriteSet:
    """Rewrite ``a.md`` first, then delete each of ``delete`` from its committed bytes."""
    write_set = WriteSet(top=top, paths=paths, writes={}, originals={})
    write_set.add(paths.folder / "a.md", b"a new\n", b"a old\n")
    for name in delete:
        write_set.add(paths.folder / name, None, _original(name))
    return write_set


def _apply(write_set: WriteSet, paths: TiromexPaths) -> str:
    return apply_and_commit(
        write_set,
        subject=SUBJECT,
        tx_id=TX_ID,
        identity=IDENTITY,
        manifest=_manifest(paths),
        paths=paths,
        record=RECORD,
    )


def _vault_files(top: Path) -> dict[str, bytes]:
    return {
        path.relative_to(top).as_posix(): path.read_bytes()
        for path in top.rglob("*")
        if path.is_file() and ".git" not in path.relative_to(top).parts
    }


def _holders(folder: Path, data: bytes, *extra: Path | None) -> list[Path]:
    """Every file under ``folder`` (plus ``extra``) that holds exactly ``data``."""
    found = {path for path in folder.rglob("*") if path.is_file()} | {path for path in extra if path is not None}
    return sorted(path for path in found if path.is_file() and path.read_bytes() == data)


def _failing_pre_commit_hook(top: Path) -> None:
    hook = top / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)


def _snapshot(top: Path, paths: TiromexPaths, moved: Path | None) -> dict[str, Any]:
    """What a hard stop right now leaves on disk: the vault files, the moved file and the manifest."""
    return {
        "moved": moved,
        "moved_bytes": None if moved is None else moved.read_bytes(),
        "files": _vault_files(top),
        "manifest": _manifest(paths).read_bytes(),
    }


def _restore_crash_state(top: Path, paths: TiromexPaths, seen: dict[str, Any]) -> None:
    """Undo whatever ran after the simulated stop, so the disk is as the stop left it."""
    for rel in _vault_files(top):
        (top / rel).unlink()
    for rel, data in seen["files"].items():
        (top / rel).parent.mkdir(parents=True, exist_ok=True)
        (top / rel).write_bytes(data)
    if seen["moved"] is not None:
        seen["moved"].write_bytes(seen["moved_bytes"])
    _manifest(paths).write_bytes(seen["manifest"])


def _crash_after_move_of(
    monkeypatch: pytest.MonkeyPatch,
    top: Path,
    paths: TiromexPaths,
    target: Path,
    edited: bytes | None,
    recreated: bytes | None = None,
) -> dict[str, Any]:
    """Stop hard right after ``target`` is moved aside.

    Another writer first replaces its bytes with ``edited``, and creates ``target`` again with
    ``recreated`` after the move.
    """
    seen: dict[str, Any] = {}

    def wrap(real: Callable[..., Any]) -> Callable[..., Any]:
        def move(src: Any, dst: Any, *args: Any, **kwargs: Any) -> Any:
            if seen or Path(src) != target or Path(dst) == target:
                return real(src, dst, *args, **kwargs)
            if edited is not None:
                target.write_bytes(edited)
            real(src, dst, *args, **kwargs)
            if recreated is not None:
                target.write_bytes(recreated)
            seen.update(_snapshot(top, paths, Path(dst)))
            raise _Crash

        return move

    monkeypatch.setattr(os, "replace", wrap(os.replace))
    monkeypatch.setattr(os, "rename", wrap(os.rename))
    return seen


def _crash_after_write_of(monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths, name: str) -> dict[str, Any]:
    """Stop hard right after ``name`` gets its new bytes, before any delete."""
    real_write = staging.atomic_write_bytes
    seen: dict[str, Any] = {}

    def write(*args: Any, **kwargs: Any) -> Any:
        result = real_write(*args, **kwargs)
        if Path(args[0]).name == name and not seen:
            seen.update(_snapshot(top, paths, None))
            raise _Crash
        return result

    monkeypatch.setattr(staging, "atomic_write_bytes", write)
    return seen


def _record_moves(monkeypatch: pytest.MonkeyPatch, target: Path) -> list[Path]:
    """Collect each path ``target`` is moved aside to."""
    moved: list[Path] = []

    def wrap(real: Callable[..., Any]) -> Callable[..., Any]:
        def move(src: Any, dst: Any, *args: Any, **kwargs: Any) -> Any:
            result = real(src, dst, *args, **kwargs)
            if Path(src) == target and Path(dst) != target:
                moved.append(Path(dst))
            return result

        return move

    monkeypatch.setattr(os, "replace", wrap(os.replace))
    monkeypatch.setattr(os, "rename", wrap(os.rename))
    return moved


def _before_next_git_after_move(
    monkeypatch: pytest.MonkeyPatch, target: Path, action: Callable[[], object]
) -> list[str]:
    """Once ``target`` is moved aside, run ``action`` once, right before the next git command."""
    moved = _record_moves(monkeypatch, target)
    done: list[str] = []
    real_run = subprocess.run

    def run(argv: Any, *args: Any, **kwargs: Any) -> Any:
        if moved and not done and isinstance(argv, list) and argv[:1] == ["git"]:
            action()
            done.append(target.name)
        return real_run(argv, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", run)
    return done


def _write_through_after_move(
    monkeypatch: pytest.MonkeyPatch, target: Path, fd: int, extra: bytes, offset: int | None = None
) -> list[str]:
    """Once ``target`` is moved aside, write ``extra`` through ``fd`` (at ``offset``) before the next git command."""

    def write() -> None:
        if offset is None:
            os.write(fd, extra)
        else:
            os.pwrite(fd, extra, offset)

    return _before_next_git_after_move(monkeypatch, target, write)


def _crash_after_commit(
    monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths, target: Path
) -> dict[str, Any]:
    """Stop hard right after the commit landed, before anything else runs; record the landed sha."""
    moved = _record_moves(monkeypatch, target)
    real_commit = staging.commit_paths
    seen: dict[str, Any] = {}

    def commit(*args: Any, **kwargs: Any) -> str:
        sha = real_commit(*args, **kwargs)
        kept = next((path for path in moved if path.exists()), None)
        seen.update(_snapshot(top, paths, kept), sha=sha)
        raise _Crash

    monkeypatch.setattr(staging, "commit_paths", commit)
    return seen


def _commit_then_fail(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Let the commit land, then report a git failure; collect the landed sha."""
    real_commit = staging.commit_paths
    landed: list[str] = []

    def commit(*args: Any, **kwargs: Any) -> str:
        landed.append(real_commit(*args, **kwargs))
        raise GitCommitError("lost the reply after the commit landed")

    monkeypatch.setattr(staging, "commit_paths", commit)
    return landed


def _recover_text(paths: TiromexPaths, top: Path) -> list[str]:
    """The journal lines of ``recover_interrupted``, or its error text when it refuses."""
    try:
        return recover_interrupted(paths, top)
    except ApplyError as exc:
        return [str(exc)]


def _open_for_append(path: Path) -> int:
    return os.open(path, os.O_WRONLY | os.O_APPEND)


def _escape_recovery_path(manifest: Path, moved: Path, escape: Callable[[str], str]) -> bytes:
    """Rewrite in place every manifest value that names ``moved``; return the tampered bytes."""

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            return {key: walk(value) for key, value in node.items()}
        if isinstance(node, list):
            return [walk(value) for value in node]
        if isinstance(node, str) and moved.name in node:
            return escape(node)
        return node

    data = json.loads(manifest.read_text(encoding="utf-8"))
    tampered = walk(data)
    assert tampered != data, f"the manifest names no recovery path for {moved.name}"
    manifest.write_text(json.dumps(tampered), encoding="utf-8")
    return manifest.read_bytes()


class TestRecoverInterruptedDelete:
    @pytest.mark.parametrize(
        ("delete", "crash_on"),
        [(("d.md",), "d.md"), (("d.md", "e.md"), "e.md"), (("d.txt",), "d.txt")],
        ids=["one", "second-of-two", "no-md-suffix"],
    )
    def test_crash_after_the_move_aside_restores_the_target_and_leaves_no_recovery_file(
        self,
        monkeypatch: pytest.MonkeyPatch,
        top: Path,
        paths: TiromexPaths,
        delete: tuple[str, ...],
        crash_on: str,
    ) -> None:
        before = head(top)
        files_before = _vault_files(top)
        seen = _crash_after_move_of(monkeypatch, top, paths, paths.folder / crash_on, None)
        with pytest.raises((_Crash, ApplyError)):
            _apply(_write_set(top, paths, delete), paths)
        assert seen["moved_bytes"] == _original(crash_on)
        assert crash_on not in seen["files"]  # the stop came while the target was moved aside
        _restore_crash_state(top, paths, seen)

        lines = recover_interrupted(paths, top)

        assert f"recovered interrupted apply: {SUBJECT}" in lines
        for name in delete:
            assert (paths.folder / name).read_bytes() == _original(name)
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert _vault_files(top) == files_before  # no moved-aside copy is stranded
        assert not seen["moved"].exists()
        assert not _manifest(paths).exists()
        assert head(top) == before

    @pytest.mark.parametrize(
        ("delete", "crash_on", "edited"),
        [(("d.md",), "d.md", b"d EDITED by someone else\n"), (("d.md", "e.md"), "e.md", b"e OLD\n")],
        ids=["longer", "same-length-second-of-two"],
    )
    def test_crash_after_moving_another_writers_bytes_keeps_them_at_a_named_path(
        self,
        monkeypatch: pytest.MonkeyPatch,
        top: Path,
        paths: TiromexPaths,
        delete: tuple[str, ...],
        crash_on: str,
        edited: bytes,
    ) -> None:
        target = paths.folder / crash_on
        seen = _crash_after_move_of(monkeypatch, top, paths, target, edited)
        with pytest.raises((_Crash, ApplyError)):
            _apply(_write_set(top, paths, delete), paths)
        assert seen["moved_bytes"] == edited
        _restore_crash_state(top, paths, seen)

        lines = recover_interrupted(paths, top)

        kept = [path for path in _holders(paths.folder, edited, seen["moved"]) if path != target]
        named = [path for path in kept if any(str(path) in line for line in lines)]
        assert named, f"the edited bytes are not kept at a non-target path the lines name: {lines}"
        target_bytes = target.read_bytes() if target.exists() else None
        assert target_bytes != _original(crash_on), f"the target was restored to the older original: {lines}"
        for name in delete:
            if name != crash_on:
                assert (paths.folder / name).read_bytes() == _original(name)
        assert (top / A_REL).read_bytes() == b"a old\n"

    def test_crash_before_any_delete_leaves_the_planned_targets_untouched(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths
    ) -> None:
        files_before = _vault_files(top)
        seen = _crash_after_write_of(monkeypatch, top, paths, "a.md")
        with pytest.raises((_Crash, ApplyError)):
            _apply(_write_set(top, paths, ("d.md", "e.md")), paths)
        assert seen["files"][A_REL] == b"a new\n"
        _restore_crash_state(top, paths, seen)

        lines = recover_interrupted(paths, top)

        assert f"recovered interrupted apply: {SUBJECT}" in lines
        assert _vault_files(top) == files_before
        assert not _manifest(paths).exists()

    def test_crash_then_another_writer_recreates_the_target_keeps_both_byte_sets(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths
    ) -> None:
        target = paths.folder / "d.md"
        seen = _crash_after_move_of(monkeypatch, top, paths, target, None, recreated=RECREATED)
        with pytest.raises((_Crash, ApplyError)):
            _apply(_write_set(top, paths, ("d.md",)), paths)
        assert seen["files"][D_REL] == RECREATED
        assert seen["moved_bytes"] == _original("d.md")
        _restore_crash_state(top, paths, seen)

        lines = _recover_text(paths, top)

        assert target.read_bytes() == RECREATED  # the other writer's file is not overwritten
        kept = [path for path in _holders(paths.folder, _original("d.md"), seen["moved"]) if path != target]
        named = [path for path in kept if any(str(path) in line for line in lines)]
        assert named, f"the moved bytes are not kept at a path the lines name: {lines}"

    @pytest.mark.parametrize("escape", ["dotdot", "absolute"])
    def test_manifest_recovery_path_outside_the_folder_is_refused_and_kept(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths, escape: str
    ) -> None:
        decoy = paths.folder.parent.parent / "decoy.md"
        decoy.write_bytes(_original("d.md"))  # bytes equal to the original, so a naive restore would take it
        seen = _crash_after_move_of(monkeypatch, top, paths, paths.folder / "d.md", None)
        with pytest.raises((_Crash, ApplyError)):
            _apply(_write_set(top, paths, ("d.md",)), paths)
        _restore_crash_state(top, paths, seen)
        rewrite = {
            "dotdot": lambda old: posixpath.join(posixpath.dirname(old), "..", "..", decoy.name),
            "absolute": lambda _old: str(decoy),
        }[escape]
        tampered = _escape_recovery_path(_manifest(paths), seen["moved"], rewrite)

        with pytest.raises(ApplyError):
            recover_interrupted(paths, top)

        assert decoy.read_bytes() == _original("d.md")
        assert _manifest(paths).read_bytes() == tampered
        assert not (paths.folder / "d.md").exists()

    def test_crash_right_after_the_commit_landed_keeps_the_commit_and_leaves_no_recovery_file(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths
    ) -> None:
        files_before = _vault_files(top)
        seen = _crash_after_commit(monkeypatch, top, paths, paths.folder / "d.md")
        with pytest.raises((_Crash, ApplyError)):
            _apply(_write_set(top, paths, ("d.md",)), paths)
        assert seen["moved_bytes"] == _original("d.md")  # the moved file is kept until the transaction ends
        _restore_crash_state(top, paths, seen)

        lines = recover_interrupted(paths, top)

        assert any(seen["sha"] in line for line in lines)
        assert head(top) == seen["sha"]
        assert not (top / D_REL).exists()
        assert (top / A_REL).read_bytes() == b"a new\n"
        assert set(_vault_files(top)) == set(files_before) - {D_REL}  # no moved-aside copy is left
        assert not _manifest(paths).exists()


class TestUnwindAfterDelete:
    def test_failed_commit_puts_the_deleted_target_back_and_leaves_no_recovery_file(
        self, top: Path, paths: TiromexPaths
    ) -> None:
        before = head(top)
        files_before = _vault_files(top)
        _failing_pre_commit_hook(top)

        with pytest.raises(ApplyError):
            _apply(_write_set(top, paths, ("d.md", "e.md")), paths)

        assert _vault_files(top) == files_before
        assert (top / D_REL).read_bytes() == b"d old\n"
        assert (top / E_REL).read_bytes() == b"e old\n"
        assert head(top) == before
        assert not _manifest(paths).exists()

    @pytest.mark.parametrize(
        ("name", "extra"), [("d.md", b"MORE from the writer\n"), ("e.md", b"x")], ids=["first", "second"]
    )
    def test_failed_commit_keeps_a_late_write_to_the_moved_file_and_names_its_path(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths, name: str, extra: bytes
    ) -> None:
        before = head(top)
        _failing_pre_commit_hook(top)
        fd = _open_for_append(paths.folder / name)
        try:
            written = _write_through_after_move(monkeypatch, paths.folder / name, fd, extra)
            with pytest.raises(ApplyError) as raised:
                _apply(_write_set(top, paths, ("d.md", "e.md")), paths)
        finally:
            os.close(fd)

        assert written == [name]
        holders = _holders(paths.folder, _original(name) + extra)
        assert holders, "the write through the open descriptor was lost"
        assert any(str(path) in str(raised.value) for path in holders)
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert head(top) == before

    def test_failed_commit_after_another_writer_recreated_the_target_keeps_both_byte_sets(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths
    ) -> None:
        before = head(top)
        target = paths.folder / "d.md"
        _failing_pre_commit_hook(top)
        done = _before_next_git_after_move(monkeypatch, target, lambda: target.write_bytes(RECREATED))

        with pytest.raises(ApplyError) as raised:
            _apply(_write_set(top, paths, ("d.md", "e.md")), paths)

        assert done == ["d.md"]
        assert target.read_bytes() == RECREATED  # the other writer's file is not overwritten
        kept = [path for path in _holders(paths.folder, _original("d.md")) if path != target]
        named = [path for path in kept if str(path) in str(raised.value)]
        assert named, f"the moved bytes are not kept at a path the error names: {raised.value}"
        assert (top / E_REL).read_bytes() == b"e old\n"
        assert head(top) == before


class TestCommitLandedThenGitFailed:
    def test_landed_commit_reported_as_failed_leaves_no_recovery_file(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths
    ) -> None:
        files_before = _vault_files(top)
        landed = _commit_then_fail(monkeypatch)

        try:
            outcome: str | None = _apply(_write_set(top, paths, ("d.md", "e.md")), paths)
        except ApplyError:
            outcome = None

        assert landed == [head(top)]
        assert outcome in (None, landed[0])
        assert set(_vault_files(top)) == set(files_before) - {D_REL, E_REL}  # no moved-aside copy is left

    def test_landed_commit_reported_as_failed_names_the_kept_late_write(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths
    ) -> None:
        before = head(top)
        landed = _commit_then_fail(monkeypatch)
        extra = b"MORE from the writer\n"
        fd = _open_for_append(paths.folder / "d.md")
        try:
            written = _write_through_after_move(monkeypatch, paths.folder / "d.md", fd, extra)
            with pytest.raises(ConcurrentChangeError) as raised:
                _apply(_write_set(top, paths, ("d.md", "e.md")), paths)
        finally:
            os.close(fd)

        assert written == ["d.md"]
        assert landed == [head(top)]
        assert landed[0] != before
        holders = _holders(paths.folder, _original("d.md") + extra)
        assert holders, "the write through the open descriptor was lost"
        assert any(str(path) in str(raised.value) for path in holders)
        assert _holders(paths.folder, _original("e.md")) == []  # the unchanged moved file is not kept


class TestOpenDescriptorAcrossTheRename:
    @pytest.mark.parametrize(
        ("name", "other", "extra"),
        [("d.md", "e.md", b"MORE from the writer\n"), ("e.md", "d.md", b"x"), ("d.txt", "e.md", b"x")],
        ids=["first", "second", "no-md-suffix"],
    )
    def test_write_through_a_descriptor_opened_before_the_delete_is_kept_and_reported(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths, name: str, other: str, extra: bytes
    ) -> None:
        fd = _open_for_append(paths.folder / name)
        try:
            written = _write_through_after_move(monkeypatch, paths.folder / name, fd, extra)
            with pytest.raises(ConcurrentChangeError) as raised:
                _apply(_write_set(top, paths, (name, other)), paths)
        finally:
            os.close(fd)

        assert written == [name]
        holders = _holders(paths.folder, _original(name) + extra)
        assert holders, "the write through the open descriptor was lost"
        assert any(str(path) in str(raised.value) for path in holders)
        outside_the_write_set = {paths.folder / other, paths.folder / "d.txt"}  # d.txt holds the same bytes as d.md
        stray = [path for path in _holders(paths.folder, _original(other)) if path not in outside_the_write_set]
        assert stray == []  # the unchanged moved file of the other delete is not kept

    def test_same_length_overwrite_through_a_descriptor_opened_before_the_delete_is_kept_and_reported(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths
    ) -> None:
        changed = b"D" + _original("d.md")[1:]
        assert len(changed) == len(_original("d.md"))
        assert changed != _original("d.md")
        fd = os.open(paths.folder / "d.md", os.O_WRONLY)  # no O_APPEND: an overwrite in place
        try:
            written = _write_through_after_move(monkeypatch, paths.folder / "d.md", fd, b"D", offset=0)
            with pytest.raises(ConcurrentChangeError) as raised:
                _apply(_write_set(top, paths, ("d.md", "e.md")), paths)
        finally:
            os.close(fd)

        assert written == ["d.md"]
        holders = _holders(paths.folder, changed)
        assert holders, "the same-length overwrite through the open descriptor was lost"
        assert any(str(path) in str(raised.value) for path in holders)

    def test_descriptor_held_without_a_write_lets_the_delete_commit_and_leaves_no_recovery_file(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths
    ) -> None:
        files_before = _vault_files(top)
        fd = _open_for_append(paths.folder / "d.md")
        try:
            written = _write_through_after_move(monkeypatch, paths.folder / "d.md", fd, b"")
            sha = _apply(_write_set(top, paths, ("d.md", "e.md")), paths)
        finally:
            os.close(fd)

        assert written == ["d.md"]
        assert sha == head(top)
        assert set(_vault_files(top)) == set(files_before) - {D_REL, E_REL}
        assert (top / A_REL).read_bytes() == b"a new\n"
