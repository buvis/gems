"""The HTTP protocol of the web server, with a connection limit and a deadline for incoming requests.

The deadline applies to the headers of the first request, and to data that arrives after an answer is complete.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from uvicorn.protocols.http.h11_impl import H11Protocol

if TYPE_CHECKING:
    import asyncio

EVENTS_PATH = "/api/events"
MAX_CONNECTIONS = 100
HEADER_SECONDS = 10


class BoundedProtocol(H11Protocol):
    # The latest answered request cycle that has a deadline.
    _timed_cycle: object = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        super().connection_made(cast("asyncio.Transport", transport))
        if len(self.connections) > MAX_CONNECTIONS:
            self.transport.abort()
        else:
            self.loop.call_later(HEADER_SECONDS, self._close_if_still_latest, None)

    def data_received(self, data: bytes) -> None:
        super().data_received(data)
        # An idle connection has no deadline here: it belongs to the keep-alive timer of uvicorn.
        cycle = self.cycle
        if cycle is not None and cycle.response_complete and cycle is not self._timed_cycle:
            self._timed_cycle = cycle
            self.loop.call_later(HEADER_SECONDS, self._close_if_still_latest, cycle)

    def shutdown(self) -> None:
        super().shutdown()
        # uvicorn waits for the end of each answer, and an event stream has none.
        if self.cycle is not None and not self.cycle.response_complete and self.scope["path"] == EVENTS_PATH:
            self.transport.close()

    def _close_if_still_latest(self, cycle: object) -> None:
        # uvicorn sets a new cycle when request headers are complete, and never clears it.
        if self.cycle is cycle:
            self.transport.close()
