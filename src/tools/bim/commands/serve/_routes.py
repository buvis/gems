from __future__ import annotations

import dataclasses
from datetime import date, datetime
from pathlib import Path
from typing import Any

from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.application.use_cases.query_zettels_use_case import QueryZettelsUseCase
from buvis.pybase.zettel.domain.value_objects.property_schema import BUILTIN_SCHEMA
from buvis.pybase.zettel.naive_timezone import to_naive_timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from bim.commands.serve._actions import ACTION_HANDLERS, _resolve_templates, handle_patch
from bim.commands.serve._security import confine_path, require_token
from bim.commands.shared.os_open import open_in_os
from bim.dependencies import (
    get_evaluator,
    get_repo,
    list_query_files,
    parse_query_file,
    parse_query_spec,
    resolve_query_file,
)

router = APIRouter()

BUNDLED_QUERY_DIR = Path(__file__).parents[1] / "query"


def _envelope_response(result_dict: dict[str, Any]) -> JSONResponse:
    return JSONResponse(content=result_dict, status_code=200 if result_dict["success"] else 422)


def _get_directory(request: Request) -> str:
    return str(request.app.state.default_directory)


def _resolve_query_path(name: str) -> Path:
    if name.endswith((".yaml", ".yml")):
        raise HTTPException(status_code=404, detail=f"Unknown query: {name}")
    try:
        return resolve_query_file(name, bundled_dir=BUNDLED_QUERY_DIR)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


def _run_query(spec: Any, directory: str) -> dict[str, Any]:
    if spec.source.directory is None:
        spec.source.directory = directory
    repo = get_repo(extensions=spec.source.extensions)
    use_case = QueryZettelsUseCase(repo, get_evaluator())
    try:
        rows = use_case.execute(spec)
        serialized_rows = [_serialize_row(r) for r in rows]
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    columns = [dataclasses.asdict(c) for c in spec.columns] if spec.columns else []
    dashboard = dataclasses.asdict(spec.dashboard) if spec.dashboard else None

    # Merge builtin + manifest schema
    resolved_schema = {k: dataclasses.asdict(v) for k, v in BUILTIN_SCHEMA.items()}
    resolved_schema.update({k: dataclasses.asdict(v) for k, v in spec.schema.items()})

    item = dataclasses.asdict(spec.item) if spec.item else None
    actions = [dataclasses.asdict(a) for a in spec.actions] if spec.actions else []

    return {
        "rows": serialized_rows,
        "columns": columns,
        "dashboard": dashboard,
        "count": len(rows),
        "schema": resolved_schema,
        "item": item,
        "actions": actions,
        "output": dataclasses.asdict(spec.output),
    }


def _serialize_value(v: Any) -> Any:
    if isinstance(v, datetime):
        return to_naive_timezone(v).isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if hasattr(v, "plain"):
        return v.plain
    if isinstance(v, (list, tuple)):
        return [_serialize_value(i) for i in v]
    if isinstance(v, dict):
        return {k: _serialize_value(i) for k, i in v.items()}
    return v


def _serialize_row(row: dict[str, Any]) -> dict[str, Any]:
    return {k: _serialize_value(v) for k, v in row.items()}


def _serialize_dict(d: dict[str, Any]) -> dict[str, Any]:
    return {k: _serialize_value(v) for k, v in d.items()}


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/queries")
async def list_queries(request: Request) -> dict[str, Any]:
    found = list_query_files(bundled_dir=BUNDLED_QUERY_DIR)
    return {"queries": {name: str(path) for name, path in found.items()}}


@router.get("/queries/{name}")
async def get_query(name: str) -> dict[str, Any]:
    path = _resolve_query_path(name)
    spec = parse_query_file(str(path))
    return dataclasses.asdict(spec)


class AdhocQueryBody(BaseModel):
    spec: dict[str, Any]


@router.post("/queries/{name}/exec")
async def exec_query(
    name: str,
    request: Request,
    _: None = Depends(require_token),
) -> dict[str, Any]:
    path = _resolve_query_path(name)
    directory = _get_directory(request)
    spec = parse_query_file(str(path))
    return _run_query(spec, directory)


@router.post("/queries/_adhoc")
async def exec_adhoc(
    body: AdhocQueryBody,
    request: Request,
    _: None = Depends(require_token),
) -> dict[str, Any]:
    directory = _get_directory(request)
    spec = parse_query_spec(body.spec)
    if spec.source.directory is not None:
        confine_path(spec.source.directory, request.app.state)
    for lookup in getattr(spec, "lookups", None) or []:
        if lookup.source.directory is not None:
            confine_path(lookup.source.directory, request.app.state)
    return _run_query(spec, directory)


class PatchBody(BaseModel):
    field: str
    value: Any
    target: str = "metadata"  # metadata | reference | section


@router.patch("/zettels/{file_path:path}")
async def patch_zettel(
    file_path: str,
    body: PatchBody,
    request: Request,
    _: None = Depends(require_token),
) -> JSONResponse:
    fp = confine_path(file_path, request.app.state)
    if not fp.is_file():
        raise HTTPException(status_code=404, detail=f"File not found: {file_path}")

    result_dict = await handle_patch(
        file_path, {"field": body.field, "value": body.value, "target": body.target}, request.app.state
    )
    return _envelope_response(result_dict)


@router.get("/zettels/{file_path:path}")
async def get_zettel(file_path: str, request: Request) -> dict[str, Any]:
    fp = confine_path(file_path, request.app.state)
    if not fp.is_file():
        raise HTTPException(status_code=404, detail=f"File not found: {file_path}")

    repo = get_repo()
    try:
        zettel = repo.find_by_location(str(fp))
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    data = zettel.get_data()
    try:
        metadata = _serialize_dict(data.metadata)
        reference = _serialize_dict(data.reference)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "metadata": metadata,
        "reference": reference,
        "sections": [{"heading": h, "body": b} for h, b in data.sections],
        "file_path": data.file_path,
    }


class OpenBody(BaseModel):
    path: str


@router.post("/open")
async def open_file(
    body: OpenBody,
    request: Request,
    _: None = Depends(require_token),
) -> JSONResponse:
    fp = confine_path(body.path, request.app.state)
    if not fp.is_file():
        raise HTTPException(status_code=404, detail=f"File not found: {body.path}")
    open_in_os(fp)
    return _envelope_response(CommandResult(success=True).to_dict())


class ActionBody(BaseModel):
    file_path: str
    args: dict[str, Any] = {}
    row: dict[str, Any] = {}


@router.post("/actions/{action_name}")
async def exec_action(
    action_name: str,
    body: ActionBody,
    request: Request,
    _: None = Depends(require_token),
) -> JSONResponse:
    handler = ACTION_HANDLERS.get(action_name)
    if not handler:
        raise HTTPException(status_code=404, detail=f"Unknown action: {action_name}")
    resolved_args = _resolve_templates(body.args, body.row)
    result_dict = await handler(body.file_path, resolved_args, request.app.state)
    return _envelope_response(result_dict)
