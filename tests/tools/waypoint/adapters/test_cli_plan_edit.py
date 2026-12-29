"""The plan commands, port of bin/plan.test.mjs of the Herdr home. Each docstring is the rule name of the reference.\
The plan commands, port of bin/plan.test.mjs of the Herdr home. Each docstring is the rule name of the reference."""

from __future__ import annotations

import datetime
import errno
import json
import os
import pty
import re
import subprocess
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner
from waypoint import dependencies
from waypoint.adapters.cli import cli
from waypoint.adapters.sandbox import Route, route

from tests.tools.waypoint.adapters.test_gitrepo import make_checkout

PLAN = "1. [x] One\n>>> 2. [ ] Two\n   detail of two\n3. [ ] Three\n"
TODAY = datetime.datetime.now(datetime.UTC).date().isoformat()
USAGE_WAIT = 'waypoint wait N "who or what" --check "command"'


class Checkout:
    """A throwaway Git checkout on feature/x, and the commands run in it."""

    def __init__(self, tmp_path, name, plan, monkeypatch):
        self.dir = make_checkout(tmp_path / name, "feature/x")
        self.file = self.dir / "docs/dev/project-management/plans/next-feature-x.md"
        if plan is not None:
            self.file.parent.mkdir(parents=True)
            self.file.write_text(plan, encoding="utf-8")
        self.runner = CliRunner()
        self.monkeypatch = monkeypatch

    def run(self, *args):
        self.monkeypatch.chdir(self.dir)
        return self.runner.invoke(cli, args)

    def read(self):
        return self.file.read_text(encoding="utf-8")


@pytest.fixture
def make(tmp_path, monkeypatch):
    count = []

    def build(plan=PLAN):
        count.append(1)
        return Checkout(tmp_path, f"checkout{len(count)}", plan, monkeypatch)

    return build


def use_route(monkeypatch, kind, launcher=None):
    """Say where the command runs, and which launcher the settings name."""
    monkeypatch.setattr(dependencies, "get_sandbox_route", lambda settings: Route(kind, launcher))
    return launcher


def make_launcher(tmp_path, name, *, present):
    """A stand-in for run-agent that notes each start in `started` beside it."""
    home = tmp_path / name
    launcher = home / "bin" / "run-agent"
    started = home / "started"
    if present:
        launcher.parent.mkdir(parents=True)
        launcher.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$PWD\" >> '{started}'\nexec \"$@\"\n", encoding="utf-8")
        launcher.chmod(0o755)

    def starts():
        return started.read_text(encoding="utf-8").split("\n")[:-1] if started.exists() else []

    return launcher, starts


