import http.server
import json
import socket
import threading

import pytest
from engram import client
from engram.client import (
    EmbeddingEntry,
    EmbeddingPreflightError,
)

from tests.tools.engram._embedding_server import (
    _free_port,
)


def _free_port_v6() -> int:
    with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as s:
        s.bind(("::1", 0))
        return s.getsockname()[1]


# --- regression: _LoopbackRedirectHandler refuses off-machine redirect targets ---


@pytest.fixture
def _redirect_chain_to_reachable_off_machine_loopback():
    """Start a reachable ::1 server and a 127.0.0.1 server that redirects
    to it. Yields the redirecting server's port; tears both down on exit.
    """
    reachable_port = _free_port_v6()

    class ReachableHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            """Suppress default request logging to stderr."""

        def _respond(self):
            body = json.dumps(
                {
                    "object": "list",
                    "model": "off-machine",
                    "data": [
                        {
                            "index": 0,
                            "embedding": [9.0, 9.0, 9.0, 9.0],
                            "object": "embedding",
                        },
                    ],
                },
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._respond()

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            self.rfile.read(n)
            self._respond()

    class _V6HTTPServer(http.server.HTTPServer):
        address_family = socket.AF_INET6

    reachable_server = _V6HTTPServer(("::1", reachable_port), ReachableHandler)
    reachable_thread = threading.Thread(
        target=reachable_server.serve_forever,
        daemon=True,
    )
    reachable_thread.start()

    redirect_target = f"http://[::1]:{reachable_port}/v1/embeddings"

    class RedirectHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            """Suppress default request logging to stderr."""

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            self.rfile.read(n)
            self.send_response(302, "Found")
            self.send_header("Location", redirect_target)
            self.send_header("Content-Length", "0")
            self.end_headers()

    redirect_port = _free_port()
    redirect_server = http.server.HTTPServer(
        ("127.0.0.1", redirect_port),
        RedirectHandler,
    )
    redirect_thread = threading.Thread(
        target=redirect_server.serve_forever,
        daemon=True,
    )
    redirect_thread.start()

    try:
        yield redirect_port
    finally:
        redirect_server.shutdown()
        redirect_server.server_close()
        redirect_thread.join(timeout=5)
        reachable_server.shutdown()
        reachable_server.server_close()
        reachable_thread.join(timeout=5)


def test_post_embeddings_refuses_redirect_to_host_outside_loopback_allowlist(
    _redirect_chain_to_reachable_off_machine_loopback,
):
    """End-to-end: drives _post_embeddings's real HTTP call through _OPENER
    against a real 302 redirect, rather than calling the redirect handler
    directly.

    IPv6 ::1 IS a loopback host. It is used here deliberately as a
    REACHABLE stand-in for a host that is NOT in _LOOPBACK_HOSTS (which
    only contains "127.0.0.1" and "localhost") - a genuinely reachable,
    listening server that would answer with a valid embedding if followed.
    This proves the refusal below is allowlist-based, not reachability-
    based: with _OPENER wired in, _LoopbackRedirectHandler refuses the
    redirect regardless of reachability, so this raises
    EmbeddingPreflightError. If _post_embeddings ever stopped routing
    through _OPENER (e.g. plain urllib.request.urlopen), the default
    redirect handler would follow the redirect to the reachable stub and
    the call would SUCCEED instead of raising, so this test would fail.
    """
    redirect_port = _redirect_chain_to_reachable_off_machine_loopback
    entry = EmbeddingEntry(id="x", endpoint=f"http://127.0.0.1:{redirect_port}/v1")

    with pytest.raises(EmbeddingPreflightError):
        client._post_embeddings(entry, ["hello"])
