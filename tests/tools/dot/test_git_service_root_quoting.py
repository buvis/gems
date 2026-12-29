from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from buvis.pybase.adapters.shell.shell import ShellAdapter
from dot.git.service import DotGitService

pytestmark = [
    pytest.mark.skipif(shutil.which("git") is None, reason="needs git"),
    pytest.mark.skipif(sys.platform == "win32", reason="the alias runs through a POSIX shell"),
]


@pytest.fixture(autouse=True)
def isolated_git_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def _make_bare_repository(root: Path) -> None:
    root.mkdir()
    subprocess.run(["git", "init", "--quiet", "--bare", str(root / ".buvis")], check=True, cwd=root)


class TestDotfilesRootQuoting:
    def test_root_with_shell_metacharacters_runs_no_extra_command(self, tmp_path: Path) -> None:
        root = tmp_path / "dr2;touch pwned_root"
        _make_bare_repository(root)

        DotGitService(shell=ShellAdapter(suppress_logging=True), dotfiles_root=str(root))

        assert sorted(p.name for p in root.iterdir()) == [".buvis"]
        assert not (tmp_path / "pwned_root").exists()

    def test_root_with_a_space_reaches_the_repository(self, tmp_path: Path) -> None:
        root = tmp_path / "my dots"
        _make_bare_repository(root)

        DotGitService(shell=ShellAdapter(suppress_logging=True), dotfiles_root=str(root))

        hooks_path = subprocess.run(
            ["git", f"--git-dir={root}/.buvis", "config", "core.hooksPath"],
            check=False,
            capture_output=True,
            text=True,
        ).stdout.strip()
        assert hooks_path == f"{root}/.config/buvis/hooks"

    def test_unpushed_check_falls_back_through_the_quoted_alias_at_a_spaced_root(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        for who in ("AUTHOR", "COMMITTER"):
            monkeypatch.setenv(f"GIT_{who}_NAME", "t")
            monkeypatch.setenv(f"GIT_{who}_EMAIL", "t@example.test")
        root = tmp_path / "my dots"
        _make_bare_repository(root)
        git = ["git", f"--git-dir={root}/.buvis"]
        tree = subprocess.run([*git, "mktree"], input="", check=True, capture_output=True, text=True).stdout.strip()
        commit = subprocess.run(
            [*git, "commit-tree", tree, "-m", "x"], check=True, capture_output=True, text=True
        ).stdout.strip()
        for ref in ("refs/heads/master", "refs/remotes/origin/master"):
            subprocess.run([*git, "update-ref", ref, commit], check=True)
        subprocess.run([*git, "symbolic-ref", "HEAD", "refs/heads/master"], check=True)
        service = DotGitService(shell=ShellAdapter(suppress_logging=True), dotfiles_root=str(root))

        # No upstream is set, so `@{u}` fails and the `origin/<branch>` fallback decides.
        assert service.has_unpushed_commits() is False

    @pytest.mark.parametrize("name", ["x$EVIL", "y${EVIL}"])
    def test_root_holding_a_dollar_name_is_used_literally(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
    ) -> None:
        monkeypatch.setenv("EVIL", "a';touch pwned_env;'")
        root = tmp_path / name
        _make_bare_repository(root)
        bare_root = tmp_path / f"no-repo-{name}"
        bare_root.mkdir()

        service = DotGitService(shell=ShellAdapter(suppress_logging=True), dotfiles_root=str(root))
        hooks_path = service.hooks_path()
        # Without a repository there is no setup, but a later `cfg` call still runs.
        DotGitService(shell=ShellAdapter(suppress_logging=True), dotfiles_root=str(bare_root)).fetch()

        assert hooks_path == root / ".config/buvis/hooks"
        assert list(root.iterdir()) == [root / ".buvis"]
        assert list(bare_root.iterdir()) == []

    def test_root_without_a_repository_runs_no_setup_command(self, tmp_path: Path) -> None:
        root = tmp_path / "dr2;touch pwned_root"
        root.mkdir()
        shell = MagicMock()
        shell.exe.return_value = ("", "")

        DotGitService(shell=shell, dotfiles_root=str(root))

        shell.alias.assert_called_once()
        shell.exe.assert_not_called()
