"""The change events of the web app: one shared poll of the store, and one event stream for each client."""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager, suppress
from typing import TYPE_CHECKING

from fastapi import APIRouter, Request
from starlette.responses import StreamingResponse

from waypoint.adapters.web._auth import has_login

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Iterable

    from starlette.types import Receive, Scope, Send

    from waypoint.domain.decisions import Request as DecisionRequest

    # The id and the revision of each pending request, or None when the read failed.
    Snapshot = frozenset[tuple[str, int]] | None

KEEP_ALIVE_SECONDS = 15

_log = logging.getLogger(__name__)

events_router = APIRouter()


class Client:
    """One connected client, with the topics that it has not taken yet."""

    def __init__(self) -> None:
        self.topics: set[str] = set()
        self.wake = asyncio.Event()


class ChangeEvents:
    """Tell all connected clients about changes. While there is a client, one task polls the store."""

    def __init__(self, read_pending: Callable[[], list[DecisionRequest]], poll_seconds: float) -> None:
        self._read_pending = read_pending
        self._poll_seconds = poll_seconds
        self._clients: set[Client] = set()
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None

    def notify(self, topics: Iterable[str]) -> None:
        """Give the topics to each client. Call this on the event loop only."""
        added = set(topics)
        for client in self._clients:
            client.topics |= added
            client.wake.set()

    @asynccontextmanager
    async def client(self) -> AsyncIterator[Client]:
        """Connect a client. It is open when the poll has its start value."""
        client = Client()
        self._clients.add(client)
        try:
            async with self._lock:
                # Not "is this the first client": the join of the first one can be cancelled while others wait.
                if self._task is None:
                    start = await self._read(frozenset())
                    self._task = asyncio.create_task(self._poll(start))
            yield client
        finally:
            self._clients.remove(client)
            if not self._clients and self._task is not None:
                self._task.cancel()
                self._task = None

    async def _poll(self, last: Snapshot) -> None:
        while True:
            await asyncio.sleep(self._poll_seconds)
            current = await self._read(last)
            if current != last:
                self.notify(["inbox"])
            last = current

    async def _read(self, last: Snapshot) -> Snapshot:
        try:
            pending = await asyncio.to_thread(self._read_pending)
        except Exception:  # Any other error would end the poll while the streams look healthy.
            if last is not None:
                _log.exception("The pending decisions cannot be read.")
            return None
        return frozenset((request.id, request.revision) for request in pending)


class _ChangeResponse(StreamingResponse):
    """An event stream that is a client for the whole answer.

    The generator cannot hold the client: its ``finally`` does not run when the browser leaves before the first part.
    """

    media_type = "text/event-stream"
    _client: Client

    def __init__(self, request: Request) -> None:
        super().__init__(self._write_parts())
        self._request = request

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async with self._request.app.state.changes.client() as self._client:
            await super().__call__(scope, receive, send)

    async def _write_parts(self) -> AsyncIterator[str]:
        client = self._client
        loop = asyncio.get_running_loop()
        keep_alive_at = loop.time() + KEEP_ALIVE_SECONDS
        while True:
            with suppress(TimeoutError):
                async with asyncio.timeout_at(keep_alive_at):
                    await client.wake.wait()
            is_keep_alive = loop.time() >= keep_alive_at
            if not is_keep_alive and not client.wake.is_set():
                continue  # The timer fired a little early.
            if not has_login(self._request):
                return
            if is_keep_alive:
                keep_alive_at = loop.time() + KEEP_ALIVE_SECONDS
                yield ": keep-alive\n\n"
            else:
                data = json.dumps({"topics": sorted(client.topics)})
                client.topics.clear()
                client.wake.clear()
                yield f"event: change\ndata: {data}\n\n"


@events_router.get("/events")
async def stream_events(request: Request) -> StreamingResponse:
    return _ChangeResponse(request)
