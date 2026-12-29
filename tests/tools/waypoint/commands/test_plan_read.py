from __future__ import annotations

from dataclasses import FrozenInstanceError
from hashlib import sha256
from importlib.resources import files

import pytest
from buvis.pybase.result import CommandResult
from waypoint.adapters.gitrepo import PlanRef
from waypoint.adapters.planfile import read_plan
from waypoint.commands.plan import CommandCheck, CommandShow, CommandSpec, CommandView
from waypoint.domain.plan.shape import outline, waits
from waypoint.params.plan import PlanParams

# Output from plan.mjs in a temporary checkout on feature/x.
CLEAN = "1. [x] Read café notes\n2. Read café\n   Detail one\n   Detail two\n3. Finish\n"
POINTER = "1. First\n>>> 2. Read café\n   Detail one\n   Detail two\n"
NESTED = "1. Parent\n   >>> - Child\n       More\n2. Finish\n"
MISSING_CHECK = "1. Wait (waiting for CI)\n"
CHECK_FAULT = (
    'line 1: a step that waits needs the line "Wait check: <command>" in its details '
    '(exit 0: the wait is over), or "Wait check: ask: <instructions>" when only a person can check it'
)
FAULTY = "1. >>> One\n2. >>> Two\n"
FAULTS = [
    'line 1: write ">>> 1. text", not "1. >>> text" (">>>" goes before the marker)',
    'line 2: remove the ">>>" behind "2. " (there it is text, not the pointer)',
]


@pytest.fixture
def plan(tmp_path):
    path = tmp_path / "docs/dev/project-management/plans/next-feature-x.md"
    path.parent.mkdir(parents=True)
    return PlanRef(root=tmp_path, branch="feature/x", git=True, file=path)


def execute(command, plan):
    folder = plan.root / "docs"
    extra = (lambda _: None,) if command is CommandView else ()
    return command(PlanParams(folder), {folder: plan}.__getitem__, read_plan, *extra).execute()


def view(plan):
    result = execute(CommandView, plan)
    assert result.success is True
    assert result.error is None
    return result.metadata["value"]


class TestShowAndCheck:
    @pytest.mark.parametrize(
        ("text", "content"),
        [
            (CLEAN, "Read café\n\nDetail one\nDetail two"),
            (POINTER, "Read café\n\nDetail one\nDetail two"),
            (NESTED, "Child\n\nMore"),
            ("1. [x] Finished\n", "no open step"),
            ("", "no open step"),
        ],
    )
    def test_show_gives_current_step_and_details(self, plan, text, content):
        plan.file.write_bytes(text.encode())
        assert execute(CommandShow, plan) == CommandResult(success=True, output=f"{content}\nfile: {plan.file}\n")
        assert plan.file.read_bytes() == text.encode()

    def test_show_succeeds_and_lists_each_fault_after_the_file(self, plan):
        plan.file.write_bytes(FAULTY.encode())
        output = f">>> One\nfile: {plan.file}\nfault: {FAULTS[0]}\nfault: {FAULTS[1]}\n"
        assert execute(CommandShow, plan) == CommandResult(success=True, output=output)

    @pytest.mark.parametrize(
        ("text", "output"), [(FAULTY, f"{FAULTS[0]}\n{FAULTS[1]}\n"), (MISSING_CHECK, f"{CHECK_FAULT}\n")]
    )
    def test_check_fails_with_reference_sentences(self, plan, text, output):
        plan.file.write_bytes(text.encode())
        assert execute(CommandCheck, plan) == CommandResult(success=False, output=output)

    @pytest.mark.parametrize("text", [CLEAN, NESTED, "1. [x] Finished\n", ""])
    def test_check_is_silent_on_success(self, plan, text):
        plan.file.write_bytes(text.encode())
        result = execute(CommandCheck, plan)
        assert result.success is True
        assert result.error is None
        assert not result.output

    @pytest.mark.parametrize("command", [CommandShow, CommandCheck])
    def test_reports_missing_plan_and_outside_checkout_separately(self, command, plan):
        plan.file.with_name("next-feature-xy.md").write_bytes(CLEAN.encode())
        error = f"plan: no plan at {plan.file} (do not create one unasked)"
        assert execute(command, plan) == CommandResult(success=False, error=error)
        assert not plan.file.exists()
        outside = command(PlanParams(plan.root), lambda _: None, read_plan).execute()
        assert outside == CommandResult(success=False, error="plan: not inside a project checkout")


