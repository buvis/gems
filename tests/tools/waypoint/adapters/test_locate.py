from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from waypoint.adapters.gitrepo import PlanRef, locate

from tests.tools.waypoint.adapters.test_gitrepo import (
    add_worktree,
    git,
    make_checkout,
    make_folder,
    make_repository,
    make_stand_in,
    make_tree,
)

PLANS = Path("docs/dev/project-management/plans")


@pytest.fixture(autouse=True)
def no_git_configuration(monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


class TestLocate:
    @pytest.mark.parametrize(
        ("branch", "filename"), [("Feature/ABC", "next-Feature-ABC.md"), ("feature/one/two", "next-feature-one-two.md")]
    )
    def test_branch_slash_becomes_dash(self, tmp_path, branch, filename):
        root = make_repository(tmp_path / "new")
        git(root, "symbolic-ref", "HEAD", f"refs/heads/{branch}")

        ref = locate(make_folder(root / "src"))

        assert ref == PlanRef(root=root, branch=branch, git=True, file=root / PLANS / filename)
        with pytest.raises(AttributeError):
            ref.branch = "other"

    def test_detached_head_uses_next_md(self, tmp_path):
        root = make_checkout(tmp_path / "project", "trunk")
        assert locate(root) == PlanRef(root=root, branch="trunk", git=True, file=root / PLANS / "next-trunk.md")

        git(root, "checkout", "--detach")

        assert locate(root) == PlanRef(root=root, branch=None, git=True, file=root / PLANS / "next.md")

    def test_folder_outside_git_uses_project_tree_above(self, tmp_path):
        """outside git the plan belongs to the nearest folder with the project-management tree"""
        root = make_tree(tmp_path / "project")
        folder = make_folder(root / "src" / "deep")

        assert locate(folder) == PlanRef(root=root, branch=None, git=False, file=root / PLANS / "next.md")

    def test_worktree_uses_its_own_branch(self, tmp_path):
        """the plan of a folder is the file of its checkout and branch"""
        root = make_checkout(tmp_path / "project", "trunk")
        linked = add_worktree(root, tmp_path / "linked", "feature/read")
        plans = make_folder(linked / PLANS)
        (plans / "next.md").touch()
        expected = PlanRef(root=linked, branch="feature/read", git=True, file=plans / "next-feature-read.md")
        assert locate(linked) == expected

        (plans / "next-feature-read-more.md").touch()
        expected.file.touch()

        assert locate(plans) == expected
        assert locate(root) == PlanRef(root=root, branch="trunk", git=True, file=root / PLANS / "next-trunk.md")

    @pytest.mark.parametrize("name", ["src", "src-missing"])
    def test_file_or_missing_folder_raises_and_names_the_path(self, tmp_path, name):
        root = make_checkout(tmp_path / "project", "feature/read")
        plans = make_folder(root / PLANS)
        (plans / "next.md").write_bytes(b"1. Fallback\n")
        (plans / "next-feature-read.md").write_bytes(b"1. Branch\n2. More\n")
        (root / "src").touch()
        folder = root / name

        with pytest.raises(ValueError) as error:
            locate(folder)

        assert str(folder) in str(error.value)

    def test_folder_outside_a_project_gives_nothing(self, tmp_path):
        make_folder(tmp_path / "docs/dev/project-management-old/plans")

        assert locate(make_folder(tmp_path / "src" / "deep")) is None

    def test_branch_failure_names_the_root(self, tmp_path, monkeypatch):
        root = make_folder(tmp_path / "checkout")
        commands = make_stand_in(tmp_path / "commands", 'if [ "$1" = rev-parse ]; then pwd -P; exit 0; fi', "exit 1")
        monkeypatch.setenv("PATH", str(commands))

        with pytest.raises(ValueError) as error:
            locate(root)

        assert str(root) in str(error.value)

    def test_git_branch_query_has_a_timeout_and_disables_optional_locks(self, tmp_path, monkeypatch):
        root = make_checkout(tmp_path / "checkout", "release")
        other = make_checkout(tmp_path / "other", "other-branch")
        run = subprocess.run
        queries = []

        def record_query(command, **kwargs):
            if command[1] == "branch":
                queries.append((command[1:], kwargs["timeout"], kwargs["env"]["GIT_OPTIONAL_LOCKS"]))
            return run(command, **kwargs)

        monkeypatch.setenv("GIT_OPTIONAL_LOCKS", "1")
        monkeypatch.setenv("GIT_DIR", str(other / ".git"))
        monkeypatch.setenv("GIT_WORK_TREE", str(other))
        monkeypatch.setattr(subprocess, "run", record_query)

        assert locate(root).branch == "release"
        assert queries == [(["branch", "--show-current"], 5, "0")]
