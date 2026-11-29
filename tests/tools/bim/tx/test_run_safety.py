"""Run safety for ``bim tx ingest``: the git gate, the tx identity, the per-vault lock and git reads.

The vault and the state home come from ``conftest.py``; every git repository lives under
``tmp_path``, and git never sees the host's config or a repository above ``tmp_path``.
"""

from __future__ import annotations

import fcntl
import hashlib
import os
import subprocess
import unicodedata
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from bim.commands.tx.shared.git import GIT_REFUSAL, TxGitError, require_work_tree, tx_identity
from bim.commands.tx.shared.lock import LockBusyError, lock_path, tx_lock
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.settings import TxSettings
from bim.commands.tx.shared.state import vault_digest
from bim.shared.git_commit import GitCommitError, GitIdentity, commit_paths, index_blobs, landed_commit

from tests.tools.bim.tx.fixtures.ingest import commit_file, git, git_env, head, init_git_vault, init_repo

if TYPE_CHECKING:
    from tests.tools.bim.tx.conftest import TxVault

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")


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
        assert landed_commit(top, second, "Tx-Id: dup") is None
        assert landed_commit(top, second, "Tx-Id: late") == later
        assert landed_commit(top, later, "Tx-Id: late") is None

    def test_commit_on_a_branch_head_does_not_contain_is_not_landed(self, tx_vault: TxVault) -> None:
        top = init_git_vault(tx_vault.root)
        base = head(top)
        git(top, "checkout", "-q", "-b", "side")
        side = commit_file(top, "notes/tiromex/s.md", "s\n", "feat: side\n\nTx-Id: x-side")
        git(top, "checkout", "-q", "-")
        assert head(top) == base

        assert landed_commit(top, "", "Tx-Id: x-side") is None
        assert landed_commit(top, base, "Tx-Id: x-side") is None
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
