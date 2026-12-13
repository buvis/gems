"""Staging hardening for ``bim tx ingest`` (00153 cycle 1 rework): landed check, OS/git errors, index race.

The vault and the state home come from ``conftest.py``; every git repository lives under
``tmp_path``, and git never sees the host's config or a repository above ``tmp_path``.
"""

from __future__ import annotations

import builtins
import errno
import hashlib
import io
import os
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from bim.commands.tx.prompts import DEFAULT_VOICE, load_voice
from bim.commands.tx.shared import staging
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
from bim.shared.git_commit import GitCommitError, GitIdentity

from tests.tools.bim.tx.fixtures.ingest import commit_file, git, git_env, head, init_git_vault

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from tests.tools.bim.tx.conftest import TxVault

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
IDENTITY = GitIdentity(name="Tess Ingest", email="tess@example.org")
SUBJECT = "tx ingest: mirror:books/x.md"
TX_ID = "20261129120000a1b2c3d4-1"
TX_LINE = f"Tx-Id: {TX_ID}"
CITATION = "mirror:books/x.md"
SOURCE_SHA = hashlib.sha256(b"source x\n").hexdigest()
RECORD = RecordUpdate(citation=CITATION, sha256=SOURCE_SHA)
BROKEN_STATE = b"{broken state"
A_REL = "notes/tiromex/a.md"
N_REL = "notes/tiromex/sub/n.md"
C_REL = "notes/tiromex/c.md"
OURS = {A_REL: b"a new\n", N_REL: b"n new\n", C_REL: b"c ours\n"}
UNRELATED_REL = "notes/tiromex/staged.md"  # staged by someone else, never a target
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
def top(tx_vault: TxVault) -> Path:
    """A git vault with ``a.md`` committed, an unrelated staged file and an unrelated dirty file."""
    root = init_git_vault(tx_vault.root)
    commit_file(root, A_REL, "a old\n", "feat: a")
    commit_file(root, "notes/tiromex/dirty.md", "dirty old\n", "feat: dirty")
    (root / "notes/tiromex/dirty.md").write_bytes(b"dirty, not staged\n")
    (root / "notes/tiromex/staged.md").write_bytes(b"staged by someone\n")
    git(root, "add", "--", "notes/tiromex/staged.md")
    return root


@pytest.fixture
def read_only() -> Iterator[Callable[[Path, int], None]]:
    """Set a mode on a path (making a missing directory first); give back ``u+rwx`` on teardown."""
    changed: list[Path] = []

    def set_mode(path: Path, mode: int) -> None:
        if not path.exists():
            path.mkdir(parents=True)
        path.chmod(mode)
        changed.append(path)

    yield set_mode
    for path in reversed(changed):
        path.chmod(0o755)


def _blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def _manifest(paths: TiromexPaths) -> Path:
    target = manifest_dir(paths) / f"{TX_ID}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _write_set(top: Path, paths: TiromexPaths, extra: dict[str, bytes] | None = None) -> WriteSet:
    """Edit ``a.md`` from its committed bytes and create ``sub/n.md`` plus any ``extra`` new files."""
    write_set = WriteSet(top=top, paths=paths, writes={}, originals={})
    write_set.add(paths.folder / "a.md", b"a new\n", b"a old\n")
    write_set.add(paths.folder / "sub" / "n.md", b"n new\n", None)
    for name, data in (extra or {}).items():
        write_set.add(paths.folder / name, data, None)
    return write_set


def _apply(write_set: WriteSet, paths: TiromexPaths, record: RecordUpdate | None = RECORD) -> str:
    manifest = _manifest(paths)
    return apply_and_commit(
        write_set, subject=SUBJECT, tx_id=TX_ID, identity=IDENTITY, manifest=manifest, paths=paths, record=record
    )


def _git_state(top: Path) -> tuple[str, str, str]:
    """The whole index, the work-tree status and HEAD."""
    status = git(top, "status", "--porcelain=v1", "--untracked-files=all").stdout
    return git(top, "ls-files", "-s").stdout, status, head(top)


def _index_blob(top: Path, rel: str) -> str | None:
    """The blob id the index holds for ``rel``, or None when it holds no entry."""
    fields = git(top, "ls-files", "-s", "--", rel).stdout.split()
    return fields[1] if fields else None


