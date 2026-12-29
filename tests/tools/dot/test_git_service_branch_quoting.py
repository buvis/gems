from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from buvis.pybase.adapters.shell.shell import ShellAdapter
from dot.git.service import DotGitService

pytestmark = [
    pytest.mark.skipif(shutil.which("git") is None, reason="needs git"),
    pytest.mark.skipif(sys.platform == "win32", reason="the alias runs through a POSIX shell"),
]

# Git refuses a space in a ref name, so ${IFS} stands in for it: unquoted, the shell runs `touch pwned_branch...HEAD`.
BRANCH = "a;touch${IFS}pwned_branch"


@pytest.fixture(autouse=True)
def isolated_git_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def _make_bare_repository(root: Path) -> None:
    root.mkdir()
    subprocess.run(["git", "init", "--quiet", "--bare", str(root / ".buvis")], check=True, cwd=root)


class TestBranchQuoting:
    def test_branch_with_shell_characters_runs_no_extra_command(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        for who in ("AUTHOR", "COMMITTER"):
            monkeypatch.setenv(f"GIT_{who}_NAME", "t")
            monkeypatch.setenv(f"GIT_{who}_EMAIL", "t@example.test")
        root = tmp_path / "dots"
        _make_bare_repository(root)
        git = ["git", f"--git-dir={root}/.buvis"]
        tree = subprocess.run([*git, "mktree"], input="", check=True, capture_output=True, text=True).stdout.strip()
        commit = subprocess.run(
            [*git, "commit-tree", tree, "-m", "x"], check=True, capture_output=True, text=True
        ).stdout.strip()
        subprocess.run([*git, "update-ref", f"refs/heads/{BRANCH}", commit], check=True)
        subprocess.run([*git, "symbolic-ref", "HEAD", f"refs/heads/{BRANCH}"], check=True)
        service = DotGitService(shell=ShellAdapter(suppress_logging=True), dotfiles_root=str(root))

        # No upstream and no origin ref: the `origin/<branch>` fallback runs and fails harmlessly.
        info = service.branch_info()

        assert info.name == BRANCH
        assert sorted(p.name for p in root.iterdir()) == [".buvis"]
        assert list(root.glob("pwned_branch*")) == []
        assert list(Path.cwd().glob("pwned_branch*")) == []
