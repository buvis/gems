from __future__ import annotations

import dataclasses
import datetime as dt
from pathlib import Path
from typing import TYPE_CHECKING

import click
from buvis.pybase.adapters import console
from buvis.pybase.configuration import get_settings
from rich.markup import escape

from bim.commands.tx.shared.format import NEW_NOTE_TYPES, ConceptType
from bim.settings import BimSettings

if TYPE_CHECKING:
    from buvis.pybase.result import CommandResult

    from bim.commands.tx.shared.paths import TiromexPaths
    from bim.dependencies import TxCommand

__all__ = ["register_tx_group"]

_CONCEPT_TYPES = [member.value for member in ConceptType]


def register_tx_group(cli: click.Group) -> None:
    cli.add_command(tx)


def _resolve_paths(settings: BimSettings) -> TiromexPaths | None:
    """Return the tiromex paths, or panic (exit 1) on a bad folder setting."""
    from bim.dependencies import get_tiromex_paths

    try:
        return get_tiromex_paths(settings)
    except ValueError as exc:
        console.panic(escape(str(exc)))
        return None


def _build(ctx: click.Context, verb: str, args: dict[str, object]) -> TxCommand | None:
    """Build the ``verb`` command through ``build_tx_command``, or panic (exit 1) on a failed build."""
    from buvis.pybase.result import CommandResult

    from bim.dependencies import build_tx_command

    built = build_tx_command(verb, get_settings(ctx, BimSettings), args)
    if isinstance(built, CommandResult):
        console.panic(escape(built.error or f"tx {verb} failed"))
        return None
    return built


def _warn_stderr(warnings: list[str]) -> None:
    for message in warnings:
        console.warning(escape(message), stderr=True)


def _out(text: str) -> None:
    """Write a machine-read payload on stdout: no markers, no markup, no wrapping."""
    console.console.out(text, highlight=False)


@click.group("tx", help="Tiromex: the concept notes in the tiromex folder")
def tx() -> None:
    """Group of tiromex commands."""


def _warn_if_overdue(ctx: click.Context) -> None:
    """Warn once on stderr when maintenance is overdue (``status`` shows it itself).

    Runs inside each command callback, so an eager ``--help`` exits before it.
    """
    from bim.commands.tx.status import staleness

    settings = get_settings(ctx, BimSettings)
    reason, days = staleness(dt.datetime.now().astimezone(), settings.tx.maintenance_window_days)
    wording = {
        "never": "maintenance has never run",
        "unparseable": "maintenance state is unreadable",
        "stale": f"maintenance is stale: last run {days}d ago",
    }
    if reason in wording:
        console.warning(wording[reason], stderr=True)


@tx.command("new", help="Create one note in the tiromex folder and print its path")
@click.option("--title", "title", required=True, help="Note title (also the H1)")
@click.option("--type", "zettel_type", type=click.Choice(NEW_NOTE_TYPES), default="note", show_default=True)
@click.option("--concept-type", "concept_type", type=click.Choice(_CONCEPT_TYPES), default=None)
@click.pass_context
def tx_new(ctx: click.Context, title: str, zettel_type: str, concept_type: str | None) -> None:
    from bim.commands.tx.new import CommandTxNew
    from bim.dependencies import get_repo

    _warn_if_overdue(ctx)
    paths = _resolve_paths(get_settings(ctx, BimSettings))
    if paths is None:
        return
    result = CommandTxNew(paths, get_repo(), title=title, zettel_type=zettel_type, concept_type=concept_type).execute()
    if not result.success:
        console.report_result(result, literal=True)
        ctx.exit(1)
    _out(result.output or "")


@tx.command("validate", help="Check every note in the tiromex folder")
@click.option("--json", "as_json", is_flag=True, default=False, help="Print a JSON report on stdout")
@click.pass_context
def tx_validate(ctx: click.Context, *, as_json: bool) -> None:
    _warn_if_overdue(ctx)
    command = _build(ctx, "validate", {"json": as_json})
    if command is None:
        return
    result = command.execute()
    if as_json:
        _warn_stderr(result.warnings)
        _out(result.output or "")
    else:
        console.report_result(result, literal=True)
    if not result.success:
        ctx.exit(1)


@tx.command("export-claims", help="Print the claim index as JSON, or write it with --out")
@click.option("--out", "out", type=click.Path(path_type=Path), default=None, help="Write the JSON to this file")
@click.pass_context
def tx_export_claims(ctx: click.Context, out: Path | None) -> None:
    from bim.commands.tx.export_claims import CommandTxExportClaims

    _warn_if_overdue(ctx)
    paths = _resolve_paths(get_settings(ctx, BimSettings))
    if paths is None:
        return
    result = CommandTxExportClaims(paths, out=out).execute()
    _warn_stderr(result.warnings)
    if not result.success:
        console.failure(escape(result.error or "export-claims failed"), stderr=True)
        ctx.exit(1)
    _out(result.output or "")


