from __future__ import annotations

import io
import logging
import re
import sys
from contextlib import contextmanager
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Generator
    from pathlib import Path

    from buvis.pybase.result import CommandResult
    from rich.console import Capture
    from rich.status import Status

from buvis.pybase.adapters.console.capturing_rich_handler import CapturingRichHandler
from rich.columns import Columns
from rich.console import Console, Group, RenderableType
from rich.markdown import Markdown
from rich.markup import escape
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.text import Text

CHECKMARK = "[bold green1]\u2714[/bold green1]"
WARNING = "[bold orange3]\u26a0[/bold orange3]"
CROSSMARK = "[bold indian_red]\u2718[/bold indian_red]"
STYLE_SUCCESS_MSG = "spring_green1"
STYLE_WARNING_MSG = "light_goldenrod3"
STYLE_FAILURE_MSG = "bold light_salmon3"
# C0 (except TAB and newline), DEL and C1: a terminal can act on these.
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def replace_control_chars(text: str) -> str:
    """Replace terminal control characters with ``?``, keeping TAB and newline."""
    return _CONTROL_CHARS.sub("?", text)


class ConsoleAdapter:
    """Rich console wrapper for styled terminal output.

    Example:
        >>> from buvis.pybase.adapters import ConsoleAdapter
        >>> console = ConsoleAdapter()
        >>> console.success("Operation completed")

    Checkmark, warning, and failure flows reuse the
    `CHECKMARK`, `WARNING`, and `CROSSMARK` markers together with
    `STYLE_SUCCESS_MSG`, `STYLE_WARNING_MSG`, and `STYLE_FAILURE_MSG`
    so decorated messages remain consistent.
    """

    def __init__(self: ConsoleAdapter) -> None:
        """Initialize the console adapter.

        On Windows wrap `sys.stdout.buffer` with UTF-8 so `CHECKMARK`,
        `WARNING`, and `CROSSMARK` glyphs render properly using their
        respective `STYLE_*_MSG` colors.
        """
        if sys.platform == "win32" and hasattr(sys.stdout, "buffer"):
            utf8_stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
            self.console = Console(file=utf8_stdout, log_path=False)
        else:
            self.console = Console(log_path=False)
        # For diagnostics that must stay out of machine-read stdout (git filter
        # payloads, --json). sys.stderr escapes unencodable glyphs by default.
        self.err_console = Console(stderr=True, log_path=False)

    def format_success(self: ConsoleAdapter, message: str) -> str:
        """Return a green checkmark Rich markup string.

        Args:
            message (str): Text to format.

        Returns:
            str: Rich markup string with checkmark and green styling.
        """
        return f" {CHECKMARK} [{STYLE_SUCCESS_MSG}]{replace_control_chars(message)}[/{STYLE_SUCCESS_MSG}]"

    def success(self: ConsoleAdapter, message: str) -> None:
        """Print a green checkmark status message.

        Args:
            message (str): Text to display.
        """
        self.console.print(self.format_success(message))

    def format_warning(self: ConsoleAdapter, message: str) -> str:
        """Return an orange warning symbol Rich markup string.

        Args:
            message (str): Text to format.

        Returns:
            str: Rich markup string with warning symbol and orange styling.
        """
        return f" {WARNING} [{STYLE_WARNING_MSG}]{replace_control_chars(message)}[/{STYLE_WARNING_MSG}]"

    def warning(self: ConsoleAdapter, message: str) -> None:
        """Print an orange warning status message.

        Args:
            message (str): Text to display.
        """
        self.console.print(self.format_warning(message))

    def format_failure(self: ConsoleAdapter, message: str, details: str | None = None) -> str:
        """Return a red crossmark Rich markup string with optional details.

        Args:
            message (str): Text to format.
            details (str | None): Additional detail text to append.

        Returns:
            str: Rich markup string with crossmark and red styling.
        """
        formatted_message = f" {CROSSMARK} [{STYLE_FAILURE_MSG}]{replace_control_chars(message)}[/{STYLE_FAILURE_MSG}]"

        if details:
            formatted_message += f" \n\n Details:\n\n {replace_control_chars(details)}"

        return formatted_message

    def failure(
        self: ConsoleAdapter,
        message: str,
        details: str | None = None,
        *,
        soft_wrap: bool = False,
        stderr: bool = False,
    ) -> None:
        """Print a red failure message, optionally including details.

        Args:
            message (str): Text to display.
            details (str | None): Additional information to display after the failure message.
            soft_wrap (bool): Leave line wrapping to the terminal, so a long path is never split.
            stderr (bool): Print on stderr, keeping stdout clean for machine-read output.
        """
        target = self.err_console if stderr else self.console
        target.print(self.format_failure(message, details), soft_wrap=soft_wrap)

    def panic(
        self: ConsoleAdapter,
        message: str,
        details: str | None = None,
        *,
        soft_wrap: bool = False,
        stderr: bool = False,
    ) -> None:
        """Print a failure message and exit the program.

        Args:
            message (str): Text to display.
            details (str | None): Additional information to display after the failure message.
            soft_wrap (bool): Leave line wrapping to the terminal, so a long path is never split.
            stderr (bool): Print on stderr, keeping stdout clean for machine-read output.

        Note:
            Terminates the program by calling `sys.exit(1)`.
        """
        self.failure(message, details, soft_wrap=soft_wrap, stderr=stderr)
        sys.exit(1)

    def status(self: ConsoleAdapter, message: str) -> Status:
        """Return a Rich Status context manager with arrow3 spinner.

        Args:
            message (str): Text to display while the status context is active.

        Returns:
            Status: Context manager for long-running operations.
        """
        return self.console.status(replace_control_chars(message), spinner="arrow3")

    def capture(self: ConsoleAdapter) -> Capture:
        """Return a Rich Capture context manager for console output.

        Returns:
            Capture: Context manager that captures console output.
        """
        return self.console.capture()

    def confirm(self: ConsoleAdapter, question: str) -> bool:
        """Prompt the user for confirmation via Rich Confirm.ask.

        Args:
            question (str): Prompt text presented to the user.

        Returns:
            bool: Result of the confirmation.
        """
        return Confirm.ask(replace_control_chars(question))

    def choose(
        self: ConsoleAdapter,
        question: str,
        choices: list[str],
        default: str | None = None,
    ) -> str:
        """Prompt the user to select from a list of choices.

        Args:
            question: The prompt text.
            choices: Valid choices.
            default: Pre-selected default value.

        Returns:
            The user's selection.
        """
        question = replace_control_chars(question)
        if default is not None:
            return Prompt.ask(question, choices=choices, default=default)
        return Prompt.ask(question, choices=choices)

    def render(self: ConsoleAdapter, renderable: RenderableType) -> None:
        """Print a Rich renderable object directly.

        Args:
            renderable: Any Rich renderable (Table, Panel, Tree, etc.).
        """
        self.console.print(renderable)

    def print(self: ConsoleAdapter, message: str, *, mode: str = "normal") -> None:
        """Render text through the console with optional rendering modes.

        Args:
            message (str): Content to print.
            mode (str): Rendering mode, one of ``normal``, ``raw``, or
                ``markdown_with_frontmatter``.
        """
        return self.console.print(_stylize_text(message, mode))

    def info(self: ConsoleAdapter, message: str) -> None:
        """Print dimmed informational text."""
        self.console.print(f"[dim]{replace_control_chars(message)}[/dim]")

    def print_side_by_side(  # noqa: PLR0913  # side-by-side display needs both panels' title+text+mode
        self: ConsoleAdapter,
        title_left: str,
        text_left: str,
        title_right: str,
        text_right: str,
        *,
        mode_left: str = "normal",
        mode_right: str = "normal",
    ) -> None:
        """Render two panels in a half-width, side-by-side layout where each panel
        uses half the console width to keep columns balanced.

        Args:
            title_left (str): Panel title for the left column.
            text_left (str): Content for the left column body.
            title_right (str): Panel title for the right column.
            text_right (str): Content for the right column body.
            mode_left (str): Rendering mode for the left column content.
            mode_right (str): Rendering mode for the right column content.

        Example:
            >>> console.print_side_by_side(
            ...     title_left="Config",
            ...     text_left="name: buvis\\n---\\n# details",
            ...     title_right="Result",
            ...     text_right="Success",
            ...     mode_left="markdown_with_frontmatter",
            ...     mode_right="raw",
            ... )
        """
        width = self.console.width // 2

        panel_left = Panel.fit(
            _stylize_text(text_left, mode_left),
            title=title_left,
            width=width,
        )
        panel_right = Panel.fit(
            _stylize_text(text_right, mode_right),
            title=title_right,
            width=width,
        )

        columns = Columns(
            [panel_left, panel_right],
            expand=True,
            equal=True,
            padding=(0, 1),
        )

        return self.console.print(columns)

    def report_result(  # noqa: PLR0913  # Keep existing callbacks and message overrides compatible.
        self: ConsoleAdapter,
        result: CommandResult,
        *,
        success_msg: str | None = None,
        failure_msg: str = "Failed",
        on_success: Callable[[CommandResult], None] | None = None,
        on_failure: Callable[[CommandResult], None] | None = None,
        literal: bool = False,
        exit_on_failure: bool = False,
    ) -> None:
        """Print warnings then success/failure from a CommandResult.

        Args:
            result: The command result to report.
            success_msg: Override message on success (default: result.output).
            failure_msg: Fallback message on failure (default: "Failed").
            on_success: Custom handler called instead of default success output.
            on_failure: Custom handler called instead of default failure output.
            literal: Keep emoji codes (``:name:``) as text in standard messages.
                Square brackets print as written in both modes. Custom callbacks
                still receive the original result.
            exit_on_failure: Exit with code 1 after reporting a failed result.
        """

        def emit(message: str, reporter: Callable[[str], None], marker: str, style: str) -> None:
            if literal:
                self.render(Text.from_markup(f" {marker} ").append(replace_control_chars(message), style=style))
            else:
                reporter(escape(message))

        warnings = result.warnings
        failures = [result.error or failure_msg]
        if not result.success and on_failure is None and warnings and result.error == "\n".join(warnings):
            # The error only repeats the warnings (every input failed): say each once, as a failure.
            warnings, failures = [], result.warnings

        for i in result.info:
            emit(i, self.success, CHECKMARK, STYLE_SUCCESS_MSG)
        for w in warnings:
            emit(w, self.warning, WARNING, STYLE_WARNING_MSG)
        if result.success:
            if on_success is not None:
                on_success(result)
            elif success_msg or result.output:
                emit(success_msg or result.output or "", self.success, CHECKMARK, STYLE_SUCCESS_MSG)
            return
        if on_failure is not None:
            on_failure(result)
        else:
            for message in failures:
                emit(message, self.failure, CROSSMARK, STYLE_FAILURE_MSG)
        if exit_on_failure:
            sys.exit(1)

    def require_import(self: ConsoleAdapter, extra: str, tool_name: str | None = None) -> None:
        """Panic with a standardized install hint for a missing optional extra.

        Args:
            extra: The extras key (e.g. "muc", "bim").
            tool_name: Display name for the tool. Defaults to *extra*.
        """
        name = tool_name or extra
        self.panic(f"{name} requires the '{extra}' extra. Install with: uv tool install buvis-gems\\[{extra}]")

    def validate_path(
        self: ConsoleAdapter,
        path: Path,
        *,
        kind: str = "dir",
        label: str | None = None,
    ) -> None:
        """Panic if *path* does not exist as the expected kind.

        Args:
            path: Path to check.
            kind: ``"dir"`` (default) or ``"file"``.
            label: Human-readable name for error messages. Defaults to *str(path)*.
        """
        display = label or str(path)
        if kind == "file":
            if not path.is_file():
                self.panic(f"{display} doesn't exist")
        elif not path.is_dir():
            self.panic(f"{display} isn't a directory")

    def nl(self: ConsoleAdapter) -> None:
        """Output an empty line to the console."""
        return self.console.out("")


