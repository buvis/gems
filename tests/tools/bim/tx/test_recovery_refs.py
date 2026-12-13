"""Recovery of ``bim tx ingest`` finds a transaction commit that is not on HEAD (PRD 00255).

A transaction commit can sit on another branch, only in a reflog, or on a branch that was
lost while HEAD was unborn. ``landed_commit`` then must not answer "not landed", because
recovery would undo a transaction that git still holds. Every git repository lives under
``tmp_path``, and git never sees the host's config or a repository above ``tmp_path``.
"""

from __future__ import annotations

import hashlib
import subprocess
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.staging import (
    RecordPendingError,
    RecordUpdate,
    RecoveryRequiredError,
    WriteSet,
    apply_and_commit,
    manifest_dir,
    recover_interrupted,
)
from bim.commands.tx.shared.state import load_records, state_file
from bim.shared.git_commit import GitCommitError, GitIdentity, landed_commit

from tests.tools.bim.tx.fixtures.ingest import commit_file, git, git_env, head, init_git_vault, init_repo

if TYPE_CHECKING:
    from pathlib import Path

    from tests.tools.bim.tx.conftest import TxVault

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
IDENTITY = GitIdentity(name="Tess Ingest", email="tess@example.org")
NEEDLE = "Tx-Id: t-1"
NEAR_MISS = "Tx-Id: t-10"  # holds the needle as a prefix; a different transaction
SUBJECT = "tx ingest: mirror:books/x.md"
TX_ID = "20261210120000a1b2c3d4-1"
CITATION = "mirror:books/x.md"
RECORD = RecordUpdate(citation=CITATION, sha256=hashlib.sha256(b"source x\n").hexdigest())
A_REL = "notes/tiromex/a.md"
N_REL = "notes/tiromex/sub/n.md"


