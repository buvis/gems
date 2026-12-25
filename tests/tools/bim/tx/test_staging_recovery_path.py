"""Delete recovery path in ``bim tx`` staging: a moved-aside target is journaled and kept to the end.

A crash after a delete moved its target aside must leave enough in the manifest for
``recover_interrupted`` to put the bytes back, and a writer that still holds a descriptor on
the moved file must never lose an edit it writes after the delete read the file.

The vault and the state home come from ``conftest.py``; every git repository lives under
``tmp_path``, and git never sees the host's config or a repository above ``tmp_path``.
"""

from __future__ import annotations

import hashlib
import os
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
from bim.shared.git_commit import GitIdentity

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
    """A git vault with ``a.md``, ``d.md`` and ``e.md`` committed."""
    root = init_git_vault(tx_vault.root)
    commit_file(root, A_REL, "a old\n", "feat: a")
    commit_file(root, D_REL, "d old\n", "feat: d")
    commit_file(root, E_REL, "e old\n", "feat: e")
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
    monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths, target: Path, edited: bytes | None
) -> dict[str, Any]:
    """Stop hard right after ``target`` is moved aside; another writer first replaces its bytes with ``edited``."""
    seen: dict[str, Any] = {}

    def wrap(real: Callable[..., Any]) -> Callable[..., Any]:
        def move(src: Any, dst: Any, *args: Any, **kwargs: Any) -> Any:
            if seen or Path(src) != target or Path(dst) == target:
                return real(src, dst, *args, **kwargs)
            if edited is not None:
                target.write_bytes(edited)
            real(src, dst, *args, **kwargs)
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


def _write_through_after_move(monkeypatch: pytest.MonkeyPatch, target: Path, fd: int, extra: bytes) -> list[str]:
    """Once ``target`` is moved aside, write ``extra`` through ``fd`` right before the next git command."""
    moved: list[Path] = []
    written: list[str] = []

    def wrap(real: Callable[..., Any]) -> Callable[..., Any]:
        def move(src: Any, dst: Any, *args: Any, **kwargs: Any) -> Any:
            result = real(src, dst, *args, **kwargs)
            if Path(src) == target and Path(dst) != target:
                moved.append(Path(dst))
            return result

        return move

    real_run = subprocess.run

    def run(argv: Any, *args: Any, **kwargs: Any) -> Any:
        if moved and not written and isinstance(argv, list) and argv[:1] == ["git"]:
            os.write(fd, extra)
            written.append(target.name)
        return real_run(argv, *args, **kwargs)

    monkeypatch.setattr(os, "replace", wrap(os.replace))
    monkeypatch.setattr(os, "rename", wrap(os.rename))
    monkeypatch.setattr(subprocess, "run", run)
    return written


def _open_for_append(path: Path) -> int:
    return os.open(path, os.O_WRONLY | os.O_APPEND)


class TestRecoverInterruptedDelete:
    @pytest.mark.parametrize(
        ("delete", "crash_on"), [(("d.md",), "d.md"), (("d.md", "e.md"), "e.md")], ids=["one", "second-of-two"]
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


class TestOpenDescriptorAcrossTheRename:
    @pytest.mark.parametrize(
        ("name", "other", "extra"),
        [("d.md", "e.md", b"MORE from the writer\n"), ("e.md", "d.md", b"x")],
        ids=["first", "second"],
    )
    def test_write_through_a_descriptor_opened_before_the_delete_is_kept_and_reported(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths, name: str, other: str, extra: bytes
    ) -> None:
        fd = _open_for_append(paths.folder / name)
        try:
            written = _write_through_after_move(monkeypatch, paths.folder / name, fd, extra)
            with pytest.raises(ConcurrentChangeError) as raised:
                _apply(_write_set(top, paths, ("d.md", "e.md")), paths)
        finally:
            os.close(fd)

        assert written == [name]
        holders = _holders(paths.folder, _original(name) + extra)
        assert holders, "the write through the open descriptor was lost"
        assert any(str(path) in str(raised.value) for path in holders)
        stray = [path for path in _holders(paths.folder, _original(other)) if path != paths.folder / other]
        assert stray == []  # the unchanged moved file of the other delete is not kept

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