class TestView:
    @pytest.mark.parametrize(
        ("text", "current", "checkout"),
        [
            (CLEAN.replace("\n", "\r\n"), 1, "branch"),
            (NESTED, 0, "branch"),
            ("1. [x] Finished\n", None, "branch"),
            ("", None, "branch"),
            ("1. [x] Start\n2. [x] Build\n3. Review\n", 2, "detached"),
            (POINTER, 1, "tree"),
        ],
    )
    def test_view_has_sum_and_steps(self, plan, text, current, checkout):
        if checkout != "branch":
            plan = PlanRef(root=plan.root, branch=None, git=checkout == "detached", file=plan.file.with_name("next.md"))
        data = text.encode()
        plan.file.write_bytes(data)
        assert view(plan) == {
            "file": str(plan.file),
            "exists": True,
            "sum": sha256(data).hexdigest(),
            "steps": [row.to_json() for row in outline(text)],
            "current": current,
            "faults": [],
            "fixable": False,
            "waits": [],
            "freshness": None,
        }

    @pytest.mark.parametrize(
        ("text", "faults", "fixable"),
        [
            (FAULTY, FAULTS, True),
            (
                "1. Start\n2. >>> text\n",
                ['line 2: write ">>> 2. text", not "2. >>> text" (">>>" goes before the marker)'],
                True,
            ),
            ("1. Review (waiting for CI)\n", [CHECK_FAULT], False),
            (
                MISSING_CHECK + "2. Review (waiting for Pat)\n",
                [CHECK_FAULT, CHECK_FAULT.replace("line 1:", "line 2:")],
                False,
            ),
        ],
    )
    def test_view_says_fixable_for_a_fault_that_repair_removes(self, plan, text, faults, fixable):
        plan.file.write_bytes(text.encode())
        value = view(plan)
        assert value["faults"] == faults
        assert value["fixable"] is fixable
        assert plan.file.read_bytes() == text.encode()

    def test_view_lists_waits_without_running_them(self, plan):
        marker = plan.root / "ran"
        text = (
            f"1. Build (waiting for CI)\n   Wait check: `touch '{marker}'`\n"
            ">>> 2. Review (waiting for Pat)\n   Wait check: ask: Read the report.\n"
        )
        plan.file.write_bytes(text.encode())
        value = view(plan)
        assert value["current"] == 1
        assert value["sum"] == sha256(text.encode()).hexdigest()
        assert value["waits"] == [wait.to_json() for wait in waits(text)]
        assert not marker.exists()

    @pytest.mark.parametrize("outside", [False, True])
    def test_view_of_missing_plan_says_exists_false(self, plan, outside):
        projects = {} if outside else {plan.root: plan}
        result = CommandView(PlanParams(plan.root), projects.get, read_plan, lambda _: None).execute()
        assert result.success is True
        assert result.metadata["value"] == {
            "file": None if outside else str(plan.file),
            "exists": False,
            "sum": None,
            "steps": [],
            "current": None,
            "faults": [],
            "fixable": False,
            "waits": [],
            "freshness": None,
        }
        assert not plan.file.exists()


class TestReadErrors:
    @pytest.mark.parametrize("command", [CommandShow, CommandCheck, CommandView])
    def test_lookup_error_is_a_failure(self, command, plan):
        def refuse_lookup(folder):
            raise ValueError(f"cannot determine branch at {folder}")

        extra = (lambda _: None,) if command is CommandView else ()
        result = command(PlanParams(plan.root), refuse_lookup, read_plan, *extra).execute()
        assert result == CommandResult(success=False, error=f"cannot determine branch at {plan.root}")

    @pytest.mark.parametrize("command", [CommandShow, CommandCheck, CommandView])
    @pytest.mark.parametrize("error", [OSError("cannot read"), ValueError("invalid encoding")])
    def test_unreadable_plan_is_a_failure(self, command, plan, error):
        def refuse_read(path):
            assert path == plan.file
            raise error

        extra = (lambda _: None,) if command is CommandView else ()
        result = command(PlanParams(plan.root), lambda _: plan, refuse_read, *extra).execute()
        assert result == CommandResult(success=False, error=str(error))

    def test_params_refuse_a_change_of_folder(self, tmp_path):
        with pytest.raises(FrozenInstanceError):
            PlanParams(tmp_path).folder = tmp_path / "other"


class TestSpec:
    def test_spec_gives_the_rules(self):
        rules = files("waypoint").joinpath("spec", "worktree-plan.md").read_bytes()
        assert CommandSpec().execute() == CommandResult(success=True, output=rules.decode("utf-8"))

    def test_reports_unreadable_rules(self, mocker):
        rules = files("waypoint").joinpath("spec", "worktree-plan.md")
        mocker.patch.object(type(rules), "read_bytes", side_effect=OSError("cannot read rules"))
        assert CommandSpec().execute() == CommandResult(success=False, error="cannot read rules")