def _committed_files(top: Path, sha: str) -> list[str]:
    return sorted(git(top, "diff-tree", "--no-commit-id", "--name-only", "-r", sha).stdout.split())


def _crash_in_commit(
    monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths, rels: list[str], tx_line: str
) -> dict[str, Any]:
    """Make ``commit_paths`` commit only ``rels`` with ``tx_line`` and then raise KeyboardInterrupt.

    The returned dict gets the manifest bytes seen during the commit, the crash commit's sha
    and the raised error.
    """
    seen: dict[str, Any] = {"error": KeyboardInterrupt("crash")}

    def commit_paths(*args: Any, **kwargs: Any) -> Any:
        seen["manifest"] = _manifest(paths).read_bytes()
        specs = [f":(literal){rel}" for rel in rels]
        git(top, "add", "--", *specs)
        git(top, "-c", "commit.gpgsign=false", "commit", "-q", "-m", f"{SUBJECT}\n\n{tx_line}", "--", *specs)
        seen["sha"] = head(top)
        raise seen["error"]

    monkeypatch.setattr(staging, "commit_paths", commit_paths)
    return seen


def _land_without_record(top: Path, paths: TiromexPaths, extra: dict[str, bytes] | None = None) -> str:
    """Land a commit whose record store fails, leaving its manifest; then repair the state file."""
    state_file(paths).parent.mkdir(parents=True, exist_ok=True)
    state_file(paths).write_bytes(BROKEN_STATE)
    with pytest.raises(RecordPendingError) as raised:
        _apply(_write_set(top, paths, extra), paths)
    state_file(paths).unlink()
    return raised.value.sha


def _assert_partial_commit_kept(top: Path, paths: TiromexPaths, sha: str, message: str, lacking: str) -> None:
    """After a Tx-Id commit that holds only part of the targets everything stays until the manifest goes.

    ``message`` is the raised error's text: it names the manifest, the commit and, after ``lacks:``,
    only the ``lacking`` file. Recovery refuses again without touching git; with the manifest gone it
    has nothing to do.
    """
    assert str(_manifest(paths)) in message
    assert sha in message
    assert "lacks:" in message
    lacks = message.split("lacks:", 1)[1]
    for name in ("a.md", "n.md", "c.md", lacking):
        assert (name in lacks) == (name == lacking), (name, message)
    assert _manifest(paths).exists()
    assert (top / A_REL).read_bytes() == b"a new\n"
    assert (top / N_REL).read_bytes() == b"n new\n"
    assert head(top) == sha
    assert load_records(paths) == {}
    kept = _git_state(top)
    with pytest.raises(RecoveryRequiredError) as again:
        recover_interrupted(paths, top)
    assert str(_manifest(paths)) in str(again.value)
    assert _git_state(top) == kept
    assert _manifest(paths).exists()
    assert load_records(paths) == {}
    _manifest(paths).unlink()
    assert recover_interrupted(paths, top) == []
    assert git(top, "ls-files", "-s").stdout == kept[0]
    assert head(top) == sha
    assert (top / A_REL).read_bytes() == b"a new\n"
    assert (top / N_REL).read_bytes() == b"n new\n"


