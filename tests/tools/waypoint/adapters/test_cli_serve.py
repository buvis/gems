"""``waypoint serve``, ``waypoint token`` and the manifest.

No test here starts a server, runs a launcher or reads the account of the person: ``stand_ins`` replaces
all three. The module stays importable without the ``waypoint-web`` extra: a test that needs the extra
takes the ``web`` fixture.
"""

from __future__ import annotations

import errno
import json
import os
import re
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path

import pytest
import waypoint
from buvis.pybase.adapters import console
from buvis.pybase.manifest import ToolManifest
from waypoint.adapters import sandbox
from waypoint.adapters.cli import cli

from tests.tools.waypoint.adapters.web.conftest import log_in, make_client

FIRST = "first-token_0123456789-ABCDEFGHI"
SECOND = "other-token_9876543210-JKLMNOPQR"
WEB_PACKAGES = "fastapi starlette uvicorn"
INSTALL_HINT = (
    "waypoint serve requires the 'waypoint-web' extra. Install with: uv tool install buvis-gems[waypoint-web]"
)

# Runs the CLI in a new interpreter where the named packages are missing, and prints which of them it asked for.
CHILD = """
import errno, sys
from pathlib import Path

home, missing, *arguments = sys.argv[1:]
asked = set()

class MissingPackages:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in missing.split():
            asked.add(name.split(".")[0])
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)

sys.meta_path.insert(0, MissingPackages())

from waypoint.adapters import sandbox

sandbox.account_home = lambda: Path(home)
sandbox.access_errno = lambda path, mode: 0 if path.exists() else errno.ENOENT
sandbox.route.__defaults__ = (sandbox.access_errno,)

from waypoint.adapters.cli import cli

try:
    cli(arguments)
finally:
    print("asked for", sorted(asked))
"""


class StandIns:
    """An account and a web server. ``sandboxed`` and the files of the test decide what access(2) answers."""

    def __init__(self, folder):
        self.folder = folder
        self.home = folder / "account"
        self.sandboxed = False
        self.starts = []
        self.start_error = None

    def access(self, path, mode):
        assert self.folder in path.parents, f"{path} is not below the folder of the test"
        if mode == os.W_OK:
            return errno.EPERM if self.sandboxed else 0
        return 0 if path.is_file() and path.stat().st_mode & 0o100 else errno.ENOENT

    def run(self, app, **options):
        self.starts.append((app, options))
        if self.start_error is not None:
            raise self.start_error


@pytest.fixture(autouse=True)
def stand_ins(tmp_path, monkeypatch):
    stand_ins = StandIns(tmp_path)
    stand_ins.home.mkdir()
    monkeypatch.setattr(sandbox, "account_home", lambda: stand_ins.home)
    monkeypatch.setattr(sandbox, "access_errno", stand_ins.access)
    # ``route`` took the real function as its default argument when it was defined.
    monkeypatch.setattr(sandbox.route, "__defaults__", (stand_ins.access,))
    if find_spec("uvicorn"):
        monkeypatch.setattr("uvicorn.run", stand_ins.run)
    return stand_ins


@pytest.fixture
def web(stand_ins):
    """The stand-ins, for a test that loads the real web app."""
    pytest.importorskip("fastapi")
    pytest.importorskip("uvicorn")
    return stand_ins


@pytest.fixture
def narrow(monkeypatch):
    monkeypatch.setenv("COLUMNS", "20")
    # Without this width a test for one line proves nothing.
    assert (console.console.width, console.err_console.width) == (20, 20)


def make_launcher(path, mode=0o700):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\nexit 1\n")
    path.chmod(mode)
    return path


def put_token(folder, token):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / "serve-token"
    path.write_text(f"{token}\n")
    path.chmod(0o600)


def run_child(tmp_path, home, missing, *arguments):
    folders = {"HOME": str(tmp_path / "home"), "XDG_STATE_HOME": str(tmp_path / "state")}
    python = {"PYTHONPATH": os.pathsep.join(sys.path), "PYTHONUTF8": "1"}
    return subprocess.run(
        [sys.executable, "-c", CHILD, str(home), missing, *arguments],
        # The real updater must not run from a test.
        env={**folders, **python, "BUVIS_DEV_MODE": "1", "COLUMNS": "300"},
        cwd=tmp_path,
        capture_output=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )


