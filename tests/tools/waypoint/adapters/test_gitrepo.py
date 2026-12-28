from __future__ import annotations

import os
import shlex
import subprocess
from pathlib import Path

import pytest
from waypoint.adapters.gitrepo import Root, project_root

IDENTITY = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]


def git(folder, *arguments):
    """Run real Git in the folder, also when the test points GIT_DIR to another repository."""
    environment = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    subprocess.run(["git", *IDENTITY, *arguments], cwd=folder, env=environment, check=True, capture_output=True)


def make_folder(folder):
    folder.mkdir(parents=True, exist_ok=True)
    return folder.resolve()


def make_repository(folder):
    make_folder(folder)
    git(folder, "init")
    return folder.resolve()


def make_tree(folder):
    make_folder(folder / "docs" / "dev" / "project-management")
    return folder.resolve()


def make_stand_in(folder, *lines):
    """Put an executable script with the name git in the folder. It can use only the builtins of /bin/sh."""
    make_folder(folder)
    script = folder / "git"
    script.write_text("\n".join(["#!/bin/sh", *lines, ""]))
    script.chmod(0o755)
    return folder.resolve()


class TestRoot:
    def test_roots_with_another_path_or_another_kind_are_not_equal(self, tmp_path):
        root = Root(path=tmp_path, kind="tree")

        assert root == Root(path=tmp_path, kind="tree")
        assert root != Root(path=tmp_path / "other", kind="tree")
        assert root != Root(path=tmp_path, kind="git")
        assert root != Root(path=tmp_path, kind="folder")


class TestInsideGit:
    def test_gives_worktree_root(self, tmp_path):
        main = make_repository(tmp_path / "main")
        git(main, "commit", "--allow-empty", "-m", "first")
        git(main, "worktree", "add", "-b", "other", str(tmp_path / "linked"))
        linked = (tmp_path / "linked").resolve()
        deep = make_folder(linked / "src" / "deep")

        root = project_root(linked)

        assert isinstance(root.path, Path)
        assert (root.path, root.kind) == (linked, "git")
        assert project_root(deep) == Root(path=linked, kind="git")
        assert project_root(main) == Root(path=main, kind="git")

    @pytest.mark.parametrize("name", ["one", "two"])
    @pytest.mark.parametrize("below", [".", "src", "src/deep", "a/b/c/d/e/f/g/h"])
    def test_gives_the_top_level_for_each_folder_of_a_repository(self, tmp_path, name, below):
        repository = make_repository(tmp_path / name)
        folder = make_folder(repository / below)

        assert project_root(folder) == Root(path=repository, kind="git")

    def test_git_wins_over_a_nearer_project_tree(self, tmp_path):
        repository = make_repository(tmp_path / "repository")
        nearer = make_tree(repository / "package")
        folder = make_folder(nearer / "src")

        assert project_root(nearer) == Root(path=repository, kind="git")
        assert project_root(folder) == Root(path=repository, kind="git")

    def test_nearest_repository_wins_over_the_one_around_it(self, tmp_path):
        outer = make_repository(tmp_path / "outer")
        inner = make_repository(outer / "inner")

        assert project_root(make_folder(inner / "src")) == Root(path=inner, kind="git")
        assert project_root(make_folder(outer / "inner-two")) == Root(path=outer, kind="git")

    @pytest.mark.parametrize(
        "name",
        [
            pytest.param("space at the end ", id="space at the end"),
            pytest.param("line\nfeed", id="line feed inside"),
            pytest.param("line feed at the end\n", id="line feed at the end"),
            pytest.param("p\u0159\u00edklad", id="not ascii"),
        ],
    )
    def test_gives_the_exact_path_of_a_repository_with_an_unusual_name(self, tmp_path, name):
        repository = make_repository(tmp_path / name)
        folder = make_folder(repository / "src")

        assert project_root(folder) == Root(path=repository, kind="git")

    def test_repository_without_a_work_tree_is_outside_git(self, tmp_path):
        project = make_tree(tmp_path / "project")
        in_tree = make_folder(project / "bare")
        alone = make_folder(tmp_path / "bare")
        git(in_tree, "init", "--bare")
        git(alone, "init", "--bare")

        assert project_root(in_tree) == Root(path=project, kind="tree")
        assert project_root(alone) == Root(path=alone, kind="folder")

    def test_empty_folder_with_the_name_of_the_git_folder_is_no_repository(self, tmp_path):
        project = make_tree(tmp_path / "project")
        in_tree = make_folder(project / "package")
        repository = make_repository(tmp_path / "repository")
        in_repository = make_folder(repository / "package")
        for folder in (in_tree, in_repository):
            make_folder(folder / ".git")

        assert project_root(in_tree) == Root(path=project, kind="tree")
        assert project_root(in_repository) == Root(path=repository, kind="git")

    def test_git_folder_of_a_repository_is_outside_its_work_tree(self, tmp_path):
        repository = make_repository(tmp_path / "repository")

        assert project_root(repository / ".git") == Root(path=repository / ".git", kind="folder")


