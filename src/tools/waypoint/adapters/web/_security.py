"""The guards around the whole web app: response headers, host rule and origin rule."""

from __future__ import annotations

from typing import TYPE_CHECKING

from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse

if TYPE_CHECKING:
    from collections.abc import Iterable

    from fastapi import FastAPI
    from starlette.types import ASGIApp, Message, Receive, Scope, Send

_LOOPBACK_HOSTS = ["127.0.0.1", "localhost", "[::1]"]
_CHANGES = {"POST", "PUT", "PATCH", "DELETE"}


def security_headers(path: str) -> dict[str, str]:
    headers = {
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": "frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'",
    }
    if path == "/api" or path.startswith("/api/"):
        headers["Cache-Control"] = "no-store"
    return headers


class _ResponseHeaders:
    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                message.setdefault("headers", [])
                MutableHeaders(scope=message).update(security_headers(scope["path"]))
            await send(message)

        await self._app(scope, receive, send_with_headers)


class _OriginRule:
    """Refuse a change that a page of another origin sends."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("method") in _CHANGES and _is_from_other_origin(scope):
            await JSONResponse({"error": "origin"}, 403)(scope, receive, send)
        else:
            await self._app(scope, receive, send)


def _is_from_other_origin(scope: Scope) -> bool:
    headers = Headers(scope=scope)
    own = f"{scope['scheme']}://{headers['host']}".lower()
    return any(origin.lower() != own for origin in headers.getlist("origin")) or any(
        site not in ("same-origin", "none") for site in headers.getlist("sec-fetch-site")
    )


def install_security(app: FastAPI, allowed_hosts: Iterable[str]) -> None:
    # The middleware that is added last runs first.
    app.add_middleware(_OriginRule)
    # By default Starlette redirects a refused name to its "www." form when that form is allowed.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[*_LOOPBACK_HOSTS, *allowed_hosts], www_redirect=False)
    app.add_middleware(_ResponseHeaders)
