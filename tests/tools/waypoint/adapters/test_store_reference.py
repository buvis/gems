"""Waypoint and the reference script work on one decision store, in both directions."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import pytest

REFERENCE = Path(__file__).parents[1] / "fixtures" / "reference" / "decision-inbox.mjs"
WAYPOINT_COLUMNS = {"project", "answered"}
TIMEOUT = 60


@dataclass(frozen=True)
class Program:
    """One of the two programs, bound to the store of the test."""

    argv: list[str]
    env: dict[str, str]
    cwd: Path

    def run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [*self.argv, *args],
            env=self.env,
            cwd=self.cwd,
            capture_output=True,
            encoding="utf-8",
            timeout=TIMEOUT,
            check=False,
        )

    def result(self, *args: str):
        completed = self.run(*args)
        assert completed.returncode == 0, completed.stderr
        return json.loads(completed.stdout)

    def refusal(self, *args: str) -> str:
        completed = self.run(*args)
        assert completed.returncode == 1, completed.stdout
        assert completed.stdout == ""
        return completed.stderr


def _stop_without_node(reason: str) -> None:
    """Skip, or fail when the run must prove the compatibility."""
    if os.environ.get("WAYPOINT_REFERENCE") == "1":
        pytest.fail(reason)
    pytest.skip(reason)


@pytest.fixture(scope="session")
def node_argv() -> list[str]:
    """Find the real Node binary while HOME is still the real one: node can be a mise shim."""
    shim = shutil.which("node")
    if shim is None:
        _stop_without_node("node is not on PATH")
    env = os.environ.copy()
    found = subprocess.run(
        [shim, "-p", "process.execPath"], env=env, capture_output=True, encoding="utf-8", timeout=TIMEOUT, check=False
    )
    if found.returncode != 0:
        _stop_without_node(f"node does not run: {found.stderr}")
    for flags in ([], ["--experimental-sqlite"]):
        argv = [found.stdout.strip(), "--disable-warning=ExperimentalWarning", *flags]
        probe = subprocess.run(
            [*argv, "-e", 'require("node:sqlite")'], env=env, capture_output=True, timeout=TIMEOUT, check=False
        )
        if probe.returncode == 0:
            return argv
    _stop_without_node("node has no node:sqlite, version 22.5 or later is necessary")


@pytest.fixture
def store(tmp_path) -> Path:
    return tmp_path / "herdr-app" / "decisions.sqlite"


@pytest.fixture
def env(tmp_path, store) -> dict[str, str]:
    return os.environ.copy() | {
        "XDG_STATE_HOME": str(tmp_path),
        "BUVIS_WAYPOINT_DECISION_STORE": str(store),
        "HC_TERMINAL_ID": "t42",
        # The real updater must not run from a test.
        "BUVIS_DEV_MODE": "1",
    }


@pytest.fixture
def reference(node_argv, env, tmp_path) -> Program:
    return Program([*node_argv, str(REFERENCE)], env, tmp_path)


@pytest.fixture
def waypoint(node_argv, env, tmp_path) -> Program:
    """Waypoint, only with a usable Node: every test of this file is part of one proof."""
    return Program([sys.executable, "-m", "waypoint", "decision"], env, tmp_path)


def _columns(store: Path) -> set[str]:
    connection = sqlite3.connect(store)
    try:
        return {row[1] for row in connection.execute("PRAGMA table_info(requests)")}
    finally:
        connection.close()


def _start_wait(waypoint: Program, request_id: str, trace: Path) -> subprocess.Popen[str]:
    """Start `wait` and return when it has loaded the store module, the last step before it reads.

    The import trace of Python on stderr is the signal, so no fixed sleep is necessary.
    """
    with trace.open("w", encoding="utf-8") as stderr:
        process = subprocess.Popen(
            [*waypoint.argv, "wait", request_id, "30"],
            env=waypoint.env | {"PYTHONPROFILEIMPORTTIME": "1"},
            cwd=waypoint.cwd,
            stdout=subprocess.PIPE,
            stderr=stderr,
            encoding="utf-8",
        )
    deadline = time.monotonic() + TIMEOUT
    while "waypoint.adapters.store" not in trace.read_text(encoding="utf-8"):
        if process.poll() is not None or time.monotonic() > deadline:
            process.kill()
            process.communicate()
            pytest.fail("wait did not reach the store: " + trace.read_text(encoding="utf-8")[-500:])
        time.sleep(0.02)
    return process


class TestOneStoreForBothPrograms:
    def test_waypoint_answers_request_of_reference(self, reference, waypoint):
        asked = reference.result("ask", "Release date", "Tuesday or Thursday?")
        request = reference.result("read", asked["id"])
        assert waypoint.result("pending") == [request | {"project": None, "answered": None}]

        answered = waypoint.result("reply", asked["id"], "1", "Tuesday.\nStart at 09:00.")

        assert answered == request | {
            "state": "answered",
            "reply": "Tuesday.\nStart at 09:00.",
            "project": None,
            "answered": answered["answered"],
        }
        assert reference.result("read", asked["id"]) == answered
        assert reference.result("wait", asked["id"], "1") == answered
        assert reference.result("pending") == []

    def test_reference_answers_request_of_waypoint(self, reference, waypoint):
        asked = waypoint.result("ask", "Retry policy", "One retry or two?")
        assert asked == {"id": asked["id"], "state": "pending"}
        request = waypoint.result("read", asked["id"])
        assert request["terminal"] == "t42"
        assert request["messages"] == ["One retry or two?"]
        assert reference.result("pending") == [request]

        answered = reference.result("reply", asked["id"], "1", "Two retries.")

        assert answered == request | {"state": "answered", "reply": "Two retries."}
        assert waypoint.result("read", asked["id"]) == answered
        assert waypoint.result("wait", asked["id"], "1") == answered
        assert waypoint.result("pending") == []

    def test_reference_reads_store_after_waypoint_added_columns(self, reference, waypoint, store):
        first = reference.result("ask", "Release date", "Tuesday or Thursday?")
        before = reference.result("read", first["id"])
        assert not WAYPOINT_COLUMNS & _columns(store)

        second = waypoint.result("ask", "Retry policy", "One retry or two?")
        assert _columns(store) >= WAYPOINT_COLUMNS

        assert reference.result("read", first["id"]) == before | {"project": None, "answered": None}
        assert reference.result("read", second["id"]) == waypoint.result("read", second["id"])
        third = reference.result("ask", "Log format", "Text or JSON?")
        pending = reference.result("pending")
        assert [request["id"] for request in pending] == [first["id"], second["id"], third["id"]]
        assert waypoint.result("pending") == pending
        appended = reference.result("append", second["id"], "The limit is ten seconds.")
        assert appended["messages"] == ["One retry or two?", "The limit is ten seconds."]
        assert waypoint.result("read", second["id"]) == appended


class TestStepsOfTheReferenceTests:
    def test_agent_retrieves_its_reply_by_id(self, waypoint, tmp_path):
        """an agent retrieves its reply by ID after the user acts"""
        assert waypoint.result("pending") == []
        request_id = waypoint.result("ask", "Release date", "Tuesday or Thursday?")["id"]
        other = waypoint.result("ask", "Retry policy", "One retry or two?")
        request = waypoint.result("pending")[0]
        assert request["terminal"] == "t42"
        assert request["messages"] == ["Tuesday or Thursday?"]

        waiting = _start_wait(waypoint, request_id, tmp_path / "wait.log")
        try:
            replied = waypoint.result("reply", request_id, "1", "Tuesday.\nStart at 09:00.")
            stdout, _ = waiting.communicate(timeout=TIMEOUT)
        finally:
            waiting.kill()
            waiting.wait(timeout=TIMEOUT)

        assert waiting.returncode == 0
        answered = json.loads(stdout)
        assert answered == replied
        assert answered["id"] == request_id
        assert answered["reply"] == "Tuesday.\nStart at 09:00."
        assert answered["state"] == "answered"
        assert [request["id"] for request in waypoint.result("pending")] == [other["id"]]

    def test_follow_up_prevents_resolving_a_stale_view(self, waypoint):
        """a follow-up keeps the thread and prevents resolving a stale view"""
        request_id = waypoint.result("ask", "Release date", "Tuesday or Thursday?")["id"]
        waypoint.result("append", request_id, "Thursday has a maintenance window.")
        assert "request changed" in waypoint.refusal("reply", request_id, "1", "Thursday")
        assert "request changed" in waypoint.refusal("dismiss", request_id, "1")
        updated = waypoint.result("read", request_id)
        assert updated["messages"] == ["Tuesday or Thursday?", "Thursday has a maintenance window."]
        assert updated["state"] == "pending"
        assert waypoint.result("dismiss", request_id, str(updated["revision"]))["state"] == "dismissed"
        assert "no longer pending" in waypoint.refusal("append", request_id, "Another update")
        assert waypoint.result("pending") == []