class TestEnvironment:
    def test_git_dir_and_git_work_tree_of_another_repository_do_not_change_the_answer(self, tmp_path, monkeypatch):
        other = make_repository(tmp_path / "other")
        repository = make_repository(tmp_path / "repository")
        inside = make_folder(repository / "src")
        outside = make_folder(tmp_path / "outside")
        monkeypatch.setenv("GIT_DIR", str(other / ".git"))
        monkeypatch.setenv("GIT_WORK_TREE", str(other))

        assert project_root(inside) == Root(path=repository, kind="git")
        assert project_root(outside) == Root(path=outside, kind="folder")

    def test_keeps_the_environment_of_the_caller(self, tmp_path, monkeypatch):
        other = make_repository(tmp_path / "other")
        repository = make_repository(tmp_path / "repository")
        monkeypatch.setenv("GIT_DIR", str(other / ".git"))
        monkeypatch.setenv("GIT_WORK_TREE", str(other))
        monkeypatch.delenv("GIT_OPTIONAL_LOCKS", raising=False)
        before = dict(os.environ)

        assert project_root(repository) == Root(path=repository, kind="git")
        assert dict(os.environ) == before

    def test_missing_git_is_the_case_outside_git(self, tmp_path, monkeypatch):
        project = make_tree(tmp_path / "project")
        in_tree = make_repository(project / "repository")
        alone = make_repository(tmp_path / "alone")
        assert project_root(in_tree) == Root(path=in_tree, kind="git")
        assert project_root(alone) == Root(path=alone, kind="git")

        monkeypatch.setenv("PATH", str(make_folder(tmp_path / "empty")))

        assert project_root(in_tree) == Root(path=project, kind="tree")
        assert project_root(alone) == Root(path=alone, kind="folder")

    def test_git_without_execute_permission_is_the_case_outside_git(self, tmp_path, monkeypatch):
        project = make_tree(tmp_path / "project")
        in_tree = make_repository(project / "repository")
        alone = make_repository(tmp_path / "alone")
        commands = make_stand_in(tmp_path / "commands")
        (commands / "git").chmod(0o644)

        monkeypatch.setenv("PATH", str(commands))

        assert project_root(in_tree) == Root(path=project, kind="tree")
        assert project_root(alone) == Root(path=alone, kind="folder")

    def test_changes_no_file_and_no_working_folder_and_prints_nothing(self, tmp_path, monkeypatch, capfd):
        repository = make_repository(tmp_path / "repository")
        project = make_tree(tmp_path / "project")
        plain = make_folder(tmp_path / "plain")
        monkeypatch.chdir(make_folder(tmp_path / "elsewhere"))
        working_folder = Path.cwd()
        files = sorted(tmp_path.rglob("*"))
        capfd.readouterr()

        for folder, kind in ((repository, "git"), (project, "tree"), (plain, "folder")):
            assert project_root(folder) == Root(path=folder, kind=kind)
            assert Path.cwd() == working_folder
            assert sorted(tmp_path.rglob("*")) == files
            assert capfd.readouterr() == ("", "")

    def test_each_call_sees_the_present_state_of_the_folder(self, tmp_path):
        folder = make_folder(tmp_path / "project")
        assert project_root(folder) == Root(path=folder, kind="folder")

        make_tree(folder)
        assert project_root(folder) == Root(path=folder, kind="tree")

        make_repository(folder)
        assert project_root(folder) == Root(path=folder, kind="git")