class TestEdits:
    def test_even_after_stop_a_saved_parallel_group_owns_writes_but_leaves_the_plan_readable(self, make, tmp_path):
        """even after Stop a saved parallel group owns writes but leaves the plan readable"""
        c = make()
        state = (
            Path(os.environ["XDG_STATE_HOME"])
            / "herdr-plan-runner"
            / re.sub("[^A-Za-z0-9]+", "-", str(c.dir.resolve()))
        )
        state.mkdir(parents=True)
        (state / "state.json").write_text(
            json.dumps({"status": "stopped", "batch": {"name": "panels"}}), encoding="utf-8"
        )

        assert c.run("check").exit_code == 0
        done = c.run("done")
        assert done.exit_code == 1
        assert "parallel group panels" in done.stderr
        assert c.read() == PLAN

    def test_show_prints_the_current_step_with_its_details_and_the_plan_file(self, make):
        """show prints the current step with its details and the plan file"""
        result = make().run("show")

        assert result.exit_code == 0
        assert re.fullmatch(r"Two\n\ndetail of two\nfile: .*next-feature-x\.md\n", result.stdout)

    def test_done_ticks_the_current_step_and_moves_to_the_next_open_one(self, make):
        """done ticks the current step and moves >>> to the next open one"""
        c = make()
        result = c.run("done")

        assert result.exit_code == 0
        assert c.read() == "1. [x] One\n2. [x] Two\n   detail of two\n>>> 3. [ ] Three\n"
        assert result.stdout == "3. Three\n"

    def test_done_n_ticks_a_step_without_a_box_with_done_and_the_date(self, make):
        """done N ticks a step without a box with DONE and the date"""
        c = make("1. One\n2. Two\n")

        assert c.run("done", "1").exit_code == 0
        assert c.read() == f"1. One DONE {TODAY}.\n>>> 2. Two\n"

    def test_point_moves_the_pointer_to_a_step_and_nowhere_else(self, make):
        """point moves the pointer to a step, and nowhere else"""
        c = make()
        c.run("point", "3")

        assert c.read() == "1. [x] One\n2. [ ] Two\n   detail of two\n>>> 3. [ ] Three\n"

    def test_add_writes_the_next_step_with_the_next_number(self, make):
        """add writes the next step with the next number"""
        c = make()
        c.run("add", "Four")

        assert re.search(r"\n4\. \[ \] Four\n?$", c.read())

    def test_check_reports_a_pointer_behind_the_marker_and_fix_moves_it(self, make):
        """check reports a pointer behind the marker and fix moves it"""
        c = make("1. [ ] One\n2. >>> [ ] Two\n")
        result = c.run("check")

        assert result.exit_code == 1
        assert re.search(r'line 2: write ">>> 2\. text"', result.stdout)
        assert c.run("fix").exit_code == 0
        assert c.read() == "1. [ ] One\n>>> 2. [ ] Two\n"
        assert c.run("check").exit_code == 0

    def test_a_missing_plan_is_an_error_the_command_never_creates_one(self, make):
        """a missing plan is an error: the command never creates one"""
        c = make(None)
        result = c.run("show")

        assert result.exit_code == 1
        assert re.search(r"no plan at .*do not create one unasked", result.stderr)
        for command in (("done",), ("add", "Step"), ("fix",), ("wait", "1", "--end")):
            assert c.run(*command).exit_code == 1
        assert not c.file.exists()

    def test_an_unknown_step_or_command_fails(self, make):
        """an unknown step or command fails"""
        c = make()

        assert "no step 9" in c.run("done", "9").stderr
        assert c.run("nope").exit_code != 0


class TestLabels:
    def test_plan_mjs_inserts_by_label_says_which_labels_moved_and_fix_puts_odd_labels_in_order(self, make):
        """plan.mjs inserts by label, says which labels moved, and fix puts odd labels in order"""
        c = make("1. [x] Build\n2. [ ] Open the PR\n")

        assert c.run("add", "Review", "--before", "2").stdout == (
            'new labels (correct each "step N" reference): 2. is 3.\n2. Review\n'
        )
        assert c.run("point", "2").exit_code == 0
        assert c.run("done", "2").exit_code == 0
        assert c.run("add", "Merge").exit_code == 0
        assert c.read() == "1. [x] Build\n2. [x] Review\n>>> 3. [ ] Open the PR\n4. [ ] Merge\n"
        c.file.write_text("1. [x] Build\n3b. [x] Review\n3a. [ ] Open the PR\n", encoding="utf-8")
        assert c.run("fix").exit_code == 0
        assert c.read() == "1. [x] Build\n2. [x] Review\n3. [ ] Open the PR\n"

    def test_plan_mjs_refuses_an_ambiguous_label_and_accepts_the_line_for_done_point_and_add_before(self, make):
        """plan.mjs refuses an ambiguous label and accepts the line for done, point and add --before"""
        body = "# Plan\n\n## Done\n\n- [x] one\n- [x] two\n\n## Later\n\n- [ ] three\n- [ ] four\n"
        c = make(body)
        for args in (("done", "2"), ("point", "2"), ("add", "review", "--before", "2")):
            result = c.run(*args)
            assert result.exit_code == 1
            assert "L6  2. two" in result.stderr
            assert "L11  2. four" in result.stderr
            assert c.read() == body
        assert c.run("done", "L8").exit_code == 1
        assert c.run("done", "L11").exit_code == 0
        assert "- [x] four" in c.read() and "- [x] two" in c.read()
        ticked = c.read()
        assert c.run("add", "review", "--before", "L11").exit_code == 0
        assert c.read() == ticked.replace("- [x] four", "- [ ] review\n- [x] four")

    def test_an_invalid_before_never_appends_a_step(self, make):
        """an invalid --before never appends a step"""
        body = "# Plan\n1. Open the PR\n"
        c = make(body)
        for args in (("--before",), ("--before", "L1"), ("--before", "9"), ("--before", "1", "2"), ("--befor", "1")):
            assert c.run("add", "Review", *args).exit_code == 1, args
            assert c.read() == body

    def test_plan_mjs_refuses_an_insertion_that_would_already_be_finished(self, make):
        """plan.mjs refuses an insertion that would already be finished"""
        body = "1. [x] Build\n   - Check\n2. Release\n"
        c = make(body)
        for title, target in (("Review DONE", "2"), ("Run tests", "L2"), ("[x] Review", "2")):
            assert c.run("add", title, "--before", target).exit_code == 1, title
            assert c.read() == body

    def test_l0_and_a_non_ascii_digit_name_no_step(self, make):
        c = make()

        assert "line 0 is not a step" in c.run("done", "L0").stderr
        assert "line 9999 is not a step" in c.run("done", "L9999").stderr
        assert "no step L\u0663" in c.run("done", "L\u0663").stderr
        assert c.read() == PLAN