@tx.command("ingest", help="Turn changed mirror sources into tiromex notes, one git commit per source")
@click.argument("path", required=False, type=click.Path(path_type=Path))
@click.option("--backend", "backend_name", default=None, help="LLM backend name (default: the tx.backend setting)")
@click.option("--max-sources", "max_sources", type=int, default=None, help="Most sources to ingest in this run")
@click.option("--timeout", "timeout", type=int, default=None, help="Seconds the backend gets per source")
@click.option("--dry-run", "dry_run", is_flag=True, default=False, help="List the selection; write nothing")
@click.pass_context
def tx_ingest(
    ctx: click.Context,
    path: Path | None,
    backend_name: str | None,
    max_sources: int | None,
    timeout: int | None,
    *,
    dry_run: bool,
) -> None:
    _warn_if_overdue(ctx)
    for option, value in (("--max-sources", max_sources), ("--timeout", timeout)):
        if value is not None and value < 1:
            console.panic(f"{option} must be at least 1, got {value}")
            return
    args: dict[str, object] = {"dry_run": dry_run, "path": path}
    # A dry run never looks at the backend, so a bad --backend name must not fail it.
    backend_arg = None if dry_run else backend_name
    for key, given in (("backend", backend_arg), ("max_sources", max_sources), ("timeout", timeout)):
        if given is not None:
            args[key] = given
    command = _build(ctx, "ingest", args)
    if command is None:
        return
    result = command.execute()
    _warn_stderr(result.warnings)
    if not result.success and result.output:
        _out(result.output)
    console.report_result(dataclasses.replace(result, warnings=[]), literal=True)
    if not result.success:
        ctx.exit(1)


@tx.command("status", help="Print the tiromex dashboard")
@click.pass_context
def tx_status(ctx: click.Context) -> None:
    command = _build(ctx, "status", {})
    if command is None:
        return
    result = command.execute()
    if not result.success:
        console.report_result(result, literal=True)
        ctx.exit(1)
    _warn_stderr(result.warnings)
    _out(result.output or "")


@tx.command("maintain", help="Lint the tiromex folder, apply lifecycle transitions, reconcile MOCs and prune")
@click.option("--dry-run", "dry_run", is_flag=True, default=False, help="Report what would change; write nothing")
@click.pass_context
def tx_maintain(ctx: click.Context, *, dry_run: bool) -> None:
    command = _build(ctx, "maintain", {"dry_run": dry_run})
    if command is None:
        return
    result = command.execute()
    _warn_stderr(result.warnings)
    console.report_result(dataclasses.replace(result, warnings=[]), literal=True)
    if not result.success:
        ctx.exit(1)


# No help paragraph: ``bim tx schedule --help`` then lists only its commands.
@tx.group("schedule", short_help="Install, show or remove the daily ingest and maintain run")
def tx_schedule() -> None:
    pass


def _report_schedule(ctx: click.Context, result: CommandResult) -> None:
    console.report_result(result, literal=True)
    if not result.success:
        ctx.exit(1)


@tx_schedule.command("install", help="Install the daily schedule (a re-install replaces it)")
@click.option("--at", "at", default="03:00", show_default=True, help="Daily run time, HH:MM")
@click.pass_context
def tx_schedule_install(ctx: click.Context, at: str) -> None:
    from bim.commands.tx.schedule import CommandTxScheduleInstall
    from bim.dependencies import get_tx_backend
    from bim.shared.llm import LLMConfigError

    backend_error = None
    try:
        get_tx_backend(get_settings(ctx, BimSettings))
    except LLMConfigError as exc:
        backend_error = str(exc)
    config_error = None
    root_obj = ctx.find_root().obj or {}
    if root_obj.get("config_path"):
        config_error = f"--config {root_obj['config_path']} cannot be reproduced by the scheduled job"
    elif root_obj.get("config_dir"):
        config_error = f"--config-dir {root_obj['config_dir']} cannot be reproduced by the scheduled job"
    _report_schedule(
        ctx, CommandTxScheduleInstall(at=at, backend_error=backend_error, config_error=config_error).execute()
    )


@tx_schedule.command("status", help="Show whether the schedule is installed, unmodified and loaded")
@click.pass_context
def tx_schedule_status(ctx: click.Context) -> None:
    from bim.commands.tx.schedule import CommandTxScheduleStatus

    _report_schedule(ctx, CommandTxScheduleStatus().execute())


@tx_schedule.command("uninstall", help="Remove the installed schedule")
@click.pass_context
def tx_schedule_uninstall(ctx: click.Context) -> None:
    from bim.commands.tx.schedule import CommandTxScheduleUninstall

    _report_schedule(ctx, CommandTxScheduleUninstall().execute())
