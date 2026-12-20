"""``bim tx schedule install|status|uninstall``: thin commands over the schedule installer."""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from buvis.pybase.result import CommandResult

from bim.commands.tx.shared.lock import LockBusyError
from bim.commands.tx.shared.paths import read_last_maintain
from bim.commands.tx.shared.schedule import installer
from bim.commands.tx.shared.schedule.installer import ScheduleResult, UnsupportedPlatformError

if TYPE_CHECKING:
    import datetime as dt

__all__ = ["CommandTxScheduleInstall", "CommandTxScheduleStatus", "CommandTxScheduleUninstall", "resolve_binary"]

_AT = re.compile(r"([0-9]{2}):([0-9]{2})")


def resolve_binary() -> str:
    """Return ``bim`` found on PATH (symlinks resolved), else an absolute ``sys.argv[0]``, else ``"bim"``."""
    found = shutil.which("bim")
    if found:
        return str(Path(found).resolve())
    argv0 = Path(sys.argv[0])
    return str(argv0) if argv0.is_absolute() else "bim"


def _to_command_result(res: ScheduleResult) -> CommandResult:
    return CommandResult(
        success=res.success,
        output=res.message if res.success else None,
        error=None if res.success else res.message,
        metadata={"artifact": res.artifact_path},
    )


class CommandTxScheduleInstall:
    """Install or re-install the daily ``bim tx ingest; bim tx maintain`` schedule."""

    def __init__(
        self,
        *,
        at: str = "03:00",
        binary: str | None = None,
        path_env: str | None = None,
        backend_error: str | None = None,
        config_error: str | None = None,
        now: dt.datetime | None = None,
    ) -> None:
        self.at = at
        self.binary = binary
        self.path_env = path_env
        self.backend_error = backend_error
        self.config_error = config_error
        self.now = now

    def execute(self) -> CommandResult:
        if self.config_error is not None:
            return CommandResult(success=False, error=self.config_error)
        if self.backend_error is not None:
            return CommandResult(success=False, error=self.backend_error)
        match = _AT.fullmatch(self.at)
        if match is None or int(match.group(1)) > 23 or int(match.group(2)) > 59:
            return CommandResult(success=False, error=f"--at must be HH:MM between 00:00 and 23:59, got {self.at!r}")
        try:
            res = installer.install(
                binary=self.binary or resolve_binary(),
                hour=int(match.group(1)),
                minute=int(match.group(2)),
                path_env=self.path_env,
                now=self.now,
            )
        except (UnsupportedPlatformError, LockBusyError, ValueError, OSError) as exc:
            return CommandResult(success=False, error=str(exc))
        return _to_command_result(res)


class CommandTxScheduleStatus:
    """Report whether the schedule is installed, unmodified and loaded, and when maintain last ran."""

    def execute(self) -> CommandResult:
        try:
            info = installer.status(last_maintain=read_last_maintain())
        except (UnsupportedPlatformError, ValueError, OSError) as exc:
            return CommandResult(success=False, error=str(exc))
        lines = [
            f"schedule: {info.message}",
            f"artifact: {info.artifact_path}",
            f"present on disk: {info.present_on_disk}",
            f"hash matches: {info.hash_matches}",
            f"loaded: {info.loaded}",
            f"scheduled time: {info.scheduled_time or '(none)'}",
            f"last maintain: {info.last_maintain or 'never'}",
        ]
        metadata = {
            "installed": info.installed,
            "artifact": info.artifact_path,
            "present_on_disk": info.present_on_disk,
            "hash_matches": info.hash_matches,
            "loaded": info.loaded,
            "scheduled_time": info.scheduled_time,
            "last_maintain": info.last_maintain,
        }
        return CommandResult(success=True, output="\n".join(lines), metadata=metadata)


class CommandTxScheduleUninstall:
    """Remove the owned schedule artifact."""

    def execute(self) -> CommandResult:
        try:
            res = installer.uninstall()
        except (UnsupportedPlatformError, LockBusyError, OSError) as exc:
            return CommandResult(success=False, error=str(exc))
        return _to_command_result(res)