def refusal(launcher):
    return f"waypoint serve runs in the agent sandbox only. Start it with: {launcher} waypoint serve"


def assert_failure(result, sentence):
    assert (result.exit_code, result.stdout, result.stderr) == (1, "", f" \u2718 {sentence}\n")


def assert_started(result, stand_ins, host="127.0.0.1", port=8642):
    assert result.exit_code == 0, result.output
    assert "waypoint serve stopped" in result.output
    assert [(options["host"], options["port"]) for _app, options in stand_ins.starts] == [(host, port)]


class TestSandboxRule:
    @pytest.mark.parametrize(
        ("existing", "configured", "named"),
        [
            pytest.param(["account/bin/run-agent"], None, "account/bin/run-agent", id="HOME is another folder"),
            pytest.param(["home/bin/run-agent"], None, "home/bin/run-agent", id="only below HOME"),
            pytest.param(["account/bin/run-agent", "tools/go"], "tools/go", "tools/go", id="configured"),
            pytest.param(["account/bin/run-agent"], "tools/go", "account/bin/run-agent", id="configured is missing"),
            pytest.param(
                ["account/bin/run-agent", "home/bin/run-agent"],
                "tools/go",
                "account/bin/run-agent",
                id="configured is missing and HOME has one",
            ),
        ],
    )
    def test_refuses_outside_sandbox_and_opens_no_port(
        self, runner, stand_ins, monkeypatch, tmp_path, existing, configured, named
    ):
        for name in existing:
            make_launcher(tmp_path / name)
        if configured:
            monkeypatch.setenv("BUVIS_WAYPOINT_SANDBOX_LAUNCHER", str(tmp_path / configured))

        assert_failure(runner.invoke(cli, ["serve"]), refusal(tmp_path / named))
        assert stand_ins.starts == []

    def test_refuses_outside_sandbox_and_opens_no_port_or_web_package(self, tmp_path, stand_ins):
        launcher = make_launcher(stand_ins.home / "bin" / "run-agent")

        done = run_child(tmp_path, stand_ins.home, WEB_PACKAGES, "serve")

        assert (done.returncode, done.stdout) == (1, "asked for []\n")
        assert done.stderr == f" \u2718 {refusal(launcher)}\n"

    def test_refusal_is_one_line_and_keeps_square_brackets(self, runner, monkeypatch, tmp_path, narrow):
        launcher = make_launcher(tmp_path / "[bold] tools" / "run-agent")
        monkeypatch.setenv("BUVIS_WAYPOINT_SANDBOX_LAUNCHER", str(launcher))

        assert_failure(runner.invoke(cli, ["serve"]), refusal(launcher))

    @pytest.mark.parametrize("mode", [None, 0o600], ids=["no file", "file that cannot run"])
    def test_starts_without_launcher(self, runner, web, mode):
        if mode is not None:
            make_launcher(web.home / "bin" / "run-agent", mode)

        assert_started(runner.invoke(cli, ["serve"]), web)

    def test_starts_in_the_sandbox(self, runner, web):
        make_launcher(web.home / "bin" / "run-agent")
        web.sandboxed = True

        assert_started(runner.invoke(cli, ["serve"]), web)


class TestServeOptions:
    @pytest.mark.parametrize(
        ("options", "host", "port"),
        [
            ([], "box.example", 9001),
            (["--host", "localhost"], "localhost", 9001),
            (["--port", "1"], "box.example", 1),
            (["--host", "::1", "--port", "65535"], "::1", 65535),
        ],
    )
    def test_option_wins_over_its_setting_only(self, runner, web, monkeypatch, options, host, port):
        monkeypatch.setenv("BUVIS_WAYPOINT_SERVE_HOST", "box.example")
        monkeypatch.setenv("BUVIS_WAYPOINT_SERVE_PORT", "9001")

        assert_started(runner.invoke(cli, ["serve", *options]), web, host, port)

    @pytest.mark.parametrize(
        ("options", "sentence"),
        [
            (["--host", ""], "The host must not be empty."),
            (["--port", "0"], "The port must be from 1 to 65535."),
            (["--port", "-1"], "The port must be from 1 to 65535."),
            (["--port", "65536"], "The port must be from 1 to 65535."),
        ],
    )
    def test_empty_or_zero_option_is_refused_and_not_replaced_by_its_setting(
        self, runner, stand_ins, options, sentence
    ):
        assert_failure(runner.invoke(cli, ["serve", *options]), sentence)
        assert stand_ins.starts == []