class TestLandedNeedsEveryTarget:
    @pytest.mark.parametrize(
        ("rels", "tx_line", "landed"),
        [([A_REL, N_REL], f"{TX_LINE}0", False), ([A_REL, N_REL], TX_LINE, True)],
        ids=["near-miss-tx-id", "every-target"],
    )
    def test_interrupted_apply_keeps_only_a_commit_holding_every_target(
        self,
        monkeypatch: pytest.MonkeyPatch,
        top: Path,
        paths: TiromexPaths,
        rels: list[str],
        tx_line: str,
        landed: bool,
    ) -> None:
        seen = _crash_in_commit(monkeypatch, top, paths, rels, tx_line)

        with pytest.raises(KeyboardInterrupt) as raised:
            _apply(_write_set(top, paths), paths)

        assert raised.value is seen["error"]
        assert head(top) == seen["sha"]
        assert _committed_files(top, seen["sha"]) == sorted(rels)
        assert not _manifest(paths).exists()
        if landed:
            assert (top / A_REL).read_bytes() == b"a new\n"
            assert (top / N_REL).read_bytes() == b"n new\n"
            assert load_records(paths)[CITATION].sha256 == SOURCE_SHA
            return
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert not (top / N_REL).exists()
        assert load_records(paths) == {}

    @pytest.mark.parametrize(
        ("tx_line", "landed"),
        [(f"{TX_LINE}0", False), (TX_LINE, True)],
        ids=["near-miss-tx-id", "every-target"],
    )
    def test_recovery_treats_a_tx_id_commit_missing_a_target_as_not_landed(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths, tx_line: str, landed: bool
    ) -> None:
        seen = _crash_in_commit(monkeypatch, top, paths, [A_REL, N_REL], tx_line)
        with pytest.raises(KeyboardInterrupt):
            _apply(_write_set(top, paths), paths)
        # Rebuild the state a SIGKILL inside the commit leaves: the manifest, our bytes, our blobs staged.
        _manifest(paths).write_bytes(seen["manifest"])
        (top / A_REL).write_bytes(b"a new\n")
        (top / N_REL).parent.mkdir(exist_ok=True)
        (top / N_REL).write_bytes(b"n new\n")
        git(top, "add", "--", A_REL, N_REL)
        state_file(paths).unlink(missing_ok=True)

        lines = recover_interrupted(paths, top)

        assert f"recovered interrupted apply: {SUBJECT}" in lines
        assert head(top) == seen["sha"]
        assert not _manifest(paths).exists()
        assert recover_interrupted(paths, top) == []
        if landed:
            assert (top / A_REL).read_bytes() == b"a new\n"
            assert (top / N_REL).read_bytes() == b"n new\n"
            assert load_records(paths)[CITATION].sha256 == SOURCE_SHA
            return
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert not (top / N_REL).exists()
        # The near-miss commit holds both files, so the index entries return to its blobs.
        assert _index_blob(top, A_REL) == _blob(b"a new\n")
        assert _index_blob(top, N_REL) == _blob(b"n new\n")
        assert load_records(paths) == {}


PARTIAL_SHAPES = pytest.mark.parametrize(
    "rels", [[A_REL], [A_REL, UNRELATED_REL]], ids=["missing-a-target", "unrelated-file-instead-of-a-target"]
)
SAME_C = {"c.md": (b"c same\n", b"c same\n")}  # extra write: name -> (new bytes, original bytes or None)
# Rows: extra writes, the target the crash commit lacks (None: the commit counts as landed), error, record.
UNCHANGED_ROWS = [
    pytest.param(SAME_C, None, KeyboardInterrupt, RECORD, id="unchanged"),
    pytest.param({**SAME_C, "d.md": (b"d same\n", b"d same\n")}, None, KeyboardInterrupt, RECORD, id="two-unchanged"),
    pytest.param(SAME_C, None, GitCommitError, RECORD, id="unchanged-git-error-after-the-commit"),
    pytest.param(SAME_C, None, KeyboardInterrupt, None, id="unchanged-without-record"),
    pytest.param({"c.md": (b"c SAME\n", b"c same\n")}, "c.md", KeyboardInterrupt, RECORD, id="changed-same-length"),
    pytest.param({"c.md": (b"c same \n", b"c same\n")}, "c.md", KeyboardInterrupt, RECORD, id="whitespace-only"),
    pytest.param({"c.md": (b"c same", b"c same\n")}, "c.md", KeyboardInterrupt, RECORD, id="final-newline-dropped"),
    pytest.param({"empty.md": (b"", None)}, "empty.md", KeyboardInterrupt, RECORD, id="new-empty-file"),
]


