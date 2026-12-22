"""Staging deletes for ``bim tx``: a ``WriteSet`` entry of ``None`` removes the file in the same commit.

A delete lands in the one transaction commit, a failed commit puts the file back and unstages it,
recovery after an interrupted apply leaves the path clean, and a file another writer re-created is
left alone. The vault and the state home come from ``conftest.py``; every git repository lives
under ``tmp_path``, and git never sees the host's config or a repository above ``tmp_path``.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from bim.commands.tx.shared import prune as prune_module
from bim.commands.tx.shared.graph import TxGraph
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
    from collections.abc import Callable, Iterator

    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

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


def _index_blob(top: Path, rel: str) -> str:
    return git(top, "ls-files", "-s", "--", rel).stdout.split()[1]


def _subcommand(argv: list[str]) -> str:
    index = 3
    while index < len(argv) and argv[index] == "-c":
        index += 2
    return argv[index] if index < len(argv) else ""


def _interrupt_after_add(monkeypatch: pytest.MonkeyPatch, observe: Callable[[], None]) -> KeyboardInterrupt:
    """Run ``observe`` right after the first successful ``git add``, then raise KeyboardInterrupt."""
    real = subprocess.run
    error = KeyboardInterrupt("stop")

    def run(argv: Any, *args: Any, **kwargs: Any) -> Any:
        result = real(argv, *args, **kwargs)
        if isinstance(argv, list) and argv[:1] == ["git"] and _subcommand([str(part) for part in argv]) == "add":
            if result.returncode == 0:
                monkeypatch.setattr(subprocess, "run", real)
                observe()
                raise error
        return result

    monkeypatch.setattr(subprocess, "run", run)
    return error


def _recreate_after_unlink(monkeypatch: pytest.MonkeyPatch, target: Path, data: bytes) -> list[bool]:
    """Write ``data`` back to ``target`` right after its delete lands, as another writer would.

    A delete moves the target aside and unlinks the recovery file ``.<name>.<id>.recover``, so that
    unlink counts as the delete landing, like an unlink of the target itself.
    """
    fired: list[bool] = []
    for name in ("unlink", "remove"):
        real = getattr(os, name)

        def wrapper(path: Any, *args: Any, _real: Callable[..., None] = real, **kwargs: Any) -> None:
            _real(path, *args, **kwargs)
            gone = Path(os.fsdecode(path)).resolve()
            recovery = gone.parent == target.parent and gone.name.startswith(f".{target.name}.")
            if not fired and (gone == target or recovery):
                fired.append(True)
                target.write_bytes(data)

        monkeypatch.setattr(os, name, wrapper)
    return fired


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
            lambda top: (top / OLD_REL).write_bytes(b"old dirty\n"),  # the second delete, not the first
        ],
        ids=["dirty", "committed-same-length", "already-gone", "second-delete-dirty"],
    )
    def test_delete_of_a_file_changed_since_the_plan_raises_and_deletes_nothing(
        self, top: Path, paths: TiromexPaths, change: Any
    ) -> None:
        change(top)
        before = head(top)
        rels = (GONE_REL, OLD_REL)
        kept = {rel: (top / rel).read_bytes() if (top / rel).exists() else None for rel in rels}
        status_before = _status(top)

        with pytest.raises(ConcurrentChangeError) as raised:
            _apply(_write_set(top, paths), paths)

        assert isinstance(raised.value, ApplyError)
        assert head(top) == before
        assert {rel: (top / rel).read_bytes() if (top / rel).exists() else None for rel in rels} == kept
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
        assert _index_blob(top, GONE_REL) == _blob(GONE)  # our staged removal does not stay in the index
        assert (top / OLD_REL).read_bytes() == OLD
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert not _manifest(paths).exists()

    def test_staged_recreated_file_keeps_its_index_entry_on_rollback(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths
    ) -> None:
        def recreate_and_stage() -> None:
            (top / GONE_REL).write_bytes(OTHER)
            git(top, "add", "--", GONE_REL)

        error = _interrupt_after_add(monkeypatch, recreate_and_stage)
        before = head(top)

        with pytest.raises(KeyboardInterrupt) as raised:
            _apply(_write_set(top, paths), paths)

        assert raised.value is error
        assert head(top) == before
        assert (top / GONE_REL).read_bytes() == OTHER
        assert _index_blob(top, GONE_REL) == _blob(OTHER)
        assert (top / OLD_REL).read_bytes() == OLD
        assert _index_blob(top, OLD_REL) == _blob(OLD)
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert not _manifest(paths).exists()

    def test_failed_write_before_the_delete_keeps_the_file(self, top: Path, paths: TiromexPaths) -> None:
        locked = paths.folder / "locked"
        locked.mkdir()
        write_set = WriteSet(top=top, paths=paths, writes={}, originals={})
        write_set.add(paths.folder / "a.md", b"a new\n", b"a old\n")
        write_set.add(locked / "x.md", b"x new\n", None)  # a write that cannot land, planned before the delete
        write_set.add(paths.folder / "gone.md", None, GONE)
        before = head(top)
        locked.chmod(0o555)
        try:
            with pytest.raises((ApplyError, OSError)):
                _apply(write_set, paths)
        finally:
            locked.chmod(0o755)

        assert head(top) == before
        assert (top / GONE_REL).read_bytes() == GONE
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert not (locked / "x.md").exists()
        assert _status(top, A_REL, GONE_REL) == ""
        assert _index_blob(top, GONE_REL) == _blob(GONE)

    def test_file_recreated_after_the_unlink_stops_the_commit(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths
    ) -> None:
        fired = _recreate_after_unlink(monkeypatch, top / GONE_REL, OTHER)
        before = head(top)

        with pytest.raises(ApplyError):
            _apply(_write_set(top, paths), paths)

        assert fired == [True]
        assert head(top) == before
        assert git(top, "ls-tree", "--name-only", "HEAD", "--", GONE_REL).stdout.strip() == GONE_REL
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

    @pytest.mark.parametrize(
        ("staged", "blob"), [(False, _blob(GONE)), (True, _blob(OTHER))], ids=["unstaged", "staged-by-another"]
    )
    def test_recreated_file_left_alone_on_recovery(
        self, top: Path, paths: TiromexPaths, staged: bool, blob: str
    ) -> None:
        before = head(top)
        _land_without_record(top, paths)
        _unland(top, before)
        (top / GONE_REL).write_bytes(OTHER)  # another writer re-creates the deleted file
        if staged:
            git(top, "add", "--", GONE_REL)

        lines = recover_interrupted(paths, top)

        assert f"recovered interrupted apply: {SUBJECT}" in lines
        assert any(_left_for(GONE_REL).search(line) for line in lines)
        assert not any(_left_for(OLD_REL).search(line) or _left_for(A_REL).search(line) for line in lines)
        assert head(top) == before
        assert (top / GONE_REL).read_bytes() == OTHER
        assert _index_blob(top, GONE_REL) == blob  # no staged removal of ours; another writer's stage kept
        assert (top / OLD_REL).read_bytes() == OLD
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert _status(top, OLD_REL, A_REL) == ""
        assert not _manifest(paths).exists()

    def test_apply_stopped_before_the_unlink_recovers_with_the_file_kept(
        self, top: Path, paths: TiromexPaths, tmp_path: Path
    ) -> None:
        before = head(top)
        journal = tmp_path / "journal-copy.json"
        _pre_commit_hook(top, f"cp '{_manifest(paths)}' '{journal}'\nexit 1\n")
        with pytest.raises(ApplyError):
            _apply(_write_set(top, paths), paths)
        (top / ".git" / "hooks" / "pre-commit").unlink()
        _manifest(paths).write_bytes(journal.read_bytes())  # the journal a kill before any file change leaves
        assert (top / GONE_REL).read_bytes() == GONE

        lines = recover_interrupted(paths, top)

        assert f"recovered interrupted apply: {SUBJECT}" in lines
        assert not any(LEFT in line for line in lines)
        assert head(top) == before
        assert (top / GONE_REL).read_bytes() == GONE
        assert (top / OLD_REL).read_bytes() == OLD
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert _status(top) == ""
        assert _index_blob(top, GONE_REL) == _blob(GONE)
        assert not _manifest(paths).exists()

    def test_tx_commit_lacking_a_delete_stops_recovery_and_keeps_the_manifest(
        self, top: Path, paths: TiromexPaths
    ) -> None:
        before = head(top)
        _land_without_record(top, paths, both=False)
        _unland(top, before)
        git(top, "reset", "-q", "--", GONE_REL)  # our removal leaves the index; the commit below holds only a.md
        git(top, "-c", "commit.gpgsign=false", "commit", "-q", "-m", f"{SUBJECT}\n\nTx-Id: {TX_ID}", "--", A_REL)
        sha = head(top)
        assert _name_status(top, sha) == [f"M {A_REL}"]

        with pytest.raises(RecoveryRequiredError) as raised:
            recover_interrupted(paths, top)

        message = str(raised.value)
        assert str(_manifest(paths)) in message
        assert sha in message
        lacks = message.split("lacks:", 1)[1]
        assert "gone.md" in lacks
        assert "a.md" not in lacks
        assert _manifest(paths).exists()
        assert head(top) == sha
        assert not (top / GONE_REL).exists()
        assert (top / A_REL).read_bytes() == b"a new\n"
        assert load_records(paths) == {}


# --------------------------------------------------------------------------- #
# Regression tests for the prune sweep's own candidate-recheck pipeline:
# ``prune``, ``find_candidates`` and ``build_reference_index`` (via ``external_inbound``).
# Every vault and git repository below lives under ``tx_vault``/``tmp_path`` too.
# --------------------------------------------------------------------------- #

PRUNE_NOW = dt.datetime(2026, 6, 1, tzinfo=dt.timezone.utc)
PRUNE_WINDOW_DAYS = 30
PRUNE_CANDIDATE_ID = "20260411145300"


def _prune_candidate(paths: TiromexPaths, target: str) -> prune_module.PruneCandidate:
    """Return the sole found candidate matching ``target``, rebuilding the graph fresh."""
    found = prune_module.find_candidates(TxGraph.build(paths), window_days=PRUNE_WINDOW_DAYS, now=PRUNE_NOW)
    [match] = [candidate for candidate in found if candidate.path == target]
    return match


def _run_prune(top: Path, paths: TiromexPaths, candidate: prune_module.PruneCandidate) -> prune_module.PruneOutcome:
    return prune_module.prune(top, paths, candidate, window_days=PRUNE_WINDOW_DAYS, now=PRUNE_NOW, identity=IDENTITY)


class TestReferenceScanSafety:
    """prune.py:131 — an incomplete or unsafe work-tree scan must not be treated as a clean one."""

    def test_outside_markdown_symlink_blocks_prune_without_reading_its_target(
        self, top: Path, paths: TiromexPaths, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        outside = tmp_path / "outside.md"
        outside.write_text("Outside the worktree.\n", encoding="utf-8")
        alias = top / "outside.md"
        alias.symlink_to(outside)
        read_text = Path.read_text

        def guarded_read(path: Path, *args: Any, **kwargs: Any) -> str:
            assert path not in (alias, outside), "backlink scan read a Markdown symlink outside the worktree"
            return read_text(path, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", guarded_read)
        index = prune_module.build_reference_index(top, paths)

        assert index.external_inbound(A_REL) == ["outside.md"]

    def test_alias_outside_tiromex_counts_as_an_external_backlink(
        self, top: Path, paths: TiromexPaths, tx_notes: TxNoteBuilder
    ) -> None:
        source = tx_notes.write(tx_notes.concept(backmatter=["- supports:: [[notes/tiromex/a]]"]), "source")
        (top / "alias.md").symlink_to(source)

        assert prune_module.build_reference_index(top, paths).external_inbound(A_REL) == ["alias.md"]

    def test_prune_refuses_the_delete_when_a_work_tree_directory_cannot_be_scanned(
        self, tx_vault: TxVault, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        target = f"{tx_notes.prefix}/{PRUNE_CANDIDATE_ID}.md"
        tx_notes.write(tx_notes.concept(PRUNE_CANDIDATE_ID), PRUNE_CANDIDATE_ID)
        root = init_git_vault(tx_vault.root)
        blocked = root / "notes" / "blocked"
        blocked.mkdir(parents=True)
        (blocked / "hidden.md").write_text(f"See [[{PRUNE_CANDIDATE_ID}]].\n", encoding="utf-8")
        candidate = _prune_candidate(paths, target)
        before = head(root)
        blocked.chmod(0o000)
        try:
            outcome = _run_prune(root, paths, candidate)
        finally:
            blocked.chmod(0o755)

        assert outcome.sha is None
        assert outcome.skipped is not None
        assert outcome.skipped.strip()
        assert head(root) == before
        assert (root / target).exists()

    def test_prune_still_deletes_when_every_work_tree_directory_is_readable(
        self, tx_vault: TxVault, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        """Control for the test above: an extra, fully readable directory must not block the prune."""
        target = f"{tx_notes.prefix}/{PRUNE_CANDIDATE_ID}.md"
        tx_notes.write(tx_notes.concept(PRUNE_CANDIDATE_ID), PRUNE_CANDIDATE_ID)
        root = init_git_vault(tx_vault.root)
        open_dir = root / "notes" / "open"
        open_dir.mkdir(parents=True)
        (open_dir / "unrelated.md").write_text("Nothing to do with it.\n", encoding="utf-8")
        candidate = _prune_candidate(paths, target)

        outcome = _run_prune(root, paths, candidate)

        assert outcome.skipped is None
        assert outcome.sha is not None
        assert not (root / target).exists()


class TestPruneGraphFreshness:
    """prune.py:249 — the write plan must reflect a relation that lands during the reference scan."""

    def test_prune_cancels_when_a_relation_lands_during_the_reference_scan(
        self, tx_vault: TxVault, tx_notes: TxNoteBuilder, paths: TiromexPaths, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        target = f"{tx_notes.prefix}/{PRUNE_CANDIDATE_ID}.md"
        tx_notes.write(tx_notes.concept(PRUNE_CANDIDATE_ID), PRUNE_CANDIDATE_ID)
        root = init_git_vault(tx_vault.root)
        candidate = _prune_candidate(paths, target)
        opponent_id = "20260411145306"
        opponent_text = tx_notes.concept(
            opponent_id,
            "Opponent",
            backmatter=[f"- contradicts:: [[{tx_notes.prefix}/{PRUNE_CANDIDATE_ID}|Knowledge is justified belief]]"],
        )
        real_external_inbound = prune_module.external_inbound
        landed: list[bool] = []

        def _external_inbound_after_late_relation(
            scan_top: Path, scan_paths: TiromexPaths, scan_target: str
        ) -> list[str]:
            # Simulate a relation landing on disk exactly as the reference scan starts: the scan
            # itself does not create this, but it is the only point ``prune`` reaches between
            # building its graph and planning the write set, so this is where the race lands.
            if not landed:
                landed.append(True)
                commit_file(scan_top, f"{tx_notes.prefix}/{opponent_id}.md", opponent_text, "feat: late opponent")
            return real_external_inbound(scan_top, scan_paths, scan_target)

        monkeypatch.setattr(prune_module, "external_inbound", _external_inbound_after_late_relation)

        outcome = _run_prune(root, paths, candidate)

        assert landed == [True]
        assert outcome.skipped is not None
        assert outcome.skipped.strip()
        assert outcome.sha is None
        assert (root / target).exists()


class TestMalformedIndexProtection:
    """prune.py:179 — a malformed index with two members blocks must not hide a live reference."""

    def test_prune_refuses_when_a_malformed_index_still_lists_the_target_in_a_second_block(
        self, tx_vault: TxVault, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        index_id = "20260411140000"
        target = f"{tx_notes.prefix}/{PRUNE_CANDIDATE_ID}.md"
        index_rel = f"{tx_notes.prefix}/{index_id}.md"
        tx_notes.write(tx_notes.concept(PRUNE_CANDIDATE_ID), PRUNE_CANDIDATE_ID)
        well_formed = tx_notes.index(index_id, members=[])
        malformed = (
            well_formed
            + "<!-- tx:members -->\n"
            + f"- [[{tx_notes.prefix}/{PRUNE_CANDIDATE_ID}|Knowledge is justified belief]]\n"
            + "<!-- /tx:members -->\n"
        )
        tx_notes.write(malformed, index_id)
        root = init_git_vault(tx_vault.root)
        candidate = _prune_candidate(paths, target)
        before = head(root)

        outcome = _run_prune(root, paths, candidate)

        assert outcome.skipped is not None
        assert outcome.skipped.strip()
        assert outcome.sha is None
        assert head(root) == before
        assert (root / target).exists()
        assert (root / index_rel).read_text(encoding="utf-8") == malformed

    def test_prune_rewrites_a_well_formed_index_that_lists_the_target_in_its_one_block(
        self, tx_vault: TxVault, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        """Control for the test above: a single, well-formed block must still be read and rewritten."""
        index_id = "20260411140000"
        target = f"{tx_notes.prefix}/{PRUNE_CANDIDATE_ID}.md"
        index_rel = f"{tx_notes.prefix}/{index_id}.md"
        tx_notes.write(tx_notes.concept(PRUNE_CANDIDATE_ID), PRUNE_CANDIDATE_ID)
        tx_notes.write(tx_notes.index(index_id), index_id)
        root = init_git_vault(tx_vault.root)
        candidate = _prune_candidate(paths, target)

        outcome = _run_prune(root, paths, candidate)

        assert outcome.skipped is None
        assert outcome.sha is not None
        assert not (root / target).exists()
        assert f"[[{tx_notes.prefix}/{PRUNE_CANDIDATE_ID}|" not in (root / index_rel).read_text(encoding="utf-8")
