"""Connection limit and header deadline of the waypoint web server, over real sockets on 127.0.0.1."""

from __future__ import annotations

import asyncio
import logging
import socket
import struct
import threading
import time
from http.client import HTTPResponse

import pytest

pytest.importorskip("uvicorn")

import uvicorn
from waypoint.adapters.web import _protocol

# Upper limit of each wait. It is below the real deadline of 10 seconds, so that a server that ignores
# the patched deadline fails the test.
WAIT_SECONDS = 5
DEADLINE = 0.5
# Clearly past DEADLINE, for the work that the deadline must not cut.
PAST_DEADLINE = 1.2
# A timer of an event loop can fire some milliseconds early.
EARLY = 0.9
CHUNKS = [f"part {number};".encode() for number in range(6)]


class RecordingHandler(logging.Handler):
    """Keep the text of each warning and error."""

    def __init__(self):
        super().__init__(logging.WARNING)
        self.messages = []

    def emit(self, record):
        self.messages.append(self.format(record))


class LoopbackServer:
    """uvicorn with ``BoundedProtocol`` and a small app, in a thread, on a free port of 127.0.0.1."""

    def __init__(self):
        self.paths = []
        self.log = RecordingHandler()
        self._clients = []
        self._listener = socket.create_server(("127.0.0.1", 0))
        self._address = self._listener.getsockname()
        config = uvicorn.Config(
            self._app,
            interface="asgi3",
            http=_protocol.BoundedProtocol,
            ws="none",
            lifespan="off",
            log_config=None,
            timeout_keep_alive=30,
            timeout_graceful_shutdown=2,
        )
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, args=([self._listener],), daemon=True)

    async def _app(self, scope, receive, send):
        """Answer with the method, the path and the body. ``/slow`` and ``/stream`` go on past the deadline."""
        self.paths.append(scope["path"])
        body, more = b"", True
        while more:
            message = await receive()
            body += message.get("body", b"")
            more = message.get("more_body", False)
        if scope["path"] == "/slow":
            await asyncio.sleep(PAST_DEADLINE)
        if scope["path"] == "/stream":
            await send({"type": "http.response.start", "status": 200, "headers": []})
            for chunk in CHUNKS:
                await send({"type": "http.response.body", "body": chunk, "more_body": True})
                await asyncio.sleep(PAST_DEADLINE / len(CHUNKS))
            await send({"type": "http.response.body", "body": b"end"})
            return
        answer = f"{scope['method']} {scope['path']} ".encode() + body
        headers = [(b"content-length", str(len(answer)).encode())]
        await send({"type": "http.response.start", "status": 200, "headers": headers})
        await send({"type": "http.response.body", "body": answer})

    def start(self):
        for name in ("uvicorn.error", "asyncio"):
            logging.getLogger(name).addHandler(self.log)
        self._thread.start()
        wait_until(lambda: self._server.started)

    def stop(self):
        for client in self._clients:
            client.close()
        self._server.should_exit = True
        if self._thread.ident is not None:
            self._thread.join(2 * WAIT_SECONDS)
        self._listener.close()
        for name in ("uvicorn.error", "asyncio"):
            logging.getLogger(name).removeHandler(self.log)
        assert not self._thread.is_alive()

    def connect(self):
        client = socket.create_connection(self._address, timeout=WAIT_SECONDS)
        self._clients.append(client)
        return client

    def wait_for_connections(self, count):
        """Wait until the server itself knows exactly this number of connections."""
        wait_until(lambda: len(self._server.server_state.connections) == count)


def wait_until(condition):
    limit = time.monotonic() + WAIT_SECONDS
    while not condition():
        assert time.monotonic() < limit, "the server did not reach the expected state in time"
        time.sleep(0.01)


def request_for(path):
    return f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n".encode()


def read_answer(client):
    """Read one complete answer. An answer that is cut raises an error."""
    response = HTTPResponse(client)
    response.begin()
    return response.status, response.read()