class TestPartialCommitStopsRecovery:
    @PARTIAL_SHAPES
    def test_partial_commit_keeps_the_manifest_and_every_file(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths, rels: list[str]
    ) -> None:
        seen = _crash_in_commit(monkeypatch, top, paths, rels, TX_LINE)

        with pytest.raises(RecoveryRequiredError) as raised:
            _apply(_write_set(top, paths), paths)

        assert _committed_files(top, seen["sha"]) == sorted(rels)
        _assert_partial_commit_kept(top, paths, seen["sha"], str(raised.value), "n.md")

    @PARTIAL_SHAPES
    def test_recovery_stops_at_a_partial_commit_until_the_manifest_is_removed(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths, rels: list[str]
    ) -> None:
        seen = _crash_in_commit(monkeypatch, top, paths, rels, TX_LINE)
        with pytest.raises(RecoveryRequiredError):
            _apply(_write_set(top, paths), paths)
        # Rebuild the state a SIGKILL inside the commit leaves: the manifest, our bytes, our blobs staged.
        _manifest(paths).write_bytes(seen["manifest"])
        (top / A_REL).write_bytes(b"a new\n")
        (top / N_REL).parent.mkdir(exist_ok=True)
        (top / N_REL).write_bytes(b"n new\n")
        git(top, "add", "--", A_REL, N_REL)
        state_file(paths).unlink(missing_ok=True)

        with pytest.raises(RecoveryRequiredError) as raised:
            recover_interrupted(paths, top)

        _assert_partial_commit_kept(top, paths, seen["sha"], str(raised.value), "n.md")

    @pytest.mark.parametrize(("extra", "lacking", "error", "record"), UNCHANGED_ROWS)
    def test_unchanged_write_does_not_make_a_landed_commit_partial(
        self,
        monkeypatch: pytest.MonkeyPatch,
        top: Path,
        paths: TiromexPaths,
        extra: dict[str, tuple[bytes, bytes | None]],
        lacking: str | None,
        error: type[BaseException],
        record: RecordUpdate | None,
    ) -> None:
        write_set = _write_set(top, paths)
        for name, (data, original) in extra.items():
            if original is not None:
                commit_file(top, f"notes/tiromex/{name}", original.decode(), f"feat: {name}")
            write_set.add(paths.folder / name, data, original)
        seen = _crash_in_commit(monkeypatch, top, paths, [A_REL, N_REL], TX_LINE)
        seen["error"] = error("crash after the commit")
        if lacking is not None:  # a write whose bytes change, missing from the commit, makes it partial
            with pytest.raises(RecoveryRequiredError) as stopped:
                _apply(write_set, paths, record)
            original = extra[lacking][1]  # another writer puts it back: recovery reads the manifest, not the disk
            if original is None:
                (paths.folder / lacking).unlink()
            else:
                (paths.folder / lacking).write_bytes(original)
            _assert_partial_commit_kept(top, paths, seen["sha"], str(stopped.value), lacking)
            return
        stored = {} if record is None else {CITATION: SOURCE_SHA}
        if error is GitCommitError:  # the commit landed, then git failed: the apply returns the commit
            assert _apply(write_set, paths, record) == seen["sha"]
        else:
            with pytest.raises(KeyboardInterrupt) as raised:
                _apply(write_set, paths, record)
            assert raised.value is seen["error"]
        assert _committed_files(top, seen["sha"]) == [A_REL, N_REL]
        assert {key: value.sha256 for key, value in load_records(paths).items()} == stored
        assert not _manifest(paths).exists()
        # The recovery path: rebuild what a SIGKILL right after the commit leaves, the manifest and no record.
        _manifest(paths).write_bytes(seen["manifest"])
        state_file(paths).unlink(missing_ok=True)
        assert f"recovered interrupted apply: {SUBJECT}" in recover_interrupted(paths, top)
        assert {key: value.sha256 for key, value in load_records(paths).items()} == stored
        assert not _manifest(paths).exists()
        assert head(top) == seen["sha"]
        assert (top / A_REL).read_bytes() == b"a new\n"
        assert (top / N_REL).read_bytes() == b"n new\n"
        for name, (data, _) in extra.items():
            assert (paths.folder / name).read_bytes() == data

    @pytest.mark.parametrize("fault", ["probe-timeout", "lost-branch"])
    def test_probe_failure_after_a_landed_commit_keeps_files_and_manifest(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths, fault: str
    ) -> None:
        sha = _land_without_record(top, paths)
        index = git(top, "ls-files", "-s").stdout
        branch = git(top, "symbolic-ref", "HEAD").stdout.strip()
        real_run = subprocess.run
        probes: list[list[str]] = []

        def fake_run(*args: Any, **kwargs: Any) -> Any:
            argv = [str(part) for part in (args[0] if args else kwargs["args"])]
            if "rev-parse" in argv and "--verify" in argv:
                probes.append(argv)
                raise subprocess.TimeoutExpired(argv, 1)
            return real_run(*args, **kwargs)

        with monkeypatch.context() as patched:
            if fault == "probe-timeout":
                patched.setattr(subprocess, "run", fake_run)
            else:
                git(top, "symbolic-ref", "HEAD", "refs/heads/nowhere")  # a branch with no ref
            with pytest.raises(RecoveryRequiredError) as raised:
                recover_interrupted(paths, top)

        assert str(_manifest(paths)) in str(raised.value)
        if fault == "probe-timeout":
            assert probes
            assert probes[0][probes[0].index("-C") + 1] == str(top)
        assert git(top, "ls-files", "-s").stdout == index
        assert _manifest(paths).exists()
        assert (top / A_REL).read_bytes() == b"a new\n"
        assert (top / N_REL).read_bytes() == b"n new\n"
        assert load_records(paths) == {}
        git(top, "symbolic-ref", "HEAD", branch)
        assert head(top) == sha

        lines = recover_interrupted(paths, top)

        assert f"recovered interrupted apply: {SUBJECT}" in lines
        assert load_records(paths)[CITATION].sha256 == SOURCE_SHA
        assert not _manifest(paths).exists()
        assert head(top) == sha
        assert git(top, "ls-files", "-s").stdout == index
        assert (top / A_REL).read_bytes() == b"a new\n"
        assert (top / N_REL).read_bytes() == b"n new\n"


