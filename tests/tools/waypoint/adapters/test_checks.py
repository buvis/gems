from __future__ import annotations

import os
import pty
import subprocess
import sys
import time
from pathlib import Path

import pytest
from waypoint.adapters.checks import KEEP, RUN, run_check
from waypoint.adapters.sandbox import Route

DIRECT = Route("direct")


@pytest.fixture
def root(tmp_path):
    folder = tmp_path / "checkout"
    folder.mkdir()
    return folder


@pytest.fixture
def launcher(tmp_path):
    """A stand-in for run-agent: it notes the folder it starts in, then runs its arguments."""
    script = tmp_path / "bin" / "run-agent"
    script.parent.mkdir()
    script.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$PWD\" >> '{tmp_path}/started'\nexec \"$@\"\n", encoding="utf-8")
    script.chmod(0o755)
    return script


def starts(tmp_path):
    started = tmp_path / "started"
    return started.read_text(encoding="utf-8").split() if started.exists() else []


class TestRunCheck:
    def test_exit_0_ends_the_wait(self, root):
        assert run_check(root, "true", DIRECT).to_json() == {"over": True, "text": "the wait is over"}

    def test_other_exit_code_keeps_waiting_with_its_text(self, root):
        verdict = run_check(root, "echo it is not here >&2; exit 3", DIRECT)

        assert verdict.to_json() == {"over": False, "text": "still waiting (exit 3: it is not here)"}

    def test_the_check_runs_in_the_root_of_the_checkout(self, root):
        assert run_check(root, "test -f marker", DIRECT).over is False
        (root / "marker").write_text("", encoding="utf-8")

        assert run_check(root, "test -f marker", DIRECT).over is True

    def test_no_launcher_means_no_run(self, root):
        """a wait check that cannot be asked leaves the step waiting and says why"""
        verdict = run_check(root, "touch ran.txt", Route("none"))

        assert verdict.to_json() == {"over": False, "text": "still waiting (not run: no sandbox launcher was named)"}
        assert not (root / "ran.txt").exists()

    def test_runs_through_launcher_outside_sandbox(self, root, launcher, tmp_path):
        """Check runs the wait check through the sandbox launcher and shows what it says, and without the launcher \
the command does not run"""
        verdict = run_check(root, "touch ran.txt", Route("through", launcher))

        assert verdict.over is True
        assert (root / "ran.txt").exists()
        [folder] = starts(tmp_path)
        assert os.path.realpath(folder) in {os.path.realpath("/var/empty"), "/"}

    def test_check_runs_in_the_root_and_the_launcher_starts_where_no_repo_is(self, root, launcher, tmp_path):
        """a wait check runs in the root of the checkout; through the sandbox launcher it starts where no repo is"""
        (root / "marker").write_text("", encoding="utf-8")

        assert run_check(root, "test -f marker", DIRECT).over is True
        assert run_check(root, "test -f marker", Route("through", launcher)).over is True
        [folder] = starts(tmp_path)
        assert os.path.realpath(folder) in {os.path.realpath("/var/empty"), "/"}

    def test_launcher_path_with_equals_sign_is_refused(self, root, tmp_path):
        odd = tmp_path / "a=b" / "run-agent"
        odd.parent.mkdir()
        odd.write_text('#!/bin/sh\ntouch started\nexec "$@"\n', encoding="utf-8")
        odd.chmod(0o755)

        verdict = run_check(root, "touch ran.txt", Route("through", odd))

        assert verdict.text == "still waiting (not run: the path of the sandbox launcher cannot be used)"
        assert not (root / "ran.txt").exists()
        assert not (Path.cwd() / "started").exists()

    def test_a_relative_launcher_path_is_refused(self, root):
        verdict = run_check(root, "touch ran.txt", Route("through", Path("bin/run-agent")))

        assert verdict.text == "still waiting (not run: the path of the sandbox launcher cannot be used)"
        assert not (root / "ran.txt").exists()

    @pytest.mark.parametrize(
        ("command", "reason"),
        [
            ("touch ran.txt; : " + "x" * 300, "the check is longer than 300 characters"),
            ("touch ran.txt # caf\u00e9", "the check holds a character that is not printable ASCII"),
            ("touch ran.txt\t", "the check holds a character that is not printable ASCII"),
        ],
    )
    def test_unfit_check_never_runs(self, root, launcher, tmp_path, command, reason):
        for route in (DIRECT, Route("through", launcher)):
            assert run_check(root, command, route).text == f"still waiting (not run: {reason})"

        assert not (root / "ran.txt").exists()
        assert starts(tmp_path) == []

    @pytest.mark.parametrize(
        "command", ["false", "/bin/false", "/usr/bin/false", "ask: touch ran.txt", "ASK: touch ran.txt"]
    )
    def test_check_of_a_person_never_runs(self, root, launcher, tmp_path, command):
        for route in (DIRECT, Route("through", launcher)):
            verdict = run_check(root, command, route)
            assert verdict.to_json() == {"over": False, "text": "still waiting (not run: a person makes this check)"}

        assert not (root / "ran.txt").exists()
        assert starts(tmp_path) == []

    def test_check_sees_only_kept_variables(self, root, monkeypatch):
        """a wait check gets a clean environment: where things are and how text is written, and no token of its \
caller"""
        monkeypatch.setenv("PLAN_TEST_TOKEN", "secret")
        monkeypatch.setenv("GH_CONFIG_DIR", "/kept")

        assert run_check(
            root, 'test -z "$PLAN_TEST_TOKEN" && test "$GH_CONFIG_DIR" = /kept && test -n "$HOME"', DIRECT
        ).over
        assert "GH_CONFIG_DIR" in KEEP.split()
        assert "PLAN_TEST_TOKEN" not in KEEP.split()

    def test_check_cannot_open_a_terminal(self, root, tmp_path):
        """a wait check does not run in a process that has a controlling terminal"""
        """A check that runs under a terminal of the caller still gets none."""
        helper = tmp_path / "helper.py"
        helper.write_text(
            "import sys\nfrom pathlib import Path\n"
            f"sys.path[:0] = {[str(p) for p in sys.path if p]!r}\n"
            "from waypoint.adapters.checks import run_check\nfrom waypoint.adapters.sandbox import Route\n"
            f"root = Path({str(root)!r})\n"
            "print(run_check(root, ': </dev/tty', Route('direct')).over)\n"
            "print(run_check(root, ': >/dev/tty', Route('direct')).over)\n",
            encoding="utf-8",
        )
        process, descriptor = pty.fork()
        if process == 0:
            os._exit(subprocess.call([sys.executable, str(helper)]))
        output = b""
        while chunk := _read(descriptor):
            output += chunk
        os.waitpid(process, 0)

        assert output.decode().split() == ["False", "False"]

    def test_the_script_refuses_to_run_with_a_terminal(self, root):
        process, descriptor = pty.fork()
        if process == 0:
            os._exit(subprocess.call(["/bin/sh", "-c", RUN, "sh", str(root), "touch ran.txt"]))
        output = b""
        while chunk := _read(descriptor):
            output += chunk
        _, status = os.waitpid(process, 0)

        assert os.waitstatus_to_exitcode(status) == 126
        assert b"a check must not get one" in output
        assert not (root / "ran.txt").exists()

    def test_check_is_ended_after_the_time_limit(self, root):
        started = time.monotonic()
        verdict = run_check(root, "sleep 30 & echo $! > pid; wait", DIRECT, timeout=0.5)

        assert time.monotonic() - started < 5
        assert verdict.text == "still waiting (no result: the check ran longer than 0.5 seconds)"
        pid = int((root / "pid").read_text(encoding="utf-8"))
        deadline = time.monotonic() + 3
        while _alive(pid) and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not _alive(pid)

    def test_check_is_ended_when_the_caller_is_interrupted(self, root, monkeypatch):
        real = subprocess.Popen.wait

        def interrupted(self, timeout=None):
            if timeout == 30:
                deadline = time.monotonic() + 3
                while not (root / "pid").exists() and time.monotonic() < deadline:
                    time.sleep(0.02)
                raise KeyboardInterrupt
            return real(self, timeout)

        monkeypatch.setattr(subprocess.Popen, "wait", interrupted)

        with pytest.raises(KeyboardInterrupt):
            run_check(root, "sleep 30 & echo $! > pid; wait", DIRECT)

        pid = int((root / "pid").read_text(encoding="utf-8"))
        deadline = time.monotonic() + 3
        while _alive(pid) and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not _alive(pid)

    def test_check_output_is_bounded(self, root):
        verdict = run_check(root, "yes xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx | head -c 50000000 >&2; exit 4", DIRECT)

        assert verdict.over is False
        assert verdict.text.startswith("still waiting (exit 4: ")
        assert len(verdict.text) < 250

    def test_a_descendant_that_keeps_the_pipe_does_not_hold_the_result(self, root):
        started = time.monotonic()
        verdict = run_check(root, "sleep 20 >/dev/null & exit 0", DIRECT)
        # The child ends at once; the background sleep holds no stderr pipe here.
        assert verdict.over is True
        assert time.monotonic() - started < 5
        started = time.monotonic()
        verdict = run_check(root, "(sleep 20 >&2 &) ; echo said >&2; exit 5", DIRECT)

        assert verdict.text.startswith("still waiting (exit 5: said")
        assert time.monotonic() - started < 6

    def test_a_launcher_that_is_gone_leaves_the_step_waiting(self, root, tmp_path):
        missing = tmp_path / "gone" / "run-agent"

        verdict = run_check(root, "true", Route("through", missing))

        assert verdict.over is False
        assert verdict.text.startswith("still waiting (exit 127: ")


def _read(descriptor):
    try:
        return os.read(descriptor, 4096)
    except OSError:
        return b""


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return (
        subprocess.run(
            ["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True, check=False
        ).stdout.strip()[:1]
        != "Z"
    )