def ask(client, path):
    client.sendall(request_for(path))
    return read_answer(client)


def read_until_closed(client):
    """Return all bytes that arrive before the server closes. A connection that stays open raises TimeoutError."""
    received = b""
    try:
        while data := client.recv(4096):
            received += data
    except (ConnectionResetError, BrokenPipeError):
        pass
    return received


@pytest.fixture
def set_limits(monkeypatch):
    def change(*, connections=None, seconds=None):
        if connections is not None:
            monkeypatch.setattr(_protocol, "MAX_CONNECTIONS", connections)
        if seconds is not None:
            monkeypatch.setattr(_protocol, "HEADER_SECONDS", seconds)

    return change


@pytest.fixture
def server(set_limits):
    running = LoopbackServer()
    try:
        running.start()
        yield running
    finally:
        running.stop()


def test_real_limits_are_100_connections_and_10_seconds():
    assert (_protocol.MAX_CONNECTIONS, _protocol.HEADER_SECONDS) == (100, 10)


class TestConnectionLimit:
    @pytest.mark.parametrize("limit", [1, 3])
    def test_connection_above_the_limit_is_closed_without_an_answer(self, server, set_limits, limit):
        set_limits(connections=limit)
        allowed = [server.connect() for _ in range(limit)]
        for number, client in enumerate(allowed):
            assert ask(client, f"/first/{number}") == (200, f"GET /first/{number} ".encode())

        # The client sends nothing, so an answer of the server cannot get lost in a connection reset.
        assert read_until_closed(server.connect()) == b""

        for number, client in enumerate(allowed):
            assert ask(client, f"/second/{number}") == (200, f"GET /second/{number} ".encode())

    def test_connections_without_a_request_count_and_the_last_place_works(self, server, set_limits):
        set_limits(connections=3)
        for _ in range(2):
            server.connect()
        server.wait_for_connections(2)

        last = server.connect()

        assert ask(last, "/last") == (200, b"GET /last ")
        assert read_until_closed(server.connect()) == b""
        assert ask(last, "/again") == (200, b"GET /again ")

    def test_request_above_the_limit_does_not_reach_the_app(self, server, set_limits):
        set_limits(connections=1)
        allowed = server.connect()
        assert ask(allowed, "/allowed") == (200, b"GET /allowed ")

        refused = server.connect()
        try:
            refused.sendall(request_for("/refused"))
        except (ConnectionResetError, BrokenPipeError):
            pass  # The server was faster than the client.

        assert read_until_closed(refused) == b""
        assert ask(allowed, "/allowed/again") == (200, b"GET /allowed/again ")
        assert server.paths == ["/allowed", "/allowed/again"]
        assert server.log.messages == []

    def test_all_connections_above_the_limit_are_closed(self, server, set_limits):
        set_limits(connections=2)
        allowed = [server.connect() for _ in range(2)]
        server.wait_for_connections(2)

        refused = [server.connect() for _ in range(5)]

        assert [read_until_closed(client) for client in refused] == [b""] * 5
        assert [ask(client, "/alive") for client in allowed] == [(200, b"GET /alive ")] * 2

    def test_place_is_free_again_after_a_connection_closes(self, server, set_limits):
        set_limits(connections=2)
        leaving, staying = server.connect(), server.connect()
        server.wait_for_connections(2)
        for _ in range(3):
            assert read_until_closed(server.connect()) == b""

        leaving.close()
        server.wait_for_connections(1)

        assert ask(server.connect(), "/new") == (200, b"GET /new ")
        assert ask(staying, "/staying") == (200, b"GET /staying ")
        assert read_until_closed(server.connect()) == b""