@pytest.fixture(autouse=True)
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in git_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    for name in IDENTITY_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repository with one base commit on its first branch."""
    top = init_repo(tmp_path / "repo")
    commit_file(top, "base.md", "base\n", "base")
    return top


def _tx_commit(top: Path, line: str, name: str = "tx.md") -> str:
    """Commit one file with ``line`` as a message line of its own; return the sha."""
    return commit_file(top, name, f"{line}\n", f"tx ingest: one source\n\n{line}")


class TestLandedCommitSearchesOffHead:
    def test_landed_commit_refuses_a_transaction_commit_on_another_branch(self, repo: Path) -> None:
        base = head(repo)
        git(repo, "checkout", "-q", "-b", "a")
        sha = _tx_commit(repo, NEEDLE)
        git(repo, "checkout", "-q", "-b", "b", base)

        with pytest.raises(GitCommitError) as raised:
            landed_commit(repo, base, NEEDLE)

        assert sha in str(raised.value)
        assert "is not in" in str(raised.value)
        assert head(repo) == base

    def test_landed_commit_refuses_a_transaction_commit_only_in_the_reflog(self, repo: Path) -> None:
        base = head(repo)
        sha = _tx_commit(repo, NEEDLE)
        git(repo, "reset", "-q", "--hard", base)
        assert git(repo, "branch", "--contains", sha).stdout == ""  # no ref holds it any more

        with pytest.raises(GitCommitError) as raised:
            landed_commit(repo, base, NEEDLE)

        assert sha in str(raised.value)
        assert "is not in" in str(raised.value)

    def test_landed_commit_on_an_unborn_head_refuses_a_lost_branch_commit(self, tmp_path: Path) -> None:
        top = init_repo(tmp_path / "unborn")
        branch = git(top, "symbolic-ref", "--short", "HEAD").stdout.strip()
        sha = _tx_commit(top, NEEDLE)
        git(top, "update-ref", "-d", f"refs/heads/{branch}")
        with pytest.raises(subprocess.CalledProcessError):
            git(top, "rev-parse", "--verify", "-q", "HEAD")  # HEAD is unborn again

        with pytest.raises(GitCommitError) as raised:
            landed_commit(top, "", NEEDLE)

        assert sha in str(raised.value)
        assert "is not in" in str(raised.value)

    def test_landed_commit_returns_none_when_no_ref_holds_the_transaction(self, repo: Path) -> None:
        base = head(repo)
        git(repo, "checkout", "-q", "-b", "other")
        _tx_commit(repo, NEAR_MISS)
        _tx_commit(repo, f" {NEEDLE}", name="spaced.md")  # leading space survives git cleanup
        git(repo, "checkout", "-q", "-b", "work", base)

        assert landed_commit(repo, base, NEEDLE) is None
        assert landed_commit(repo, "", NEEDLE) is None


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


@pytest.fixture
def top(tx_vault: TxVault) -> Path:
    root = init_git_vault(tx_vault.root)
    commit_file(root, A_REL, "a old\n", "feat: a")
    return root


def _land_without_record(top: Path, paths: TiromexPaths) -> str:
    """Land a transaction commit whose record store fails, leaving its manifest; repair the state file."""
    write_set = WriteSet(top=top, paths=paths, writes={}, originals={})
    write_set.add(paths.folder / "a.md", b"a new\n", b"a old\n")
    write_set.add(paths.folder / "sub" / "n.md", b"n new\n", None)
    manifest = manifest_dir(paths) / f"{TX_ID}.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    state_file(paths).parent.mkdir(parents=True, exist_ok=True)
    state_file(paths).write_bytes(b"{broken state")
    with pytest.raises(RecordPendingError) as raised:
        apply_and_commit(
            write_set, subject=SUBJECT, tx_id=TX_ID, identity=IDENTITY, manifest=manifest, paths=paths, record=RECORD
        )
    state_file(paths).unlink()
    return raised.value.sha


class TestRecoveryOffHead:
    def test_recovery_after_a_branch_switch_keeps_the_manifest_and_files(self, top: Path, paths: TiromexPaths) -> None:
        head_before = head(top)
        sha = _land_without_record(top, paths)
        manifest = manifest_dir(paths) / f"{TX_ID}.json"
        assert manifest.exists()
        branch = git(top, "symbolic-ref", "HEAD").stdout.strip()
        git(top, "branch", "elsewhere", head_before)
        git(top, "symbolic-ref", "HEAD", "refs/heads/elsewhere")  # the switch leaves the work tree alone
        index = git(top, "ls-files", "-s").stdout

        with pytest.raises(RecoveryRequiredError) as raised:
            recover_interrupted(paths, top)

        assert str(manifest) in str(raised.value)
        assert manifest.exists()
        assert (top / A_REL).read_bytes() == b"a new\n"
        assert (top / N_REL).read_bytes() == b"n new\n"
        assert git(top, "ls-files", "-s").stdout == index
        assert head(top) == head_before
        assert load_records(paths) == {}

        git(top, "symbolic-ref", "HEAD", branch)
        lines = recover_interrupted(paths, top)

        assert f"recovered interrupted apply: {SUBJECT}" in lines
        assert head(top) == sha
        assert not manifest.exists()
        assert load_records(paths)[CITATION].sha256 == RECORD.sha256

    def test_a_failing_all_ref_search_stops_recovery_and_keeps_the_files(self, top: Path, paths: TiromexPaths) -> None:
        head_before = head(top)
        _land_without_record(top, paths)
        manifest = manifest_dir(paths) / f"{TX_ID}.json"
        git(top, "branch", "elsewhere", head_before)
        git(top, "symbolic-ref", "HEAD", "refs/heads/elsewhere")
        (top / ".git" / "refs" / "heads" / "dangling").write_text("1" * 40 + "\n")  # git log --all fails on it

        with pytest.raises(RecoveryRequiredError):
            recover_interrupted(paths, top)

        assert manifest.exists()
        assert (top / A_REL).read_bytes() == b"a new\n"
        assert (top / N_REL).read_bytes() == b"n new\n"
