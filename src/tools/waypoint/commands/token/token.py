"""One command class for each token action."""

from __future__ import annotations

from typing import TYPE_CHECKING

from buvis.pybase.result import CommandResult

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from waypoint.adapters.token_file import TokenFile


def _result_of(action: Callable[[], str], path: Path) -> CommandResult:
    """Run the action and give its token, or the reason why the file failed."""
    try:
        return CommandResult(success=True, output=action())
    except OSError as exc:
        return CommandResult(success=False, error=f"Token file {path}: {exc.strerror}")


class CommandTokenShow:
    """Give the token, and make one when there is none."""

    def __init__(self, token_file: TokenFile) -> None:
        self.token_file = token_file

    def execute(self) -> CommandResult:
        return _result_of(self.token_file.ensure, self.token_file.path)


class CommandTokenRotate:
    """Replace the token with a new one."""

    def __init__(self, token_file: TokenFile) -> None:
        self.token_file = token_file

    def execute(self) -> CommandResult:
        return _result_of(self.token_file.rotate, self.token_file.path)