def _stylize_text(text: str, mode: str) -> RenderableType:
    if mode == "raw":
        return Text(text)

    if mode == "markdown_with_frontmatter":
        return Group(*_stylize_text_md_frontmatter(text))

    return text


def _stylize_text_md_frontmatter(markdown_text: str) -> list[RenderableType]:
    yaml_content, _, markdown_content = markdown_text.partition("\n---\n")

    def highlight_yaml(yaml_text: str) -> list[RenderableType]:
        lines = yaml_text.split("\n")
        highlighted_lines: list[RenderableType] = []

        for line in lines:
            if ":" in line:
                key, value = line.split(":", 1)
                highlighted_line = Text()
                highlighted_line.append(key.strip(), style="#859900")
                highlighted_line.append(":", style="bold gray")
                highlighted_line.append(value, style="#b58900")
            else:
                highlighted_line = Text(line, style="#859900")

            highlighted_lines.append(highlighted_line)

        return highlighted_lines

    md = Markdown(markdown_content)
    output_lines: list[RenderableType] = [line for line in highlight_yaml(yaml_content) if str(line).rstrip() != "---"]
    output_lines.append(md)

    return output_lines


console = ConsoleAdapter()


@contextmanager
def logging_to_console(
    *,
    show_level: bool = True,
    show_time: bool = False,
    show_path: bool = False,
) -> Generator[None, None, None]:
    """Context manager that routes logging output through the Rich console.

    Temporarily adds a :class:`CapturingRichHandler` to the root logger, setting the
    logger level to ``INFO`` while the context is active and restoring the previous
    handler and level on exit.

    Args:
        show_level (bool): Include the log level in the captured output. Defaults to ``True``.
        show_time (bool): Include timestamps in the captured output. Defaults to ``False``.
        show_path (bool): Include the logger path in the captured output. Defaults to ``False``.

    Yields:
        None: Logging is redirected to the Rich console for the duration of the context.

    Example:
        >>> with logging_to_console():
        ...     logging.info("Hello Rich")
    """
    handler = CapturingRichHandler(
        console=console.console,
        show_level=show_level,
        show_time=show_time,
        show_path=show_path,
        rich_tracebacks=False,
        tracebacks_show_locals=False,
    )

    logger = logging.getLogger()
    logger.addHandler(handler)
    original_level = logger.level
    logger.setLevel(logging.INFO)

    try:
        yield
    finally:
        logger.removeHandler(handler)
        logger.setLevel(original_level)
