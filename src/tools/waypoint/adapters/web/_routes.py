"""The read routes of the web app: the inbox and one decision."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, HTTPException, Request
from starlette.responses import JSONResponse

from waypoint.commands.inbox import CommandInbox, CommandShowDecision
from waypoint.dependencies import get_decision_store, get_project_describer
from waypoint.domain.decisions import NOT_FOUND
from waypoint.params import InboxParams, ReadParams

if TYPE_CHECKING:
    from buvis.pybase.result import CommandResult

decisions_router = APIRouter()


class AsciiJsonResponse(JSONResponse):
    """JSON with escapes only: Starlette's own form raises on a lone surrogate, which a stored message can hold."""

    def render(self, content: Any) -> bytes:
        return json.dumps(content, separators=(",", ":")).encode()


def _answer(result: CommandResult) -> AsciiJsonResponse:
    if not result.success:
        raise HTTPException(404 if result.error == NOT_FOUND else 500, result.error)
    return AsciiJsonResponse(result.metadata["value"])


# Both are "def" routes, so FastAPI runs the store and Git in a worker thread.
@decisions_router.get("/inbox")
def show_inbox(request: Request) -> AsciiJsonResponse:
    store = get_decision_store(request.app.state.waypoint.settings)
    return _answer(CommandInbox(InboxParams(), store, get_project_describer()).execute())


@decisions_router.get("/decisions/{request_id}")
def show_decision(request: Request, request_id: str) -> AsciiJsonResponse:
    store = get_decision_store(request.app.state.waypoint.settings)
    return _answer(CommandShowDecision(ReadParams(request_id), store, get_project_describer()).execute())