class TestApplyErrorsAreUndone:
    @pytest.mark.skipif(AS_ROOT, reason="root writes into read-only directories")
    @pytest.mark.parametrize("where", ["tiromex-folder", "new-file-dir", "manifest-dir"])
    def test_os_error_writing_a_target_or_the_manifest_is_undone_and_raised_as_apply_error(
        self, top: Path, paths: TiromexPaths, read_only: Callable[[Path, int], None], where: str
    ) -> None:
        locked = {
            "tiromex-folder": paths.folder,
            "new-file-dir": paths.folder / "sub",
            "manifest-dir": manifest_dir(paths),
        }[where]
        read_only(locked, 0o555)
        state_before = _git_state(top)

        with pytest.raises(ApplyError) as raised:
            _apply(_write_set(top, paths), paths)

        assert not isinstance(raised.value, (ConcurrentChangeError, RecoveryRequiredError))
        assert _git_state(top) == state_before
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert not (top / N_REL).exists()
        assert (top / "notes/tiromex/dirty.md").read_bytes() == b"dirty, not staged\n"
        assert not state_file(paths).exists()
        assert list(manifest_dir(paths).glob("*.json")) == []

    def test_staged_targets_on_unborn_branch_are_refused_before_commit(self, top: Path, paths: TiromexPaths) -> None:
        branch = git(top, "symbolic-ref", "HEAD").stdout.strip()
        before = head(top)
        git(top, "symbolic-ref", "HEAD", "refs/heads/nowhere")  # HEAD now names no commit

        # The plan check refuses the targets that show as staged; no git call fails.
        with pytest.raises(ConcurrentChangeError):
            _apply(_write_set(top, paths), paths)

        assert git(top, "for-each-ref", "refs/heads/nowhere").stdout == ""
        git(top, "symbolic-ref", "HEAD", branch)
        assert head(top) == before
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert not (top / N_REL).exists()
        assert not state_file(paths).exists()

    @pytest.mark.parametrize(
        ("name", "error_type", "code"),
        [
            ("a.md", PermissionError, errno.EACCES),
            ("sub/n.md", OSError, errno.EIO),
            ("a.md", OSError, errno.ELOOP),
            ("sub/n.md", IsADirectoryError, errno.EISDIR),
        ],
        ids=["permission-on-the-edited-target", "io-error-on-the-new-target", "symlink-loop", "is-a-directory"],
    )
    def test_unreadable_target_fails_only_that_source(
        self, monkeypatch: pytest.MonkeyPatch, top: Path, paths: TiromexPaths, name: str, error_type: type, code: int
    ) -> None:
        locked, real_read = (paths.folder / name).resolve(), staging._read
        error = error_type(code, os.strerror(code), str(locked))

        def read(path: Path) -> bytes | None:
            if Path(path).resolve() == locked:
                assert list(manifest_dir(paths).glob("*.json")) == []  # nothing written before the read
                raise error
            return real_read(path)

        monkeypatch.setattr(staging, "_read", read)
        for undo in ("unstage_paths", "rollback"):  # nothing was written, so nothing may be undone
            monkeypatch.setattr(staging, undo, lambda *args, **kwargs: pytest.fail(f"undo called: {args}"))
        state_before = _git_state(top)  # the status covers a.md's bytes and the untracked sub/n.md

        with pytest.raises(ApplyError) as raised:
            _apply(_write_set(top, paths), paths)

        assert type(raised.value) is ApplyError  # neither RecoveryRequiredError nor ConcurrentChangeError
        assert str(raised.value) == f"cannot read the targets: {error}"
        assert raised.value.__cause__ is error
        assert _git_state(top) == state_before
        assert not state_file(paths).exists()
        assert list(manifest_dir(paths).glob("*.json")) == []


