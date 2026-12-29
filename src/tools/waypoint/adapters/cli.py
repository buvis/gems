from __future__ import annotations

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

import click
from buvis.pybase.adapters import console
from buvis.pybase.configuration import buvis_options, get_settings
from rich.markup import escape

from waypoint.settings import WaypointSettings

if TYPE_CHECKING:
    from typing import IO

    from buvis.pybase.result import CommandResult

# A text may start with a dash, as a Markdown list does.
_TEXT_WITH_DASH = {"ignore_unknown_options": True}
_plan_folder = click.option("--folder", type=click.Path(path_type=Path), default=".", help="Folder in the checkout")
_plan_sum = click.option("--sum", "digest", default=None, help="Sum of the plan text that you read (from view --json)")
# The words after the command name go to the command class as typed: --check and --before are theirs.
_EDIT_WORDS = {"ignore_unknown_options": True}


def _print_result(ctx: click.Context, result: CommandResult) -> None:
    # Agents and clients read both streams, so neither goes through the console adapter:
    # Rich would wrap the JSON line, and a marker would change the sentence.
    if not result.success:
        click.echo(result.error, err=True)
        ctx.exit(1)
    line = json.dumps(result.metadata["value"], ensure_ascii=False, separators=(",", ":"))
    # Another writer can store a lone surrogate, which has no UTF-8 form: print its JSON escape.
    click.echo(line.encode("utf-8", "backslashreplace"))


def _write_plan(stream: IO[str], text: str) -> None:
    data = text.encode("utf-8", "backslashreplace")
    buffer = getattr(stream, "buffer", None)
    if buffer is None:
        stream.write(data.decode("utf-8"))
    else:
        buffer.write(data)


def _print_plan(ctx: click.Context, result: CommandResult, *, compact: bool = False) -> None:
    # Keep the plan's text and line endings intact. Check reports faults on stdout even on failure.
    if result.output:
        _write_plan(console.console.file, result.output)
    if result.error:
        _write_plan(console.err_console.file, f"{result.error}\n")
    if not result.success:
        ctx.exit(1)
    if "value" in result.metadata:
        value = result.metadata["value"]
        text = json.dumps(value, separators=(",", ":")) if compact else json.dumps(value, indent=2)
        _write_plan(console.console.file, text + "\n")


def _print_token(result: CommandResult) -> None:
    if not result.success:
        console.panic(escape(result.error or ""), stderr=True, soft_wrap=True)
    # Not console.print: it breaks a line at the terminal width.
    console.console.print(result.output, soft_wrap=True, markup=False, highlight=False)


def _print_inbox(value: dict[str, Any]) -> None:
    # Not console.print: a title is no markup, and a line must not break at the terminal width.
    if not value["groups"]:
        console.console.out("Nothing needs you.", highlight=False)
    for number, group in enumerate(value["groups"]):
        if number:
            console.console.out("", highlight=False)
        project = group["project"]
        heading = "No project" if project["id"] == "none" else project["repository"]
        if project["branch"] is not None:
            heading += f" ({project['branch']})"
        console.console.out(heading, highlight=False)
        for item in group["items"]:
            console.console.out(f"  {item['decision']['id']}  {item['title']}", highlight=False)


@click.group(help="Worktree plans and agent decisions")
@buvis_options(settings_class=WaypointSettings)
@click.pass_context
def cli(ctx: click.Context) -> None:
    pass


@cli.command("show", help="Show the current step of the worktree plan")
@_plan_folder
@click.pass_context
def show_plan(ctx: click.Context, folder: Path) -> None:
    from waypoint.commands.plan.read import CommandShow
    from waypoint.dependencies import get_plan_locator, get_plan_reader
    from waypoint.params.plan import PlanParams

    _print_plan(ctx, CommandShow(PlanParams(folder), get_plan_locator(), get_plan_reader()).execute())


@cli.command("check", help="Check the worktree plan for faults")
@_plan_folder
@click.pass_context
def check(ctx: click.Context, folder: Path) -> None:
    from waypoint.commands.plan.read import CommandCheck
    from waypoint.dependencies import get_plan_locator, get_plan_reader
    from waypoint.params.plan import PlanParams

    _print_plan(ctx, CommandCheck(PlanParams(folder), get_plan_locator(), get_plan_reader()).execute())


@cli.command("view", help="Print the worktree plan as JSON")
@_plan_folder
@click.option("--json", "as_json", is_flag=True, help="Print one line of JSON")
@click.pass_context
def view(ctx: click.Context, folder: Path, as_json: bool) -> None:
    from waypoint.commands.plan.read import CommandView
    from waypoint.dependencies import get_plan_freshness, get_plan_locator, get_plan_reader
    from waypoint.params.plan import PlanParams

    result = CommandView(PlanParams(folder), get_plan_locator(), get_plan_reader(), get_plan_freshness()).execute()
    _print_plan(ctx, result, compact=as_json)