class TestWait:
    def test_wait_writes_who_a_step_waits_for_with_its_check_and_wait_end_removes_both(self, make):
        """wait writes who a step waits for with its check, and wait --end removes both"""
        c = make()
        result = c.run("wait", "3", "the review of Two", "--check", "test -f review.md")
        assert result.exit_code == 0, result.stderr
        assert c.read() == (
            "1. [x] One\n>>> 2. [ ] Two\n   detail of two\n"
            "3. [ ] Three (waiting for the review of Two)\n   Wait check: `test -f review.md`\n"
        )
        assert c.run("check").exit_code == 0
        assert c.run("wait", "3", "the user", "--ask", "Open the page; the token must not show.").exit_code == 0
        assert re.search(
            r"3\. \[ \] Three \(waiting for the user\)\n   Wait check: ask: Open the page; the token must not show\.\n$",
            c.read(),
        )
        assert c.run("check").exit_code == 0
        assert c.run("wait", "3", "--end").exit_code == 0
        assert c.read() == PLAN
        for args in (
            ("wait", "3", "the user"),
            ("wait", "3", "the user", "--check", " "),
            ("wait", "3", " ", "--check", "true"),
            ("wait",),
            ("wait", "3", "--end", "x"),
        ):
            bad = c.run(*args)
            assert bad.exit_code == 1, args
            assert USAGE_WAIT in bad.stderr
        assert "a finished step cannot wait" in c.run("wait", "1", "the user", "--check", "true").stderr
        assert (
            "these words would finish the step"
            in c.run("wait", "3", "the build DONE 2026-12-25", "--check", "true").stderr
        )
        assert "nothing changed" in c.run("wait", "2", "--end").stderr
        assert 'close each "(" with a ")"' in c.run("wait", "3", "the user)", "--check", "true").stderr
        assert (
            "the check holds a character that is not printable ASCII, so it would never run. Write one short command in printable ASCII characters"
            in c.run("wait", "3", "the user", "--check", "test -f a\tb").stderr
        )
        assert (
            "the check holds a character that is not printable ASCII, so it would never run"
            in c.run("wait", "3", "the user", "--check", "test -f caf\u00e9").stderr
        )
        assert (
            "the check is longer than 300 characters, so it would never run"
            in c.run("wait", "3", "the user", "--check", "test -f " + "a" * 300).stderr
        )
        assert USAGE_WAIT in c.run("wait", "3", "the user", "--chek", "true").stderr
        assert c.read() == PLAN
        assert c.run("wait", "3", "B (the second one)", "--check", "true").exit_code == 0
        assert re.search(r"3\. \[ \] Three \(waiting for B \(the second one\)\)\n   Wait check: `true`\n$", c.read())

    def test_a_check_that_a_person_makes_needs_instructions_and_waits_prints_them_and_runs_nothing(
        self, make, tmp_path, monkeypatch
    ):
        """a check that a person makes needs instructions, and waits prints them and runs nothing"""
        launcher, starts = make_launcher(tmp_path, "user", present=True)
        use_route(monkeypatch, "through", launcher)
        monkeypatch.setenv("BUVIS_WAYPOINT_SANDBOX_LAUNCHER", str(launcher))
        c = make()
        for flags in (("--check", "false"), ("--check", "ask:")):
            bad = c.run("wait", "3", "the user", *flags)
            assert (bad.exit_code, c.read()) == (1, PLAN), flags
            assert re.search(r'gives the person no instructions\. .* --ask "instructions"', bad.stderr)
        assert c.run("wait", "3", "the user", "--ask", "Zavolej Ji\u0159\u00edmu; touch ran.txt").exit_code == 0
        assert c.run("waits").stdout == (
            "3. Three\n  waits for: the user\n  check: ask: Zavolej Ji\u0159\u00edmu; touch ran.txt\n"
            "  result: ends by hand (no command can see it: look for the result yourself; "
            "if you find none, the wait stays and your report names it)\n"
        )
        assert starts() == []
        old = make("1. [ ] One (waiting for the user)\n   Wait check: false\n")
        assert old.run("waits").stdout.endswith(
            'The plan has no instructions for the person, so write them: waypoint wait L1 "<who or what>" --ask "<instructions>")\n'
        )

    def test_check_fails_for_a_step_that_waits_without_a_check_with_the_line_to_write(self, make):
        """check fails for a step that waits without a check, with the line to write"""
        result = make("1. [ ] One (waiting for the user)\n2. [ ] Two\n").run("check")

        assert result.exit_code == 1
        assert result.stdout.startswith(
            'line 1: a step that waits needs the line "Wait check: <command>" in its details'
        )


