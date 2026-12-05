import os
import signal
import threading
import time
from pathlib import Path

import pytest
from engram import client
from engram.client import (
    EMBED_BATCH_SIZE,
    EMBED_MAX_CHARS,
    EmbeddingEntry,
    EmbeddingModelIdentityError,
    EmbeddingPreflightError,
    EmbeddingServerError,
    ServerLease,
    embed,
    ensure_served,
    preflight,
    stop_served,
)

from tests.tools.engram._embedding_server import (
    _embed_payloads,
    _free_port,
    _input_list,
    _MockEmbeddingServer,
)


@pytest.fixture
def mock_server():
    port = _free_port()
    server = _MockEmbeddingServer(port, model_id="test-model")
    server.start()
    yield server
    server.stop()


_STUB_LLAMA_SERVER = """#!/usr/bin/env python3
import http.server
import json
import sys

args = sys.argv[1:]


def _flag(name, default=None):
    if name in args:
        return args[args.index(name) + 1]
    return default


alias = _flag("--alias", "stub-model")
port = int(_flag("--port"))


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send(404, b"{}")

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n)
        payload = json.loads(raw) if raw else {}
        inputs = payload.get("input", [])
        if isinstance(inputs, str):
            inputs = [inputs]
        data = [
            {"index": i, "embedding": [0.1, 0.2, 0.3, 0.4], "object": "embedding"}
            for i in range(len(inputs))
        ]
        body = json.dumps({"object": "list", "model": alias, "data": data}).encode()
        self._send(200, body)


http.server.HTTPServer(("127.0.0.1", port), Handler).serve_forever()
"""


def _write_stub_llama_server(bin_dir: Path) -> Path:
    stub_path = bin_dir / "llama-server"
    stub_path.write_text(_STUB_LLAMA_SERVER)
    stub_path.chmod(0o755)
    return stub_path


_STUB_LLAMA_SERVER_NEVER_READY = """#!/usr/bin/env python3
import http.server
import sys

args = sys.argv[1:]


def _flag(name, default=None):
    if name in args:
        return args[args.index(name) + 1]
    return default


port = int(_flag("--port"))


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send_404(self):
        body = b"{}"
        self.send_response(404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send_404()

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(n)
        self._send_404()


http.server.HTTPServer(("127.0.0.1", port), Handler).serve_forever()
"""


def _write_never_ready_stub_llama_server(bin_dir: Path) -> Path:
    stub_path = bin_dir / "llama-server"
    stub_path.write_text(_STUB_LLAMA_SERVER_NEVER_READY)
    stub_path.chmod(0o755)
    return stub_path


_STUB_LLAMA_SERVER_IGNORES_SIGTERM = """#!/usr/bin/env python3
import http.server
import json
import signal
import sys

signal.signal(signal.SIGTERM, signal.SIG_IGN)

args = sys.argv[1:]


def _flag(name, default=None):
    if name in args:
        return args[args.index(name) + 1]
    return default


alias = _flag("--alias", "stub-model")
port = int(_flag("--port"))


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send(404, b"{}")

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n)
        payload = json.loads(raw) if raw else {}
        inputs = payload.get("input", [])
        if isinstance(inputs, str):
            inputs = [inputs]
        data = [
            {"index": i, "embedding": [0.1, 0.2, 0.3, 0.4], "object": "embedding"}
            for i in range(len(inputs))
        ]
        body = json.dumps({"object": "list", "model": alias, "data": data}).encode()
        self._send(200, body)


http.server.HTTPServer(("127.0.0.1", port), Handler).serve_forever()
"""


def _write_stub_llama_server_ignoring_sigterm(bin_dir: Path) -> Path:
    stub_path = bin_dir / "llama-server"
    stub_path.write_text(_STUB_LLAMA_SERVER_IGNORES_SIGTERM)
    stub_path.chmod(0o755)
    return stub_path


