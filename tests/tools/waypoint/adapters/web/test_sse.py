"""The event stream of the waypoint web app, and the stop of the server while a stream is open.

``TestClient`` returns only when an answer is complete, so ``Stream`` calls the app as an ASGI function.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import asynccontextmanager, contextmanager
from dataclasses import replace

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("uvicorn")
pytest.importorskip("httpx2")

import httpx2
import uvicorn
from waypoint.adapters.web import _actions, _sse
from waypoint.adapters.web._auth import make_cookie
from waypoint.adapters.web._protocol import BoundedProtocol
from waypoint.adapters.web.app import create_app

from tests.tools.waypoint.adapters.web.conftest import (
    BASE_URL,
    WAIT_SECONDS,
    in_event_loop,
    make_state,
    runs_on_event_loop,
    until,
    until_no_other_task,
)
from tests.tools.waypoint.adapters.web.test_protocol import (
    RecordingHandler,
    read_answer,
    read_until_closed,
    wait_until,
)

EVENT = b'event: change\ndata: {"topics": ["inbox"]}\n\n'
KEEP_ALIVE = b": keep-alive\n\n"
REPLY = "/api/actions/decision_reply"
DISMISS = "/api/actions/decision_dismiss"
POLL = 0.02
# Longer than any test, so that no event comes from the poll.
NO_POLL = 60
# A timer of an event loop can fire some milliseconds early.
EARLY = 0.9
# What a slow machine may add to the whole of some intervals. It is less than these intervals themselves for
# the longest time, so that a line at half the speed is too late.
SLACK = 0.5

# Prints the number of shared routes, and if two new apps leave them as they are. It needs a new interpreter:
# in this one another test can have made the first app.
ROUTES_CHILD = """
import sys
from pathlib import Path

from waypoint.adapters.token_file import TokenFile
from waypoint.adapters.web._auth import AppState
from waypoint.adapters.web.app import api_router, create_app
from waypoint.settings import WaypointSettings

folder = Path(sys.argv[1])
before = list(api_router.routes)
for name in ("one", "two"):
    settings = WaypointSettings(state_dir=folder / name)
    create_app(AppState(settings=settings, token_file=TokenFile(settings.state_dir / "serve-token")))
