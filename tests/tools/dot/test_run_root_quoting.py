from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from buvis.pybase.adapters.shell.shell import ShellAdapter
from dot.commands.run.run import CommandRun

pytestmark = [
    pytest.mark.skipif(shutil.which("git") is None, reason="needs git"),
    pytest.mark.skipif(sys.platform == "win32", reason="the alias runs through a POSIX shell"),
]


@pytest.fixture(autouse=True)
def isolated_git_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


class TestRunRootQuoting:
    def test_run_reaches_the_repository_at_a_spaced_root(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        root = tmp_path / "my dots"
        root.mkdir()
        subprocess.run(["git", "init", "--quiet", "--bare", str(root / ".buvis")], check=True, cwd=root)
        monkeypatch.setenv("DOTFILES_ROOT", str(root))

        result = CommandRun(shell=ShellAdapter(suppress_logging=True), args=("rev-parse", "--git-dir")).execute()

        assert result.success, result.error
        assert str(root / ".buvis") in result.output

    def test_run_at_a_metacharacter_root_runs_no_extra_command(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        root = tmp_path / "dr4;touch pwned_run"
        root.mkdir()
        monkeypatch.setenv("DOTFILES_ROOT", str(root))
        before = sorted(p.name for p in tmp_path.iterdir())

        CommandRun(shell=ShellAdapter(suppress_logging=True), args=("status",)).execute()

        assert sorted(p.name for p in tmp_path.iterdir()) == before
        # The shell runs with the root as cwd, so a smuggled command writes there.
        assert list(root.iterdir()) == []
        assert not (tmp_path / "pwned_run").exists()
        assert not (tmp_path / "status").exists()
