"""The login of the web app: cookie, routes and gate."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import anyio
from fastapi import APIRouter, HTTPException, Request, Response
from starlette.requests import ClientDisconnect, HTTPConnection
from starlette.responses import JSONResponse
from starlette.websockets import WebSocketClose

from waypoint.adapters.token_file import TokenFile
from waypoint.adapters.web._security import is_api_path

if TYPE_CHECKING:
    from starlette.types import ASGIApp, Receive, Scope, Send

    from waypoint.settings import WaypointSettings

COOKIE = "waypoint_login"
COOKIE_MAX_AGE = 400 * 24 * 60 * 60
LOGIN_BODY_LIMIT = 4096
LOGIN_BODY_SECONDS = 10
BUILD_DIR = Path(__file__).parent / "frontend" / "build"

login_router = APIRouter()
session_router = APIRouter()


@dataclass
class AppState:
    settings: WaypointSettings
    token_file: TokenFile
    build_dir: Path = BUILD_DIR


def make_cookie(token: str) -> str:
    nonce = secrets.token_urlsafe(16)
    return f"{nonce}.{_mac(nonce, token)}"


def is_valid_cookie(value: str | None, token: str | None) -> bool:
    if value is None or token is None:
        return False
    nonce, _, mac = value.partition(".")
    return _is_same(mac, _mac(nonce, token))


def _mac(nonce: str, token: str) -> str:
    return hmac.new(token.encode(), nonce.encode(), hashlib.sha256).hexdigest()


def _is_same(sent: str, expected: str) -> bool:
    # compare_digest raises on a text with a character outside ASCII.
    return hmac.compare_digest(sent.encode("utf-8", "surrogatepass"), expected.encode("utf-8", "surrogatepass"))


def has_login(connection: HTTPConnection) -> bool:
    state: AppState = connection.app.state.waypoint
    return is_valid_cookie(connection.cookies.get(COOKIE), state.token_file.read())


async def require_login(request: Request) -> None:
    if not has_login(request):
        raise HTTPException(401, "login")


class LoginGate:
    """Refuse a connection to the API without a login, before the routing and before its body is read.

    The router dependency alone does not cover a raw route, a mount, a malformed body or an unknown method.
    """

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "")  # A lifespan scope has no path.
        is_login = path == "/api/login" and scope.get("method") == "POST"
        if not is_api_path(path) or is_login or has_login(HTTPConnection(scope)):
            await self._app(scope, receive, send)
        elif scope["type"] == "websocket":
            await WebSocketClose()(scope, receive, send)
        else:
            await JSONResponse({"error": "login"}, 401)(scope, receive, send)


@login_router.post("/login")
async def login(request: Request) -> Response:
    sent = await _read_sent_token(request)
    token = request.app.state.waypoint.token_file.read()
    if sent is None or token is None or not _is_same(sent, token):
        raise HTTPException(401, "login")
    response = Response(status_code=204)
    response.set_cookie(
        COOKIE,
        make_cookie(token),
        max_age=COOKIE_MAX_AGE,
        secure=request.url.scheme == "https",
        httponly=True,
        samesite="strict",
    )
    return response


async def _read_sent_token(request: Request) -> str | None:
    """Read the body by hand: a FastAPI body model would repeat the token in its 422 answer."""
    body = b""
    try:
        with anyio.fail_after(LOGIN_BODY_SECONDS):
            async for chunk in request.stream():
                body += chunk
                if len(body) > LOGIN_BODY_LIMIT:
                    return None
        content = json.loads(body)
    except (TimeoutError, ClientDisconnect, ValueError, RecursionError):
        return None
    token = content.get("token") if isinstance(content, dict) else None
    return token if isinstance(token, str) else None


@session_router.post("/logout")
async def logout(request: Request) -> Response:
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, secure=request.url.scheme == "https", httponly=True, samesite="strict")
    return response


@session_router.get("/session")
async def session() -> dict[str, bool]:
    return {"ok": True}
