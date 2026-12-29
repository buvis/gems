"""The actions of the web app: reply to a decision and dismiss one."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from buvis.pybase.result import CommandResult
from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from waypoint.adapters.web._auth import AppState, require_login
from waypoint.adapters.web._routes import AsciiJsonResponse
from waypoint.adapters.web._security import read_body
from waypoint.commands.decision import CommandDismiss, CommandReply
from waypoint.dependencies import get_decision_store
from waypoint.params import DismissParams, ReplyParams

ACTION_BODY_LIMIT = 64 * 1024
ACTION_BODY_SECONDS = 30

ActionHandler = Callable[[dict[str, Any], AppState], dict[str, Any]]

actions_router = APIRouter()


def decision_reply(arguments: dict[str, Any], state: AppState) -> dict[str, Any]:
    """Answer a pending request. Needs the keys id, revision and text."""
    error = _find_key_error(arguments, ["id", "revision", "text"])
    if error is not None:
        return _refuse(error)
    params = ReplyParams(arguments["id"], arguments["revision"], arguments["text"])
    return CommandReply(params, get_decision_store(state.settings)).execute().to_dict()


def decision_dismiss(arguments: dict[str, Any], state: AppState) -> dict[str, Any]:
    """Dismiss a pending request. Needs the keys id and revision."""
    error = _find_key_error(arguments, ["id", "revision"])
    if error is not None:
        return _refuse(error)
    params = DismissParams(arguments["id"], arguments["revision"])
    return CommandDismiss(params, get_decision_store(state.settings)).execute().to_dict()


ACTION_HANDLERS: dict[str, ActionHandler] = {"decision_reply": decision_reply, "decision_dismiss": decision_dismiss}


def _find_key_error(arguments: dict[str, Any], keys: list[str]) -> str | None:
    for key in keys:
        if key not in arguments:
            return f"Missing key: {key}"
        # The command itself refuses each wrong revision.
        if key != "revision" and not isinstance(arguments[key], str):
            return f"The key {key} must be a text."
    return None


def _refuse(error: str) -> dict[str, Any]:
    return CommandResult(success=False, error=error).to_dict()


def _parse_object(body: bytes) -> dict[str, Any] | None:
    try:
        content = json.loads(body)
    except (ValueError, RecursionError):
        return None
    return content if isinstance(content, dict) else None


@actions_router.post("/actions/{name}")
async def run_action(request: Request, name: str) -> AsciiJsonResponse:
    handler = ACTION_HANDLERS.get(name)
    if handler is None:
        raise HTTPException(404, "Unknown action.")
    body = await read_body(request, ACTION_BODY_LIMIT, ACTION_BODY_SECONDS)
    if body is None:
        raise HTTPException(413, "The request body is too large or too slow.")
    # A rotation can end the login while the body arrives.
    await require_login(request)
    arguments = _parse_object(body)
    if arguments is None:
        return AsciiJsonResponse(_refuse("The body must be a JSON object."), 422)
    envelope = await run_in_threadpool(handler, arguments, request.app.state.waypoint)
    if envelope["success"]:
        request.app.state.changes.notify(["inbox"])
    return AsciiJsonResponse(envelope, 200 if envelope["success"] else 422)
