from __future__ import annotations

from logging import LogRecord
from typing import Any

from rich.console import Console
from rich.logging import RichHandler


class CapturingRichHandler(RichHandler):
    """RichHandler that captures log output to a specific Rich Console.

    With ``soft_wrap`` a record prints as level name and message, never
    hard-wrapped; the time and path columns are not shown.
    """

    def __init__(self, console: Console, *args: Any, soft_wrap: bool = False, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.console = console
        self.soft_wrap = soft_wrap

    def emit(self, record: LogRecord) -> None:
        """Render and print a log record to the captured console."""
        message = self.format(record)
        message_renderable = self.render_message(record, message)
        if self.soft_wrap:
            # RichHandler's table layout folds long words whatever print() is told.
            self.console.print(self.get_level_text(record), message_renderable, soft_wrap=True)
            return
        rendered = self.render(
            record=record,
            traceback=None,
            message_renderable=message_renderable,
        )
        self.console.print(rendered)
