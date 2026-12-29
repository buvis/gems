"""Shared fixtures for the tests of the waypoint web app.

The imports of the web app are local, so that this file stays importable without the ``waypoint-web``
extra. Each test module guards itself with ``pytest.importorskip``.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import subprocess
import time
from contextlib import closing
from functools import wraps

import pytest

BASE_URL = "http://127.0.0.1"
# Upper limit of each wait in an event loop.
WAIT_SECONDS = 5


def make_state(folder):
    """Build the state of an app with all its files below the folder. There is no token file yet."""
    from waypoint.adapters.token_file import TokenFile
    from waypoint.adapters.web._auth import AppState
    from waypoint.settings import WaypointSettings

    settings = WaypointSettings(state_dir=folder)
    return AppState(
        settings=settings, token_file=TokenFile(settings.state_dir / "serve-token"), build_dir=folder / "build"
    )


def make_client(app, **options):
    """Open an in-process client that shows a redirect as it is."""
    from starlette.testclient import TestClient

    return TestClient(app, **{"base_url": BASE_URL, "follow_redirects": False, **options})


def log_in(client, token):
    response = client.post("/api/login", json={"token": token})
    assert response.status_code == 204
    return response


def store_path(state):
    return state.settings.state_dir / "decisions.sqlite"


def set_messages(state, request_id, messages):
    """Put messages into the store as another writer does, a lone surrogate as a JSON escape."""
    with closing(sqlite3.connect(store_path(state))) as connection, connection:
        changed = connection.execute(
            "UPDATE requests SET messages = ? WHERE id = ?", (json.dumps(messages), request_id)
        ).rowcount
    assert changed == 1


def in_event_loop(test):
    """Run an ``async`` test in an event loop of its own, with a limit for the whole test."""

    async def run_with_limit(*args, **kwargs):
        async with asyncio.timeout(2 * WAIT_SECONDS):
            await test(*args, **kwargs)

    @wraps(test)
    def run(*args, **kwargs):
        asyncio.run(run_with_limit(*args, **kwargs))

    return run


async def until(condition):
    """Let the event loop go on until the condition is true. Fail when this takes too long."""
    limit = time.monotonic() + WAIT_SECONDS
    while not condition():
        assert time.monotonic() < limit, "the expected state did not come in time"
        await asyncio.sleep(0.005)


async def until_no_other_task():
    """Wait until the task of the caller is the only one of its event loop."""
    await until(lambda: asyncio.all_tasks() == {asyncio.current_task()})


@pytest.fixture
def state(tmp_path):
    return make_state(tmp_path / "waypoint")


@pytest.fixture
def token(state):
    return state.token_file.ensure()


@pytest.fixture
def client(state, token):
    """A client without a login."""
    from waypoint.adapters.web.app import create_app

    return make_client(create_app(state))


@pytest.fixture
def logged_in(client, token):
    log_in(client, token)
    return client


@pytest.fixture
def store(state):
    """The store that the app of ``client`` reads and changes."""
    from waypoint.dependencies import get_decision_store

    return get_decision_store(state.settings)


def runs_on_event_loop():
    """Tell if the thread of the caller runs an event loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


@pytest.fixture
def store_threads(monkeypatch):
    """Tell for each connection to a store if it was opened on the thread of an event loop."""
    connect = sqlite3.connect
    on_loop = []

    def record(*args, **kwargs):
        on_loop.append(runs_on_event_loop())
        return connect(*args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", record)
    return on_loop


@pytest.fixture
def process_threads(monkeypatch):
    """Tell for each start of a process if it was on the thread of an event loop."""
    start = subprocess.Popen.__init__
    on_loop = []

    def record(self, *args, **kwargs):
        on_loop.append(runs_on_event_loop())
        start(self, *args, **kwargs)

    monkeypatch.setattr(subprocess.Popen, "__init__", record)
    return on_loop


@pytest.fixture
def api_routes():
    """The shared ``api_router``. Routes that a test adds to it are gone after the test."""
    from waypoint.adapters.web.app import api_router

    before = list(api_router.routes)
    yield api_router
    api_router.routes[:] = before