class TestServeStart:
    @pytest.mark.parametrize(
        "environment", [{}, {"FORWARDED_ALLOW_IPS": "*", "WEB_CONCURRENCY": "4"}], ids=["plain", "uvicorn variables"]
    )
    def test_uvicorn_gets_exactly_the_arguments_of_the_design(self, runner, web, monkeypatch, environment):
        from waypoint.adapters.web._protocol import BoundedProtocol

        for name, value in environment.items():
            monkeypatch.setenv(name, value)

        assert_started(runner.invoke(cli, ["serve", "--host", "localhost", "--port", "9001"]), web, "localhost", 9001)
        ((_app, options),) = web.starts
        assert options == {
            "host": "localhost",
            "port": 9001,
            "log_level": "info",
            "proxy_headers": True,
            "forwarded_allow_ips": "127.0.0.1",
            "ws": "none",
            "http": BoundedProtocol,
            "workers": 1,
        }

    @pytest.mark.parametrize("name", [None, "elsewhere"], ids=["default folder", "folder of the settings"])
    def test_app_takes_the_token_of_the_state_folder(self, runner, web, monkeypatch, tmp_path, name):
        pytest.importorskip("httpx2")
        put_token(tmp_path / "state" / "waypoint", FIRST)
        put_token(tmp_path / "elsewhere", SECOND)
        if name:
            monkeypatch.setenv("BUVIS_WAYPOINT_STATE_DIR", str(tmp_path / name))
        own, other = (SECOND, FIRST) if name else (FIRST, SECOND)

        assert_started(runner.invoke(cli, ["serve"]), web)
        client = make_client(web.starts[0][0])

        assert client.get("/api/session").status_code == 401
        assert client.post("/api/login", json={"token": other}).status_code == 401
        log_in(client, own)
        assert client.get("/api/session").status_code == 200

    @pytest.mark.parametrize(
        ("allowed", "statuses"), [([], [401, 400, 400, 400]), (["box.example", "den.example"], [401, 401, 401, 400])]
    )
    def test_app_takes_the_allowed_hosts_of_the_settings(self, runner, web, monkeypatch, allowed, statuses):
        pytest.importorskip("httpx2")
        monkeypatch.setenv("BUVIS_WAYPOINT_ALLOWED_HOSTS", json.dumps(allowed))

        assert_started(runner.invoke(cli, ["serve"]), web)
        client = make_client(web.starts[0][0])

        hosts = ["127.0.0.1", "box.example", "den.example", "notbox.example"]
        assert [client.get("/api/session", headers={"host": host}).status_code for host in hosts] == statuses


class TestServeFailure:
    @pytest.mark.parametrize("missing", ["uvicorn", "fastapi", WEB_PACKAGES])
    def test_missing_extra_prints_install_hint(self, tmp_path, stand_ins, missing):
        done = run_child(tmp_path, stand_ins.home, missing, "serve")

        assert done.returncode == 1, done.stderr
        assert INSTALL_HINT in done.stdout + done.stderr
        assert "Traceback" not in done.stderr

    @pytest.mark.parametrize(
        ("error", "host"),
        [
            pytest.param(OSError(errno.EADDRINUSE, "Address already in use"), "127.0.0.1", id="address in use"),
            pytest.param(SystemExit(3), "localhost", id="uvicorn exits"),
            pytest.param(UnicodeError("label empty or too long"), "a..b", id="malformed host"),
            pytest.param(OSError(errno.EADDRNOTAVAIL, "No address"), "[bold]box[/red]", id="square brackets"),
        ],
    )
    def test_server_that_does_not_start_gives_one_sentence(self, runner, web, narrow, error, host):
        web.start_error = error

        result = runner.invoke(cli, ["serve", "--host", host, "--port", "9001"])

        assert_failure(result, f"The server did not start on {host}:9001.")
        assert len(web.starts) == 1


