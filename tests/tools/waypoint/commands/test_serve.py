"""The serve command with a stand-in for the web server: no test here needs the ``waypoint-web`` extra."""

from __future__ import annotations

import errno
from contextlib import suppress
from pathlib import Path

import pytest
from waypoint.adapters.sandbox import Route
from waypoint.commands.serve.serve import MISSING_EXTRA_ERROR, CommandServe
from waypoint.params.serve import ServeParams

DIRECT = Route("direct")
NO_LAUNCHER = Route("none")
EMPTY_HOST = "The host must not be empty."
BAD_PORT = "The port must be from 1 to 65535."
STOPPED = (True, "waypoint serve stopped", None)


class StandInServer:
    """Record each load and each start in order. The load or the start fails with the given error."""

    def __init__(self, *, load_error=None, start_error=None):
        self.calls = []
        self._load_error = load_error
        self._start_error = start_error

    def load(self):
        self.calls.append("load")
        if self._load_error is not None:
            raise self._load_error
        return self._start

    def _start(self, host, port):
        self.calls.append((host, port))
        if self._start_error is not None:
            raise self._start_error


def serve(server, host="127.0.0.1", port=8642, route=DIRECT):
    result = CommandServe(ServeParams(host=host, port=port), route, server.load).execute()
    return result.success, result.output, result.error


def failure(sentence):
    return False, None, sentence


class TestStart:
    @pytest.mark.parametrize("route", [DIRECT, NO_LAUNCHER], ids=["in the sandbox", "without launcher"])
    @pytest.mark.parametrize(
        ("host", "port"), [("127.0.0.1", 8642), ("box.example", 9001), ("::1", 1), ("localhost", 65535)]
    )
    def test_server_is_loaded_and_started_once_on_the_host_and_port(self, route, host, port):
        server = StandInServer()

        assert serve(server, host, port, route) == STOPPED
        assert server.calls == ["load", (host, port)]


class TestRefusal:
    @pytest.mark.parametrize("launcher", ["/people/one/bin/run-agent", "/tools/start [red] here"])
    @pytest.mark.parametrize(
        ("host", "port"),
        [("127.0.0.1", 8642), ("", 8642), ("127.0.0.1", 0), ("127.0.0.1", 65536)],
        ids=["valid", "empty host", "port 0", "port 65536"],
    )
    def test_outside_the_sandbox_nothing_is_loaded_and_the_launcher_is_named_first(self, launcher, host, port):
        server = StandInServer()

        assert serve(server, host, port, Route("through", Path(launcher))) == failure(
            f"waypoint serve runs in the agent sandbox only. Start it with: {Path(launcher)} waypoint serve"
        )
        assert server.calls == []

    @pytest.mark.parametrize("route", [DIRECT, NO_LAUNCHER], ids=["in the sandbox", "without launcher"])
    @pytest.mark.parametrize(
        ("host", "port", "sentence"),
        [
            ("", 8642, EMPTY_HOST),
            ("127.0.0.1", 0, BAD_PORT),
            ("127.0.0.1", -1, BAD_PORT),
            ("127.0.0.1", 65536, BAD_PORT),
        ],
    )
    def test_empty_host_and_port_out_of_range_are_refused_before_the_load(self, route, host, port, sentence):
        # The missing extra must not hide the mistake.
        server = StandInServer(load_error=ImportError("No module named 'uvicorn'"))

        assert serve(server, host, port, route) == failure(sentence)
        assert server.calls == []


class TestServerFailure:
    @pytest.mark.parametrize("error", [ImportError("cannot import name"), ModuleNotFoundError("No module named 'x'")])
    def test_import_error_of_the_load_is_the_missing_extra(self, error):
        server = StandInServer(load_error=error)

        assert serve(server) == failure("waypoint-web extra is not installed")
        assert MISSING_EXTRA_ERROR == "waypoint-web extra is not installed"
        assert server.calls == ["load"]

    @pytest.mark.parametrize(
        "error",
        [
            pytest.param(OSError(errno.EADDRINUSE, "Address already in use"), id="address in use"),
            pytest.param(PermissionError(errno.EACCES, "Permission denied"), id="port not allowed"),
            pytest.param(UnicodeError("label empty or too long"), id="malformed host"),
            pytest.param(SystemExit(1), id="exit 1"),
            pytest.param(SystemExit(3), id="exit 3"),
            pytest.param(SystemExit(0), id="exit 0"),
            pytest.param(SystemExit(), id="exit without a code"),
        ],
    )
    @pytest.mark.parametrize(("host", "port"), [("127.0.0.1", 8642), ("a..b", 80)])
    def test_server_that_cannot_start_is_a_failure_with_host_and_port(self, error, host, port):
        server = StandInServer(start_error=error)

        assert serve(server, host, port) == failure(f"The server did not start on {host}:{port}.")
        assert server.calls == ["load", (host, port)]

    def test_keyboard_interrupt_is_no_failed_start(self):
        server = StandInServer(start_error=KeyboardInterrupt())
        outcome = STOPPED

        # The contract does not say who handles Ctrl-C: it may leave the command or end it normally.
        with suppress(KeyboardInterrupt):
            outcome = serve(server)

        assert outcome == STOPPED
        assert server.calls == ["load", ("127.0.0.1", 8642)]