MOMENTS = ["before-first-write", "after-a-write", "after-n-write", "in-commit-before-git-add"]


def _stage_theirs(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    top: Path,
    rel: str,
    data: bytes,
    moment: str = "before-first-write",
) -> list[str]:
    """At ``moment``, another writer stages ``data`` for ``rel`` (once).

    The moments: before the first ``atomic_write_bytes`` call, right after the write of
    ``a.md`` or ``sub/n.md``, or inside ``commit_paths`` before it hands over to the real one.
    """
    real_write = staging.atomic_write_bytes
    real_commit = staging.commit_paths
    staged: list[str] = []

    def stage() -> None:
        if staged:
            return
        source = tmp_path / "theirs.bin"
        source.write_bytes(data)
        blob = git(top, "hash-object", "-w", "--no-filters", str(source)).stdout.strip()
        git(top, "update-index", "--add", "--cacheinfo", f"100644,{blob},{rel}")
        staged.append(blob)

    def write(*args: Any, **kwargs: Any) -> Any:
        if moment == "before-first-write":
            stage()
        result = real_write(*args, **kwargs)
        if moment == f"after-{Path(args[0]).stem}-write":
            stage()
        return result

    def commit(*args: Any, **kwargs: Any) -> Any:
        if moment == "in-commit-before-git-add":
            stage()
        return real_commit(*args, **kwargs)

    monkeypatch.setattr(staging, "atomic_write_bytes", write)
    monkeypatch.setattr(staging, "commit_paths", commit)
    return staged


class TestIndexRace:
    @pytest.mark.parametrize("moment", MOMENTS)
    @pytest.mark.parametrize(
        ("rel", "data"),
        [(A_REL, b"a theirs\n"), (A_REL, b"A NEW\n"), (N_REL, b"n theirs\n")],
        ids=["edited-target", "edited-target-same-length", "new-target"],
    )
    def test_other_writer_staging_a_target_after_the_check_stops_the_commit_and_keeps_their_blob(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        top: Path,
        paths: TiromexPaths,
        rel: str,
        data: bytes,
        moment: str,
    ) -> None:
        before = head(top)
        staged = _stage_theirs(monkeypatch, tmp_path, top, rel, data, moment)

        with pytest.raises(ConcurrentChangeError) as raised:
            _apply(_write_set(top, paths), paths)

        assert isinstance(raised.value, ApplyError)
        assert staged == [_blob(data)]
        assert head(top) == before
        assert _index_blob(top, rel) == _blob(data)
        other = N_REL if rel == A_REL else A_REL
        assert _index_blob(top, other) == (_blob(b"a old\n") if other == A_REL else None)
        assert (top / A_REL).read_bytes() == b"a old\n"
        assert not (top / N_REL).exists()
        assert _index_blob(top, "notes/tiromex/staged.md") == _blob(b"staged by someone\n")
        assert load_records(paths) == {}
        assert not _manifest(paths).exists()

    @pytest.mark.parametrize("rel", [A_REL, N_REL])
    def test_our_own_bytes_staged_after_the_check_still_commit(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, top: Path, paths: TiromexPaths, rel: str
    ) -> None:
        before = head(top)
        staged = _stage_theirs(monkeypatch, tmp_path, top, rel, OURS[rel])

        sha = _apply(_write_set(top, paths), paths)

        assert staged == [_blob(OURS[rel])]
        assert sha == head(top) != before
        assert _committed_files(top, sha) == [A_REL, N_REL]
        assert git(top, "show", f"{sha}:{A_REL}").stdout == "a new\n"
        assert git(top, "show", f"{sha}:{N_REL}").stdout == "n new\n"
        assert load_records(paths)[CITATION].sha256 == SOURCE_SHA
        assert not _manifest(paths).exists()

    @pytest.mark.parametrize(
        ("rel", "data"),
        [(A_REL, b"a theirs\n"), (A_REL, b"A NEW\n"), (N_REL, b"n theirs\n"), (N_REL, OURS[N_REL]), (A_REL, None)],
        ids=["edited-target", "near-miss-of-ours", "new-target", "our-own-bytes-pin", "entry-removed"],
    )
    def test_entry_staged_right_after_the_plan_check_is_refused_and_kept(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        top: Path,
        paths: TiromexPaths,
        rel: str,
        data: bytes | None,
    ) -> None:
        before, real_check, staged, calls = head(top), staging._check_plan, [], []
        for name in ("index_blobs", "head_sha"):  # keep the real reads, record their order
            monkeypatch.setattr(staging, name, lambda *a, r=getattr(staging, name), n=name: calls.append(n) or r(*a))

        def check_then_stage(*args: Any, **kwargs: Any) -> None:
            assert calls == ["index_blobs"]  # the index is read first, HEAD only after the check
            assert list(manifest_dir(paths).glob("*.json")) == []
            real_check(*args, **kwargs)
            if not staged:  # another writer stages once, right after the real check returned
                (tmp_path / "theirs.bin").write_bytes(data or b"")
                blob = git(top, "hash-object", "-w", str(tmp_path / "theirs.bin")).stdout.strip()
                cacheinfo = ["update-index", "--add", "--cacheinfo", f"100644,{blob},{rel}"]
                git(top, *(["rm", "-q", "--cached", "--", rel] if data is None else cacheinfo))
                staged.append(_index_blob(top, rel))

        monkeypatch.setattr(staging, "_check_plan", check_then_stage)
        if data == OURS[rel]:  # our own blob staged by someone else still commits
            sha = _apply(_write_set(top, paths), paths)
            assert git(top, "show", f"{sha}:{N_REL}").stdout == "n new\n" and sha == head(top) != before
            return
        with pytest.raises(ConcurrentChangeError):
            _apply(_write_set(top, paths), paths)

        theirs = None if data is None else _blob(data)
        assert staged == [theirs]
        assert (head(top), _index_blob(top, rel)) == (before, theirs)
        assert (top / A_REL).read_bytes() == b"a old\n" and not (top / N_REL).exists()
        assert (load_records(paths), _manifest(paths).exists()) == ({}, False)


