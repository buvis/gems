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


def test_root_with_shell_metacharacters_runs_no_extra_command(tmp_path: Path) -> None:
    root = tmp_path / "dr2;touch pwned_root"
    _make_bare_repository(root)

    DotGitService(shell=ShellAdapter(suppress_logging=True), dotfiles_root=str(root))

    assert sorted(p.name for p in root.iterdir()) == [".buvis"]
    assert not (tmp_path / "pwned_root").exists()


def test_root_with_a_space_reaches_the_repository(tmp_path: Path) -> None:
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


def test_root_without_a_repository_runs_no_setup_command(tmp_path: Path) -> None:
    root = tmp_path / "dr2;touch pwned_root"
    root.mkdir()
    shell = MagicMock()
    shell.exe.return_value = ("", "")

    DotGitService(shell=shell, dotfiles_root=str(root))

    shell.alias.assert_called_once()
    shell.exe.assert_not_called()