class TestToken:
    @pytest.mark.parametrize("token", [FIRST, SECOND, FIRST + SECOND])
    def test_token_show_prints_the_token(self, runner, narrow, tmp_path, token):
        put_token(tmp_path / "state" / "waypoint", token)

        for _ in range(2):
            result = runner.invoke(cli, ["token", "show"])
            assert (result.exit_code, result.stdout, result.stderr) == (0, f"{token}\n", "")

    def test_token_rotate_prints_a_new_token(self, runner, narrow, monkeypatch, tmp_path):
        put_token(tmp_path / "state" / "waypoint", FIRST)
        monkeypatch.setenv("BUVIS_WAYPOINT_STATE_DIR", str(tmp_path / "elsewhere"))
        outputs = []

        for command in ("show", "rotate", "show", "rotate"):
            result = runner.invoke(cli, ["token", command])
            assert (result.exit_code, result.stderr) == (0, "")
            assert re.fullmatch(r"[A-Za-z0-9_-]{32}\n", result.stdout)
            assert (tmp_path / "elsewhere" / "serve-token").read_text() == result.stdout
            outputs.append(result.stdout)

        made, rotated, shown, rotated_again = outputs
        assert shown == rotated
        assert len({made, rotated, rotated_again, f"{FIRST}\n"}) == 4

    @pytest.mark.parametrize("command", ["show", "rotate"])
    def test_token_failure_is_one_sentence_on_stderr(self, runner, narrow, monkeypatch, tmp_path, command):
        folder = tmp_path / "[bold] state"
        folder.write_text("not a folder")
        monkeypatch.setenv("BUVIS_WAYPOINT_STATE_DIR", str(folder))

        result = runner.invoke(cli, ["token", command])

        assert_failure(result, f"Token file {folder / 'serve-token'}: {os.strerror(errno.ENOTDIR)}")

    @pytest.mark.parametrize("command", ["show", "rotate"])
    def test_token_commands_work_outside_the_sandbox_and_without_the_extra(self, tmp_path, stand_ins, command):
        make_launcher(stand_ins.home / "bin" / "run-agent")

        done = run_child(tmp_path, stand_ins.home, WEB_PACKAGES, "token", command)

        assert (done.returncode, done.stderr) == (0, "")
        token = (tmp_path / "state" / "waypoint" / "serve-token").read_text()
        assert done.stdout == f"{token}asked for []\n"


class TestUsage:
    @pytest.mark.parametrize(
        ("arguments", "expected"),
        [
            ([], [r"decision\b", r"serve\b", r"token\b"]),
            (["serve"], [r"--host TEXT\b", r"--port INTEGER\b"]),
            (["token"], [r"rotate\b", r"show\b"]),
        ],
        ids=["waypoint", "serve", "token"],
    )
    def test_help_lists_the_commands_and_options(self, runner, arguments, expected):
        result = runner.invoke(cli, [*arguments, "--help"])

        assert result.exit_code == 0, result.output
        for pattern in expected:
            assert re.search(rf"^\s+{pattern}", result.output, re.MULTILINE), pattern

    def test_decision_commands_keep_working(self, runner):
        result = runner.invoke(cli, ["decision", "pending"])

        assert (result.exit_code, result.stdout, result.stderr) == (0, "[]\n", "")


class TestManifest:
    def test_manifest_offers_the_server_and_its_extra(self):
        manifest = ToolManifest.from_toml(Path(waypoint.__file__).parent / "manifest.toml")

        assert manifest.interfaces == {"cli": True, "rest": True, "tui": False, "web": False}
        assert manifest.requirements == {"python": ">=3.11", "extras": ["waypoint-web"]}

    def test_manifest_lists_each_command_with_its_description(self):
        manifest = ToolManifest.from_toml(Path(waypoint.__file__).parent / "manifest.toml")

        assert set(manifest.commands) == set(cli.commands) == {"decision", "serve", "token"}
        assert manifest.commands["decision"] == "Ask the person a question and get the reply"
        assert all(text.strip() for text in manifest.commands.values())
