from __future__ import annotations

import os
import subprocess

import pytest
from waypoint.adapters.gitrepo import commit_plan, freshness, locate

from tests.tools.waypoint.adapters.test_gitrepo import git, make_checkout, make_folder

MESSAGE = "docs(plan): update worktree plan"


@pytest.fixture(autouse=True)
def git_identity(monkeypatch):
    """Keep the Git configuration of the person away, and give commits an author."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for who in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{who}_NAME", "t")
        monkeypatch.setenv(f"GIT_{who}_EMAIL", "t@example.invalid")


@pytest.fixture
def plan(tmp_path):
    root = make_checkout(tmp_path / "checkout", "feature/x")
    reference = locate(root)
    reference.file.parent.mkdir(parents=True)
    return reference


def run(plan, *arguments):
    result = subprocess.run(["git", *arguments], cwd=plan.root, capture_output=True, text=True, check=True)
    return result.stdout


def commit_file(plan, name, text, message):
    (plan.root / name).parent.mkdir(parents=True, exist_ok=True)
    (plan.root / name).write_text(text, encoding="utf-8")
    git(plan.root, "add", "--", name)
    git(plan.root, "commit", "-m", message)


class TestFreshness:
    def test_counts_commits_since_plan_changed(self, plan):
        relative = str(plan.file.relative_to(plan.root))
        commit_file(plan, relative, "1. One\n", "plan")
        head_of_plan = run(plan, "rev-parse", "HEAD").strip()
        commit_file(plan, "a.txt", "a", "a")
        commit_file(plan, "b.txt", "b", "b")

        value = freshness(plan)

        assert value == {
            "behind": 2,
            "dirty": False,
            "head": run(plan, "rev-parse", "HEAD").strip(),
            "stale": True,
        }
        assert value["head"] != head_of_plan

    def test_dirty_plan_is_not_stale(self, plan):
        relative = str(plan.file.relative_to(plan.root))
        commit_file(plan, relative, "1. One\n", "plan")
        commit_file(plan, "a.txt", "a", "a")
        plan.file.write_text("1. One\n2. Two\n", encoding="utf-8")

        value = freshness(plan)

        assert (value["behind"], value["dirty"], value["stale"]) == (1, True, False)

    def test_plan_without_a_commit_is_behind_nothing(self, plan):
        value = freshness(plan)

        assert (value["behind"], value["dirty"], value["stale"]) == (0, False, False)

    def test_new_plan_file_is_dirty(self, plan):
        plan.file.write_text("1. One\n", encoding="utf-8")

        assert freshness(plan)["dirty"] is True

    def test_outside_git_gives_null(self, tmp_path):
        make_folder(tmp_path / "tree" / "docs" / "dev" / "project-management")
        reference = locate(tmp_path / "tree")

        assert reference.git is False
        assert freshness(reference) is None

    def test_takes_no_git_lock_and_changes_nothing(self, plan):
        relative = str(plan.file.relative_to(plan.root))
        commit_file(plan, relative, "1. One\n", "plan")
        before = run(plan, "status", "--porcelain=v2", "--branch")
        index = (plan.root / ".git" / "index").stat().st_mtime_ns

        freshness(plan)

        assert (plan.root / ".git" / "index").stat().st_mtime_ns == index
        assert run(plan, "status", "--porcelain=v2", "--branch") == before

    def test_refuses_to_say_when_git_cannot_count(self, plan, monkeypatch):
        relative = str(plan.file.relative_to(plan.root))
        commit_file(plan, relative, "1. One\n", "plan")
        monkeypatch.setattr("waypoint.adapters.gitrepo._run", lambda *a, **k: None)

        assert freshness(plan) is None or freshness(plan)["head"] is None

    def test_stale_follows_commits_and_an_open_edit(self, plan):
        """a plan is stale when commits came after its last change, and not while it has an open edit"""
        plan.file.write_text(">>> 1. a\n", encoding="utf-8")
        assert freshness(plan)["stale"] is False, "a plan that was never committed is new, not stale"
        git(plan.root, "add", "-A")
        git(plan.root, "commit", "-m", "plan")
        value = freshness(plan)
        assert (value["behind"], value["dirty"], value["stale"]) == (0, False, False)
        commit_file(plan, "code.txt", "2\n", "work")
        value = freshness(plan)
        assert (value["behind"], value["dirty"], value["stale"]) == (1, False, True)
        assert value["head"] == run(plan, "rev-parse", "HEAD").strip()
        plan.file.write_text("1. a DONE 2026-12-12.\n", encoding="utf-8")
        value = freshness(plan)
        assert (value["behind"], value["dirty"], value["stale"]) == (1, True, False)


class TestCommitPlan:
    def test_commit_holds_only_the_plan_file(self, plan):
        """Save commits the plan file alone: what an agent has staged stays staged"""
        plan.file.write_text("1. One\n", encoding="utf-8")
        (plan.root / "other.txt").write_text("other", encoding="utf-8")

        assert commit_plan(plan) is True

        assert run(plan, "log", "-1", "--format=%s").strip() == MESSAGE
        assert run(plan, "show", "--name-only", "--format=").split() == [str(plan.file.relative_to(plan.root))]
        assert run(plan, "status", "--porcelain").strip() == "?? other.txt"

    def test_staged_file_of_agent_stays_staged(self, plan):
        (plan.root / "agent.txt").write_text("staged", encoding="utf-8")
        git(plan.root, "add", "agent.txt")
        plan.file.write_text("1. One\n", encoding="utf-8")

        commit_plan(plan)

        assert run(plan, "diff", "--cached", "--name-only").split() == ["agent.txt"]
        assert run(plan, "show", "--name-only", "--format=").split() == [str(plan.file.relative_to(plan.root))]

    def test_nothing_is_committed_when_the_plan_has_no_change(self, plan):
        """leaving an edit that changed nothing writes nothing and commits nothing"""
        plan.file.write_text("1. One\n", encoding="utf-8")
        commit_plan(plan)
        before = run(plan, "rev-parse", "HEAD")

        assert commit_plan(plan) is False
        assert run(plan, "rev-parse", "HEAD") == before

    def test_refuses_commit_after_branch_switch(self, plan):
        """a plan is not committed to another branch: the write lands, and the missing commit is reported"""
        plan.file.write_text("1. One\n", encoding="utf-8")
        git(plan.root, "checkout", "-q", "-b", "feature/other")
        before = run(plan, "rev-parse", "HEAD")

        with pytest.raises(RuntimeError, match="the checkout is on another branch now, so the plan is not committed"):
            commit_plan(plan)

        assert run(plan, "rev-parse", "HEAD") == before

    def test_no_commit_on_detached_head(self, plan, monkeypatch):
        """on a detached HEAD the plan is written and not committed: a file committed there leaves the tree at the \
