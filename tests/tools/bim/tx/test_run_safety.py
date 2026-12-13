"""Run safety for ``bim tx ingest``: the git gate, the tx identity, the per-vault lock and git reads.

The vault and the state home come from ``conftest.py``; every git repository lives under
``tmp_path``, and git never sees the host's config or a repository above ``tmp_path``.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import fcntl
import hashlib
import os
import subprocess
import unicodedata
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from bim.commands.tx.ingest import CommandTxIngest, IngestLimits
from bim.commands.tx.shared.git import GIT_REFUSAL, TxGitError, require_work_tree, tx_identity
from bim.commands.tx.shared.lock import LockBusyError, lock_path, tx_lock
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.settings import TxSettings
from bim.commands.tx.shared.staging import manifest_dir
from bim.commands.tx.shared.state import SourceRecord, load_records, save_record, vault_digest
from bim.shared.git_commit import GitCommitError, GitIdentity, commit_paths, index_blobs, landed_commit
from bim.shared.llm.base import BackendError, LLMRequest

from tests.tools.bim.tx.fixtures.ingest import (
    ACCEPTED_ID,
    EPISTEMICS_ID,
    IngestBed,
    RecordingBackend,
    accepted_note,
    changed_files,
    citing,
    commit_file,
    conflict_payload,
    draft,
    edit,
    git,
    git_env,
    head,
    init_git_vault,
    init_repo,
    journals,
    make_ingest_bed,
    subjects,
    write_source,
)

if TYPE_CHECKING:
    from buvis.pybase.result import CommandResult

    from tests.tools.bim.tx.conftest import TxVault

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
NOW = dt.datetime(2027, 5, 1, 10, 0, tzinfo=dt.UTC)
LATER = NOW + dt.timedelta(days=1)
LAST = NOW + dt.timedelta(days=2)
LIMITS = IngestLimits(max_sources=5, timeout_seconds=60, max_body_lines=12, settle_minutes=10)
TX_IDENTITY = GitIdentity(name="Tess Ingest", email="tess@example.org")
FOLDER_REL = "notes/tiromex"


@pytest.fixture(autouse=True)
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in git_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    for name in IDENTITY_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


def _other_paths(tmp_path: Path) -> TiromexPaths:
    zettelkasten = tmp_path.resolve() / "vault2" / "notes"
    (zettelkasten / "tiromex").mkdir(parents=True)
    return resolve_tiromex(zettelkasten, "tiromex")


def _blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def _can_flock(path: Path) -> bool:
    """True when a fresh descriptor can take the exclusive lock on ``path`` right now."""
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    else:
        fcntl.flock(fd, fcntl.LOCK_UN)
        return True
    finally:
        os.close(fd)


def _subcommand(argv: list[str]) -> str:
    index = 3
    while argv[index] == "-c":
        index += 2
    return argv[index]


class TestGitGate:
    def test_vault_root_repository_is_the_work_tree(self, tx_vault: TxVault, paths: TiromexPaths) -> None:
        top = init_git_vault(tx_vault.root)

        assert require_work_tree(paths) == top == tx_vault.root

    def test_vault_inside_an_outer_repository_returns_the_outer_top(self, tmp_path: Path) -> None:
        outer = init_git_vault(tmp_path / "outer", "vault/notes/tiromex")
        nested = resolve_tiromex(outer / "vault" / "notes", "tiromex")

        assert require_work_tree(nested) == outer

    def test_vault_outside_any_work_tree_is_refused(self, tx_vault: TxVault, paths: TiromexPaths) -> None:
        with pytest.raises(TxGitError) as raised:
            require_work_tree(paths)

        assert str(raised.value) == GIT_REFUSAL
        assert GIT_REFUSAL == (
            "the vault is not inside a git work tree: bim tx ingest refuses to write there; "
            "run 'git init' in the vault root first"
        )
        assert issubclass(TxGitError, RuntimeError)
        assert not (tx_vault.root / ".git").exists()

    def test_repository_only_at_the_zettelkasten_is_refused(self, tx_vault: TxVault, paths: TiromexPaths) -> None:
        init_repo(tx_vault.zettelkasten)

        with pytest.raises(TxGitError, match="not inside a git work tree"):
            require_work_tree(paths)

    def test_vault_in_a_linked_worktree_returns_the_worktree_top(self, tmp_path: Path) -> None:
        main = init_git_vault(tmp_path / "main")
        git(main, "worktree", "add", "-q", "--detach", str(tmp_path / "linked"))
        linked = (tmp_path / "linked").resolve()
        assert (linked / ".git").is_file()

        assert require_work_tree(resolve_tiromex(linked / "notes", "tiromex")) == linked

    def test_empty_git_directory_is_not_a_work_tree(self, tx_vault: TxVault, paths: TiromexPaths) -> None:
        (tx_vault.root / ".git").mkdir()

        with pytest.raises(TxGitError) as raised:
            require_work_tree(paths)

        assert str(raised.value) == GIT_REFUSAL


class TestTxIdentity:
    @pytest.mark.parametrize(
        ("settings", "expected"),
        [
            (TxSettings(), GitIdentity(name="bim-tx", email="bim-tx@localhost")),
            (
                TxSettings(git_identity_name="Tess Ingest", git_identity_email="tess@example.org"),
                GitIdentity(name="Tess Ingest", email="tess@example.org"),
            ),
            (
                TxSettings(git_identity_name="Other", git_identity_email="o@x.y"),
                GitIdentity(name="Other", email="o@x.y"),
            ),
            (TxSettings(git_identity_email="only@x.y"), GitIdentity(name="bim-tx", email="only@x.y")),
        ],
        ids=["default", "configured", "other", "email-only"],
    )
    def test_identity_comes_from_the_settings(self, settings: TxSettings, expected: GitIdentity) -> None:
        assert tx_identity(settings) == expected

    def test_commit_carries_the_tx_identity_over_hostile_env_and_signing(
        self, monkeypatch: pytest.MonkeyPatch, tx_vault: TxVault, paths: TiromexPaths
    ) -> None:
        top = init_git_vault(tx_vault.root)
        git(top, "config", "commit.gpgsign", "true")
        for name in IDENTITY_VARS:
            monkeypatch.setenv(name, "leaky@host")
        note = paths.folder / "n.md"
        note.write_text("note\n", encoding="utf-8")
        settings = TxSettings(git_identity_name="Tess Ingest", git_identity_email="tess@example.org")

        sha = commit_paths(require_work_tree(paths), [note], "feat: n", tx_identity(settings))

        out = git(top, "log", "-1", "--format=%an|%ae|%cn|%ce", sha).stdout.strip()
        assert out == "Tess Ingest|tess@example.org|Tess Ingest|tess@example.org"


class TestLock:
    def test_lock_path_is_named_by_the_vault_digest_in_the_state_dir(
        self, tmp_path: Path, tx_vault: TxVault, paths: TiromexPaths
    ) -> None:
        other = _other_paths(tmp_path)

        assert lock_path(paths) == tx_vault.state_home / "bim" / "tx" / f"{vault_digest(paths)}.lock"
        assert lock_path(other) == tx_vault.state_home / "bim" / "tx" / f"{vault_digest(other)}.lock"
        assert lock_path(paths) != lock_path(other)
        assert list(tx_vault.state_home.iterdir()) == []

    def test_lock_is_held_for_the_block_and_released_after(self, paths: TiromexPaths) -> None:
        assert not lock_path(paths).parent.exists()

        with tx_lock(paths) as held:
            assert held == lock_path(paths)
            assert held.exists()
            inode = held.stat().st_ino
            assert not _can_flock(held)

        # The file outlives the block: unlinking a held flock file lets two runs lock two inodes.
        assert held.exists()
        assert held.stat().st_ino == inode
        assert _can_flock(held)
        with tx_lock(paths) as again:
            assert again.stat().st_ino == inode

    def test_lock_held_elsewhere_raises_busy_naming_the_path(self, paths: TiromexPaths) -> None:
        target = lock_path(paths)
        target.parent.mkdir(parents=True)
        holder = os.open(target, os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
        entered: list[bool] = []
        try:
            with pytest.raises(LockBusyError) as raised, tx_lock(paths):
                entered.append(True)
        finally:
            os.close(holder)

        assert entered == []
        assert str(target) in str(raised.value)
        assert issubclass(LockBusyError, RuntimeError)
        with tx_lock(paths) as held:
            entered.append(held == target)
        assert entered == [True]

    def test_second_lock_on_the_same_vault_is_busy_and_another_vault_is_free(
        self, tmp_path: Path, paths: TiromexPaths
    ) -> None:
        other = _other_paths(tmp_path)

        with tx_lock(paths) as held:
            with pytest.raises(LockBusyError), tx_lock(paths):
                pytest.fail("a second lock on the same vault was granted")
            assert not _can_flock(held)
            with tx_lock(other) as other_held:
                assert other_held == lock_path(other) != held

        assert _can_flock(held)

    @pytest.mark.parametrize("error_type", [KeyboardInterrupt, SystemExit, ValueError])
    def test_lock_is_released_on_any_base_exception(self, paths: TiromexPaths, error_type: type[BaseException]) -> None:
        error = error_type("stop")

        with pytest.raises(error_type) as raised, tx_lock(paths):
            raise error

        assert raised.value is error
        assert lock_path(paths).exists()
        assert _can_flock(lock_path(paths))
        with tx_lock(paths) as held:
            assert held == lock_path(paths)


class TestLandedCommit:
    def test_matches_only_a_whole_message_line(self, tx_vault: TxVault) -> None:
        top = init_git_vault(tx_vault.root)
        base = head(top)
        one = commit_file(top, "notes/tiromex/a.md", "a\n", "feat: one\n\nTx-Id: x-1")
        ten = commit_file(top, "notes/tiromex/b.md", "b\n", "feat: ten\n\nTx-Id: x-10")
        commit_file(top, "notes/tiromex/c.md", "c\n", "feat: two\n\nSee Tx-Id: x-2\nTx-Id: x-2-retry")
        trailer = "feat: three\n\nTx-Id: x-3\nCo-Authored-By: A <a@example.org>"
        three = commit_file(top, "notes/tiromex/d.md", "d\n", trailer)

        assert landed_commit(top, base, "Tx-Id: x-1") == one
        assert landed_commit(top, base, "Tx-Id: x-10") == ten
        assert landed_commit(top, base, "Tx-Id: x-3") == three
        near_misses = ["Tx-Id: x-", "Tx-Id: x", "Tx-Id: x-100", "x-1", "Tx-Id: x-1 ", "Tx-Id: x-2"]
        for near_miss in [*near_misses, "tx-id: x-1", "TX-ID: X-1"]:
            assert landed_commit(top, base, near_miss) is None, near_miss

    def test_regex_characters_in_the_needle_match_literally(self, tx_vault: TxVault) -> None:
        top = init_git_vault(tx_vault.root)
        base = head(top)
        commit_file(top, "notes/tiromex/a.md", "a\n", "feat: a\n\nTx-Id: aXb")
        commit_file(top, "notes/tiromex/b.md", "b\n", "feat: b\n\nTx-Id: abc")

        assert landed_commit(top, base, "Tx-Id: a.b") is None
        assert landed_commit(top, base, "Tx-Id: a.*") is None
        dotted = commit_file(top, "notes/tiromex/c.md", "c\n", "feat: c\n\nTx-Id: a.b")
        assert landed_commit(top, base, "Tx-Id: a.b") == dotted

    def test_returns_the_newest_match_and_since_bounds_the_range(self, tx_vault: TxVault) -> None:
        top = init_git_vault(tx_vault.root)
        first = commit_file(top, "notes/tiromex/a.md", "a\n", "feat: a\n\nTx-Id: dup")
        second = commit_file(top, "notes/tiromex/b.md", "b\n", "feat: b\n\nTx-Id: dup")
        later = commit_file(top, "notes/tiromex/c.md", "c\n", "feat: c\n\nTx-Id: late")
        for number in range(6):
            commit_file(top, f"notes/tiromex/f{number}.md", "f\n", f"feat: filler {number}")

        assert landed_commit(top, "", "Tx-Id: dup") == second
        assert landed_commit(top, "", "Tx-Id: late") == later
        assert landed_commit(top, first, "Tx-Id: dup") == second
        with pytest.raises(GitCommitError, match=rf"not in {second}\.\.HEAD;"):
            landed_commit(top, second, "Tx-Id: dup")
        assert landed_commit(top, second, "Tx-Id: late") == later
        with pytest.raises(GitCommitError, match=rf"commit {later} .* not in {later}\.\.HEAD;"):
            landed_commit(top, later, "Tx-Id: late")

    def test_commit_on_a_side_branch_stops_recovery_until_it_reaches_head(self, tx_vault: TxVault) -> None:
        top = init_git_vault(tx_vault.root)
        base = head(top)
        git(top, "checkout", "-q", "-b", "side")
        side = commit_file(top, "notes/tiromex/s.md", "s\n", "feat: side\n\nTx-Id: x-side")
        git(top, "checkout", "-q", "-")
        assert head(top) == base

        with pytest.raises(GitCommitError, match=rf"commit {side} .* not in HEAD;"):
            landed_commit(top, "", "Tx-Id: x-side")
        with pytest.raises(GitCommitError, match=rf"commit {side} .* not in {base}\.\.HEAD;"):
            landed_commit(top, base, "Tx-Id: x-side")
        git(top, "merge", "-q", "--ff-only", "side")
        assert landed_commit(top, base, "Tx-Id: x-side") == side

    def test_unborn_head_gives_none(self, tx_vault: TxVault) -> None:
        top = init_repo(tx_vault.root)

        assert landed_commit(top, "", "Tx-Id: x-1") is None

    def test_root_outside_a_work_tree_raises(self, tx_vault: TxVault) -> None:
        with pytest.raises(GitCommitError, match=r"^git "):
            landed_commit(tx_vault.root, "", "Tx-Id: x-1")

    def test_log_runs_in_the_given_root_without_optional_locks(self, tx_vault: TxVault, mocker: Any) -> None:
        top = init_git_vault(tx_vault.root)
        sha = commit_file(top, "notes/tiromex/a.md", "a\n", "feat: a\n\nTx-Id: x-1")
        spy = mocker.spy(subprocess, "run")

        found = landed_commit(tx_vault.zettelkasten, "", "Tx-Id: x-1")
        calls = [[str(part) for part in call.args[0]] for call in spy.call_args_list]
        envs = [call.kwargs["env"] for call in spy.call_args_list]
        mocker.stopall()

        assert found == sha
        logs = [index for index, argv in enumerate(calls) if _subcommand(argv) == "log"]
        assert logs
        for index in logs:
            assert Path(calls[index][2]).resolve() == tx_vault.zettelkasten
            assert envs[index]["GIT_OPTIONAL_LOCKS"] == "0"


class TestIndexBlobs:
    def test_maps_each_indexed_path_to_its_index_blob(self, tx_vault: TxVault, paths: TiromexPaths) -> None:
        top = init_git_vault(tx_vault.root)
        folder = paths.folder
        commit_file(top, "notes/tiromex/a.md", "a old\n", "feat: a")
        commit_file(top, "notes/tiromex/b.md", "b old\n", "feat: b")
        commit_file(top, "notes/tiromex/a.md.bak", "backup\n", "feat: bak")
        (folder / "a.md").write_bytes(b"a staged\n")
        git(top, "add", "--", "notes/tiromex/a.md")
        (folder / "b.md").write_bytes(b"b in the work tree only\n")
        (folder / "c.md").write_bytes(b"untracked\n")

        result = index_blobs(top, [folder / "a.md", folder / "b.md", folder / "c.md", folder / "a"])

        assert result == {folder / "a.md": _blob(b"a staged\n"), folder / "b.md": _blob(b"b old\n")}
        assert index_blobs(top, [folder / "a.md.bak"]) == {folder / "a.md.bak": _blob(b"backup\n")}
        assert index_blobs(top, []) == {}

    def test_maps_every_path_of_a_long_list(self, tx_vault: TxVault, paths: TiromexPaths) -> None:
        top = init_git_vault(tx_vault.root)
        texts = {paths.folder / f"n{number:03}.md": f"note {number}\n" for number in range(450)}
        for path, text in texts.items():
            path.write_text(text, encoding="utf-8")
        git(top, "add", "--", "notes/tiromex")
        git(top, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "feat: many")

        result = index_blobs(top, list(texts))

        assert result == {path: _blob(text.encode()) for path, text in texts.items()}

    def test_keys_are_resolved_and_nfc_from_a_subdirectory_root(
        self, tmp_path: Path, tx_vault: TxVault, paths: TiromexPaths
    ) -> None:
        top = init_git_vault(tx_vault.root)
        nfc = "Čaj s mlékem.md"
        nfd = unicodedata.normalize("NFD", nfc)
        assert nfd != nfc
        commit_file(top, f"notes/tiromex/{nfd}", "tea\n", "feat: tea")
        link = tmp_path / "link"
        link.symlink_to(tx_vault.root, target_is_directory=True)

        result = index_blobs(tx_vault.zettelkasten, [link / "notes" / "tiromex" / nfd])

        assert result == {paths.folder / nfc: _blob(b"tea\n")}

    def test_glob_characters_in_a_name_never_match_a_sibling(self, tx_vault: TxVault, paths: TiromexPaths) -> None:
        top = init_git_vault(tx_vault.root)
        commit_file(top, "notes/tiromex/[x].md", "bracket\n", "feat: bracket")
        commit_file(top, "notes/tiromex/x.md", "sibling\n", "feat: sibling")

        assert index_blobs(top, [paths.folder / "[x].md"]) == {paths.folder / "[x].md": _blob(b"bracket\n")}

    def test_path_outside_the_repository_raises(self, tmp_path: Path, tx_vault: TxVault) -> None:
        top = init_git_vault(tx_vault.root)
        outside = tmp_path / "elsewhere.md"
        outside.write_text("x\n", encoding="utf-8")

        with pytest.raises(GitCommitError, match=r"^git ls-files failed:"):
            index_blobs(top, [outside])


# --------------------------------------------------------------------------- #
# The ingest command over a real scratch git vault (task 7).
# --------------------------------------------------------------------------- #


@pytest.fixture
def bed(tmp_path: Path, paths: TiromexPaths) -> IngestBed:
    return make_ingest_bed(paths, tmp_path.resolve() / "mirror-git")


def _source(bed: IngestBed, rel: str, text: str, *, now: dt.datetime = NOW) -> str:
    """Write a settled mirror source (an hour older than ``now``); return its citation."""
    write_source(bed.mirror, rel, text, (now - dt.timedelta(hours=1)).timestamp())
    return f"mirror:git/{rel}"


def _ingest(
    bed: IngestBed,
    backend: RecordingBackend | None,
    *,
    now: dt.datetime = NOW,
    limits: IngestLimits = LIMITS,
    dry_run: bool = False,
) -> CommandResult:
    command = CommandTxIngest(
        bed.paths, bed.mirrors, backend=backend, identity=TX_IDENTITY, limits=limits, dry_run=dry_run, now=now
    )
    return command.execute()


def _tree(root: Path) -> dict[str, bytes | None]:
    """Every path under ``root`` with its bytes (None for a directory)."""
    return {path.relative_to(root).as_posix(): None if path.is_dir() else path.read_bytes() for path in root.rglob("*")}


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _tx_files(top: Path, since: str) -> set[str]:
    shas = git(top, "log", "--format=%H", f"--author={TX_IDENTITY.name}", f"{since}..HEAD").stdout.split()
    return {name for sha in shas for name in changed_files(top, sha)}


class TestIngestInterrupts:
    @pytest.mark.parametrize("error_type", [KeyboardInterrupt, SystemExit])
    def test_interrupted_backend_call_leaves_no_trace_and_the_next_run_ingests(
        self, bed: IngestBed, paths: TiromexPaths, error_type: type[BaseException]
    ) -> None:
        alpha = _source(bed, "a.md", "Alpha text.\n")
        base = head(bed.top)
        before = _tree(paths.folder)
        error = error_type("killed")

        def interrupt(request: LLMRequest) -> dict[str, object]:
            raise error

        with pytest.raises(error_type) as raised:
            _ingest(bed, RecordingBackend(interrupt))

        assert raised.value is error
        assert head(bed.top) == base
        assert _tree(paths.folder) == before
        assert load_records(paths) == {}
        assert list(manifest_dir(paths).glob("*")) == []
        assert git(bed.top, "status", "--porcelain").stdout == ""
        assert _can_flock(lock_path(paths))

        backend = RecordingBackend([{"notes": [draft("Alpha thesis", "Alpha claim.")]}])
        result = _ingest(bed, backend, now=LATER)

        assert result.success, result.error
        assert len(backend.requests) == 1
        assert alpha in backend.prompts[0]
        assert len(citing(paths, alpha)) == 1
        assert set(load_records(paths)) == {alpha}
        assert subjects(bed.top, base) == [f"tx ingest: {alpha}"]

    def test_caught_failure_then_interrupt_keeps_the_failure_journaled(
        self, bed: IngestBed, paths: TiromexPaths
    ) -> None:
        alpha = _source(bed, "a.md", "Alpha text.\n")
        beta = _source(bed, "b.md", "Beta text.\n")
        base = head(bed.top)
        calls: list[LLMRequest] = []

        def reply(request: LLMRequest) -> dict[str, object]:
            calls.append(request)
            if len(calls) == 1:
                raise BackendError("timeout", "no answer in 60 s", backend="recording")
            raise KeyboardInterrupt

        with pytest.raises(KeyboardInterrupt):
            _ingest(bed, RecordingBackend(reply))

        assert len(calls) == 2
        (journal,) = journals(paths)
        journal_rel = f"{FOLDER_REL}/runs/{journal.name}"
        assert subjects(bed.top, base) == [f"tx ingest: run journal {journal.stem}"]
        assert changed_files(bed.top, head(bed.top)) == [journal_rel]
        committed = git(bed.top, "show", f"HEAD:{journal_rel}").stdout
        assert alpha in committed
        assert "backend failed (timeout): no answer in 60 s" in committed
        assert beta not in committed
        assert load_records(paths) == {}
        assert citing(paths, alpha) == citing(paths, beta) == {}
        assert git(bed.top, "status", "--porcelain").stdout == ""
        assert _can_flock(lock_path(paths))


class TestIngestDryRun:
    def test_dry_run_reports_the_selection_and_writes_nothing_anywhere(
        self, tmp_path: Path, bed: IngestBed, paths: TiromexPaths
    ) -> None:
        _source(bed, "a.md", "Alpha text.\n")
        _source(bed, "b.md", "Beta text.\n")
        write_source(bed.mirror, "c.md", "Fresh text.\n", (NOW - dt.timedelta(minutes=1)).timestamp())
        known = _source(bed, "ab.md", "Known text.\n")
        save_record(paths, known, SourceRecord(sha256=_sha("Known text.\n"), ingested_at="2027-04-01T10:00:00+00:00"))
        before = _tree(tmp_path)

        result = _ingest(bed, None, limits=dataclasses.replace(LIMITS, max_sources=1), dry_run=True)

        assert result.success, result.error
        assert _tree(tmp_path) == before
        assert not lock_path(paths).exists()
        output = result.output or ""
        for citation in ("mirror:git/a.md", "mirror:git/b.md", "mirror:git/c.md"):
            assert output.count(citation) == 1, citation
        # Categories come in contract order: would-ingest (a), settling (c), deferred (b, over the cap).
        assert output.index("mirror:git/a.md") < output.index("mirror:git/c.md") < output.index("mirror:git/b.md")
        assert known not in output


class TestIngestConcurrentWriters:
    @pytest.mark.parametrize("committed", [True, False], ids=["committed", "dirty"])
    def test_conflict_target_changed_during_the_backend_call_is_skipped_not_overwritten(
        self, bed: IngestBed, paths: TiromexPaths, committed: bool
    ) -> None:
        alpha = _source(bed, "a.md", "Alpha text.\n")
        target_rel = f"{FOLDER_REL}/{ACCEPTED_ID}.md"
        human = accepted_note().replace("as an earlier source argued.", "as the owner rewrote it.")
        assert human != accepted_note()
        base = head(bed.top)

        def reply(request: LLMRequest) -> dict[str, object]:
            if committed:
                commit_file(bed.top, target_rel, human, "owner: edit during the call")
            else:
                (paths.vault_root / target_rel).write_text(human, encoding="utf-8")
            return conflict_payload("conflict-aporia-doubt")

        result = _ingest(bed, RecordingBackend(reply))

        assert result.success, result.error
        assert (paths.vault_root / target_rel).read_text(encoding="utf-8") == human
        (handle,) = citing(paths, alpha)
        new_text = (paths.folder / f"{handle}.md").read_text(encoding="utf-8")
        assert f"contradicts:: [[{FOLDER_REL}/{ACCEPTED_ID}|" in new_text
        assert f"[[{FOLDER_REL}/{handle}|" in (paths.folder / f"{EPISTEMICS_ID}.md").read_text(encoding="utf-8")
        (journal,) = journals(paths)
        assert f"skipped changed file: {target_rel} (" in journal.read_text(encoding="utf-8")
        assert set(load_records(paths)) == {alpha}
        assert target_rel not in _tx_files(bed.top, base)
        if committed:
            assert "owner: edit during the call" in subjects(bed.top, base)
        else:
            assert git(bed.top, "diff", "--name-only").stdout.split() == [target_rel]

    def test_skipped_own_note_edit_holds_the_record_until_a_later_run_lands_it(
        self, bed: IngestBed, paths: TiromexPaths
    ) -> None:
        alpha = _source(bed, "a.md", "Alpha v1.\n")
        assert _ingest(bed, RecordingBackend([{"notes": [draft("Alpha thesis", "Alpha claim.")]}])).success
        (h_alpha,) = citing(paths, alpha)
        rel = f"{FOLDER_REL}/{h_alpha}.md"
        original = (paths.vault_root / rel).read_text(encoding="utf-8")
        human = original.replace("The source argues it", "The owner argues it")
        assert human != original
        _source(bed, "a.md", "Alpha v2.\n", now=LATER)

        def reply(request: LLMRequest) -> dict[str, object]:
            commit_file(bed.top, rel, human, "owner: edit own note during the call")
            return {
                "notes": [draft("Alpha second thought", "Second claim.")],
                "edits": [edit(h_alpha, "Alpha hijack", "Overwritten claim.")],
            }

        result = _ingest(bed, RecordingBackend(reply), now=LATER)

        assert result.success, result.error
        assert (paths.vault_root / rel).read_text(encoding="utf-8") == human
        (second,) = set(citing(paths, alpha)) - {h_alpha}
        assert load_records(paths)[alpha].sha256 == _sha("Alpha v1.\n")
        journal = journals(paths)[-1].read_text(encoding="utf-8")
        assert f"skipped changed file: {rel} (" in journal
        assert f"record held, own-note edit skipped: {rel}" in journal

        final = RecordingBackend([{"edits": [edit(h_alpha, "Alpha thesis revised", "Revised claim.")]}])
        result = _ingest(bed, final, now=LAST)

        assert result.success, result.error
        assert len(final.requests) == 1
        assert h_alpha in final.prompts[0]
        assert second in final.prompts[0]
        assert citing(paths, alpha)[h_alpha].note.data.metadata["title"] == "Alpha thesis revised"
        assert load_records(paths)[alpha].sha256 == _sha("Alpha v2.\n")