class TestGitCall:
    def test_asks_git_for_the_top_level_in_the_real_folder(self, tmp_path, monkeypatch):
        folder = make_folder(tmp_path / "folder")
        answer = make_folder(tmp_path / "answer")
        link = tmp_path / "link"
        link.symlink_to(folder)
        record = tmp_path / "record.txt"
        commands = make_stand_in(
            tmp_path / "commands",
            f"record={shlex.quote(str(record))}",
            'printf "%s\\n" "$@" "$(pwd -P)" > "$record"',
            'printf "%s\\n" "${GIT_OPTIONAL_LOCKS-none}" "${GIT_DIR-none}" "${GIT_WORK_TREE-none}" >> "$record"',
            f'printf "%s\\n" {shlex.quote(str(answer))}',
        )
        monkeypatch.setenv("PATH", str(commands))
        monkeypatch.setenv("GIT_OPTIONAL_LOCKS", "1")
        monkeypatch.setenv("GIT_DIR", str(tmp_path / "other" / ".git"))
        monkeypatch.setenv("GIT_WORK_TREE", str(tmp_path / "other"))

        assert project_root(link) == Root(path=answer, kind="git")
        assert record.read_text().splitlines() == [
            "rev-parse",
            "--show-toplevel",
            str(folder),
            "0",
            "none",
            "none",
        ]

    def test_empty_answer_of_git_is_the_case_outside_git(self, tmp_path, monkeypatch):
        project = make_tree(tmp_path / "project")
        in_tree = make_folder(project / "src")
        alone = make_folder(tmp_path / "alone")
        monkeypatch.setenv("PATH", str(make_stand_in(tmp_path / "commands", "exit 0")))

        assert project_root(in_tree) == Root(path=project, kind="tree")
        assert project_root(alone) == Root(path=alone, kind="folder")

    def test_answer_of_a_git_that_fails_is_the_case_outside_git(self, tmp_path, monkeypatch):
        project = make_tree(tmp_path / "project")
        in_tree = make_folder(project / "src")
        alone = make_folder(tmp_path / "alone")
        answer = shlex.quote(str(make_folder(tmp_path / "answer")))
        commands = make_stand_in(tmp_path / "commands", f'printf "%s\\n" {answer}', "exit 1")
        monkeypatch.setenv("PATH", str(commands))

        assert project_root(in_tree) == Root(path=project, kind="tree")
        assert project_root(alone) == Root(path=alone, kind="folder")


