from __future__ import annotations

from hashlib import sha256
from pathlib import Path

import pytest
from buvis.pybase.result import CommandResult
from waypoint.adapters.gitrepo import PlanRef
from waypoint.adapters.planfile import PlanChanged, read_plan, write_plan
from waypoint.adapters.sandbox import Route
from waypoint.commands.plan.edit import (
    Checks,
    CommandAdd,
    CommandDone,
    CommandFix,
    CommandPoint,
    CommandWait,
    CommandWaits,
)
from waypoint.domain.plan import Verdict
from waypoint.params.plan import EditParams

PLAN = "1. [x] One\n>>> 2. [ ] Two\n3. [ ] Three\n"


@pytest.fixture
def plan(tmp_path):
    path = tmp_path / "docs/dev/project-management/plans/next-feature-x.md"
    path.parent.mkdir(parents=True)
    path.write_text(PLAN, encoding="utf-8")
    return PlanRef(root=tmp_path, branch="feature/x", git=True, file=path)


def edit(command, plan, *args, sum=None, owner=lambda _: None, writer=write_plan, locate=None):
    params = EditParams(plan.root, args, sum)
    return command(params, locate or (lambda _: plan), read_plan, writer, owner).execute()


class TestEditCommands:
    def test_label_of_two_steps_changes_nothing(self, plan):
        text = "# A\n1. [ ] One\n# B\n1. [ ] Other\n"
        plan.file.write_text(text, encoding="utf-8")

        result = edit(CommandDone, plan, "1")

        assert result.success is False
        assert result.error == "plan: 1 names 2 steps, nothing changed. Use a line:\n  L2  1. One\n  L4  1. Other"
        assert plan.file.read_text(encoding="utf-8") == text

    def test_done_moves_the_pointer(self, plan):
        result = edit(CommandDone, plan)

        assert result == CommandResult(success=True, output="3. Three\n")
        assert plan.file.read_text(encoding="utf-8") == "1. [x] One\n2. [x] Two\n>>> 3. [ ] Three\n"

    def test_add_before_moves_later_labels(self, plan):
        result = edit(CommandAdd, plan, "Inserted", "--before", "3")

        assert result.output.startswith('new labels (correct each "step N" reference): 3. is 4.\n')
        assert plan.file.read_text(encoding="utf-8") == "1. [x] One\n>>> 2. [ ] Two\n3. [ ] Inserted\n4. [ ] Three\n"

    def test_point_names_a_line(self, plan):
        assert edit(CommandPoint, plan, "L3").success is True
        assert plan.file.read_text(encoding="utf-8") == "1. [x] One\n2. [ ] Two\n>>> 3. [ ] Three\n"

    def test_fix_orders_labels_and_reports_them(self, plan):
        plan.file.write_text("1. [x] One\n3b. [ ] Two\n", encoding="utf-8")

        result = edit(CommandFix, plan)

        assert result.output.startswith('new labels (correct each "step N" reference): 3b. is 2.\n')

    def test_wait_end_removes_wait_and_check_line(self, plan):
        assert edit(CommandWait, plan, "3", "the user", "--check", "true").success is True
        assert edit(CommandWait, plan, "3", "--end").success is True
        assert plan.file.read_text(encoding="utf-8") == PLAN

    def test_wait_ask_writes_the_instructions(self, plan):
        assert edit(CommandWait, plan, "3", "the user", "--ask", "Look at it").success is True
        assert plan.file.read_text(encoding="utf-8").endswith(
            "3. [ ] Three (waiting for the user)\n   Wait check: ask: Look at it\n"
        )

    @pytest.mark.parametrize("check", ["false", "ask:", "/bin/false"])
    def test_wait_check_false_is_refused(self, plan, check):
        result = edit(CommandWait, plan, "3", "the user", "--check", check)

        assert result.success is False
        assert "gives the person no instructions" in result.error
        assert plan.file.read_text(encoding="utf-8") == PLAN

    def test_given_old_sum_is_refused(self, plan):
        old = sha256(b"older").hexdigest()
        calls = []

        result = edit(CommandDone, plan, sum=old, writer=lambda *a: calls.append(a))

        assert result == CommandResult(success=False, error="the plan changed")
        assert calls == []

    def test_the_write_gets_the_sum_that_was_read(self, plan):
        calls = []

        def writer(path, text, base):
            calls.append((path, base))
            return write_plan(path, text, base)

        edit(CommandDone, plan, writer=writer)

        assert calls == [(plan.file, sha256(PLAN.encode()).hexdigest())]

    def test_a_write_that_loses_the_race_is_the_plan_changed(self, plan):
        def writer(*_):
            raise PlanChanged

        assert edit(CommandDone, plan, writer=writer) == CommandResult(success=False, error="the plan changed")

    def test_never_creates_a_plan(self, plan):
        plan.file.unlink()
        calls = []

        for command, args in ((CommandAdd, ("Step",)), (CommandDone, ()), (CommandFix, ())):
            result = edit(command, plan, *args, writer=lambda *a: calls.append(a))
            assert result.error == f"plan: no plan at {plan.file} (do not create one unasked)"

        assert calls == []
        assert not plan.file.exists()

    def test_outside_a_project_is_an_error(self, plan):
        result = edit(CommandDone, plan, locate=lambda _: None)

        assert result.error == "plan: not inside a project checkout"

    def test_a_runner_group_refuses_the_write(self, plan):
        result = edit(CommandDone, plan, owner=lambda root: "panels")

        assert result.error == "plan: the runner owns parallel group panels. Check plan-run.mjs status before editing."
        assert plan.file.read_text(encoding="utf-8") == PLAN

    def test_nothing_changed_is_an_error(self, plan):
        assert edit(CommandPoint, plan, "2").error == "plan: nothing changed"

    def test_a_file_that_is_not_utf8_is_refused(self, plan):
        plan.file.write_bytes(b"1. \xff\n")

        assert "not valid UTF-8" in edit(CommandDone, plan).error


