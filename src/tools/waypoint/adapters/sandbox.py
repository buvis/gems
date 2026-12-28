"""Say where this process runs: inside the agent sandbox, outside it with a launcher, or neither."""

from __future__ import annotations

import ctypes
import errno
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

if sys.platform != "win32":
    import pwd

if TYPE_CHECKING:
    from collections.abc import Callable


@dataclass(frozen=True)
class Route:
    """In the sandbox (direct), outside it with a launcher that runs (through), or outside it without one (none)."""

    kind: Literal["direct", "through", "none"]
    launcher: Path | None = None


def account_home() -> Path:
    """Give the home folder from the account database, because a caller can change ``HOME``."""
    if sys.platform == "win32":
        return Path.home()
    try:
        return Path(pwd.getpwuid(os.getuid()).pw_dir)
    except KeyError:
        return Path.home()


def access_errno(path: Path, mode: int) -> int:
    """Ask access(2) and give 0 when allowed, else the error number, which ``os.access`` hides."""
    if sys.platform == "win32":
        return 0 if os.access(path, mode) else errno.EACCES
    libc = ctypes.CDLL(None, use_errno=True)
    libc.access.argtypes = [ctypes.c_char_p, ctypes.c_int]
    return 0 if libc.access(os.fsencode(path), mode) == 0 else ctypes.get_errno()


def route(home: Path, launcher: Path, access: Callable[[Path, int], int] = access_errno) -> Route:
    """Say where the process runs. Only EPERM on both folders proves the sandbox: file modes give EACCES."""
    if access(home, os.W_OK) == errno.EPERM and access(launcher.parent, os.W_OK) == errno.EPERM:
        return Route("direct")
    # access(2) says yes also for a folder that can be searched.
    if access(launcher, os.X_OK) == 0 and not launcher.is_dir():
        return Route("through", launcher)
    return Route("none")