after = list(api_router.routes)
print(len(before) > 0, [id(route) for route in after] == [id(route) for route in before])
"""


def ask(store, title="Colour"):
    return store.ask(title, "Which one?", terminal=None, project=None)


def make_app(state, poll_seconds):
    return create_app(replace(state, poll_seconds=poll_seconds))


def cookie_for(token):
    return f"waypoint_login={make_cookie(token)}"


def make_poster(app, cookie):
    """An HTTP client for complete answers, in the event loop of the caller."""
    headers = {"cookie": cookie}
    return httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url=BASE_URL, headers=headers)


class Stream:
    """One client of ``/api/events``. It can leave at once, and it can stop to take what the app sends."""

    def __init__(self, app, cookie, *, gone=False, paused=False):
        self.sent = []
        self.is_blocked = False
        self._app = app
        self._cookie = cookie
        self._request = [] if gone else [{"type": "http.request", "body": b"", "more_body": False}]
        self._gone = asyncio.Event()
        self._free = asyncio.Event()
        if gone:
            self._gone.set()
        if not paused:
            self._free.set()
        self.task = asyncio.create_task(self._run())

    async def _run(self):
        headers = [(b"host", b"127.0.0.1")]
        if self._cookie is not None:
            headers.append((b"cookie", self._cookie.encode()))
        scope = {
            "type": "http",
            # The version that uvicorn gives.
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/api/events",
            "raw_path": b"/api/events",
            "root_path": "",
            "query_string": b"",
            "headers": headers,
            "client": ("127.0.0.1", 50000),
            "server": ("127.0.0.1", 80),
        }
        await self._app(scope, self._receive, self._send)

    async def _receive(self):
        if self._request:
            return self._request.pop()
        await self._gone.wait()
        return {"type": "http.disconnect"}

    async def _send(self, message):
        if not self._free.is_set():
            self.is_blocked = True
            await self._free.wait()
        self.sent.append(message)

    @property
    def status(self):
        return self.sent[0]["status"]

    @property
    def content_types(self):
        return [value for name, value in self.sent[0]["headers"] if name.lower() == b"content-type"]

    @property
    def body(self):
        return b"".join(message.get("body", b"") for message in self.sent)

    def pause(self):
        self._free.clear()

    def resume(self):
        self._free.set()

    async def shows(self, body):
        await until(lambda: self.body == body)

    async def ends(self):
        await asyncio.wait_for(self.task, WAIT_SECONDS)

    async def leave(self):
        self._gone.set()
        await self.ends()


@asynccontextmanager
async def open_stream(app, cookie):
    """Give a stream whose headers are there. The client leaves at the end."""
    stream = Stream(app, cookie)
    try:
        await until(lambda: stream.sent or stream.task.done())
        yield stream
    finally:
        await stream.leave()


class Connections:
    """All connections to a store. Those of a worker thread are counted, and can fail or block."""

    def __init__(self):
        self.reads = 0
        self.error = None
        self.gate = None
        self._connect = sqlite3.connect

    def open(self, *args, **kwargs):
        if not runs_on_event_loop():
            self.reads += 1
            if self.gate is not None:
                self.gate.wait(WAIT_SECONDS)
            if self.error is not None:
                raise self.error
        return self._connect(*args, **kwargs)

    async def next_polls(self):
        """Wait until the poll has read and compared the present state."""
        count = self.reads + 3
        await until(lambda: self.reads >= count)


@pytest.fixture
def connections(monkeypatch):
    connections = Connections()
    monkeypatch.setattr(sqlite3, "connect", connections.open)
    return connections


@pytest.fixture
def cookie(token):
    return cookie_for(token)


class TestAnswer:
    @in_event_loop
    async def test_events_need_login(self, state, token, store, connections):
        ask(store)
        old = cookie_for(token)
        new = cookie_for(state.token_file.rotate())
        app = make_app(state, POLL)

        for refused in (None, old, cookie_for(token[:-1]), "waypoint_login="):
            async with open_stream(app, refused) as stream:
                await stream.ends()
                assert (stream.status, json.loads(stream.body)) == (401, {"error": "login"})
        assert connections.reads == 0

        async with open_stream(app, new) as stream:
            assert stream.status == 200

    @in_event_loop
    async def test_stream_says_nothing_before_the_first_change(self, state, store, cookie, connections):
        ask(store)
        async with open_stream(make_app(state, POLL), cookie) as stream:
            assert stream.status == 200
            assert [value.split(b";")[0] for value in stream.content_types] == [b"text/event-stream"]

            await connections.next_polls()

            assert stream.body == b""
            assert not stream.task.done()

    @in_event_loop
    async def test_headers_wait_for_the_first_read(self, state, store, cookie, connections):
        ask(store)
        connections.gate = threading.Event()
        stream = Stream(make_app(state, POLL), cookie)
        await until(lambda: connections.reads == 1)
        # Time for headers that do not wait.
        await asyncio.sleep(0.05)
        assert stream.sent == []

        connections.gate.set()

        await until(lambda: stream.sent)
        ask(store, "Size")
        await stream.shows(EVENT)
        await stream.leave()


class TestChange:
    @in_event_loop
    async def test_new_decision_sends_change(self, state, store, cookie, connections):
        async with open_stream(make_app(state, POLL), cookie) as stream:
            first = ask(store)
            await stream.shows(EVENT)
            ask(store, "Size")
            await stream.shows(EVENT * 2)
            # A new revision, with the same ids.
            store.append(first, "Or no colour?")
            await stream.shows(EVENT * 3)
            store.append(first, "Or two of them?")
            await stream.shows(EVENT * 4)
            store.reply(first, 3, "Blue")
            await stream.shows(EVENT * 5)

            await connections.next_polls()
            assert stream.body == EVENT * 5

    @in_event_loop
    async def test_action_sends_change_at_once(self, state, store, cookie):
        first, second = ask(store), ask(store, "Size")
        app = make_app(state, NO_POLL)
        # In this mode the loop raises an error when another thread wakes one of its tasks.
        asyncio.get_running_loop().set_debug(True)

        async with open_stream(app, cookie) as one, open_stream(app, cookie) as two, make_poster(app, cookie) as poster:
            response = await poster.post(REPLY, json={"id": first, "revision": 1, "text": "Blue"})
            assert response.status_code == 200
            await one.shows(EVENT)
            await two.shows(EVENT)

            response = await poster.post(DISMISS, json={"id": second, "revision": 1})
            assert response.status_code == 200
            await one.shows(EVENT * 2)
            await two.shows(EVENT * 2)

    @pytest.mark.parametrize(
        ("path", "changes", "status"),
        [
            pytest.param(REPLY, {"revision": 2, "text": "Blue"}, 422, id="reply to another revision"),
            pytest.param(REPLY, {"id": "unknown", "text": "Blue"}, 422, id="reply to an unknown request"),
            pytest.param(DISMISS, {"revision": 2}, 422, id="dismiss another revision"),
            pytest.param(f"{DISMISS}ed", {}, 404, id="unknown action"),
        ],
    )
    @in_event_loop
    async def test_refused_action_sends_no_event(self, state, store, cookie, path, changes, status):
        body = {"id": ask(store), "revision": 1}
        app = make_app(state, NO_POLL)
        async with app.state.changes.client() as client, make_poster(app, cookie) as poster:
            # An event is there before its answer, so there is nothing to wait for.
            assert (await poster.post(path, json={**body, **changes})).status_code == status
            assert (client.topics, client.wake.is_set()) == (set(), False)

            assert (await poster.post(DISMISS, json=body)).status_code == 200
            assert (client.topics, client.wake.is_set()) == ({"inbox"}, True)

    @pytest.mark.parametrize("path", [REPLY, DISMISS])
    @pytest.mark.parametrize(
        ("content", "status"),
        [
            pytest.param(b"[]", 422, id="list"),
            pytest.param(b"no JSON", 422, id="no JSON"),
            pytest.param(None, 413, id="too large"),
        ],
    )
    @in_event_loop
    async def test_action_with_a_refused_body_sends_no_event(self, state, store, cookie, path, content, status):
        body = json.dumps({"id": ask(store), "revision": 1, **({"text": "Blue"} if path == REPLY else {})}).encode()
        if content is None:
            # Without its last byte this is a good body.
            content = body.ljust(_actions.ACTION_BODY_LIMIT + 1)
        app = make_app(state, NO_POLL)
        async with app.state.changes.client() as client, make_poster(app, cookie) as poster:
            assert (await poster.post(path, content=content)).status_code == status
            assert (client.topics, client.wake.is_set()) == (set(), False)

            assert (await poster.post(path, content=body)).status_code == 200
            assert (client.topics, client.wake.is_set()) == ({"inbox"}, True)

    @in_event_loop
    async def test_action_reaches_the_clients_of_its_own_app_only(self, state, store, cookie, tmp_path):
        app, other = make_app(state, NO_POLL), make_app(make_state(tmp_path / "other"), NO_POLL)
        body = {"id": ask(store), "revision": 1}
        async with app.state.changes.client() as own, other.state.changes.client() as foreign:
            async with make_poster(app, cookie) as poster:
                assert (await poster.post(DISMISS, json=body)).status_code == 200

            assert (own.topics, foreign.topics) == ({"inbox"}, set())

    @in_event_loop
    async def test_store_that_fails_and_works_again_sends_change_each_time(self, state, store, cookie, connections):
        ask(store)
        async with open_stream(make_app(state, POLL), cookie) as stream:
            connections.error = sqlite3.OperationalError("disk I/O error")
            await stream.shows(EVENT)
            await connections.next_polls()
            assert stream.body == EVENT

            connections.error = None
            await stream.shows(EVENT * 2)

    @in_event_loop
    async def test_slow_client_gets_joined_topics_in_one_sorted_event(self, state, cookie):
        app = make_app(state, NO_POLL)
        async with open_stream(app, cookie) as stream:
            stream.pause()
            app.state.changes.notify(["inbox"])
            await until(lambda: stream.is_blocked)
            for topics in (["inbox"], ["zeta", "inbox"], ["alpha"]):
                app.state.changes.notify(topics)
                await asyncio.sleep(0)
            stream.resume()

            await stream.shows(EVENT + b'event: change\ndata: {"topics": ["alpha", "inbox", "zeta"]}\n\n')


def test_new_app_adds_nothing_to_the_shared_routes(tmp_path):
    done = subprocess.run(
        [sys.executable, "-c", ROUTES_CHILD, str(tmp_path / "apps")],
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
        cwd=tmp_path,
        capture_output=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )

    assert (done.returncode, done.stdout) == (0, "True True\n"), done.stderr


class TestPollOfTheApp:
    @in_event_loop
    async def test_no_client_means_no_store_read(self, state, store, cookie, connections):
        ask(store)
        app = make_app(state, POLL)
        async with make_poster(app, cookie) as poster:
            assert (await poster.get("/api/session")).status_code == 200
        await asyncio.sleep(5 * POLL)
        assert connections.reads == 0

        async with open_stream(app, cookie):
            await connections.next_polls()

        await until_no_other_task()
        reads = connections.reads
        await asyncio.sleep(5 * POLL)
        assert connections.reads == reads

    @pytest.mark.parametrize("paused", [False, True], ids=["before the answer", "before it takes the headers"])
    @in_event_loop
    async def test_poll_stops_when_the_client_leaves_before_the_first_part(
        self, state, store, cookie, connections, paused
    ):
        ask(store)
        stream = Stream(make_app(state, POLL), cookie, gone=not paused, paused=paused)
        if paused:
            await until(lambda: stream.is_blocked)

        await stream.leave()

        assert stream.body == b""
        assert connections.reads >= 1
        await until_no_other_task()
        reads = connections.reads
        await asyncio.sleep(5 * POLL)
        assert connections.reads == reads

    @in_event_loop
    async def test_client_that_leaves_during_its_first_read_is_gone(self, state, store, cookie, connections):
        ask(store)
        connections.gate = threading.Event()
        stream = Stream(make_app(state, POLL), cookie)
        await until(lambda: connections.reads == 1)
        leaving = asyncio.create_task(stream.leave())
        await asyncio.sleep(0)

        connections.gate.set()

        await asyncio.wait_for(leaving, WAIT_SECONDS)
        await until_no_other_task()


class TestRotatedToken:
    @in_event_loop
    async def test_stream_ends_without_the_event_after_the_rotation(self, state, cookie):
        app = make_app(state, NO_POLL)
        async with open_stream(app, cookie) as stream:
            app.state.changes.notify(["inbox"])
            await stream.shows(EVENT)

            state.token_file.rotate()
            app.state.changes.notify(["inbox"])

            await stream.ends()
            assert stream.body == EVENT
        await until_no_other_task()

    @in_event_loop
    async def test_stream_without_changes_ends_with_the_next_keep_alive(self, state, cookie, monkeypatch):
        monkeypatch.setattr(_sse, "KEEP_ALIVE_SECONDS", 0.2)
        async with open_stream(make_app(state, NO_POLL), cookie) as stream:
            await until(lambda: stream.body.startswith(KEEP_ALIVE))

            state.token_file.rotate()
            before = stream.body

            await stream.ends()
            assert stream.body == before


class TestKeepAlive:
    def test_real_time_is_15_seconds(self):
        assert _sse.KEEP_ALIVE_SECONDS == 15

    @pytest.mark.parametrize("seconds", [0.1, 0.3])
    @in_event_loop
    async def test_quiet_stream_gets_a_line_each_interval(self, state, cookie, monkeypatch, seconds):
        monkeypatch.setattr(_sse, "KEEP_ALIVE_SECONDS", seconds)
        start = time.monotonic()
        async with open_stream(make_app(state, NO_POLL), cookie) as stream:
            for count in (1, 2, 3):
                await until(lambda: stream.body.count(KEEP_ALIVE) >= count)
                lines = stream.body.count(KEEP_ALIVE)
                assert lines * seconds * EARLY <= time.monotonic() - start < count * seconds + SLACK
                assert stream.body == KEEP_ALIVE * lines

    @in_event_loop
    async def test_events_do_not_move_the_keep_alive_line(self, state, cookie, monkeypatch):
        seconds = 0.3
        monkeypatch.setattr(_sse, "KEEP_ALIVE_SECONDS", seconds)
        app = make_app(state, NO_POLL)
        start = time.monotonic()
        async with open_stream(app, cookie) as stream:
            while stream.body.count(KEEP_ALIVE) < 3:
                assert time.monotonic() - start < 3 * seconds + SLACK, "the changes hold up the keep-alive line"
                app.state.changes.notify(["inbox"])
                await asyncio.sleep(0.02)

            assert time.monotonic() - start >= 3 * seconds * EARLY
            assert stream.body.count(EVENT) > 2
            assert stream.body.replace(EVENT, b"").replace(KEEP_ALIVE, b"") == b""


class AppServer:
    """uvicorn with the web app, in a thread, on a free port of 127.0.0.1."""

    def __init__(self, app):
        self.log = RecordingHandler()
        self._clients = []
        self._listener = socket.create_server(("127.0.0.1", 0))
        self._address = self._listener.getsockname()
        config = uvicorn.Config(
            app, http=BoundedProtocol, ws="none", log_config=None, access_log=False, timeout_graceful_shutdown=3
        )
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, args=([self._listener],), daemon=True)

    def start(self):
        self._thread.start()
        wait_until(lambda: self._server.started)

    def ask_to_stop(self):
        self._server.should_exit = True

    def stop(self):
        """Stop the server, and give the seconds that this took."""
        start = time.monotonic()
        self.ask_to_stop()
        self._thread.join(WAIT_SECONDS)
        assert not self._thread.is_alive()
        return time.monotonic() - start

    def close(self):
        for client in self._clients:
            client.close()
        self._listener.close()

    def connect(self):
        client = socket.create_connection(self._address, timeout=WAIT_SECONDS)
        self._clients.append(client)
        return client

    def get(self, path, cookie):
        client = self.connect()
        client.sendall(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1\r\nCookie: {cookie}\r\n\r\n".encode())
        return client


@contextmanager
def running_server(app, monkeypatch):
    server = AppServer(app)
    with monkeypatch.context() as patch:
        for name in ("uvicorn.error", "asyncio"):
            logger = logging.getLogger(name)
            patch.setattr(logger, "handlers", [*logger.handlers, server.log])
        try:
            server.start()
            yield server
            server.stop()
        finally:
            server.ask_to_stop()
            server.close()


def read_until(client, end):
    """Read until these bytes arrive. A connection that is closed or silent before them fails the test."""
    received = b""
    while end not in received:
        data = client.recv(4096)
        assert data, f"the connection was closed after {received!r}"
        received += data
    return received


class TestStopOfTheServer:
    def test_server_stops_at_once_with_open_streams(self, state, store, cookie, monkeypatch):
        with running_server(make_app(state, POLL), monkeypatch) as server:
            streams = [server.get("/api/events", cookie) for _ in range(2)]
            for stream in streams:
                assert read_until(stream, b"\r\n\r\n").startswith(b"HTTP/1.1 200 ")
            # A connection without a request has no path.
            server.connect()
            ask(store)
            for stream in streams:
                read_until(stream, EVENT)

            # With a stream that holds up the stop, this takes the 3 seconds of the limit.
            assert server.stop() < 1.5

            for stream in streams:
                read_until_closed(stream)
            assert server.log.messages == []

    @pytest.mark.parametrize("path", ["/events/slow", "/slow", "/slow/events"])
    def test_stop_does_not_cut_the_answer_of_another_path(self, state, cookie, api_routes, monkeypatch, path):
        reached = threading.Event()

        @api_routes.get(path)
        async def slow():
            reached.set()
            await asyncio.sleep(0.5)
            return {"done": True}

        with running_server(make_app(state, POLL), monkeypatch) as server:
            client = server.get(f"/api{path}", cookie)
            assert reached.wait(WAIT_SECONDS)
            server.ask_to_stop()

            status, body = read_answer(client)

            assert (status, json.loads(body)) == (200, {"done": True})
            server.stop()
            assert server.log.messages == []