class TestWaits:
    PLAN = "1. [ ] One (waiting for a)\n   Wait check: `true`\n"

    def waits(self, plan, route, run, launcher=Path("/h/bin/run-agent")):
        checks = Checks(route, launcher, run)
        return CommandWaits(EditParams(plan.root), lambda _: plan, read_plan, checks).execute()

    def test_waits_runs_each_check_with_the_root_and_never_writes(self, plan):
        plan.file.write_text(self.PLAN, encoding="utf-8")
        calls = []

        def run(root, command):
            calls.append((root, command))
            return Verdict(over=True, text="the wait is over")

        result = self.waits(plan, Route("direct"), run)

        assert calls == [(plan.root, "true")]
        assert result == CommandResult(
            success=True, output="1. One\n  waits for: a\n  check: true\n  result: the wait is over\n"
        )
        assert plan.file.read_text(encoding="utf-8") == self.PLAN

    def test_waits_says_which_launcher_a_shell_outside_the_sandbox_uses(self, plan):
        plan.file.write_text(self.PLAN, encoding="utf-8")
        launcher = Path("/h/bin/run-agent")

        result = self.waits(plan, Route("through", launcher), lambda *_: Verdict(over=False, text="x"))

        assert result.error == f"plan: this shell is outside the agent sandbox: each check runs through {launcher}"

    def test_waits_starts_nothing_without_a_launcher(self, plan):
        plan.file.write_text(self.PLAN, encoding="utf-8")

        def run(*_):
            raise AssertionError("started")

        result = self.waits(plan, Route("none"), run)

        assert (
            "result: not run (this shell is outside the agent sandbox, and the sandbox launcher /h/bin/run-agent is not here"
            in result.output
        )

    def test_waits_starts_nothing_for_a_check_of_a_person(self, plan):
        plan.file.write_text("1. [ ] One (waiting for a)\n   Wait check: ask: Look\n", encoding="utf-8")

        def run(*_):
            raise AssertionError("started")

        assert "result: ends by hand" in self.waits(plan, Route("direct"), run).output
