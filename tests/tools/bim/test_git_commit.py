"""Exact-path git helper for bim, on real scratch repositories under tmp_path."""

from __future__ import annotations

import dataclasses
import os
import subprocess
import time
import unicodedata
from pathlib import Path
from typing import Any

import pytest
from bim.shared.git_commit import (
    BIM_GIT_IDENTITY,
    GIT_TIMEOUT_SECONDS,
    GitCommitError,
    GitIdentity,
    commit_paths,
    dirty_paths,
    landed_commit,
    tracked_paths,
    unstage_paths,
    work_tree_top,
)

from tests.tools.bim.create_note_helpers import LEAKY_AUTHOR, create_symlink, git, git_repo, isolated_env

TIROMEX = GitIdentity(name="tiromex", email="tx@example.org")


@pytest.fixture
def global_config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    return isolated_env(monkeypatch, tmp_path)


@pytest.fixture
def repo(global_config: Path, tmp_path: Path) -> Path:
    return git_repo(tmp_path / "repo")


def _write(path: Path, text: str = "x\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _seed(root: Path, *names: str) -> None:
    for name in names:
        _write(root / name, f"seed {name}\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "seed")


def _head(root: Path) -> str:
    return git(root, "rev-parse", "HEAD").stdout.strip()


def _count(root: Path) -> int:
    return int(git(root, "rev-list", "--count", "HEAD").stdout.strip())


def _commit_files(root: Path, sha: str) -> list[str]:
    out = git(root, "diff-tree", "-r", "--root", "--no-commit-id", "--name-only", "-z", sha).stdout
    return sorted(name for name in out.split("\0") if name)


def _log(root: Path, fmt: str) -> str:
    return git(root, "log", "-1", f"--format={fmt}").stdout.strip()


def _status(root: Path) -> dict[str, str]:
    out = git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames").stdout
    return {entry[3:]: entry[:2] for entry in out.split("\0") if entry}


def _hook(root: Path, name: str, body: str) -> None:
    hook = root / ".git" / "hooks" / name
    hook.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    hook.chmod(0o755)


def _argv(call: Any) -> list[str]:
    return [str(part) for part in (call.args[0] if call.args else call.kwargs["args"])]


def _subcommand(argv: list[str]) -> str:
    index = 3
    while argv[index] == "-c":
        index += 2
    return argv[index]


class TestContract:
    @pytest.mark.parametrize("variable", ["GIT_LITERAL_PATHSPECS", "GIT_ICASE_PATHSPECS"])
    def test_caller_pathspec_mode_cannot_change_exact_matching(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, variable: str
    ) -> None:
        _seed(repo, "Example[x].md")
        note = _write(repo / "Example[x].md", "changed\n")
        monkeypatch.setenv(variable, "1")

        assert tracked_paths(repo, [note]) == {note}
        assert dirty_paths(repo, [note]) == {note}
        assert not tracked_paths(repo, [repo / "example[x].md"])
        sha = commit_paths(repo, [note], "update note", BIM_GIT_IDENTITY)
        assert _commit_files(repo, sha) == ["Example[x].md"]

    def test_identity_timeout_and_error_type(self) -> None:
        assert GIT_TIMEOUT_SECONDS == 120
        assert BIM_GIT_IDENTITY == GitIdentity(name="bim", email="bim@localhost")
        assert BIM_GIT_IDENTITY != GitIdentity(name="bim", email="bim@elsewhere")
        assert issubclass(GitCommitError, RuntimeError)
        field = "name"
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(BIM_GIT_IDENTITY, field, "other")


class TestWorkTreeTop:
    def test_returns_resolved_top_from_subdirectory_and_symlink(self, tmp_path: Path, repo: Path) -> None:
        other = git_repo(tmp_path / "other")
        sub = repo / "vault" / "notes"
        sub.mkdir(parents=True)
        link = tmp_path / "link"
        create_symlink(link, other, target_is_directory=True)

        assert work_tree_top(sub) == repo
        assert work_tree_top(repo) == repo
        assert work_tree_top(link) == other

    def test_returns_none_outside_a_work_tree(self, tmp_path: Path, repo: Path) -> None:
        plain = tmp_path / "plain"
        plain.mkdir()

        assert work_tree_top(plain) is None
        assert work_tree_top(tmp_path / "missing") is None
        assert work_tree_top(repo / ".git") is None


class TestTrackedPaths:
    def test_returns_only_tracked_paths_absolute_from_a_subdirectory_root(self, repo: Path) -> None:
        _seed(repo, "vault/notes/a.md", "vault/notes/b.md")
        root = repo / "vault"
        a, b = root / "notes" / "a.md", root / "notes" / "b.md"
        untracked = _write(root / "notes" / "c.md")
        same_basename = _write(root / "a.md")

        assert tracked_paths(root, [a, untracked, same_basename]) == frozenset({a})
        assert tracked_paths(root, [a, b]) == frozenset({a, b})
        assert tracked_paths(root, []) == frozenset()

    def test_path_outside_the_repository_raises_ls_files_failure(self, tmp_path: Path, repo: Path) -> None:
        _seed(repo, "a.md")
        outside = _write(tmp_path / "elsewhere.md")

        with pytest.raises(GitCommitError) as raised:
            tracked_paths(repo, [repo / "a.md", outside])

        assert str(raised.value).startswith("git ls-files failed:")
        assert "elsewhere.md" in str(raised.value)

    def test_staged_but_uncommitted_file_counts_as_tracked(self, repo: Path) -> None:
        _seed(repo, "a.md")
        new = _write(repo / "new.md")
        loose = _write(repo / "loose.md")
        git(repo, "add", "new.md")

        assert tracked_paths(repo, [new, loose]) == frozenset({new})


class TestDirtyPaths:
    def test_every_kind_of_change_counts_and_clean_files_do_not(self, repo: Path) -> None:
        _seed(repo, "vault/clean.md", "vault/mod.md", "vault/del.md", "vault/staged.md", "vault/other.md")
        root = repo / "vault"
        _write(root / "mod.md", "changed\n")
        (root / "del.md").unlink()
        _write(root / "staged.md", "staged\n")
        _write(root / "new.md")
        git(repo, "add", "vault/staged.md", "vault/new.md")
        _write(root / "unt.md")
        _write(root / "other.md", "dirty but not asked\n")
        names = ["clean.md", "mod.md", "del.md", "staged.md", "new.md", "unt.md", "never.md"]

        result = dirty_paths(root, [root / name for name in names])

        assert result == frozenset(root / name for name in ["mod.md", "del.md", "staged.md", "new.md", "unt.md"])
        assert dirty_paths(root, []) == frozenset()

    def test_reads_leave_the_index_bytes_unchanged(self, repo: Path) -> None:
        _seed(repo, "a.md")
        a = repo / "a.md"
        past = time.time() - 1000
        os.utime(a, (past, past))
        index = repo / ".git" / "index"
        before = index.read_bytes()

        assert dirty_paths(repo, [a]) == frozenset()
        assert tracked_paths(repo, [a]) == frozenset({a})
        assert work_tree_top(repo) == repo

        assert index.read_bytes() == before
        git(repo, "status")  # control: a plain status refreshes the stale stat data
        assert index.read_bytes() != before

    def test_path_outside_the_repository_raises_status_failure(self, tmp_path: Path, repo: Path) -> None:
        _seed(repo, "a.md")
        outside = _write(tmp_path / "elsewhere.md")

        with pytest.raises(GitCommitError, match=r"^git status failed:"):
            dirty_paths(repo, [outside])


class TestUnicodeNormalization:
    def test_nfd_and_nfc_forms_of_a_name_compare_equal(self, repo: Path) -> None:
        nfc = "Čaj s mlékem.md"
        nfd = unicodedata.normalize("NFD", nfc)
        assert nfd != nfc
        _seed(repo, nfd)
        untracked_nfd = unicodedata.normalize("NFD", "Žluťoučký.md")
        _write(repo / untracked_nfd)

        assert tracked_paths(repo, [repo / nfd]) == frozenset({repo / nfc})
        assert dirty_paths(repo, [repo / untracked_nfd]) == frozenset({repo / "Žluťoučký.md"})


class TestCommitPaths:
    @pytest.mark.parametrize("identity", [BIM_GIT_IDENTITY, TIROMEX], ids=["bim", "tiromex"])
    def test_commits_only_the_given_path_under_the_identity(self, repo: Path, identity: GitIdentity) -> None:
        _seed(repo, "base.md")
        target = _write(repo / "articles" / "target.md")
        _write(repo / "base.md", "staged by the human\n")
        git(repo, "add", "base.md")
        _write(repo / "loose.md")
        before = _count(repo)
        message = f"feat: archive for {identity.name}\n\nFirst body line.\nSecond body line.\n"

        sha = commit_paths(repo, [target], message, identity)

        assert sha == _head(repo)
        assert _count(repo) == before + 1
        assert _commit_files(repo, sha) == ["articles/target.md"]
        assert _log(repo, "%an|%ae|%cn|%ce") == f"{identity.name}|{identity.email}|{identity.name}|{identity.email}"
        assert LEAKY_AUTHOR not in _log(repo, "%an %cn")
        assert _log(repo, "%s") == f"feat: archive for {identity.name}"
        assert _log(repo, "%B") == message.strip()
        assert _status(repo) == {"base.md": "M ", "loose.md": "??"}

    def test_205_paths_make_exactly_one_commit(self, repo: Path) -> None:
        _seed(repo, "README.md")
        root = repo / "vault"
        paths = [_write(root / "notes" / f"n{index:03}.md", f"{index}\n") for index in range(205)]
        before = _count(repo)

        sha = commit_paths(root, paths, "feat: many", BIM_GIT_IDENTITY)

        assert _count(repo) == before + 1
        assert _commit_files(repo, sha) == [f"vault/notes/n{index:03}.md" for index in range(205)]
        assert tracked_paths(root, paths) == frozenset(paths)
        assert dirty_paths(root, paths) == frozenset()

    def test_glob_characters_in_a_name_never_match_a_sibling(self, repo: Path) -> None:
        _seed(repo, "README.md")
        bracket = _write(repo / "[x]*?.md")
        sibling = _write(repo / "xy.md")

        sha = commit_paths(repo, [bracket], "feat: bracket", BIM_GIT_IDENTITY)

        assert _commit_files(repo, sha) == ["[x]*?.md"]
        assert _status(repo) == {"xy.md": "??"}
        assert tracked_paths(repo, [bracket, sibling]) == frozenset({bracket})
        assert dirty_paths(repo, [bracket]) == frozenset()
        assert dirty_paths(repo, [sibling]) == frozenset({sibling})

    def test_empty_paths_raise_and_commit_nothing(self, repo: Path) -> None:
        _seed(repo, "a.md")
        _write(repo / "a.md", "changed\n")
        head = _head(repo)

        with pytest.raises(GitCommitError, match=r"^commit requires at least one path$"):
            commit_paths(repo, [], "feat: nothing", BIM_GIT_IDENTITY)

        assert _head(repo) == head
        assert _status(repo) == {"a.md": " M"}

    def test_failing_pre_commit_hook_raises_commit_failure(self, repo: Path) -> None:
        _seed(repo, "a.md")
        head = _head(repo)
        _hook(repo, "pre-commit", "echo 'hook says no' >&2\nexit 1")
        target = _write(repo / "t.md")

        with pytest.raises(GitCommitError) as raised:
            commit_paths(repo, [target], "feat: blocked", BIM_GIT_IDENTITY)

        message = str(raised.value)
        assert message.startswith("git commit failed:")
        assert not message.startswith("git -c")
        assert "hook says no" in message
        assert _head(repo) == head

    def test_hook_printing_non_utf8_bytes_is_still_a_successful_commit(self, repo: Path) -> None:
        _seed(repo, "a.md")
        _hook(repo, "pre-commit", "printf '\\377\\376 pre\\n'\nprintf '\\377\\n' >&2\nexit 0")
        _hook(repo, "post-commit", "printf '\\376\\377 post\\n' >&2\nexit 0")
        target = _write(repo / "t.md")

        sha = commit_paths(repo, [target], "feat: noisy hooks", BIM_GIT_IDENTITY)

        assert sha == _head(repo)
        assert _commit_files(repo, sha) == ["t.md"]

    def test_hooks_see_the_identity_but_not_read_only_overrides(self, tmp_path: Path, repo: Path) -> None:
        _seed(repo, "a.md")
        dump = tmp_path / "hook-env.txt"
        _hook(repo, "pre-commit", f"env > '{dump}'")
        _write(repo / "t.md")

        commit_paths(repo, [repo / "t.md"], "feat: env", TIROMEX)

        hook_env = dump.read_text(encoding="utf-8", errors="replace").splitlines()
        assert "GIT_AUTHOR_NAME=tiromex" in hook_env
        assert "GIT_COMMITTER_EMAIL=tx@example.org" in hook_env
        assert not any(line.startswith(("GIT_LITERAL_PATHSPECS=", "GIT_OPTIONAL_LOCKS=")) for line in hook_env)

    def test_hooks_do_not_inherit_a_caller_optional_locks_override(
        self, tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _seed(repo, "a.md")
        dump = tmp_path / "hook-env.txt"
        _hook(repo, "pre-commit", f"env > '{dump}'")
        _write(repo / "t.md")
        monkeypatch.setenv("GIT_OPTIONAL_LOCKS", "0")

        commit_paths(repo, [repo / "t.md"], "feat: env", TIROMEX)

        hook_env = dump.read_text(encoding="utf-8", errors="replace").splitlines()
        assert "GIT_AUTHOR_NAME=tiromex" in hook_env
        assert not any(line.startswith("GIT_OPTIONAL_LOCKS=") for line in hook_env)

    def test_caller_repository_redirect_variables_are_ignored(
        self, tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, mocker: Any
    ) -> None:
        other = git_repo(tmp_path / "other")
        _seed(other, "o.md")
        other_head = _head(other)
        _seed(repo, "a.md")
        _write(repo / "a.md", "changed\n")
        git(repo, "add", "a.md")
        a, target = repo / "a.md", _write(repo / "t.md")
        other_git = other / ".git"
        redirect = {
            "GIT_DIR": str(other_git),
            "GIT_WORK_TREE": str(other),
            "GIT_INDEX_FILE": str(other_git / "index"),
            "GIT_COMMON_DIR": str(other_git),
            "GIT_OBJECT_DIRECTORY": str(other_git / "objects"),
            "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(other_git / "objects"),
            "GIT_NAMESPACE": "elsewhere",
        }
        for name, value in redirect.items():
            monkeypatch.setenv(name, value)
        spy = mocker.spy(subprocess, "run")

        top = work_tree_top(repo)
        dirty = dirty_paths(repo, [a, target])
        sha = commit_paths(repo, [target], "feat: first", BIM_GIT_IDENTITY)
        tracked = tracked_paths(repo, [a, target])
        unstage_paths(repo, [a])
        calls = list(spy.call_args_list)
        mocker.stopall()

        for name in redirect:
            monkeypatch.delenv(name)
        assert top == repo
        assert dirty == frozenset({a, target})
        assert tracked == frozenset({a, target})
        assert sha == _head(repo)
        assert _commit_files(repo, sha) == ["t.md"]
        assert _status(repo) == {"a.md": " M"}
        assert (_head(other), _count(other), _status(other)) == (other_head, 1, {})
        assert calls
        for call in calls:
            assert not set(redirect) & set(call.kwargs["env"])

    def test_rev_parse_failure_after_commit_returns_empty_sha(self, repo: Path, mocker: Any) -> None:
        _seed(repo, "a.md")
        before = _count(repo)
        target = _write(repo / "t.md")
        original = subprocess.run
        committed: list[bool] = []

        def fake_run(*args: Any, **kwargs: Any) -> Any:
            argv = [str(part) for part in (args[0] if args else kwargs["args"])]
            if _subcommand(argv) == "commit":
                committed.append(True)
            if _subcommand(argv) == "rev-parse" and committed:
                return subprocess.CompletedProcess(argv, 1, "", "fatal: rev-parse broke")
            return original(*args, **kwargs)

        mocker.patch.object(subprocess, "run", side_effect=fake_run)
        sha = commit_paths(repo, [target], "feat: t", BIM_GIT_IDENTITY)
        mocker.stopall()

        assert sha == ""
        assert _count(repo) == before + 1
        assert _commit_files(repo, _head(repo)) == ["t.md"]

    def test_commit_paths_names_a_path_missing_from_expected(self, repo: Path, mocker: Any) -> None:
        _seed(repo, "a.md")
        a, target = repo / "a.md", _write(repo / "t.md")
        head = _head(repo)
        reads = mocker.patch("bim.shared.git_commit.index_blobs")

        with pytest.raises(GitCommitError) as raised:
            commit_paths(repo, [a, target], "feat: t", BIM_GIT_IDENTITY, expected={a: frozenset({None})})

        assert str(raised.value) == f"no expected index entry for {target}"
        reads.assert_not_called()
        assert _head(repo) == head
        assert _status(repo) == {"t.md": "??"}


class TestUnstagePaths:
    def test_with_head_unstages_only_the_given_paths(self, repo: Path) -> None:
        _seed(repo, "a.md", "b.md")
        _write(repo / "a.md", "new a\n")
        _write(repo / "b.md", "new b\n")
        git(repo, "add", "a.md", "b.md")

        unstage_paths(repo, [repo / "a.md"])

        assert _status(repo) == {"a.md": " M", "b.md": "M "}
        assert (repo / "a.md").read_text(encoding="utf-8") == "new a\n"

    def test_with_head_a_bracket_name_never_unstages_its_glob_sibling(self, repo: Path) -> None:
        _seed(repo, "[x].md", "x.md")
        _write(repo / "[x].md", "new bracket\n")
        _write(repo / "x.md", "new sibling\n")
        git(repo, "add", "-A")

        unstage_paths(repo, [repo / "[x].md"])

        assert _status(repo) == {"[x].md": " M", "x.md": "M "}

    def test_empty_paths_leave_the_index_unchanged(self, repo: Path) -> None:
        _seed(repo, "a.md", "b.md")
        _write(repo / "a.md", "new a\n")
        _write(repo / "b.md", "new b\n")
        git(repo, "add", "a.md", "b.md")

        unstage_paths(repo, [])

        assert _status(repo) == {"a.md": "M ", "b.md": "M "}

    def test_without_head_removes_the_given_paths_from_the_index(self, repo: Path) -> None:
        _write(repo / "a.md", "first a\n")
        _write(repo / "[b].md", "first b\n")
        git(repo, "add", "a.md", "[b].md")

        unstage_paths(repo, [repo / "a.md"])

        assert _status(repo) == {"a.md": "??", "[b].md": "A "}
        assert (repo / "a.md").read_text(encoding="utf-8") == "first a\n"

    def test_outside_a_work_tree_raises(self, tmp_path: Path, global_config: Path) -> None:
        plain = tmp_path / "plain"
        target = _write(plain / "a.md")

        with pytest.raises(GitCommitError, match=r"^git "):
            unstage_paths(plain, [target])


class TestGitInvocation:
    def test_calls_are_scoped_never_push_or_write_config(self, repo: Path, global_config: Path, mocker: Any) -> None:
        _seed(repo, "a.md")
        target = _write(repo / "target.md")
        spy = mocker.spy(subprocess, "run")

        work_tree_top(repo)
        tracked_paths(repo, [target])
        dirty_paths(repo, [target])
        commit_paths(repo, [target], "feat: spy", BIM_GIT_IDENTITY)
        unstage_paths(repo, [target])
        calls = list(spy.call_args_list)
        mocker.stopall()

        subcommands = {_subcommand(_argv(call)) for call in calls}
        assert {"ls-files", "status", "add", "commit"} <= subcommands
        for call in calls:
            argv = _argv(call)
            assert argv[:2] == ["git", "-C"]
            assert Path(argv[2]).resolve() == repo
            assert argv[3:5] == ["-c", "core.fsmonitor=false"]
            assert not {"push", "config", "--no-verify"} & set(argv)
            sub = _subcommand(argv)
            if sub in {"ls-files", "status"}:
                assert call.kwargs["env"]["GIT_OPTIONAL_LOCKS"] == "0"
            if sub == "commit":
                assert call.kwargs.get("timeout") is None
            else:
                assert call.kwargs["timeout"] == GIT_TIMEOUT_SECONDS, sub
            if sub in {"add", "commit", "reset", "rm"}:
                assert not any("target.md" in part for part in argv)
                assert "target.md" in call.kwargs["input"]
        assert global_config.read_bytes() == b""
        assert not (Path(os.environ["HOME"]) / ".gitconfig").exists()
        assert git(repo, "config", "user.name").stdout.strip() == "Human Owner"


class TestFailureSignals:
    @pytest.mark.parametrize(
        ("call", "subcommand"),
        [("tracked", "ls-files"), ("dirty", "status")],
    )
    def test_timeout_names_subcommand_and_limit(self, repo: Path, mocker: Any, call: str, subcommand: str) -> None:
        _seed(repo, "a.md")
        original = subprocess.run

        def fake_run(*args: Any, **kwargs: Any) -> Any:
            argv = [str(part) for part in (args[0] if args else kwargs["args"])]
            if _subcommand(argv) == subcommand:
                raise subprocess.TimeoutExpired(argv, GIT_TIMEOUT_SECONDS)
            return original(*args, **kwargs)

        mocker.patch.object(subprocess, "run", side_effect=fake_run)
        reader = tracked_paths if call == "tracked" else dirty_paths

        with pytest.raises(GitCommitError) as raised:
            reader(repo, [repo / "a.md"])

        assert str(raised.value) == f"git {subcommand} timed out after 120s"

    @pytest.mark.parametrize(
        ("call", "subcommand"),
        [
            ("tracked", "ls-files"),
            ("dirty", "status"),
            ("commit", "add"),
            ("commit", "commit"),
            ("unstage", "reset"),
            ("unstage", "rm"),
        ],
    )
    def test_missing_git_binary_is_reported(self, repo: Path, mocker: Any, call: str, subcommand: str) -> None:
        if subcommand != "rm":  # `rm --cached` is the no-HEAD unstage branch
            _seed(repo, "seed.md")
        target = _write(repo / "a.md")
        git(repo, "add", "a.md")
        original = subprocess.run

        def fake_run(*args: Any, **kwargs: Any) -> Any:
            argv = [str(part) for part in (args[0] if args else kwargs["args"])]
            if _subcommand(argv) == subcommand:
                raise FileNotFoundError("git")
            return original(*args, **kwargs)

        mocker.patch.object(subprocess, "run", side_effect=fake_run)
        actions = {
            "tracked": lambda: tracked_paths(repo, [target]),
            "dirty": lambda: dirty_paths(repo, [target]),
            "commit": lambda: commit_paths(repo, [target], "feat: a", BIM_GIT_IDENTITY),
            "unstage": lambda: unstage_paths(repo, [target]),
        }

        with pytest.raises(GitCommitError, match=r"^git is not installed$"):
            actions[call]()


NEEDLE = "Tx-Id: x-1"


def _commit_with_needle(root: Path, name: str) -> str:
    _write(root / name, f"{name}\n")
    git(root, "add", name)
    git(root, "commit", "-q", "-m", f"feat: {name}\n\n{NEEDLE}")
    return _head(root)


def _index(root: Path) -> str:
    return git(root, "ls-files", "-s").stdout


def _time_out_head_probes(mocker: Any) -> list[Any]:
    """Make every `rev-parse --verify` call time out; return the timeout each one was given."""
    original = subprocess.run
    timeouts: list[Any] = []

    def fake_run(*args: Any, **kwargs: Any) -> Any:
        argv = [str(part) for part in (args[0] if args else kwargs["args"])]
        if "rev-parse" in argv and "--verify" in argv:
            timeouts.append(kwargs.get("timeout"))
            raise subprocess.TimeoutExpired(argv, GIT_TIMEOUT_SECONDS)
        return original(*args, **kwargs)

    mocker.patch.object(subprocess, "run", side_effect=fake_run)
    return timeouts


class TestHeadProbe:
    def test_failed_head_probe_is_not_an_unborn_head(self, repo: Path, mocker: Any) -> None:
        sha = _commit_with_needle(repo, "a.md")
        assert landed_commit(repo, "", NEEDLE) == sha
        timeouts = _time_out_head_probes(mocker)

        with pytest.raises(GitCommitError) as raised:
            landed_commit(repo, "", NEEDLE)
        mocker.stopall()

        assert str(raised.value) == "git rev-parse timed out after 120s"
        assert timeouts
        assert all(timeout == GIT_TIMEOUT_SECONDS for timeout in timeouts)
        assert _head(repo) == sha

    def test_unstage_keeps_the_index_when_the_head_probe_fails(self, repo: Path, mocker: Any) -> None:
        _seed(repo, "a.md", "b.md")
        _write(repo / "a.md", "new a\n")
        _write(repo / "c.md", "new c\n")
        git(repo, "add", "a.md", "c.md")
        targets = [repo / "a.md", repo / "c.md"]
        before = _index(repo)
        timeouts = _time_out_head_probes(mocker)

        with pytest.raises(GitCommitError, match=r"^git rev-parse timed out after 120s$"):
            unstage_paths(repo, targets)
        mocker.stopall()

        assert timeouts
        assert all(timeout == GIT_TIMEOUT_SECONDS for timeout in timeouts)
        assert _index(repo) == before
        unstage_paths(repo, targets)  # control: with a working probe the same call unstages
        assert _status(repo) == {"a.md": " M", "c.md": "??"}

    @pytest.mark.parametrize(
        ("damage", "message"),
        [
            ("empty-ref", r"^cannot tell an unborn HEAD from a broken branch ref: git symbolic-ref failed: \S"),
            ("tree-id-ref", r"^HEAD names an object that is not a commit$"),
            ("blob-id-ref", r"^HEAD names an object that is not a commit$"),
        ],
        ids=["empty-ref", "tree-id-ref", "blob-id-ref"],
    )
    def test_broken_branch_ref_is_not_an_unborn_head(
        self, global_config: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str, message: str
    ) -> None:
        monkeypatch.setenv("GIT_DEFAULT_REF_FORMAT", "files")
        root = git_repo(tmp_path / "files-repo")
        sha = _commit_with_needle(root, "a.md")
        target = root / "a.md"
        assert landed_commit(root, "", NEEDLE) == sha
        branch = git(root, "symbolic-ref", "HEAD").stdout.strip()
        ref_file = root / git(root, "rev-parse", "--git-path", branch).stdout.strip()
        assert ref_file.is_file()
        blob_source = _write(tmp_path / "blob.txt", "not a commit\n")
        ids = {
            "empty-ref": "",
            "tree-id-ref": git(root, "rev-parse", "HEAD^{tree}").stdout.strip() + "\n",
            "blob-id-ref": git(root, "hash-object", "-w", str(blob_source)).stdout.strip() + "\n",
        }
        ref_file.write_text(ids[damage], encoding="utf-8")
        before = _index(root)

        with pytest.raises(GitCommitError, match=message):
            landed_commit(root, "", NEEDLE)
        with pytest.raises(GitCommitError, match=message):
            unstage_paths(root, [target])

        assert _index(root) == before

    def test_lost_branch_raises_when_the_transaction_began_on_a_commit(self, repo: Path, mocker: Any) -> None:
        _seed(repo, "seed.md")
        base = _head(repo)
        landed = _commit_with_needle(repo, "a.md")
        assert landed_commit(repo, base, NEEDLE) == landed
        git(repo, "symbolic-ref", "HEAD", "refs/heads/nowhere")
        spy = mocker.spy(subprocess, "run")

        with pytest.raises(GitCommitError) as from_base:
            landed_commit(repo, base, NEEDLE)
        with pytest.raises(GitCommitError) as from_landed:
            landed_commit(repo, landed, NEEDLE)
        with pytest.raises(GitCommitError) as unborn:  # the commit is still on the default branch
            landed_commit(repo, "", NEEDLE)
        calls = list(spy.call_args_list)
        mocker.stopall()

        lost = "when the transaction began and names no commit now"
        assert str(from_base.value) == f"HEAD named commit {base} {lost}"
        assert str(from_landed.value) == f"HEAD named commit {landed} {lost}"
        assert f"commit {landed} holds the transaction but is not in HEAD" in str(unborn.value)
        subcommands = {_subcommand(_argv(call)) for call in calls}
        assert "symbolic-ref" in subcommands  # the probe that tells unborn apart ran, so its timeout is checked
        for call in calls:
            assert call.kwargs["timeout"] == GIT_TIMEOUT_SECONDS, _argv(call)


class TestLandedCommitPaths:
    def test_landed_commit_raises_for_a_commit_that_lacks_a_path(self, repo: Path) -> None:
        _seed(repo, "seed.md", "vault/a.md.old")
        base = _head(repo)
        _write(repo / "vault" / "b.md")
        git(repo, "add", "vault/b.md")
        sha = _commit_with_needle(repo, "vault/a.md")
        a, b = repo / "vault" / "a.md", repo / "vault" / "b.md"
        seed, near, basename = repo / "seed.md", repo / "vault" / "a.md.old", repo / "a.md"
        partial = f"commit {sha} holds only part of the transaction; it lacks: "

        assert landed_commit(repo, base, NEEDLE, [a, b]) == sha
        assert landed_commit(repo / "vault", "", NEEDLE, [b]) == sha
        assert landed_commit(repo, base, NEEDLE) == sha
        with pytest.raises(GitCommitError, match="is not in"):  # the range sha..HEAD is empty, the commit is outside it
            landed_commit(repo, sha, NEEDLE, [a])
        assert landed_commit(repo, base, "Tx-Id: other", [a]) is None
        with pytest.raises(GitCommitError) as one_missing:
            landed_commit(repo, base, NEEDLE, [a, seed])
        with pytest.raises(GitCommitError) as only_path_missing:
            landed_commit(repo, base, NEEDLE, [seed])
        with pytest.raises(GitCommitError) as two_missing:
            landed_commit(repo / "vault", "", NEEDLE, [near, b, basename])

        assert str(one_missing.value) == f"{partial}{seed}"
        assert str(only_path_missing.value) == f"{partial}{seed}"
        assert str(two_missing.value) == f"{partial}{near}, {basename}"
        assert _head(repo) == sha
        assert _status(repo) == {}

    def test_checks_the_needle_commit_not_a_later_head(self, repo: Path) -> None:
        _seed(repo, "seed.md")
        base = _head(repo)
        _write(repo / "a.md")
        git(repo, "add", "a.md")
        sha = _commit_with_needle(repo, "b.md")
        _seed(repo, "c.md")
        later = _head(repo)
        a, b, c = repo / "a.md", repo / "b.md", repo / "c.md"

        assert later != sha
        assert landed_commit(repo, base, NEEDLE, [a, b]) == sha
        with pytest.raises(GitCommitError) as raised:
            landed_commit(repo, base, NEEDLE, [a, c])

        assert str(raised.value) == f"commit {sha} holds only part of the transaction; it lacks: {c}"
        assert later not in str(raised.value)

    def test_checks_the_newest_of_two_needle_commits(self, repo: Path) -> None:
        _seed(repo, "seed.md")
        base = _head(repo)
        older = _commit_with_needle(repo, "a.md")
        newer = _commit_with_needle(repo, "b.md")
        a, b = repo / "a.md", repo / "b.md"

        assert older != newer
        assert landed_commit(repo, base, NEEDLE, [b]) == newer
        with pytest.raises(GitCommitError) as raised:
            landed_commit(repo, base, NEEDLE, [a])

        assert str(raised.value) == f"commit {newer} holds only part of the transaction; it lacks: {a}"

    def test_nfd_and_nfc_forms_of_a_committed_name_both_match(self, repo: Path) -> None:
        nfc = "Čaj s mlékem.md"
        nfd = unicodedata.normalize("NFD", nfc)
        assert nfd != nfc
        _seed(repo, "seed.md")
        base = _head(repo)
        sha = _commit_with_needle(repo, nfd)
        missing = repo / "seed.md"

        assert landed_commit(repo, base, NEEDLE, [repo / nfc]) == sha
        assert landed_commit(repo, base, NEEDLE, [repo / nfd]) == sha
        with pytest.raises(GitCommitError) as raised:
            landed_commit(repo, base, NEEDLE, [repo / nfc, repo / nfd, missing])

        assert str(raised.value) == f"commit {sha} holds only part of the transaction; it lacks: {missing}"

    def test_symlinked_and_dotted_paths_to_a_committed_file_match(self, tmp_path: Path, repo: Path) -> None:
        _seed(repo, "seed.md")
        base = _head(repo)
        sha = _commit_with_needle(repo, "vault/a.md")
        alias = tmp_path / "alias"
        create_symlink(alias, repo / "vault", target_is_directory=True)
        dotted = repo / "vault" / ".." / "vault" / "a.md"
        missing = repo / "seed.md"

        assert landed_commit(repo, base, NEEDLE, [alias / "a.md", dotted]) == sha
        with pytest.raises(GitCommitError) as raised:
            landed_commit(repo, base, NEEDLE, [alias / "a.md", dotted, missing])

        assert str(raised.value) == f"commit {sha} holds only part of the transaction; it lacks: {missing}"