_STUB_LLAMA_SERVER_WRONG_MODEL_ID = """#!/usr/bin/env python3
import http.server
import json
import sys

args = sys.argv[1:]


def _flag(name, default=None):
    if name in args:
        return args[args.index(name) + 1]
    return default


port = int(_flag("--port"))


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send(404, b"{}")

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n)
        payload = json.loads(raw) if raw else {}
        inputs = payload.get("input", [])
        if isinstance(inputs, str):
            inputs = [inputs]
        data = [
            {"index": i, "embedding": [0.1, 0.2, 0.3, 0.4], "object": "embedding"}
            for i in range(len(inputs))
        ]
        body = json.dumps({"object": "list", "model": "wrong-model", "data": data}).encode()
        self._send(200, body)


http.server.HTTPServer(("127.0.0.1", port), Handler).serve_forever()
"""


def _write_stub_llama_server_wrong_model_id(bin_dir: Path) -> Path:
    stub_path = bin_dir / "llama-server"
    stub_path.write_text(_STUB_LLAMA_SERVER_WRONG_MODEL_ID)
    stub_path.chmod(0o755)
    return stub_path


# --- preflight ---


def test_preflight_raises_for_unreachable_endpoint():
    port = _free_port()
    entry = EmbeddingEntry(id="ghost-model", endpoint=f"http://127.0.0.1:{port}/v1")

    with pytest.raises(EmbeddingPreflightError) as excinfo:
        preflight(entry)

    message = str(excinfo.value)
    assert entry.endpoint in message
    assert entry.id in message


def test_preflight_raises_for_erroring_endpoint(mock_server):
    mock_server.responder = lambda payload: (500, b'{"error": "boom"}')
    entry = EmbeddingEntry(id=mock_server.model_id, endpoint=mock_server.base_url)

    with pytest.raises(EmbeddingPreflightError) as excinfo:
        preflight(entry)

    message = str(excinfo.value)
    assert entry.endpoint in message
    assert entry.id in message


def test_preflight_raises_model_identity_error_on_mismatch(mock_server):
    mock_server.model_id = "actual-model"
    entry = EmbeddingEntry(id="expected-model", endpoint=mock_server.base_url)

    with pytest.raises(EmbeddingModelIdentityError) as excinfo:
        preflight(entry)

    message = str(excinfo.value)
    assert "expected-model" in message
    assert "actual-model" in message


def test_preflight_times_out_on_hung_endpoint(mock_server, monkeypatch):
    monkeypatch.setattr(client, "EMBED_REQUEST_TIMEOUT_S", 0.3)

    def hang(payload):
        time.sleep(2.0)
        return 200, b"{}"

    mock_server.responder = hang
    entry = EmbeddingEntry(id=mock_server.model_id, endpoint=mock_server.base_url)

    start = time.monotonic()
    with pytest.raises(EmbeddingPreflightError):
        preflight(entry)
    elapsed = time.monotonic() - start

    assert elapsed < 1.5


# --- ensure_served / stop_served ---


def test_ensure_served_returns_unspawned_lease_for_healthy_endpoint(mock_server):
    entry = EmbeddingEntry(id=mock_server.model_id, endpoint=mock_server.base_url)

    lease = ensure_served(entry)

    assert lease == ServerLease(entry=entry, spawned=False, pid=None)


# --- regression: server ownership outlives the call that spawned it ---
# embed() calls ensure_served on every invocation. When the endpoint is already
# healthy the lease used to come back spawned=False, so embed() disowned a server
# it had started itself and refused to recycle it. Measured against the real
# backend: a degraded server survived un-recycled and killed the index run.


def test_ensure_served_still_leases_a_server_it_spawned_earlier_as_ours(
    tmp_path,
    monkeypatch,
):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _write_stub_llama_server(bin_dir)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")

    port = _free_port()
    entry = EmbeddingEntry(id="stub-model", endpoint=f"http://127.0.0.1:{port}/v1")

    first = ensure_served(entry)
    try:
        assert first.spawned is True
        second = ensure_served(entry)  # endpoint healthy now, but still ours
        assert second.spawned is True
        assert second.pid == first.pid
    finally:
        stop_served(first)