class TestWaits:
    def test_waits_from_a_shell_outside_the_agent_sandbox_runs_each_check_through_the_sandbox_launcher_in_the_checkout_and_says_which_wait_is_over(
        self, make, tmp_path, monkeypatch
    ):
        """waits from a shell outside the agent sandbox runs each check through the sandbox launcher, in the \
checkout, and says which wait is over"""
        plan = (
            "1. [ ] One (waiting for the build)\n   Wait check: `test -f built.txt`\n"
            "2. [ ] Two (waiting for the user)\n   Wait check: false\n"
            "3. [ ] Three (waiting for a tool)\n   Wait check: `no-such-program-of-the-plan`\n"
            "4. [ ] Four (waiting for nobody yet)\n5. [x] Five (waiting for the past)\n"
        )
        launcher, starts = make_launcher(tmp_path, "user", present=True)
        use_route(monkeypatch, "through", launcher)
        monkeypatch.setenv("BUVIS_WAYPOINT_SANDBOX_LAUNCHER", str(launcher))
        monkeypatch.setenv("PLAN_TEST_TOKEN", "secret")
        c = make(plan)
        before = c.run("waits")
        assert before.exit_code == 0, before.stderr
        assert before.stderr == f"plan: this shell is outside the agent sandbox: each check runs through {launcher}\n"
        assert len([line for line in before.stdout.split("\n") if line.startswith("  result: ")]) == 4
        assert before.stdout.startswith(
            "1. One\n  waits for: the build\n  check: test -f built.txt\n  result: still waiting (exit 1)\n"
        )
        assert re.search(
            r"\n2\. Two\n  waits for: the user\n  check: false\n  result: ends by hand \(no command can see it: look for the result yourself[^\n]*\)\n",
            before.stdout,
        )
        hand = next(line for line in before.stdout.split("\n") if line.startswith("  result: ends by hand"))
        assert not re.search(r"\bask (?:the|if|them)\b", hand)
        assert (
            "\n3. Three\n  waits for: a tool\n  check: no-such-program-of-the-plan\n  result: still waiting (exit 127: "
            in before.stdout
        )
        assert (
            "\n4. Four\n  waits for: nobody yet\n  check: none\n  result: no check (write one: waypoint wait L7 "
            in before.stdout
        )
        assert len(starts()) == 2
        for folder in starts():
            assert os.path.realpath(folder) in {os.path.realpath("/var/empty"), "/"}
        c.run("wait", "4", "--end")
        (c.dir / "built.txt").write_text("", encoding="utf-8")
        assert c.run("waits").stdout.startswith(
            "1. One\n  waits for: the build\n  check: test -f built.txt\n  result: the wait is over\n"
        )
        assert c.read() == plan.replace(" (waiting for nobody yet)", ""), "waits changes nothing in the plan"
        none = make().run("waits")
        assert (none.stdout, none.stderr) == ("no step waits\n", "")
        clean = make(
            '1. [ ] One (waiting for a)\n   Wait check: `test -z "$PLAN_TEST_TOKEN" && test -n "$HOME"`\n'
        ).run("waits")
        assert clean.stdout.endswith("\n  result: the wait is over\n"), clean.stdout

    def test_waits_runs_no_check_from_a_shell_outside_the_agent_sandbox_when_the_launcher_is_not_there_and_never_a_check_that_a_person_cannot_read(
        self, make, tmp_path, monkeypatch
    ):
        """waits runs no check from a shell outside the agent sandbox when the launcher is not there, and never a \
check that a person cannot read"""
        plan = (
            "1. [ ] One (waiting for a)\n   Wait check: `touch ran.txt`\n"
            f"2. [ ] Two (waiting for b)\n   Wait check: `touch ran.txt; : {'x' * 300}`\n"
        )
        bare, _ = make_launcher(tmp_path, "bare", present=False)
        use_route(monkeypatch, "none")
        monkeypatch.setenv("BUVIS_WAYPOINT_SANDBOX_LAUNCHER", str(bare))
        c = make(plan)
        result = c.run("waits")
        assert result.exit_code == 0, result.stderr
        assert result.stdout.startswith(
            "1. One\n  waits for: a\n  check: touch ran.txt\n  result: not run (this shell is outside the agent sandbox, "
            f"and the sandbox launcher {bare} is not here: read the command, and run it yourself only if you would run it "
            "as your own command)\n"
        )
        assert result.stdout.endswith(
            f"\n2. Two\n  waits for: b\n  check: touch ran.txt; : {'x' * 283} ...\n  result: not run (the check is longer than 300 characters)\n"
        )
        launcher, starts = make_launcher(tmp_path, "user", present=True)
        use_route(monkeypatch, "through", launcher)
        monkeypatch.setenv("BUVIS_WAYPOINT_SANDBOX_LAUNCHER", str(launcher))
        again = make(plan)
        seen = again.run("waits")
        assert seen.stdout.startswith(
            "1. One\n  waits for: a\n  check: touch ran.txt\n  result: the wait is over\n2. Two\n"
        )
        assert seen.stdout.endswith("  result: not run (the check is longer than 300 characters)\n")
        assert [(c.dir / "ran.txt").exists(), (again.dir / "ran.txt").exists(), len(starts())] == [False, True, 1]

    def test_waits_in_a_terminal_gives_no_check_that_terminal_as_its_controlling_terminal_each_check_runs_in_a_session_of_its_own(
        self, make, tmp_path
    ):
        """waits in a terminal gives no check that terminal as its controlling terminal: each check runs in a session \
of its own"""
        plan = (
            "1. [ ] One (waiting for a)\n   Wait check: `true`\n"
            "2. [ ] Two (waiting for b)\n   Wait check: `: </dev/tty`\n"
        )
        launcher, starts = make_launcher(tmp_path, "user", present=True)
        c = make(plan)
        helper = tmp_path / "helper.py"
        helper.write_text(
            "import os, sys\n"
            f"sys.path[:0] = {[p for p in sys.path if p]!r}\n"
            f"os.chdir({str(c.dir)!r})\n"
            "from pathlib import Path\nfrom click.testing import CliRunner\n"
            "from waypoint import dependencies\nfrom waypoint.adapters.sandbox import Route\n"
            f"dependencies.get_sandbox_route = lambda settings: Route('through', Path({str(launcher)!r}))\n"
            "from waypoint.adapters.cli import cli\n"
            "print(CliRunner().invoke(cli, ['waits']).stdout)\n",
            encoding="utf-8",
        )
        process, descriptor = pty.fork()
        if process == 0:
            os._exit(subprocess.call([sys.executable, str(helper)]))
        output = b""
        while True:
            try:
                chunk = os.read(descriptor, 4096)
            except OSError:
                break
            if not chunk:
                break
            output += chunk
        os.waitpid(process, 0)
        text = output.decode().replace("\r", "")

        assert "1. One\n  waits for: a\n  check: true\n  result: the wait is over\n" in text, text
        assert re.search(
            r"\n2\. Two\n  waits for: b\n  check: : </dev/tty\n  result: still waiting \(exit \d+: [^\n]*/dev/tty[^\n]*\)\n",
            text,
        ), text
        assert len(starts()) == 2, "both checks ran, through the launcher"

    def test_waits_shows_each_hidden_character_as_its_code_no_escape_sequence_of_a_plan_or_of_a_check_reaches_the_terminal(
        self, make, tmp_path, monkeypatch
    ):
        """waits shows each hidden character as its code: no escape sequence of a plan or of a check reaches the \
terminal"""
        esc = chr(0x1B)
        plan = (
            f'1. [ ] One{esc}[2J (waiting for the{esc}[1A build)\n   Wait check: `echo "{esc}[2J"`\n'
            "2. [ ] Two (waiting for b)\n   Wait check: `printf '\\033[2Jgone' >&2; exit 3`\n"
        )
        launcher, _ = make_launcher(tmp_path, "user", present=True)
        use_route(monkeypatch, "through", launcher)
        monkeypatch.setenv("BUVIS_WAYPOINT_SANDBOX_LAUNCHER", str(launcher))
        result = make(plan).run("waits")

        assert result.stdout == "\n".join(
            [
                "1. One<U+001B>[2J",
                "  waits for: the<U+001B>[1A build",
                '  check: echo "<U+001B>[2J"',
                "  result: not run (the check holds a character that is not printable ASCII)",
                "2. Two",
                "  waits for: b",
                "  check: printf '\\033[2Jgone' >&2; exit 3",
                "  result: still waiting (exit 3: <U+001B>[2Jgone)",
                "",
            ]
        )
        assert esc not in result.stdout + result.stderr

    def test_a_process_is_in_the_agent_sandbox_only_when_its_home_folder_and_the_folder_of_the_launcher_both_refuse_a_write_with_eperm(
        self, tmp_path
    ):
        """a process is in the agent sandbox only when its home folder and the folder of the launcher both refuse a \
write with EPERM"""

        def answers(codes):
            def access(path, mode):
                return codes.get((str(path), "x" if mode == os.X_OK else "w"), 0)

            return access

        home, launcher = Path("/h"), Path("/h/bin/run-agent")
        through = Route("through", launcher)
        assert route(home, launcher, answers({("/h", "w"): errno.EPERM, ("/h/bin", "w"): errno.EPERM})) == Route(
            "direct"
        )
        assert route(home, launcher, answers({})) == through
        assert route(home, launcher, answers({("/h/bin", "w"): errno.EPERM})) == through
        assert route(home, launcher, answers({("/h", "w"): errno.EPERM})) == through
        assert route(home, launcher, answers({("/h", "w"): errno.EACCES, ("/h/bin", "w"): errno.EACCES})) == through
        assert route(home, launcher, answers({("/h", "w"): errno.EPERM, ("/h/bin", "w"): errno.ENOENT})) == through
        for code in (errno.ENOENT, errno.EACCES):
            assert route(home, launcher, answers({("/h/bin/run-agent", "x"): code})) == Route("none")
        elsewhere = Path("/opt/run")
        both = answers({("/h", "w"): errno.EPERM, ("/opt", "w"): errno.EPERM})
        assert route(home, elsewhere, both) == Route("direct")
        user = tmp_path / "user"
        (user / "bin").mkdir(parents=True)
        (user / "bin" / "run-agent").write_text("#!/bin/sh\n", encoding="utf-8")
        (user / "bin" / "run-agent").chmod(0o755)
        assert route(user, user / "bin" / "run-agent") == Route("through", user / "bin" / "run-agent")
        assert route(tmp_path / "bare", tmp_path / "bare" / "bin" / "run-agent") == Route("none")


class TestSum:
    def test_given_old_sum_is_refused_at_the_command_line(self, make):
        """a tick never replaces a plan that an agent changed: it is reported, and the panel shows the file"""
        c = make()

        for command in (("done",), ("fix",), ("point", "3"), ("add", "Four"), ("wait", "3", "--end")):
            result = c.run(*command, "--sum", "0" * 64)
            assert (result.exit_code, result.stderr) == (1, "the plan changed\n"), command
        assert c.read() == PLAN

    def test_current_sum_from_view_is_accepted(self, make):
        c = make()
        digest = json.loads(c.run("view", "--json").stdout)["sum"]

        assert c.run("done", "--sum", digest).exit_code == 0
        assert c.run("done", "--sum", digest).stderr == "the plan changed\n"