class TestHeaderDeadline:
    @pytest.mark.parametrize(
        ("sent", "seconds"),
        [
            pytest.param(b"", 0.4, id="nothing"),
            pytest.param(b"GET /al", 0.9, id="half a request line"),
            pytest.param(b"GET /alpha HTTP/1.1\r\nHost: 127.0.0.1\r\n", 0.6, id="no final blank line"),
        ],
    )
    def test_stalled_headers_are_closed_after_the_deadline(self, server, set_limits, sent, seconds):
        set_limits(seconds=seconds)
        start = time.monotonic()
        client = server.connect()
        client.sendall(sent)

        assert read_until_closed(client) == b""

        assert time.monotonic() - start >= seconds * EARLY
        assert server.paths == []

    def test_slow_header_bytes_do_not_extend_the_deadline(self, server, set_limits):
        set_limits(seconds=DEADLINE)
        start = time.monotonic()
        client = server.connect()
        client.sendall(b"GET /alpha HTTP/1.1\r\nX-Slow: ")
        client.settimeout(0.05)

        closed = False
        while not closed and time.monotonic() - start < WAIT_SECONDS:
            try:
                client.sendall(b"a")
                assert client.recv(4096) == b""
                closed = True
            except TimeoutError:
                continue
            except (ConnectionResetError, BrokenPipeError):
                closed = True

        assert closed
        assert time.monotonic() - start >= DEADLINE * EARLY
        assert server.paths == []

    def test_headers_that_are_complete_in_time_get_an_answer(self, server, set_limits):
        set_limits(seconds=3)
        client = server.connect()
        for part in (b"GET /in", b"-time HTTP/1.1\r\n", b"Host: 127.0.0.1\r\n"):
            client.sendall(part)
            time.sleep(0.05)
        client.sendall(b"\r\n")

        assert read_answer(client) == (200, b"GET /in-time ")

    @pytest.mark.parametrize(
        ("path", "answer"),
        [("/slow", b"GET /slow "), ("/stream", b"".join(CHUNKS) + b"end")],
    )
    def test_answer_that_is_slower_than_the_deadline_is_not_cut(self, server, set_limits, path, answer):
        set_limits(seconds=DEADLINE)
        start = time.monotonic()

        assert ask(server.connect(), path) == (200, answer)

        assert time.monotonic() - start > DEADLINE

    def test_body_that_arrives_after_the_deadline_is_not_cut(self, server, set_limits):
        set_limits(seconds=DEADLINE)
        client = server.connect()
        client.sendall(b"POST /upload HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 10\r\n\r\nearly")
        time.sleep(PAST_DEADLINE)
        client.sendall(b"-late")

        assert read_answer(client) == (200, b"POST /upload early-late")

    def test_second_request_works_after_the_deadline_of_the_first(self, server, set_limits):
        set_limits(seconds=DEADLINE)
        client = server.connect()
        assert ask(client, "/first") == (200, b"GET /first ")
        time.sleep(PAST_DEADLINE)

        assert ask(client, "/second") == (200, b"GET /second ")

    def test_client_that_leaves_before_the_deadline_causes_no_error(self, server, set_limits):
        set_limits(seconds=DEADLINE)
        polite, rude = server.connect(), server.connect()
        polite.sendall(b"GET /al")
        rude.sendall(b"GET /al")
        polite.close()
        # Without the linger time, the close resets the connection.
        rude.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        rude.close()
        time.sleep(PAST_DEADLINE)
        server.wait_for_connections(0)

        assert ask(server.connect(), "/after") == (200, b"GET /after ")
        assert server.log.messages == []


def test_normal_request_works_after_refused_and_stalled_connections(server, set_limits):
    set_limits(connections=2, seconds=2 * DEADLINE)
    stalled = [server.connect() for _ in range(2)]
    server.wait_for_connections(2)
    refused = server.connect()

    assert read_until_closed(refused) == b""
    # The limit closed it, not the deadline: the stalled connections are still there.
    server.wait_for_connections(2)
    assert [read_until_closed(client) for client in stalled] == [b"", b""]
    server.wait_for_connections(0)

    clients = [server.connect() for _ in range(2)]
    assert [ask(client, "/normal") for client in clients] == [(200, b"GET /normal ")] * 2
    assert server.log.messages == []
