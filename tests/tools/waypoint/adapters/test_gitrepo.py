from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from waypoint.adapters.gitrepo import Root, describe, project_root
from waypoint.domain.inbox import project_id

IDENTITY = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]


@pytest.fixture(autouse=True)
def no_git_configuration(monkeypatch):
    """Keep the Git configuration of the person away from the code under test."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def git(folder, *arguments):
    """Run real Git in the folder, also when the test points GIT_DIR to another repository."""
    environment = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    environment |= {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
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


def make_checkout(folder, branch):
    """Make a repository with one commit on the branch."""
    repository = make_repository(folder)
    git(repository, "symbolic-ref", "HEAD", f"refs/heads/{branch}")
    git(repository, "commit", "--allow-empty", "-m", "first")
    return repository


def make_bare(folder, source):
    git(source, "clone", "--bare", str(source), str(folder))
    return folder.resolve()


def add_worktree(repository, folder, branch):
    git(repository, "worktree", "add", "-b", branch, str(folder))
    return folder.resolve()


def facts(project):
    return (project.name, project.repository, project.branch)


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


class TestDescribeRepository:
    @pytest.mark.parametrize(
        ("name", "branch"),
        [
            ("one", "trunk"),
            ("two", "feature/first"),
            ("site.git", "heads/odd"),
            ("line\nfeed", "x"),
            ("end\n", "y"),
            pytest.param("MixedCase", "Feature/ABC-one", id="mixed case"),
            pytest.param("p\u0159\u00edklad", "feature/stra\u00dfe", id="not ascii"),
        ],
    )
    def test_main_checkout_names_itself_and_its_branch(self, tmp_path, name, branch):
        repository = make_checkout(tmp_path / name, branch)
        below = make_folder(repository / "src" / "deep")

        # The file system can store another Unicode form of the name.
        assert facts(describe(repository)) == (repository.name, repository.name, branch)
        assert facts(describe(below)) == ("deep", "deep", None)

    @pytest.mark.parametrize(
        "name",
        ["main", "store.git", "line\nfeed", "end\n", "MixedCase", pytest.param("p\u0159\u00edklad", id="not ascii")],
    )
    def test_worktree_names_its_main_repository(self, tmp_path, name):
        main = make_checkout(tmp_path / name, "trunk")
        first = add_worktree(main, tmp_path / "first", "feature/first")
        second = add_worktree(main, tmp_path / "elsewhere" / "Second", "Second-Branch")
        inside = add_worktree(main, main / "trees" / "inside", "inside-branch")

        assert facts(describe(first)) == ("first", main.name, "feature/first")
        assert facts(describe(second)) == ("Second", main.name, "Second-Branch")
        assert facts(describe(inside)) == ("inside", main.name, "inside-branch")
        assert facts(describe(main)) == (main.name, main.name, "trunk")

    @pytest.mark.parametrize(
        ("bare", "repository"),
        [
            pytest.param("store", "store", id="no suffix"),
            pytest.param("digit.git", "digit", id="suffix"),
            pytest.param("MixedCase.git", "MixedCase", id="mixed case"),
            pytest.param("a.git.d", "a.git.d", id="suffix inside"),
            pytest.param("legit", "legit", id="end like the suffix"),
            pytest.param("end\n", "end\n", id="line feed at the end"),
            pytest.param("hub/.git", "hub", id="only the suffix"),
        ],
    )
    def test_worktree_of_a_bare_repository_names_it_without_the_suffix(self, tmp_path, bare, repository):
        source = make_checkout(tmp_path / "source", "trunk")
        make_folder((tmp_path / bare).parent)
        store = make_bare(tmp_path / bare, source)
        linked = add_worktree(store, tmp_path / "linked", "other")

        assert facts(describe(linked)) == ("linked", repository, "other")

    def test_submodule_names_its_folder_and_not_its_git_folder(self, tmp_path):
        source = make_checkout(tmp_path / "source", "trunk")
        outer = make_checkout(tmp_path / "outer", "outer-branch")
        for name, folder in (("engine", "parts/motor"), ("wheel", "tyre")):
            git(outer, "-c", "protocol.file.allow=always", "submodule", "add", "--name", name, str(source), folder)

        assert facts(describe(outer / "parts" / "motor")) == ("motor", "motor", "trunk")
        assert facts(describe(outer / "tyre")) == ("tyre", "tyre", "trunk")
        assert facts(describe(outer)) == ("outer", "outer", "outer-branch")

    def test_checkout_with_a_separate_git_folder_names_itself(self, tmp_path):
        folder = make_folder(tmp_path / "checkout")
        git(folder, "init", "--separate-git-dir", str(tmp_path / "meta.git"))
        git(folder, "symbolic-ref", "HEAD", "refs/heads/trunk")
        git(folder, "commit", "--allow-empty", "-m", "first")
        linked = add_worktree(folder, tmp_path / "linked", "other")

        assert facts(describe(folder)) == ("checkout", "checkout", "trunk")
        assert facts(describe(linked)) == ("linked", "meta", "other")

    def test_link_to_a_repository_keeps_the_name_of_the_link(self, tmp_path):
        repository = make_checkout(tmp_path / "repository", "trunk")
        link = tmp_path / "link"
        link.symlink_to(repository)

        assert facts(describe(link)) == ("link", "repository", "trunk")
        assert describe(link).id != describe(repository).id


class TestDescribeBranch:
    @pytest.mark.parametrize("branch", ["trunk", "feature/first"])
    def test_repository_without_a_commit_has_a_branch(self, tmp_path, branch):
        repository = make_repository(tmp_path / "new")
        git(repository, "symbolic-ref", "HEAD", f"refs/heads/{branch}")

        assert facts(describe(repository)) == ("new", "new", branch)

    def test_detached_head_has_no_branch(self, tmp_path):
        main = make_checkout(tmp_path / "main", "trunk")
        linked = add_worktree(main, tmp_path / "linked", "other")
        git(linked, "checkout", "--detach")

        assert facts(describe(linked)) == ("linked", "main", None)
        assert facts(describe(main)) == ("main", "main", "trunk")

    def test_each_call_sees_the_present_branch(self, tmp_path):
        repository = make_checkout(tmp_path / "repository", "trunk")
        assert describe(repository).branch == "trunk"

        git(repository, "checkout", "-b", "next")
        assert describe(repository).branch == "next"

        git(repository, "checkout", "--detach")
        assert describe(repository).branch is None

    @pytest.mark.parametrize("branch", ["release", "release/one"])
    def test_tag_with_the_name_of_the_branch_does_not_change_the_branch(self, tmp_path, branch):
        repository = make_checkout(tmp_path / "repository", branch)
        git(repository, "tag", branch)

        assert describe(repository).branch == branch


class TestDescribeOutsideGit:
    @pytest.mark.parametrize("name", ["one", "two.git", "line\nfeed", "MixedCase"])
    def test_folder_without_git_is_its_own_repository_without_a_branch(self, tmp_path, name):
        folder = make_folder(tmp_path / name)

        assert facts(describe(folder)) == (name, name, None)

    def test_folder_outside_the_work_tree_is_its_own_repository_without_a_branch(self, tmp_path):
        repository = make_checkout(tmp_path / "repository", "trunk")
        bare = make_bare(tmp_path / "bare.git", repository)

        assert facts(describe(bare)) == ("bare.git", "bare.git", None)
        assert facts(describe(repository / ".git")) == (".git", ".git", None)

    @pytest.mark.parametrize("name", ["left", "\nleft"])
    def test_folder_left_from_a_worktree_does_not_get_the_repository_around_it(self, tmp_path, name):
        main = make_checkout(tmp_path / "main", "trunk")
        nested = add_worktree(main, main / name, "other")
        assert facts(describe(nested)) == (name, "main", "other")

        (nested / ".git").unlink()

        assert facts(describe(nested)) == (name, name, None)

    def test_gone_folder_keeps_its_group(self, tmp_path):
        main = make_checkout(tmp_path / "main", "trunk")
        linked = add_worktree(main, tmp_path / "linked", "other")
        before = [describe(main), describe(linked)]
        shutil.rmtree(linked)
        shutil.rmtree(main)

        after = [describe(main), describe(linked)]

        assert [facts(project) for project in after] == [("main", "main", None), ("linked", "linked", None)]
        assert [project.id for project in after] == [project.id for project in before]

    def test_root_of_the_file_system_has_its_path_as_name(self, tmp_path, monkeypatch):
        monkeypatch.setenv("PATH", str(make_folder(tmp_path / "empty")))

        assert facts(describe(Path("/"))) == ("/", "/", None)

    def test_id_is_the_project_id_of_the_path(self, tmp_path):
        main = make_checkout(tmp_path / "main", "trunk")
        linked = add_worktree(main, tmp_path / "linked", "other")
        folders = [main, linked, make_folder(tmp_path / "one"), make_folder(tmp_path / "deep" / "one")]

        ids = [describe(folder).id for folder in folders]

        assert ids == [project_id(folder) for folder in folders]
        assert len(set(ids)) == 4


class TestDescribeGitCall:
    def make_recorder(self, tmp_path, monkeypatch, *lines):
        """Put a Git in PATH that records its arguments, its folder and its environment, then runs the lines."""
        record = tmp_path / "record.txt"
        state = '"$*" "$(pwd -P)" "${GIT_OPTIONAL_LOCKS-none}" "${GIT_DIR-none}" "${GIT_WORK_TREE-none}"'
        commands = make_stand_in(
            tmp_path / "commands", f'printf "%s|%s|%s|%s|%s\\n" {state} >> {shlex.quote(str(record))}', *lines
        )
        monkeypatch.setenv("PATH", str(commands))
        return record

    def test_git_dir_of_another_repository_does_not_change_the_answer(self, tmp_path, monkeypatch):
        other = make_checkout(tmp_path / "other", "other-branch")
        repository = make_checkout(tmp_path / "repository", "trunk")
        outside = make_folder(tmp_path / "outside")
        monkeypatch.setenv("GIT_DIR", str(other / ".git"))
        monkeypatch.setenv("GIT_WORK_TREE", str(other))

        assert facts(describe(repository)) == ("repository", "repository", "trunk")
        assert facts(describe(outside)) == ("outside", "outside", None)

    def test_describe_changes_no_file_and_no_environment_and_prints_nothing(self, tmp_path, monkeypatch, capfd):
        def state():
            files = {path: path.read_bytes() if path.is_file() else None for path in tmp_path.rglob("*")}
            return files, dict(os.environ), Path.cwd()

        repository = make_checkout(tmp_path / "repository", "trunk")
        linked = add_worktree(repository, tmp_path / "linked", "other")
        plain = make_folder(tmp_path / "plain")
        monkeypatch.chdir(make_folder(tmp_path / "elsewhere"))
        monkeypatch.setenv("GIT_DIR", str(repository / ".git"))
        monkeypatch.setenv("GIT_WORK_TREE", str(repository))
        monkeypatch.delenv("GIT_OPTIONAL_LOCKS", raising=False)
        before = state()
        capfd.readouterr()

        for folder, branch in ((repository, "trunk"), (linked, "other"), (plain, None)):
            assert describe(folder).branch == branch
            assert state() == before
            assert capfd.readouterr() == ("", "")

    @pytest.mark.parametrize("common", ["../main/.git", "{parent}/main/.git"])
    @pytest.mark.parametrize(("status", "branch"), [(0, "trunk"), (1, None)])
    def test_asks_git_twice_in_the_folder_when_the_git_folder_is_in_the_checkout(
        self, tmp_path, monkeypatch, common, status, branch
    ):
        folder = make_folder(tmp_path / "linked")
        answer = shlex.quote(common.format(parent=folder.parent))
        record = self.make_recorder(
            tmp_path,
            monkeypatch,
            f'if [ "$1" = rev-parse ]; then printf "true\\n\\n%s\\n" {answer}; exit 0; fi',
            f'printf "refs/heads/trunk\\n"; exit {status}',
        )
        monkeypatch.setenv("GIT_OPTIONAL_LOCKS", "1")
        monkeypatch.setenv("GIT_DIR", str(tmp_path / "other" / ".git"))
        monkeypatch.setenv("GIT_WORK_TREE", str(tmp_path / "other"))

        assert facts(describe(folder)) == ("linked", "main", branch)
        assert record.read_text().splitlines() == [
            f"rev-parse --is-inside-work-tree --show-cdup --git-common-dir|{folder}|0|none|none",
            f"symbolic-ref --quiet HEAD|{folder}|0|none|none",
        ]

    @pytest.mark.parametrize(
        "line",
        [
            pytest.param('printf "true\\n\\n/other/.git\\n"; exit 1', id="fails"),
            pytest.param("exit 0", id="empty"),
            pytest.param('printf "true\\n\\n"', id="no common folder"),
            pytest.param('printf "true\\n../\\n/other/.git\\n"', id="below the top level"),
            pytest.param('printf "false\\n\\n/other/.git\\n"', id="outside the work tree"),
            pytest.param('printf "truer\\n\\n/other/.git\\n"', id="starts like true"),
        ],
    )
    def test_first_answer_without_a_work_tree_ends_the_questions(self, tmp_path, monkeypatch, line):
        folder = make_folder(tmp_path / "folder")
        record = self.make_recorder(tmp_path, monkeypatch, line)

        assert facts(describe(folder)) == ("folder", "folder", None)
        assert len(record.read_text().splitlines()) == 1

    def test_missing_git_is_the_case_outside_git(self, tmp_path, monkeypatch):
        repository = make_checkout(tmp_path / "repository", "trunk")
        linked = add_worktree(repository, tmp_path / "linked", "other")
        monkeypatch.setenv("PATH", str(make_folder(tmp_path / "empty")))

        assert facts(describe(linked)) == ("linked", "linked", None)

    def test_git_without_execute_permission_gives_no_repository_and_no_branch(self, tmp_path, monkeypatch):
        repository = make_checkout(tmp_path / "repository", "trunk")
        linked = add_worktree(repository, tmp_path / "linked", "other")
        commands = make_stand_in(tmp_path / "commands")
        (commands / "git").chmod(0o644)
        monkeypatch.setenv("PATH", str(commands))

        assert facts(describe(linked)) == ("linked", "linked", None)

    def test_closed_folder_gives_no_repository_and_no_branch(self, tmp_path):
        repository = make_checkout(tmp_path / "repository", "trunk")
        linked = add_worktree(repository, tmp_path / "linked", "other")
        linked.chmod(0o000)
        try:
            project = describe(linked)
        finally:
            linked.chmod(0o700)

        assert facts(project) == ("linked", "linked", None)

    def test_git_that_is_too_slow_is_the_case_outside_git(self, tmp_path, monkeypatch):
        folder = make_folder(tmp_path / "folder")
        record = self.make_recorder(tmp_path, monkeypatch, 'printf "true\\n\\n/other/.git\\n"', "exec /bin/sleep 30")
        start = time.monotonic()

        project = describe(folder)

        assert 4 < time.monotonic() - start < 15
        assert facts(project) == ("folder", "folder", None)
        assert len(record.read_text().splitlines()) == 1

    def test_git_that_is_too_slow_for_the_branch_keeps_the_repository(self, tmp_path, monkeypatch):
        folder = make_folder(tmp_path / "linked")
        self.make_recorder(
            tmp_path,
            monkeypatch,
            'if [ "$1" = rev-parse ]; then printf "true\\n\\n../main/.git\\n"; exit 0; fi',
            'printf "refs/heads/trunk\\n"',
            "exec /bin/sleep 30",
        )
        start = time.monotonic()

        project = describe(folder)

        assert 4 < time.monotonic() - start < 15
        assert facts(project) == ("linked", "main", None)
