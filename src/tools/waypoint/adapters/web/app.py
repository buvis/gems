"""The web app: its routes and the shape of its errors."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.responses import FileResponse, JSONResponse

from waypoint.adapters.web._actions import actions_router
from waypoint.adapters.web._auth import LoginGate, login_router, require_login, session_router
from waypoint.adapters.web._routes import decisions_router
from waypoint.adapters.web._security import install_security, security_headers
from waypoint.adapters.web._sse import ChangeEvents, events_router
from waypoint.dependencies import get_decision_store

if TYPE_CHECKING:
    from starlette.requests import Request

    from waypoint.adapters.web._auth import AppState

_METHODS = ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
_PLACEHOLDER = Path(__file__).parent / "placeholder.html"

api_router = APIRouter(dependencies=[Depends(require_login)])
api_router.include_router(session_router)
api_router.include_router(decisions_router)
api_router.include_router(actions_router)
api_router.include_router(events_router)

_unknown_router = APIRouter(dependencies=[Depends(require_login)])


@_unknown_router.api_route("", methods=_METHODS)
@_unknown_router.api_route("/{path:path}", methods=_METHODS)
async def _refuse_unknown_path() -> None:
    raise HTTPException(404, "Not found.")


def _find_file(build_dir: Path, path: str) -> Path | None:
    """Give the resolved path of a file below the build folder, or None."""
    try:
        root = build_dir.resolve()
        file = (root / path).resolve()
        return file if root in file.parents and file.is_file() else None
    except (OSError, ValueError, RuntimeError):  # A null byte, or a loop of links on Python 3.11 and 3.12.
        return None


def _serve_app_file(request: Request) -> FileResponse:
    build_dir = request.app.state.waypoint.build_dir
    file = _find_file(build_dir, request.path_params["path"]) or _find_file(build_dir, "index.html") or _PLACEHOLDER
    # Without this header a browser may go on using an old page, which names files of an old build.
    return FileResponse(file, headers={"Cache-Control": "no-cache"} if file.suffix == ".html" else None)


async def _answer_http_error(_request: Request, error: HTTPException) -> JSONResponse:
    return JSONResponse({"error": error.detail}, error.status_code, error.headers)


async def _answer_invalid_request(_request: Request, _error: RequestValidationError) -> JSONResponse:
    # FastAPI's own answer repeats the input.
    return JSONResponse({"error": "The request is not valid."}, 422)


async def _answer_internal_error(request: Request, _error: Exception) -> JSONResponse:
    # Starlette runs this handler outside the middleware that adds the headers.
    return JSONResponse({"error": "Internal error."}, 500, security_headers(request.scope["path"]))


def create_app(state: AppState) -> FastAPI:
    app = FastAPI(
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        exception_handlers={
            HTTPException: _answer_http_error,
            RequestValidationError: _answer_invalid_request,
            Exception: _answer_internal_error,
        },
    )
    app.state.waypoint = state
    app.state.changes = ChangeEvents(lambda: get_decision_store(state.settings).pending(), state.poll_seconds)
    app.add_middleware(LoginGate)
    install_security(app, state.settings.allowed_hosts)
    for router in (login_router, api_router, _unknown_router):
        app.include_router(router, prefix="/api")
    app.add_route("/{path:path}", _serve_app_file)
    return app