def _edit_plan(ctx: click.Context, command: str, folder: Path, digest: str | None, words: tuple[str, ...]) -> None:
    from waypoint.commands.plan import edit
    from waypoint.dependencies import get_plan_locator, get_plan_reader, get_plan_writer, get_runner_guard
    from waypoint.params.plan import EditParams

    params = EditParams(folder, words, digest)
    result = getattr(edit, f"Command{command.capitalize()}")(
        params, get_plan_locator(), get_plan_reader(), get_plan_writer(), get_runner_guard()
    ).execute()
    _print_plan(ctx, result)


@cli.command("fix", help="Move each >>> before its marker and put the labels in order")
@_plan_folder
@_plan_sum
@click.pass_context
def fix(ctx: click.Context, folder: Path, digest: str | None) -> None:
    _edit_plan(ctx, "fix", folder, digest, ())


@cli.command("done", help="Tick step N (default: the current step)", context_settings=_EDIT_WORDS)
@_plan_folder
@_plan_sum
@click.argument("words", nargs=-1)
@click.pass_context
def done(ctx: click.Context, folder: Path, digest: str | None, words: tuple[str, ...]) -> None:
    _edit_plan(ctx, "done", folder, digest, words)


@cli.command("point", help="Make step N the current one", context_settings=_EDIT_WORDS)
@_plan_folder
@_plan_sum
@click.argument("words", nargs=-1)
@click.pass_context
def point(ctx: click.Context, folder: Path, digest: str | None, words: tuple[str, ...]) -> None:
    _edit_plan(ctx, "point", folder, digest, words)


@cli.command("add", help='Add an open step: add "text" [--before N]', context_settings=_EDIT_WORDS)
@_plan_folder
@_plan_sum
@click.argument("words", nargs=-1)
@click.pass_context
def add_step(ctx: click.Context, folder: Path, digest: str | None, words: tuple[str, ...]) -> None:
    _edit_plan(ctx, "add", folder, digest, words)


@cli.command(
    "wait", help="Make step N wait, or end its wait (see the usage in the plan rules)", context_settings=_EDIT_WORDS
)
@_plan_folder
@_plan_sum
@click.argument("words", nargs=-1)
@click.pass_context
def wait_step(ctx: click.Context, folder: Path, digest: str | None, words: tuple[str, ...]) -> None:
    _edit_plan(ctx, "wait", folder, digest, words)


@cli.command("waits", help="Run the check of each step that waits, in the agent sandbox")
@_plan_folder
@click.pass_context
def waits(ctx: click.Context, folder: Path) -> None:
    from waypoint.commands.plan.edit import Checks, CommandWaits
    from waypoint.dependencies import get_check_runner, get_plan_locator, get_plan_reader, get_sandbox_route
    from waypoint.params.plan import EditParams

    settings = get_settings(ctx, WaypointSettings)
    route = get_sandbox_route(settings)
    checks = Checks(route, settings.sandbox_launcher, get_check_runner(route))
    _print_plan(ctx, CommandWaits(EditParams(folder), get_plan_locator(), get_plan_reader(), checks).execute())


@cli.command("spec", help="Print the rules for worktree plans")
@click.pass_context
def spec(ctx: click.Context) -> None:
    from waypoint.commands.plan.read import CommandSpec

    _print_plan(ctx, CommandSpec().execute())


@cli.group("decision", help="Ask the person a question and get the reply")
def decision() -> None:
    pass


@decision.command("ask", help="Ask a new question", context_settings=_TEXT_WITH_DASH)
@click.argument("title")
@click.argument("question")
@click.pass_context
def ask(ctx: click.Context, title: str, question: str) -> None:
    from waypoint.commands.decision import CommandAsk
    from waypoint.dependencies import get_decision_store, get_project_root
    from waypoint.params.decision import AskParams

    try:
        folder = Path.cwd()
    except OSError:  # the working folder is gone: keep the question, without a project
        folder = None
    params = AskParams(
        title=title,
        question=question,
        folder=folder,
        terminal=os.environ.get("HC_TERMINAL_ID") or None,
    )
    store = get_decision_store(get_settings(ctx, WaypointSettings))
    _print_result(ctx, CommandAsk(params, store, get_project_root()).execute())


@decision.command("append", help="Add a follow-up to a pending request", context_settings=_TEXT_WITH_DASH)
@click.argument("request_id", metavar="ID")
@click.argument("text")
@click.pass_context
def append(ctx: click.Context, request_id: str, text: str) -> None:
    from waypoint.commands.decision import CommandAppend
    from waypoint.dependencies import get_decision_store
    from waypoint.params.decision import AppendParams

    store = get_decision_store(get_settings(ctx, WaypointSettings))
    _print_result(ctx, CommandAppend(AppendParams(request_id, text), store).execute())


@decision.command("read", help="Print one request", context_settings=_TEXT_WITH_DASH)
@click.argument("request_id", metavar="ID")
@click.pass_context
def read(ctx: click.Context, request_id: str) -> None:
    from waypoint.commands.decision import CommandRead
    from waypoint.dependencies import get_decision_store
    from waypoint.params.decision import ReadParams

    store = get_decision_store(get_settings(ctx, WaypointSettings))
    _print_result(ctx, CommandRead(ReadParams(request_id), store).execute())