class TestRecoveryUnstagesByIndexOwnership:
    @pytest.mark.parametrize(
        ("theirs", "they_stage"),
        [
            (b"C OURS\n", None),
            (b"c ours\nand theirs\n", None),
            (b"C THEIRS\n", b"C THEIRS\n"),
            (b"C THEIRS, LATER\n", b"C THEIRS, STAGED\n"),
        ],
        ids=["worktree-same-length", "worktree-longer", "worktree-and-index", "index-then-other-worktree"],
    )
    def test_recovery_leaves_no_index_entry_holding_our_blob(
        self, top: Path, paths: TiromexPaths, theirs: bytes, they_stage: bytes | None
    ) -> None:
        before = head(top)
        _land_without_record(top, paths, {"c.md": OURS[C_REL]})
        git(top, "reset", "-q", "--soft", before)  # the commit never landed; our blobs stay staged
        git(top, "reflog", "expire", "--expire=now", "--all")  # no ref or reflog holds it, as when it never existed
        if they_stage is not None:  # they stage these bytes, then their work tree moves on to ``theirs``
            (top / C_REL).write_bytes(they_stage)
            git(top, "add", "--", C_REL)
        (top / C_REL).write_bytes(theirs)
        their_blob = _index_blob(top, C_REL)
        assert their_blob == _blob(OURS[C_REL] if they_stage is None else they_stage)

        lines = recover_interrupted(paths, top)

        assert any("left in place, changed by another writer" in line and "c.md" in line for line in lines)
        assert (top / C_REL).read_bytes() == theirs
        index = git(top, "ls-files", "-s").stdout
        for data in OURS.values():
            assert _blob(data) not in index
        assert _index_blob(top, C_REL) == (None if they_stage is None else _blob(they_stage))
        assert _index_blob(top, A_REL) == _blob(b"a old\n")
        assert _index_blob(top, N_REL) is None
        assert _index_blob(top, "notes/tiromex/staged.md") == _blob(b"staged by someone\n")
        assert head(top) == before
        assert load_records(paths) == {}
        assert not _manifest(paths).exists()


