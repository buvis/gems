"""Staging deletes for ``bim tx``: a ``WriteSet`` entry of ``None`` removes the file in the same commit.

A delete lands in the one transaction commit, a failed commit puts the file back and unstages it,
recovery after an interrupted apply leaves the path clean, and a file another writer re-created is
left alone. The vault and the state home come from ``conftest.py``; every git repository lives
under ``tmp_path``, and git never sees the host's config or a repository above ``tmp_path``.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import TYPE_CHECKING, Any

import pytest
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.staging import (
    ApplyError,
    ConcurrentChangeError,
    RecordPendingError,
    RecordUpdate,
    RecoveryRequiredError,
    WriteSet,
    apply_and_commit,
    manifest_dir,
    recover_interrupted,
)
from bim.commands.tx.shared.state import load_records, state_file
from bim.shared.git_commit import GitIdentity

from tests.tools.bim.tx.fixtures.ingest import commit_file, git, git_env, head, init_git_vault

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from tests.tools.bim.tx.conftest import TxVault

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
IDENTITY = GitIdentity(name="Tess Prune", email="tess@example.org")
SUBJECT = "tx prune: mirror:books/x.md"
TX_ID = "20261213120000a1b2c3d4-1"
RECORD = RecordUpdate(citation="mirror:books/x.md", sha256=hashlib.sha256(b"source x\n").hexdigest())
A_REL = "notes/tiromex/a.md"
GONE_REL = "notes/tiromex/gone.md"
OLD_REL = "notes/tiromex/sub/old.md"
KEEP_REL = "notes/tiromex/gone.md.keep"  # shares the prefix of the deleted file; must stay untouched
GONE = b"gone old\n"
OLD = b"old sub note\n"
KEEP = b"keep me\n"
OTHER = b"gone by another\n"
LEFT = "left in place, changed by another writer"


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
    """A git vault with ``a.md``, ``gone.md``, ``sub/old.md`` and ``gone.md.keep`` committed."""
    root = init_git_vault(tx_vault.root)
    commit_file(root, A_REL, "a old\n", "feat: a")
    commit_file(root, GONE_REL, GONE.decode(), "feat: gone")
    commit_file(root, OLD_REL, OLD.decode(), "feat: old")
    commit_file(root, KEEP_REL, KEEP.decode(), "feat: keep")
    return root


def _blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def _manifest(paths: TiromexPaths) -> Path:
    target = manifest_dir(paths) / f"{TX_ID}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _write_set(top: Path, paths: TiromexPaths, *, both: bool = True) -> WriteSet:
    """Edit ``a.md`` and delete ``gone.md`` (and ``sub/old.md`` when ``both``) in one set."""
    write_set = WriteSet(top=top, paths=paths, writes={}, originals={})
    write_set.add(paths.folder / "a.md", b"a new\n", b"a old\n")
    write_set.add(paths.folder / "gone.md", None, GONE)
    if both:
        write_set.add(paths.folder / "sub" / "old.md", None, OLD)
    return write_set


def _apply(write_set: WriteSet, paths: TiromexPaths) -> str:
    manifest = _manifest(paths)
    return apply_and_commit(
        write_set, subject=SUBJECT, tx_id=TX_ID, identity=IDENTITY, manifest=manifest, paths=paths, record=RECORD
    )


def _status(top: Path, *rels: str) -> str:
    return git(top, "status", "--porcelain", "--untracked-files=all", "--", *rels).stdout


def _name_status(top: Path, sha: str) -> list[str]:
    out = git(top, "diff-tree", "--no-commit-id", "--name-status", "-r", sha).stdout
    return sorted(" ".join(line.split()) for line in out.splitlines())


def _pre_commit_hook(top: Path, body: str) -> None:
    hook = top / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    hook.chmod(0o755)


def _land_without_record(top: Path, paths: TiromexPaths, *, both: bool = True) -> str:
    """Land the delete commit with a broken record store so its manifest stays; repair the state file."""
    state_file(paths).parent.mkdir(parents=True, exist_ok=True)
    state_file(paths).write_bytes(b"{broken state")
    with pytest.raises(RecordPendingError) as raised:
        _apply(_write_set(top, paths, both=both), paths)
    state_file(paths).unlink()
    return raised.value.sha


def _unland(top: Path, before: str) -> None:
    """Undo the commit but keep its index, as if the apply stopped between ``git add`` and the commit."""
    git(top, "reset", "-q", "--soft", before)
    git(top, "reflog", "expire", "--expire=now", "--all")  # recovery cannot find the commit


def _dicts(value: Any) -> Iterator[dict[str, Any]]:
    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from _dicts(item)
    elif isinstance(value, list):
        for item in value:
            yield from _dicts(item)


def _left_for(rel: str) -> re.Pattern[str]:
    return re.compile(rf"{LEFT}: \S*{re.escape(rel)}(?!\S)")


class TestDeleteLands:
    @pytest.mark.parametrize(
        ("both", "deleted"),
        [(False, [GONE_REL]), (True, [GONE_REL, OLD_REL])],
        ids=["one-delete", "two-deletes"],
    )
    def test_delete_lands_in_one_commit_with_the_writes(
        self, top: Path, paths: TiromexPaths, both: bool, deleted: list[str]
    ) -> None:
        before = head(top)

        sha = _apply(_write_set(top, paths, both=both), paths)

        assert sha == head(top) != before
        assert git(top, "rev-parse", f"{sha}^").stdout.strip() == before
        assert git(top, "log", "-1", "--format=%B", sha).stdout.strip() == f"{SUBJECT}\n\nTx-Id: {TX_ID}"
        assert _name_status(top, sha) == sorted([f"M {A_REL}", *(f"D {rel}" for rel in deleted)])
        for rel in deleted:
            assert not (top / rel).exists()
            assert git(top, "ls-files", "--", rel).stdout == ""
        assert (top / A_REL).read_bytes() == b"a new\n"
        assert (top / OLD_REL).exists() is not both
        assert (top / KEEP_REL).read_bytes() == KEEP
        assert _status(top, A_REL, GONE_REL, OLD_REL, KEEP_REL) == ""
        assert not _manifest(paths).exists()

    def test_manifest_records_each_delete_with_null_hashes(self, top: Path, paths: TiromexPaths) -> None:
        sha = _land_without_record(top, paths)

        data = json.loads(_manifest(paths).read_text(encoding="utf-8"))
        entries = list(_dicts(data))
        deletes = [entry for entry in entries if entry.get("deleted") is True]
        assert len(deletes) == 2
        for entry in deletes:
            assert entry["sha256"] is None
            assert entry["blob"] is None
        writes = [entry for entry in entries if entry.get("blob")]
        assert writes  # the a.md write still records its blob
        assert all(entry.get("deleted") is not True for entry in writes)
        assert _name_status(top, sha) == sorted([f"M {A_REL}", f"D {GONE_REL}", f"D {OLD_REL}"])

    @pytest.mark.parametrize(
        "change",
        [
            lambda top: (top / GONE_REL).write_bytes(b"gone dirty\n"),
            lambda top: commit_file(top, GONE_REL, "GONE OLD\n", "feat: other"),
            lambda top: (top / GONE_REL).unlink(),
        ],
        ids=["dirty", "committed-same-length", "already-gone"],
    )
    def test_delete_of_a_file_changed_since_the_plan_raises_and_deletes_nothing(
        self, top: Path, paths: TiromexPaths, change: Any
    ) -> None:
        change(top)
        before = head(top)
        kept = (top / GONE_REL).read_bytes() if (top / GONE_REL).exists() else None
        status_before = _status(top)

        with pytest.raises(ConcurrentChangeError) as raised:
            _apply(_write_set(top, paths), paths)

        assert isinstance(raised.value, ApplyError)
        assert head(top) == before
        assert ((top / GONE_REL).read_bytes() if (top / GONE_REL).exists() else None) == kept
        assert (top / OLD_REL).read_bytes() == OLD
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert _status(top) == status_before
        assert not _manifest(paths).exists()


class TestDeleteRollback:
    def test_delete_rolled_back_when_commit_fails(self, top: Path, paths: TiromexPaths) -> None:
        _pre_commit_hook(top, "echo 'hook refuses prune' >&2\nexit 1\n")
        before = head(top)

        with pytest.raises(ApplyError) as raised:
            _apply(_write_set(top, paths), paths)

        assert "hook refuses prune" in str(raised.value)
        assert not isinstance(raised.value, (ConcurrentChangeError, RecoveryRequiredError))
        assert head(top) == before
        assert (top / GONE_REL).read_bytes() == GONE
        assert (top / OLD_REL).read_bytes() == OLD
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert _status(top) == ""
        assert git(top, "ls-files", "-s", "--", GONE_REL).stdout.split()[1] == _blob(GONE)
        assert git(top, "ls-files", "-s", "--", OLD_REL).stdout.split()[1] == _blob(OLD)
        assert git(top, "diff", "--cached", "--name-only").stdout == ""
        assert not _manifest(paths).exists()

    def test_recreated_file_left_alone_on_rollback(self, top: Path, paths: TiromexPaths) -> None:
        _pre_commit_hook(top, f"printf '{OTHER.decode().rstrip()}\\n' > {GONE_REL}\nexit 1\n")
        before = head(top)

        with pytest.raises(ApplyError) as raised:
            _apply(_write_set(top, paths), paths)

        message = str(raised.value)
        assert _left_for(GONE_REL).search(message)
        assert not _left_for(OLD_REL).search(message)
        assert not _left_for(A_REL).search(message)
        assert head(top) == before
        assert (top / GONE_REL).read_bytes() == OTHER
        assert (top / OLD_REL).read_bytes() == OLD
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert not _manifest(paths).exists()


class TestDeleteRecovery:
    def test_interrupted_delete_recovered_clean(self, top: Path, paths: TiromexPaths) -> None:
        before = head(top)
        _land_without_record(top, paths)
        _unland(top, before)
        assert not (top / GONE_REL).exists()
        assert _status(top, GONE_REL).startswith("D ")  # the removal is staged before recovery

        lines = recover_interrupted(paths, top)

        assert f"recovered interrupted apply: {SUBJECT}" in lines
        assert not any(LEFT in line for line in lines)
        assert head(top) == before
        assert (top / GONE_REL).read_bytes() == GONE
        assert (top / OLD_REL).read_bytes() == OLD
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert (top / KEEP_REL).read_bytes() == KEEP
        assert _status(top, GONE_REL, OLD_REL, A_REL, KEEP_REL) == ""
        assert git(top, "ls-files", "-s", "--", GONE_REL).stdout.split()[1] == _blob(GONE)
        assert load_records(paths) == {}
        assert not _manifest(paths).exists()
        assert recover_interrupted(paths, top) == []

    def test_recreated_file_left_alone_on_recovery(self, top: Path, paths: TiromexPaths) -> None:
        before = head(top)
        _land_without_record(top, paths)
        _unland(top, before)
        (top / GONE_REL).write_bytes(OTHER)  # another writer re-creates the deleted file

        lines = recover_interrupted(paths, top)

        assert f"recovered interrupted apply: {SUBJECT}" in lines
        assert any(_left_for(GONE_REL).search(line) for line in lines)
        assert not any(_left_for(OLD_REL).search(line) or _left_for(A_REL).search(line) for line in lines)
        assert head(top) == before
        assert (top / GONE_REL).read_bytes() == OTHER
        assert (top / OLD_REL).read_bytes() == OLD
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert _status(top, OLD_REL, A_REL) == ""
        assert not _manifest(paths).exists()