@decision.command("wait", help="Wait for the reply to a request", context_settings=_TEXT_WITH_DASH)
@click.argument("request_id", metavar="ID")
@click.argument("seconds", required=False)
@click.pass_context
def wait(ctx: click.Context, request_id: str, seconds: str | None) -> None:
    from waypoint.commands.decision import CommandWait
    from waypoint.dependencies import get_decision_store
    from waypoint.params.decision import WaitParams

    params = WaitParams(request_id) if seconds is None else WaitParams(request_id, seconds)
    store = get_decision_store(get_settings(ctx, WaypointSettings))
    _print_result(ctx, CommandWait(params, store).execute())


@decision.command("pending", help="List the pending requests", context_settings=_TEXT_WITH_DASH)
@click.pass_context
def pending(ctx: click.Context) -> None:
    from waypoint.commands.decision import CommandPending
    from waypoint.dependencies import get_decision_store
    from waypoint.params.decision import PendingParams

    store = get_decision_store(get_settings(ctx, WaypointSettings))
    _print_result(ctx, CommandPending(PendingParams(), store).execute())


@decision.command("reply", help="Reply to a pending request", context_settings=_TEXT_WITH_DASH)
@click.argument("request_id", metavar="ID")
@click.argument("revision")
@click.argument("text")
@click.pass_context
def reply(ctx: click.Context, request_id: str, revision: str, text: str) -> None:
    from waypoint.commands.decision import CommandReply
    from waypoint.dependencies import get_decision_store
    from waypoint.params.decision import ReplyParams

    store = get_decision_store(get_settings(ctx, WaypointSettings))
    _print_result(ctx, CommandReply(ReplyParams(request_id, revision, text), store).execute())


@decision.command("dismiss", help="Close a pending request without a reply", context_settings=_TEXT_WITH_DASH)
@click.argument("request_id", metavar="ID")
@click.argument("revision")
@click.pass_context
def dismiss(ctx: click.Context, request_id: str, revision: str) -> None:
    from waypoint.commands.decision import CommandDismiss
    from waypoint.dependencies import get_decision_store
    from waypoint.params.decision import DismissParams

    store = get_decision_store(get_settings(ctx, WaypointSettings))
    _print_result(ctx, CommandDismiss(DismissParams(request_id, revision), store).execute())


@cli.command("inbox", help="List what needs the person")
@click.option("--json", "as_json", is_flag=True, help="Print one line of JSON")
@click.pass_context
def inbox(ctx: click.Context, as_json: bool) -> None:
    from waypoint.commands.inbox import CommandInbox
    from waypoint.dependencies import get_decision_store, get_project_describer
    from waypoint.params.inbox import InboxParams

    store = get_decision_store(get_settings(ctx, WaypointSettings))
    result = CommandInbox(InboxParams(), store, get_project_describer()).execute()
    if not result.success:
        console.panic(escape(result.error or ""), stderr=True, soft_wrap=True)
    value = result.metadata["value"]
    if as_json:
        console.console.out(json.dumps(value, separators=(",", ":")), highlight=False)
    else:
        _print_inbox(value)


@cli.command("serve", help="Run the web server in the agent sandbox")
@click.option("--host", default=None, help="Address to bind to (default: the serve_host setting)")
@click.option("--port", type=int, default=None, help="Port to listen on (default: the serve_port setting)")
@click.pass_context
def serve(ctx: click.Context, host: str | None, port: int | None) -> None:
    from waypoint.commands.serve import MISSING_EXTRA_ERROR, CommandServe
    from waypoint.dependencies import get_sandbox_route, get_web_server
    from waypoint.params.serve import ServeParams

    settings = get_settings(ctx, WaypointSettings)
    params = ServeParams(
        host=settings.serve_host if host is None else host,
        port=settings.serve_port if port is None else port,
    )
    result = CommandServe(params, get_sandbox_route(settings), lambda: get_web_server(settings)).execute()
    if result.success:
        console.success(result.output or "")
    elif result.error == MISSING_EXTRA_ERROR:
        console.require_import("waypoint-web", tool_name="waypoint serve")
    else:
        console.panic(escape(result.error or ""), stderr=True, soft_wrap=True)


@cli.group("token", help="Show or replace the login token of the web server")
def token() -> None:
    pass


@token.command("show", help="Print the token, and make one when there is none")
@click.pass_context
def show(ctx: click.Context) -> None:
    from waypoint.commands.token import CommandTokenShow
    from waypoint.dependencies import get_token_file

    _print_token(CommandTokenShow(get_token_file(get_settings(ctx, WaypointSettings))).execute())


@token.command("rotate", help="Replace the token, print the new one and end each login")
@click.pass_context
def rotate(ctx: click.Context) -> None:
    from waypoint.commands.token import CommandTokenRotate
    from waypoint.dependencies import get_token_file

    _print_token(CommandTokenRotate(get_token_file(get_settings(ctx, WaypointSettings))).execute())


if __name__ == "__main__":
    cli()
