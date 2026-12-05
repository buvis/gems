"""Spawn options that keep a capability's children off the terminal."""

from __future__ import annotations

import subprocess
import sys
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterator

__all__ = ["child_kwargs", "detached"]

_detached = [False]


@contextmanager
def detached() -> Iterator[None]:
    """Run capability children with no terminal for the duration of the block.

    A run without elevation uses this, so neither sudo nor a tool's own
    credential prompt (pip's getpass reads /dev/tty) can stop the run.
    """
    previous = _detached[0]
    _detached[0] = True
    try:
        yield
    finally:
        _detached[0] = previous


def child_kwargs() -> dict[str, Any]:
    """``subprocess.run`` options for a capability child: /dev/null stdin and a
    new session with no controlling terminal inside :func:`detached`, else none."""
    if not _detached[0] or sys.platform == "win32":
        return {}
    return {"stdin": subprocess.DEVNULL, "start_new_session": True}
