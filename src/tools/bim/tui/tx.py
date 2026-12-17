from __future__ import annotations

from typing import TYPE_CHECKING, Any

from buvis.pybase.result import CommandResult
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.screen import Screen
from textual.widgets import Footer, Header, Label, OptionList, RichLog, Switch

if TYPE_CHECKING:
    from bim.settings import BimSettings

VERBS = ("status", "validate", "ingest", "maintain")


def _run_command(command: Any) -> CommandResult:
    try:
        result: CommandResult = command.execute()
    except Exception as exc:
        return CommandResult(success=False, error=str(exc))
    return result


class TxScreen(Screen[None]):
    """Run a Tiromex verb and show its result. The command decides everything."""

    CSS = """
    TxScreen OptionList { height: auto; margin: 0 1; }
    #tx-dry-run { height: auto; margin: 0 1; }
    #tx-dry-run Label { padding: 1 1; }
    TxScreen RichLog { height: 1fr; margin: 0 1; border: solid $accent; }
    """
    BINDINGS = [Binding("escape", "app.pop_screen", "Back", show=True)]

    def __init__(self, settings: BimSettings) -> None:
        super().__init__()
        self._settings = settings
        self._tx_busy = False

    def compose(self) -> ComposeResult:
        yield Header()
        yield OptionList(*VERBS)
        with Horizontal(id="tx-dry-run"):
            yield Switch(value=False)
            yield Label("Dry run")
        yield RichLog()
        yield Footer()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if self._tx_busy:
            return
        from bim.dependencies import build_tx_command

        log = self.query_one(RichLog)
        log.clear()
        dry_run = bool(self.query_one(Switch).value)
        command = build_tx_command(VERBS[event.option_index], self._settings, {"dry_run": dry_run})
        if isinstance(command, CommandResult):
            self._render_result(command)
            return
        self._tx_busy = True
        self._execute(command, self.app)

    @work(thread=True)
    def _execute(self, command: Any, app: App[Any]) -> None:
        try:
            app.call_from_thread(self._render_result, _run_command(command))
        finally:
            self._tx_busy = False

    def _render_result(self, result: CommandResult) -> None:
        if not self.is_attached:
            return
        log = self.query_one(RichLog)
        if result.output:
            log.write(result.output)
        for warning in result.warnings:
            log.write(f"WARNING: {warning}")
        if result.error or not result.success:
            log.write(f"ERROR: {result.error or 'command failed'}")