class TestOutsideGit:
    @pytest.mark.parametrize("name", ["one", "two"])
    @pytest.mark.parametrize("below", [".", "src", "src/deep", "a/b/c/d/e/f/g/h", "docs/dev/project-management"])
    def test_gives_folder_with_project_tree_above_outside_git(self, tmp_path, name, below):
        project = make_tree(tmp_path / name)
        folder = make_folder(project / below)

        root = project_root(folder)

        assert isinstance(root.path, Path)
        assert (root.path, root.kind) == (project, "tree")

    def test_two_folders_below_one_tree_give_one_root(self, tmp_path):
        project = make_tree(tmp_path / "project")
        neighbour = make_tree(tmp_path / "project-two")
        first = make_folder(project / "first")
        second = make_folder(project / "second" / "deep")

        assert project_root(first) == project_root(second) == Root(path=project, kind="tree")
        assert project_root(make_folder(neighbour / "first")) == Root(path=neighbour, kind="tree")

    def test_nearest_tree_wins_over_the_one_above_it(self, tmp_path):
        outer = make_tree(tmp_path / "outer")
        inner = make_tree(outer / "inner")

        assert project_root(make_folder(inner / "src")) == Root(path=inner, kind="tree")
        assert project_root(make_folder(outer / "src")) == Root(path=outer, kind="tree")

    def test_file_with_the_name_of_the_project_tree_is_no_tree(self, tmp_path):
        outer = make_tree(tmp_path / "outer")
        in_tree = make_folder(outer / "inner")
        alone = make_folder(tmp_path / "alone")
        for folder in (in_tree, alone):
            make_folder(folder / "docs" / "dev")
            (folder / "docs" / "dev" / "project-management").write_text("a file")

        assert project_root(in_tree) == Root(path=outer, kind="tree")
        assert project_root(alone) == Root(path=alone, kind="folder")

    @pytest.mark.parametrize("near_miss", ["docs/dev", "docs/dev/project-management-old", "docs/project-management"])
    def test_folder_with_a_similar_name_is_no_tree(self, tmp_path, near_miss):
        project = make_folder(tmp_path / "project")
        make_folder(project / near_miss)
        folder = make_folder(project / "src")

        assert project_root(folder) == Root(path=folder, kind="folder")

    def test_folder_without_search_permission_is_no_tree(self, tmp_path):
        outer = make_tree(tmp_path / "outer")
        inner = make_folder(outer / "inner")
        closed = make_folder(inner / "docs")
        closed.chmod(0o000)
        try:
            root = project_root(inner)
        finally:
            closed.chmod(0o700)

        assert root == Root(path=outer, kind="tree")

    @pytest.mark.parametrize("below", ["one", "two", "one/deep"])
    def test_gives_folder_itself_without_git_and_tree(self, tmp_path, below):
        folder = make_folder(tmp_path / "plain" / below)

        root = project_root(folder)

        assert isinstance(root.path, Path)
        assert (root.path, root.kind) == (folder, "folder")

    def test_closed_folder_gives_the_tree_above_or_itself(self, tmp_path):
        project = make_tree(tmp_path / "project")
        in_tree = make_folder(project / "closed")
        alone = make_folder(tmp_path / "closed")
        in_tree.chmod(0o000)
        alone.chmod(0o000)
        try:
            roots = [project_root(in_tree), project_root(alone)]
        finally:
            in_tree.chmod(0o700)
            alone.chmod(0o700)

        assert roots == [Root(path=project, kind="tree"), Root(path=alone, kind="folder")]

    def test_missing_folder_gives_the_tree_above_or_its_own_real_path(self, tmp_path):
        project = make_tree(tmp_path / "project")
        plain = make_folder(tmp_path / "plain")
        link = tmp_path / "link"
        link.symlink_to(plain)

        assert project_root(project / "missing" / "deep") == Root(path=project, kind="tree")
        assert project_root(link / "missing") == Root(path=plain / "missing", kind="folder")


class TestRealPath:
    def test_link_to_a_folder_of_a_repository_gives_the_real_top_level(self, tmp_path):
        repository = make_repository(tmp_path / "repository")
        link = tmp_path / "link"
        link.symlink_to(make_folder(repository / "src"))

        assert project_root(link) == Root(path=repository, kind="git")

    def test_link_to_a_folder_below_a_tree_gives_the_real_tree(self, tmp_path):
        project = make_tree(tmp_path / "project")
        link = tmp_path / "link"
        link.symlink_to(make_folder(project / "src"))

        assert project_root(link) == Root(path=project, kind="tree")

    def test_link_below_a_tree_to_a_folder_outside_gives_the_folder_outside(self, tmp_path):
        project = make_tree(tmp_path / "project")
        outside = make_folder(tmp_path / "outside")
        link = project / "link"
        link.symlink_to(outside)

        assert project_root(link) == Root(path=outside, kind="folder")

    def test_relative_folder_gives_a_real_path(self, tmp_path, monkeypatch):
        folder = make_folder(tmp_path / "plain" / "deep")
        monkeypatch.chdir(folder.parent)

        assert project_root(Path("deep")) == Root(path=folder, kind="folder")

    def test_relative_folder_in_a_repository_gives_the_top_level(self, tmp_path, monkeypatch):
        repository = make_repository(tmp_path / "repository")
        monkeypatch.chdir(make_folder(repository / "src"))

        assert project_root(Path(".")) == Root(path=repository, kind="git")

    def test_relative_folder_below_a_tree_gives_the_tree(self, tmp_path, monkeypatch):
        project = make_tree(tmp_path / "project")
        monkeypatch.chdir(make_folder(project / "src"))

        assert project_root(Path(".")) == Root(path=project, kind="tree")
