"""The HTTP protocol of the web server, with a connection limit and a deadline for the first request headers."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from uvicorn.protocols.http.h11_impl import H11Protocol

if TYPE_CHECKING:
    import asyncio

MAX_CONNECTIONS = 100
HEADER_SECONDS = 10


class BoundedProtocol(H11Protocol):
    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        super().connection_made(cast("asyncio.Transport", transport))
        if len(self.connections) > MAX_CONNECTIONS:
            self.transport.abort()
        else:
            self.loop.call_later(HEADER_SECONDS, self._close_without_request)

    def _close_without_request(self) -> None:
        # uvicorn sets the cycle when the request headers are complete, and never clears it.
        if self.cycle is None:
            self.transport.close()