def _bad_bytes(data: bytes) -> Callable[..., str | None]:
    """A ``voice.md`` holding ``data``, which is not valid UTF-8; the warning must say UTF-8."""

    def make(voice: Path, read_only: Callable[[Path, int], None], monkeypatch: pytest.MonkeyPatch) -> str | None:
        voice.write_bytes(data)
        return "utf-8"

    return make


def _unreadable(voice: Path, read_only: Callable[[Path, int], None], monkeypatch: pytest.MonkeyPatch) -> str | None:
    voice.write_text("Write plainly.\n", encoding="utf-8")
    read_only(voice, 0o000)
    return "permission"


def _directory(voice: Path, read_only: Callable[[Path, int], None], monkeypatch: pytest.MonkeyPatch) -> str | None:
    voice.mkdir()
    return None


def _io_error(voice: Path, read_only: Callable[[Path, int], None], monkeypatch: pytest.MonkeyPatch) -> str | None:
    """A regular, readable-mode ``voice.md`` whose read fails with EIO (an OSError, not a PermissionError)."""
    voice.write_text("Write plainly.\n", encoding="utf-8")
    real_open = io.open

    def failing_open(file: Any, *args: Any, **kwargs: Any) -> Any:
        if isinstance(file, (str, os.PathLike)) and Path(file) == voice:
            raise OSError(errno.EIO, os.strerror(errno.EIO), str(voice))
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(io, "open", failing_open)
    monkeypatch.setattr(builtins, "open", failing_open)
    return os.strerror(errno.EIO).lower()


class TestLoadVoiceFallback:
    @pytest.mark.parametrize(
        "make",
        [
            pytest.param(_bad_bytes(b"Write plainly.\n\xff\xfe broken\n"), id="not-utf8"),
            pytest.param(_bad_bytes(b"Write \xc3\x28 plainly.\n"), id="bad-continuation"),
            pytest.param(_bad_bytes(b"Write \x80 plainly.\n"), id="lone-continuation-byte"),
            pytest.param(_bad_bytes(b"Write plainly \xe2\x82"), id="cut-off-at-end"),
            pytest.param(_bad_bytes(b"Write \xc0\xaf plainly.\n"), id="overlong"),
            pytest.param(_bad_bytes(b"Write \xed\xa0\x80 plainly.\n"), id="surrogate"),
            pytest.param(
                _unreadable,
                id="unreadable",
                marks=pytest.mark.skipif(AS_ROOT, reason="root reads mode-000 files"),
            ),
            pytest.param(_directory, id="directory"),
            pytest.param(_io_error, id="io-error"),
        ],
    )
    def test_unreadable_or_non_utf8_voice_falls_back_to_the_default_with_a_warning_naming_the_file(
        self,
        monkeypatch: pytest.MonkeyPatch,
        paths: TiromexPaths,
        read_only: Callable[[Path, int], None],
        make: Callable[..., str | None],
    ) -> None:
        voice_path = paths.folder / "voice.md"
        cause = make(voice_path, read_only, monkeypatch)

        voice, warning = load_voice(paths)

        assert voice == DEFAULT_VOICE
        assert isinstance(warning, str)
        assert str(voice_path) in warning
        if cause is not None:
            assert cause in warning.replace(str(voice_path), "").lower()

    @pytest.mark.parametrize("dangling", [False, True], ids=["to-a-private-note", "dangling"])
    def test_symlinked_voice_is_never_read_so_no_outside_text_reaches_the_prompt(
        self, tmp_path: Path, paths: TiromexPaths, dangling: bool
    ) -> None:
        private = tmp_path / "private.md"
        if not dangling:
            private.write_text("Private diary: the launch code is 0000.\n", encoding="utf-8")
        voice_path = paths.folder / "voice.md"
        voice_path.symlink_to(private)

        voice, warning = load_voice(paths)

        assert voice == DEFAULT_VOICE
        assert isinstance(warning, str)
        assert str(voice_path) in warning
        assert "symlink" in warning.replace(str(voice_path), "")  # the tmp path itself holds the word

    def test_non_ascii_utf8_voice_is_used_without_warning(self, paths: TiromexPaths) -> None:
        text = "Píš jasně, krátké věty. Čeština je v pořádku.\n"
        (paths.folder / "voice.md").write_text(text, encoding="utf-8")

        voice, warning = load_voice(paths)

        assert voice.strip() == text.strip()
        assert warning is None
