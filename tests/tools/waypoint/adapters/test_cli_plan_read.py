from __future__ import annotations

import json
from hashlib import sha256
from importlib.resources import files

import pytest
from click.testing import CliRunner
from waypoint.adapters.cli import cli

from tests.tools.waypoint.adapters.test_gitrepo import make_checkout

FAULTS = [
    'line 1: write ">>> 1. text", not "1. >>> text" (">>>" goes before the marker)',
    'line 2: remove the ">>>" behind "2. " (there it is text, not the pointer)',
]
MISPLACED = b"1. >>> One\n2. >>> Two\n"


@pytest.fixture
def plan(tmp_path, monkeypatch):
    root = make_checkout(tmp_path / "[red]checkout", "feature/x")
    path = root / "docs/dev/project-management/plans/next-feature-x.md"
    path.parent.mkdir(parents=True)
    path.with_name("next-feature-xx.md").write_bytes(b"1. Other branch\n")
    monkeypatch.chdir(tmp_path)
    return path


def run(runner, *args, status=0, error=""):
    result = runner.invoke(cli, args)
    assert result.exit_code == status, result.output
    assert result.stderr_bytes == error.encode()
    return result.stdout_bytes


class TestText:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            (
                "1. [x] Done\n>>> 2. Read café\n   Detail one\n   Detail two\n3. More\n",
                "Read café\n\nDetail one\nDetail two",
            ),
            ("1. [x] Done\n2. Start\n3. More\n", "Start"),
        ],
    )
    def test_show_prints_current_step_and_details(self, runner, plan, monkeypatch, text, expected):
        plan.write_bytes(text.encode())
        monkeypatch.chdir(plan.parent)

        assert run(runner, "show") == f"{expected}\nfile: {plan}\n".encode()
        assert run(runner, "check") == b""

    @pytest.mark.parametrize("data", [b"", b"1. [x] Done\n"])
    def test_no_open_step_is_valid(self, runner, plan, data):
        plan.write_bytes(data)
        folder = str(plan.parent)

        assert run(runner, "show", "--folder", folder) == f"no open step\nfile: {plan}\n".encode()
        assert run(runner, "check", "--folder", folder) == b""

    @pytest.mark.parametrize(("data", "faults"), [(b"1. >>> One\n", FAULTS[:1]), (MISPLACED, FAULTS)])
    def test_check_exits_1_with_reference_sentences(self, runner, plan, data, faults):
        plan.write_bytes(data)
        folder = str(plan.parent)

        assert run(runner, "check", "--folder", folder, status=1) == ("\n".join(faults) + "\n").encode()
        expected = f">>> One\nfile: {plan}\n" + "".join(f"fault: {fault}\n" for fault in faults)
        assert run(runner, "show", "--folder", folder) == expected.encode()

    @pytest.mark.parametrize("command", ["show", "check"])
    def test_missing_plan_answers_as_the_reference(self, runner, plan, command):
        missing = f"plan: no plan at {plan} (do not create one unasked)\n"
        outside = "plan: not inside a project checkout\n"

        assert run(runner, command, "--folder", str(plan.parent), status=1, error=missing) == b""
        assert run(runner, command, status=1, error=outside) == b""
        assert not plan.exists()

    @pytest.mark.parametrize("args", [("show",), ("check",), ("view", "--json")])
    @pytest.mark.parametrize("name", ["src", "src-missing"])
    def test_invalid_folder_rejects_both_branch_and_fallback_plans(self, runner, plan, args, name):
        plan.write_bytes(b"1. Branch\n2. More\n")
        plan.with_name("next.md").write_bytes(b"1. Fallback\n")
        checkout = plan.parents[4]
        (checkout / "src").touch()
        folder = checkout / name

        error = f"plan: not a directory: {folder}\n"
        assert run(runner, *args, "--folder", str(folder), status=1, error=error) == b""

    @pytest.mark.parametrize("args", [("show",), ("check",), ("view", "--json")])
    def test_invalid_utf8_names_the_file_and_leaves_it_unchanged(self, runner, plan, args):
        data = b"1. Read the plan\n2. Broken \xff\n"
        plan.write_bytes(data)

        error = f"Plan is not valid UTF-8: {plan}\n"
        assert run(runner, *args, "--folder", str(plan.parent), status=1, error=error) == b""
        assert plan.read_bytes() == data

    def test_spec_prints_the_rules(self, runner, plan):
        expected = files("waypoint").joinpath("spec", "worktree-plan.md").read_bytes()
        assert run(runner, "spec") == expected


