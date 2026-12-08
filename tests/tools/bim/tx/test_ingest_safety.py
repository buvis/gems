"""Run safety for the ``bim tx ingest`` command: guards before any work, commit failure, identity.

Overflow of ``test_run_safety.py``. The vault and the state home come from ``conftest.py``;
every git repository and mirror root lives under ``tmp_path``, and git never sees the host's
config or a repository above ``tmp_path``.
"""

from __future__ import annotations

import datetime as dt
import fcntl
import os
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.ingest import CommandTxIngest, IngestLimits
from bim.commands.tx.shared.git import GIT_REFUSAL
from bim.commands.tx.shared.lock import lock_path
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.staging import manifest_dir
from bim.commands.tx.shared.state import load_records, state_file
from bim.shared.git_commit import GitIdentity
from bim.shared.llm.base import LLMRequest
from bim.shared.mirrors import MirrorRoots

from tests.tools.bim.tx.fixtures.ingest import (
    EPISTEMICS_ID,
    IngestBed,
    RecordingBackend,
    changed_files,
    citing,
    commit_file,
    draft,
    git,
    git_env,
    head,
    journals,
    make_ingest_bed,
    subjects,
    write_source,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from buvis.pybase.result import CommandResult

    from tests.tools.bim.tx.conftest import TxVault

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
NOW = dt.datetime(2027, 5, 1, 10, 0, tzinfo=dt.UTC)
LIMITS = IngestLimits(max_sources=5, timeout_seconds=60, max_body_lines=12, settle_minutes=10)
TX_IDENTITY = GitIdentity(name="Tess Ingest", email="tess@example.org")
FOLDER_REL = "notes/tiromex"
AS_ROOT = os.geteuid() == 0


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
def bed(tmp_path: Path, paths: TiromexPaths) -> IngestBed:
    return make_ingest_bed(paths, tmp_path.resolve() / "mirror-git")


@pytest.fixture
def read_only() -> Iterator[Callable[[Path, bool], None]]:
    """Make a directory (created if missing) read-only or writable again; restore ``u+rwx`` on teardown."""
    changed: list[Path] = []

    def set_read_only(path: Path, locked: bool) -> None:
        path.mkdir(parents=True, exist_ok=True)
        path.chmod(0o555 if locked else 0o755)
        changed.append(path)

    yield set_read_only
    for path in reversed(changed):
        path.chmod(0o755)


def _source(bed: IngestBed, rel: str, text: str) -> str:
    write_source(bed.mirror, rel, text, (NOW - dt.timedelta(hours=1)).timestamp())
    return f"mirror:git/{rel}"


def _ingest(
    bed: IngestBed, backend: RecordingBackend | None, *, identity: GitIdentity = TX_IDENTITY, dry_run: bool = False
) -> CommandResult:
    command = CommandTxIngest(
        bed.paths, bed.mirrors, backend=backend, identity=identity, limits=LIMITS, dry_run=dry_run, now=NOW
    )
    return command.execute()


def _alpha_backend() -> RecordingBackend:
    return RecordingBackend([{"notes": [draft("Alpha thesis", "Alpha claim.")]}])


class TestIngestGuards:
    @pytest.mark.parametrize("dry_run", [False, True], ids=["run", "dry-run"])
    def test_vault_outside_git_is_refused_before_any_work(
        self, tmp_path: Path, tx_vault: TxVault, paths: TiromexPaths, dry_run: bool
    ) -> None:
        mirror = tmp_path.resolve() / "mirror-git"
        write_source(mirror, "a.md", "Alpha text.\n", (NOW - dt.timedelta(hours=1)).timestamp())
        backend = _alpha_backend()
        bed = IngestBed(top=tx_vault.root, paths=paths, mirror=mirror, mirrors=MirrorRoots({"git": mirror}))

        result = _ingest(bed, backend, dry_run=dry_run)

        assert not result.success
        assert result.error == GIT_REFUSAL
        assert backend.requests == []
        assert list(paths.folder.iterdir()) == []
        assert list(tx_vault.state_home.iterdir()) == []
        assert not (tx_vault.root / ".git").exists()

    def test_lock_held_by_another_run_does_nothing_and_says_so(self, bed: IngestBed, paths: TiromexPaths) -> None:
        alpha = _source(bed, "a.md", "Alpha text.\n")
        base = head(bed.top)
        target = lock_path(paths)
        target.parent.mkdir(parents=True, exist_ok=True)
        holder = os.open(target, os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
        busy = _alpha_backend()
        try:
            result = _ingest(bed, busy)
        finally:
            os.close(holder)

        assert result.success, result.error
        assert result.warnings == [f"another bim tx run holds the lock: {target}"]
        assert result.output == "nothing done"
        assert busy.requests == []
        assert head(bed.top) == base
        assert load_records(paths) == {}

        free = _alpha_backend()
        assert _ingest(bed, free).success
        assert len(free.requests) == 1
        assert set(load_records(paths)) == {alpha}

    def test_lock_is_held_while_the_backend_call_runs(self, bed: IngestBed, paths: TiromexPaths) -> None:
        alpha = _source(bed, "a.md", "Alpha text.\n")
        free_during_call: list[bool] = []

        def reply(request: LLMRequest) -> dict[str, object]:
            fd = os.open(lock_path(paths), os.O_RDWR | os.O_CREAT, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                free_during_call.append(False)
            else:
                fcntl.flock(fd, fcntl.LOCK_UN)
                free_during_call.append(True)
            finally:
                os.close(fd)
            return {"notes": [draft("Alpha thesis", "Alpha claim.")]}

        result = _ingest(bed, RecordingBackend(reply))

        assert result.success, result.error
        assert free_during_call == [False]
        assert set(load_records(paths)) == {alpha}

    def test_corrupt_state_file_fails_the_run_without_a_backend_call(self, bed: IngestBed, paths: TiromexPaths) -> None:
        alpha = _source(bed, "a.md", "Alpha text.\n")
        target = state_file(paths)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"{not json")
        base = head(bed.top)
        backend = _alpha_backend()

        result = _ingest(bed, backend)

        assert not result.success
        assert result.error
        assert backend.requests == []
        assert head(bed.top) == base
        assert target.read_bytes() == b"{not json"
        assert citing(paths, alpha) == {}
        assert journals(paths) == []


class TestIngestCommitSafety:
    def test_commit_failure_rolls_back_only_that_source_and_keeps_unrelated_index_and_dirty_bytes(
        self, bed: IngestBed, paths: TiromexPaths
    ) -> None:
        commit_file(bed.top, "notes/staged.md", "staged v1\n", "owner: staged")
        commit_file(bed.top, "notes/dirty.md", "dirty v1\n", "owner: dirty")
        (bed.top / "notes" / "staged.md").write_text("staged v2\n", encoding="utf-8")
        git(bed.top, "add", "--", "notes/staged.md")
        (bed.top / "notes" / "dirty.md").write_text("dirty v2\n", encoding="utf-8")
        staged_entry = git(bed.top, "ls-files", "-s", "--", "notes/staged.md").stdout
        hook = bed.top / ".git" / "hooks" / "commit-msg"
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text('#!/bin/sh\nif grep -q "mirror:git/a.md" "$1"; then exit 1; fi\n', encoding="utf-8")
        hook.chmod(0o755)
        alpha = _source(bed, "a.md", "Alpha text.\n")
        beta = _source(bed, "b.md", "Beta text.\n")
        base = head(bed.top)
        backend = RecordingBackend(
            [{"notes": [draft("Alpha thesis", "Alpha claim.")]}, {"notes": [draft("Beta thesis", "Beta claim.")]}]
        )

        result = _ingest(bed, backend)

        assert not result.success
        assert result.error == "1 source(s) failed"
        assert citing(paths, alpha) == {}
        assert len(citing(paths, beta)) == 1
        index = (paths.folder / f"{EPISTEMICS_ID}.md").read_text(encoding="utf-8")
        assert "Beta thesis" in index
        assert "Alpha thesis" not in index
        assert set(load_records(paths)) == {beta}
        assert git(bed.top, "status", "--porcelain", "--", FOLDER_REL).stdout == ""
        assert git(bed.top, "ls-files", "-s", "--", "notes/staged.md").stdout == staged_entry
        assert git(bed.top, "diff", "--cached", "--name-only").stdout.split() == ["notes/staged.md"]
        assert git(bed.top, "diff", "--name-only").stdout.split() == ["notes/dirty.md"]
        assert (bed.top / "notes" / "dirty.md").read_text(encoding="utf-8") == "dirty v2\n"
        (journal,) = journals(paths)
        assert subjects(bed.top, base) == [f"tx ingest: run journal {journal.stem}", f"tx ingest: {beta}"]
        shas = git(bed.top, "log", "--format=%H", f"{base}..HEAD").stdout.split()
        touched = {name for sha in shas for name in changed_files(bed.top, sha)}
        assert {"notes/staged.md", "notes/dirty.md"}.isdisjoint(touched)
        assert alpha in journal.read_text(encoding="utf-8")

    @pytest.mark.parametrize(
        "identity",
        [TX_IDENTITY, GitIdentity(name="bim-tx", email="bim-tx@localhost")],
        ids=["configured", "default"],
    )
    def test_commits_carry_the_given_identity_unsigned_under_hostile_env(
        self, monkeypatch: pytest.MonkeyPatch, bed: IngestBed, identity: GitIdentity
    ) -> None:
        git(bed.top, "config", "commit.gpgsign", "true")
        for name in IDENTITY_VARS:
            monkeypatch.setenv(name, "leaky@host")
        _source(bed, "a.md", "Alpha text.\n")
        base = head(bed.top)

        result = _ingest(bed, _alpha_backend(), identity=identity)

        assert result.success, result.error
        log = git(bed.top, "log", "--format=%an|%ae|%cn|%ce|%G?", f"{base}..HEAD").stdout.splitlines()
        expected = f"{identity.name}|{identity.email}|{identity.name}|{identity.email}|N"
        assert log == [expected]


@pytest.mark.skipif(AS_ROOT, reason="root writes into read-only directories")
class TestIngestOsErrors:
    @pytest.mark.parametrize("where", ["tiromex-folder", "manifest-dir"])
    def test_os_error_in_one_source_fails_only_that_source_and_the_next_still_commits(
        self, bed: IngestBed, paths: TiromexPaths, read_only: Callable[[Path, bool], None], where: str
    ) -> None:
        alpha = _source(bed, "a.md", "Alpha text.\n")
        beta = _source(bed, "ab.md", "Beta text.\n")  # shares alpha's prefix, sorts after it
        locked = paths.folder if where == "tiromex-folder" else manifest_dir(paths)
        base = head(bed.top)

        def reply(request: LLMRequest) -> dict[str, object]:
            if alpha in request.as_text():  # alpha's transaction runs with the directory read-only
                read_only(locked, True)
                return {"notes": [draft("Alpha thesis", "Alpha claim.")]}
            read_only(locked, False)
            return {"notes": [draft("Beta thesis", "Beta claim.")]}

        backend = RecordingBackend(reply)
        result = _ingest(bed, backend)

        assert len(backend.requests) == 2
        assert not result.success
        assert result.error == "1 source(s) failed"
        assert alpha in str(result.metadata["failed"])
        assert beta not in str(result.metadata["failed"])
        assert beta in str(result.metadata["committed"])
        assert alpha not in str(result.metadata["committed"])
        assert citing(paths, alpha) == {}
        assert len(citing(paths, beta)) == 1
        index = (paths.folder / f"{EPISTEMICS_ID}.md").read_text(encoding="utf-8")
        assert "Beta thesis" in index
        assert "Alpha thesis" not in index
        assert set(load_records(paths)) == {beta}
        assert git(bed.top, "status", "--porcelain", "--untracked-files=all", "--", FOLDER_REL).stdout == ""
        assert list(manifest_dir(paths).glob("*.json")) == []
        (journal,) = journals(paths)
        assert subjects(bed.top, base) == [f"tx ingest: run journal {journal.stem}", f"tx ingest: {beta}"]
        assert alpha in journal.read_text(encoding="utf-8")

    @pytest.mark.parametrize("where", ["state-home", "lock-dir"])
    def test_read_only_tx_state_dir_fails_the_run_with_a_message_instead_of_raising(
        self,
        bed: IngestBed,
        paths: TiromexPaths,
        tx_vault: TxVault,
        read_only: Callable[[Path, bool], None],
        where: str,
    ) -> None:
        alpha = _source(bed, "a.md", "Alpha text.\n")
        assert lock_path(paths).is_relative_to(tx_vault.state_home)
        locked = tx_vault.state_home if where == "state-home" else lock_path(paths).parent
        read_only(locked, True)
        base = head(bed.top)
        backend = _alpha_backend()

        result = _ingest(bed, backend)

        assert not result.success
        assert isinstance(result.error, str)
        assert str(locked) in result.error  # names what to fix (tmp_path is already resolved)
        assert "Traceback" not in result.error
        assert backend.requests == []
        assert head(bed.top) == base
        assert journals(paths) == []
        assert citing(paths, alpha) == {}

        read_only(locked, False)  # control: the same run succeeds once the directory is writable
        retry = _ingest(bed, _alpha_backend())
        assert retry.success, retry.error
        assert set(load_records(paths)) == {alpha}