def test_ensure_served_disowns_a_stopped_server(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _write_stub_llama_server(bin_dir)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")

    port = _free_port()
    entry = EmbeddingEntry(id="stub-model", endpoint=f"http://127.0.0.1:{port}/v1")

    lease = ensure_served(entry)
    stop_served(lease)

    assert entry.endpoint not in client._spawned_pids_by_endpoint


# --- regression: a stale lease releases the replacement, not a dead pid ---
# embed() recycles a degraded server and keeps the fresh lease in a local, so the
# caller still holds the pre-recycle pid. Signalling that corpse left the
# replacement running; harness.run_harness holds a lease per candidate across a
# full scoring run, so it leaked a server for every candidate that recycled.


def test_stop_served_releases_the_replacement_when_the_lease_is_stale(monkeypatch):
    entry = EmbeddingEntry(id="stub-model", endpoint="http://127.0.0.1:9911/v1")
    stale_lease = ServerLease(entry=entry, spawned=True, pid=111111)

    # State after a recycle: we own the replacement, not the lease's pid.
    monkeypatch.setattr(client, "_spawned_processes", {})
    monkeypatch.setattr(client, "_spawned_pids_by_endpoint", {entry.endpoint: 222222})

    signalled: list[tuple[int, int]] = []
    monkeypatch.setattr(
        client.os,
        "kill",
        lambda pid, sig: signalled.append((pid, sig)),
    )

    stop_served(stale_lease)

    assert signalled == [(222222, signal.SIGTERM)]
    assert client._spawned_pids_by_endpoint == {}


def test_stop_served_is_a_noop_when_engram_owns_nothing_at_the_endpoint(monkeypatch):
    entry = EmbeddingEntry(id="stub-model", endpoint="http://127.0.0.1:9911/v1")
    lease = ServerLease(entry=entry, spawned=True, pid=111111)

    monkeypatch.setattr(client, "_spawned_processes", {})
    monkeypatch.setattr(client, "_spawned_pids_by_endpoint", {})

    signalled: list[tuple[int, int]] = []
    monkeypatch.setattr(
        client.os,
        "kill",
        lambda pid, sig: signalled.append((pid, sig)),
    )

    stop_served(lease)

    assert signalled == []


# --- regression: a sick server we own is reaped before its replacement spawns ---
# It still holds the port, so a replacement cannot bind and every readiness probe
# reaches the sick one until the deadline. Measured: the run died with "did not
# become ready ... HTTP Error 500" after burning the full 120s timeout.


def test_ensure_served_reaps_our_sick_server_before_spawning_a_replacement(
    tmp_path,
    monkeypatch,
):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stub = bin_dir / "llama-server"
    stub.write_text("#!/bin/sh\nexit 0\n")
    stub.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
    monkeypatch.setattr(client, "EMBED_REQUEST_TIMEOUT_S", 0.1)

    class _FakeProcess:
        def __init__(self, pid):
            self.pid = pid
            self.killed = False

        def poll(self):
            return None

        def terminate(self):
            """No-op: nothing was really spawned."""

        def kill(self):
            self.killed = True

        def wait(self, timeout=None):
            return 0

    sick = _FakeProcess(pid=911911)
    # Nothing is listening on this port, so preflight fails and ensure_served
    # takes its spawn path with a server it believes it owns.
    port = _free_port()
    entry = EmbeddingEntry(id="stub-model", endpoint=f"http://127.0.0.1:{port}/v1")

    monkeypatch.setattr(client, "_spawned_processes", {sick.pid: sick})
    monkeypatch.setattr(client, "_spawned_pids_by_endpoint", {entry.endpoint: sick.pid})
    monkeypatch.setattr(
        client.subprocess,
        "Popen",
        lambda argv, **kwargs: _FakeProcess(pid=922922),
    )

    with pytest.raises(EmbeddingServerError):
        ensure_served(entry)

    assert sick.killed is True
    assert sick.pid not in client._spawned_processes


def test_ensure_served_spawns_stub_server_when_endpoint_is_dead(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _write_stub_llama_server(bin_dir)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")

    port = _free_port()
    entry = EmbeddingEntry(id="stub-model", endpoint=f"http://127.0.0.1:{port}/v1")

    lease = ensure_served(entry)
    try:
        assert lease.entry == entry
        assert lease.spawned is True
        assert isinstance(lease.pid, int)
        assert lease.pid > 0
        os.kill(lease.pid, 0)  # still alive
    finally:
        stop_served(lease)


def test_ensure_served_sizes_the_spawned_server_to_hold_a_full_request(
    tmp_path,
    monkeypatch,
):
    """Without explicit -c/-b/--ubatch-size the server runs on llama.cpp
    defaults smaller than one budgeted request, and closes the connection
    mid-batch. The sizing must also cover the request budget outright.
    """
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _write_stub_llama_server(bin_dir)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
    monkeypatch.setattr(client, "EMBED_REQUEST_TIMEOUT_S", 0.1)

    spawned: list[list[str]] = []

    class _RecordingPopen:
        def __init__(self, argv, **kwargs):
            spawned.append(argv)
            self.pid = -1

        def poll(self):
            return None

        def terminate(self):
            """No-op: nothing was really spawned, so there is nothing to signal."""

        def wait(self, timeout=None):
            return 0

        def kill(self):
            """No-op: see terminate."""

    monkeypatch.setattr(client.subprocess, "Popen", _RecordingPopen)

    port = _free_port()
    entry = EmbeddingEntry(id="stub-model", endpoint=f"http://127.0.0.1:{port}/v1")

    with pytest.raises(EmbeddingServerError):
        ensure_served(entry)

    argv = spawned[0]
    sizing = str(client.EMBED_SERVER_CTX_TOKENS)
    assert argv[argv.index("-c") + 1] == sizing
    assert argv[argv.index("-b") + 1] == sizing
    assert argv[argv.index("--ubatch-size") + 1] == sizing
    # Worst case is one token per character, so the server must be at least as
    # large as the per-request character budget.
    assert client.EMBED_SERVER_CTX_TOKENS >= client.EMBED_BATCH_MAX_CHARS


def test_ensure_served_raises_when_llama_server_missing_from_path(
    tmp_path,
    monkeypatch,
):
    empty_bin = tmp_path / "empty-bin"
    empty_bin.mkdir()
    monkeypatch.setenv("PATH", str(empty_bin))

    port = _free_port()
    entry = EmbeddingEntry(id="missing-model", endpoint=f"http://127.0.0.1:{port}/v1")

    with pytest.raises(EmbeddingServerError) as excinfo:
        ensure_served(entry)

    assert "brew install llama.cpp" in str(excinfo.value)


def test_stop_served_is_noop_for_unspawned_lease():
    entry = EmbeddingEntry(id="model", endpoint="http://127.0.0.1:9999/v1")
    lease = ServerLease(entry=entry, spawned=False, pid=None)

    stop_served(lease)  # must not raise


def test_stop_served_terminates_a_spawned_process(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _write_stub_llama_server(bin_dir)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")

    port = _free_port()
    entry = EmbeddingEntry(id="stub-model-2", endpoint=f"http://127.0.0.1:{port}/v1")
    lease = ensure_served(entry)
    assert lease.spawned is True

    stop_served(lease)

    deadline = time.time() + 5
    alive = True
    while time.time() < deadline:
        try:
            os.kill(lease.pid, 0)
        except ProcessLookupError:
            alive = False
            break
        time.sleep(0.05)
    assert not alive

    stop_served(lease)  # idempotent, must not raise


# --- embed ---


def test_embed_splits_large_batch_into_multiple_requests(mock_server):
    entry = EmbeddingEntry(id=mock_server.model_id, endpoint=mock_server.base_url)
    texts = [f"text-{i}" for i in range(EMBED_BATCH_SIZE + 6)]

    vectors = embed(texts, entry)

    assert len(vectors) == EMBED_BATCH_SIZE + 6

    batch_payloads = [r for r in mock_server.requests if len(_input_list(r)) > 1]
    assert len(batch_payloads) == 2
    sizes = sorted(len(_input_list(p)) for p in batch_payloads)
    assert sizes == sorted([EMBED_BATCH_SIZE, 6])


def test_embed_truncates_long_text_only_in_outgoing_request(mock_server):
    entry = EmbeddingEntry(id=mock_server.model_id, endpoint=mock_server.base_url)
    long_text = "x" * 10000
    texts = [long_text, "short"]

    vectors = embed(texts, entry)

    assert len(vectors) == 2
    # Asserted across requests, not within one: a text at the truncation cap
    # fills the per-request char budget, so "short" rides a second request.
    sent = [t for p in _embed_payloads(mock_server) for t in _input_list(p)]
    assert len(sent[0]) == EMBED_MAX_CHARS
    assert sent == [long_text[:EMBED_MAX_CHARS], "short"]
    assert texts[0] == long_text  # the caller's own text is left intact


# --- regression: ensure_served() reaps the spawned process on readiness timeout ---


def test_ensure_served_terminates_orphaned_process_on_readiness_timeout(
    tmp_path,
    monkeypatch,
):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _write_never_ready_stub_llama_server(bin_dir)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
    monkeypatch.setattr(client, "EMBED_REQUEST_TIMEOUT_S", 0.5)

    port = _free_port()
    entry = EmbeddingEntry(
        id="never-ready-model",
        endpoint=f"http://127.0.0.1:{port}/v1",
    )

    captured = {}

    def watch():
        deadline = time.time() + 2
        while time.time() < deadline:
            if client._spawned_processes:
                captured["pid"] = next(iter(client._spawned_processes))
                return
            time.sleep(0.01)

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()

    with pytest.raises(EmbeddingServerError):
        ensure_served(entry)

    watcher.join(timeout=2)

    assert client._spawned_processes == {}
    assert "pid" in captured
    with pytest.raises(ProcessLookupError):
        os.kill(captured["pid"], 0)


# --- regression: stop_served() escalates to SIGKILL when SIGTERM is ignored ---


def test_stop_served_escalates_to_sigkill_when_process_ignores_sigterm(
    tmp_path,
    monkeypatch,
):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _write_stub_llama_server_ignoring_sigterm(bin_dir)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
    monkeypatch.setattr(client, "STOP_WAIT_TIMEOUT_S", 0.5)

    port = _free_port()
    entry = EmbeddingEntry(
        id="stub-model-ignores-sigterm",
        endpoint=f"http://127.0.0.1:{port}/v1",
    )
    lease = ensure_served(entry)
    assert lease.spawned is True

    stop_served(lease)

    deadline = time.time() + 5
    alive = True
    while time.time() < deadline:
        try:
            os.kill(lease.pid, 0)
        except ProcessLookupError:
            alive = False
            break
        time.sleep(0.05)
    assert not alive


# --- regression: preflight() rejects a non-object JSON response ---


def test_preflight_raises_preflight_error_for_non_object_json_response(mock_server):
    mock_server.responder = lambda payload: (200, b"[]")
    entry = EmbeddingEntry(id=mock_server.model_id, endpoint=mock_server.base_url)

    with pytest.raises(EmbeddingPreflightError):
        preflight(entry)


# --- regression: EmbeddingEntry requires an explicit port ---


def test_embedding_entry_rejects_endpoint_without_explicit_port():
    with pytest.raises(ValueError) as excinfo:
        EmbeddingEntry(id="x", endpoint="http://127.0.0.1/v1")

    assert "x" in str(excinfo.value)


# --- regression: ensure_served() reaps the spawned process on model identity mismatch ---


def test_ensure_served_reaps_process_on_model_identity_mismatch(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _write_stub_llama_server_wrong_model_id(bin_dir)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")

    port = _free_port()
    entry = EmbeddingEntry(id="expected-model", endpoint=f"http://127.0.0.1:{port}/v1")

    captured = {}

    def watch():
        deadline = time.time() + 2
        while time.time() < deadline:
            if client._spawned_processes:
                captured["pid"] = next(iter(client._spawned_processes))
                return
            time.sleep(0.01)

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()

    with pytest.raises((EmbeddingModelIdentityError, EmbeddingServerError)):
        ensure_served(entry)

    watcher.join(timeout=2)

    assert client._spawned_processes == {}
    assert "pid" in captured
    with pytest.raises(ProcessLookupError):
        os.kill(captured["pid"], 0)