class TestAsciiTerminal:
    def test_spec_keeps_utf8_bytes(self):
        expected = files("waypoint").joinpath("spec", "worktree-plan.md").read_bytes()
        assert run(CliRunner(charset="ascii", catch_exceptions=False), "spec") == expected

    def test_show_keeps_utf8_bytes(self, plan):
        plan.write_bytes("1. Read café\n".encode())
        runner = CliRunner(charset="ascii", catch_exceptions=False)

        assert run(runner, "show", "--folder", str(plan.parent)) == f"Read café\nfile: {plan}\n".encode()

    def test_missing_plan_error_keeps_the_utf8_path(self, tmp_path):
        checkout = make_checkout(tmp_path / "東京", "feature/x")
        path = checkout / "docs/dev/project-management/plans/next-feature-x.md"
        expected = f"plan: no plan at {path} (do not create one unasked)\n"
        runner = CliRunner(charset="ascii", catch_exceptions=False)

        assert run(runner, "check", "--folder", str(checkout), status=1, error=expected) == b""


class TestView:
    def test_view_json_has_sum_and_steps(self, runner, plan):
        data = (
            "1. [x] Done\r\n>>> 2. Read café\r\n   Detail one\r\n   Detail two\r\n"
            "3. Wait (waiting for Bob)\n   Wait check: ask: Read it."
        ).encode()
        plan.write_bytes(data)

        checkout = plan.parents[4]
        output = run(runner, "view", "--json", "--folder", str(checkout))
        value = json.loads(output)

        assert output == (json.dumps(value, separators=(",", ":"), ensure_ascii=output.isascii()) + "\n").encode()
        assert value["file"] == str(plan)
        assert value["exists"] is True
        assert value["sum"] == sha256(data).hexdigest()
        assert value["current"] == 1
        assert value["faults"] == []
        assert value["fixable"] is False
        assert [(row["line"], row["text"], row["here"], row["details"]) for row in value["steps"]] == [
            (0, "Done\r", False, ""),
            (1, "Read café\r", True, "Detail one\r\nDetail two\r"),
            (4, "Wait (waiting for Bob)", False, "Wait check: ask: Read it."),
        ]
        [wait] = value["waits"]
        assert (wait["line"], wait["who"], wait["ask"]) == (4, "Bob", "Read it.")
        assert plan.read_bytes() == data

    def test_view_indents_faults_and_keeps_the_file_unchanged(self, runner, plan, monkeypatch):
        plan.write_bytes(MISPLACED)
        monkeypatch.chdir(plan.parent)

        output = run(runner, "view")
        compact = run(runner, "view", "--json")
        value = json.loads(output)

        assert output == (json.dumps(value, indent=2, ensure_ascii=output.isascii()) + "\n").encode()
        assert compact == (json.dumps(value, separators=(",", ":"), ensure_ascii=compact.isascii()) + "\n").encode()
        assert value["exists"] is True
        assert [row["text"] for row in value["steps"] if row.get("step")] == [">>> One", ">>> Two"]
        assert value["sum"] == sha256(MISPLACED).hexdigest()
        assert value["current"] == 0
        assert value["faults"] == FAULTS
        assert value["fixable"] is True
        assert value["waits"] == []
        assert plan.read_bytes() == MISPLACED

    def test_view_reports_an_empty_file_as_present(self, runner, plan):
        plan.write_bytes(b"")

        value = json.loads(run(runner, "view", "--json", "--folder", str(plan.parent)))

        assert value["exists"] is True
        assert value["sum"] == sha256(b"").hexdigest()
        assert value["current"] is None

    @pytest.mark.parametrize("outside", [False, True])
    def test_view_reports_absence_without_creating_a_plan(self, runner, plan, outside):
        args = [] if outside else ["--folder", str(plan.parent)]
        value = json.loads(run(runner, "view", "--json", *args))

        assert value["file"] == (None if outside else str(plan))
        assert value["exists"] is False
        assert value["sum"] is None
        assert value["current"] is None
        assert value["steps"] == value["faults"] == value["waits"] == []
        assert value["fixable"] is False
        assert not plan.exists()
