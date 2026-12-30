"""Run a wait check that an agent wrote, in the agent sandbox only."""

from __future__ import annotations

import contextlib
import os
import re
import signal
import subprocess
import threading
from pathlib import Path
from typing import TYPE_CHECKING

from waypoint.domain.plan import WAIT_MS, Verdict, unfit, verdict
from waypoint.domain.plan.shape import HAND, told

if TYPE_CHECKING:
    from typing import IO

    from waypoint.adapters.sandbox import Route

__all__ = ["KEEP", "RUN", "run_check"]

# What a check gets of the environment of its caller. Source: ~/.config/herdr-app/mods/tab-notes/plan.js, const KEEP.
KEEP = (
    "HOME USER LOGNAME SHELL PATH TMPDIR LANG LC_ALL LC_CTYPE TZ TERM GH_CONFIG_DIR GIT_SSH_COMMAND "
    "HERDR_SOCKET_PATH MISE_EXEC_AUTO_INSTALL XDG_CONFIG_HOME XDG_DATA_HOME XDG_CACHE_HOME XDG_STATE_HOME"
)
# For sh, with the root of the checkout as $1 and the check as $2. Source: plan.js, const RUN.
RUN = "; ".join(
    [
        'cd "$1" || exit',
        "check=$2",
        "if (: </dev/tty) 2>/dev/null || (: >/dev/tty) 2>/dev/null; then "
        'echo "not run: this command has a terminal, and a check must not get one" >&2; exit 126; fi',
        "set --",
        f"for name in {KEEP}; do "
        'eval "if [ \\"\\${$name+set}\\" ]; then set -- \\"\\$@\\" \\"$name=\\$$name\\"; fi"; done',
        'exec /usr/bin/env -i "$@" /bin/sh -c "$check"',
    ]
)
LAUNCHER_PATH = re.compile(r"/[^=]*")
EMPTY_FOLDER = Path("/var/empty")
SAID_LIMIT = 65536
GRACE = 2


def _not_run(reason: str) -> Verdict:
    return Verdict(over=False, text=f"still waiting (not run: {reason})")


def run_check(root: Path, command: str, route: Route, *, timeout: float = WAIT_MS / 1000) -> Verdict:
    """Run one check and say what it shows.

    Nothing runs for a check that a person makes or cannot read, with no launcher outside the sandbox, or
    through a launcher whose path is not absolute or holds "=". The root and the command are arguments:
    no shell reads them as code before the sandbox.

    Args:
        root: The root of the checkout. A direct check runs here.
        command: The check.
        route: Where this process runs (``sandbox.route``).
        timeout: Seconds that the check gets. Afterwards its process group ends.

    Returns:
        Whether the wait is over, and the words for it.
    """
    if (reason := _refusal(command, route)) is not None:
        return _not_run(reason)
    arguments = ["/bin/sh", "-c", RUN, "sh", str(root), command]
    if route.kind == "through":
        arguments = ["/usr/bin/env", "GIT_DIR=/dev/null", str(route.launcher), *arguments]
        folder = EMPTY_FOLDER if EMPTY_FOLDER.is_dir() else Path("/")
    else:
        folder = root
    try:
        child = subprocess.Popen(
            arguments,
            cwd=folder,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
    except OSError as exc:
        return verdict(exc, threw=True)
    said = _Said(child.stderr)
    try:
        child.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        _end_group(child)
        return verdict(TimeoutError(f"the check ran longer than {timeout:g} seconds"), threw=True)
    except BaseException:
        # A caller that cancels (Ctrl-C) must not leave a check running in its own session.
        _end_group(child)
        raise
    # A descendant that keeps the pipe open must not hold this call: the text is what came until then.
    said.finish()
    # A death by signal has a negative code: it gives no exit code.
    code = child.returncode if child.returncode >= 0 else None
    return verdict({"code": code, "stderr": said.text()})


class _Said:
    """Keep the first bytes of what a check writes to stderr, and drain the rest."""

    def __init__(self, pipe: IO[bytes] | None) -> None:
        self._pipe = pipe
        self._kept = bytearray()
        self._thread = threading.Thread(target=self._drain, daemon=True)
        self._thread.start()

    def _drain(self) -> None:
        if self._pipe is None:
            return
        with contextlib.suppress(OSError, ValueError):
            while chunk := os.read(self._pipe.fileno(), 65536):
                self._kept += chunk[: max(0, SAID_LIMIT - len(self._kept))]

    def finish(self) -> None:
        self._thread.join(GRACE)

    def text(self) -> str:
        return bytes(self._kept).decode("utf-8", "replace")


def _refusal(command: str, route: Route) -> str | None:
    if told(command) is not None or HAND.fullmatch(command):
        return "a person makes this check"
    if (unfit_reason := unfit(command)) is not None:
        return f"the check {unfit_reason}"
    if route.kind == "none" or (route.kind == "through" and route.launcher is None):
        return "no sandbox launcher was named"
    if route.kind == "through" and not LAUNCHER_PATH.fullmatch(str(route.launcher)):
        return "the path of the sandbox launcher cannot be used"
    return None


def _end_group(child: subprocess.Popen[bytes]) -> None:
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        child.kill()
    with contextlib.suppress(subprocess.TimeoutExpired):
        child.wait(timeout=GRACE)