next switch"""
        git(plan.root, "checkout", "-q", "--detach")
        detached = locate(plan.root)
        detached.file.parent.mkdir(parents=True, exist_ok=True)
        detached.file.write_text("1. One\n", encoding="utf-8")
        calls = []
        monkeypatch.setattr("waypoint.adapters.gitrepo._run", lambda *a, **k: calls.append(a))
        before = run(plan, "rev-parse", "HEAD")

        assert detached.branch is None
        assert commit_plan(detached) is False
        assert calls == []
        assert run(plan, "rev-parse", "HEAD") == before

    def test_commit_runs_no_hook(self, plan):
        hooks = plan.root / ".git" / "hooks"
        marker = plan.root / "hook-ran"
        for name in ("pre-commit", "commit-msg", "prepare-commit-msg", "post-commit", "post-index-change"):
            hook = hooks / name
            hook.write_text(f"#!/bin/sh\ntouch '{marker}'\n", encoding="utf-8")
            hook.chmod(0o755)
        plan.file.write_text("1. One\n", encoding="utf-8")

        assert commit_plan(plan) is True

        assert not marker.exists()

    def test_commit_goes_to_this_checkout_when_a_hook_sets_git_dir(self, plan, tmp_path, monkeypatch):
        other = make_checkout(tmp_path / "other", "feature/x")
        monkeypatch.setenv("GIT_DIR", str(other / ".git"))
        monkeypatch.setenv("GIT_INDEX_FILE", str(other / ".git" / "index"))
        plan.file.write_text("1. One\n", encoding="utf-8")

        assert commit_plan(plan) is True

        monkeypatch.delenv("GIT_DIR")
        monkeypatch.delenv("GIT_INDEX_FILE")
        assert run(plan, "log", "-1", "--format=%s").strip() == MESSAGE
        assert (
            subprocess.run(
                ["git", "log", "-1", "--format=%s"], cwd=other, capture_output=True, text=True, check=True
            ).stdout.strip()
            == "first"
        )

    def test_failed_commit_reports_what_git_said(self, plan):
        plan.file.write_text("1. One\n", encoding="utf-8")
        (plan.root / ".git" / "index.lock").write_text("", encoding="utf-8")

        with pytest.raises(RuntimeError, match="index.lock"):
            commit_plan(plan)
