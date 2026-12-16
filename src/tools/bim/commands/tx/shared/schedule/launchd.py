"""The macOS launchd artifact: a pure plist renderer, unit-testable off-platform.

:func:`render_plist` returns the XML text for a ``LaunchAgent`` that runs
``/bin/sh -c '<bim> tx ingest; <bim> tx maintain'`` daily at ``HH:MM`` with an
explicit ``PATH`` and both output streams appended to one log file. It touches
no filesystem and no ``launchctl``; the installer owns those.

The label is namespaced ``net.buvis.bim.tx`` so a bootout targets exactly this
agent and never another LaunchAgent.
"""

from __future__ import annotations

import shlex
from xml.sax.saxutils import escape

__all__ = ["LABEL", "render_plist", "scheduled_command"]

LABEL = "net.buvis.bim.tx"

_PLIST_HEAD = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
    '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
    '<plist version="1.0">\n'
)


def scheduled_command(binary: str) -> str:
    """Return the ``tx ingest; tx maintain`` shell command for ``binary``.

    The binary is shell-quoted. A semicolon, not ``&&``: a failed ingest must
    never stop the maintenance pass that follows it.
    """
    q = shlex.quote(binary)
    return f"{q} tx ingest; {q} tx maintain"


def render_plist(*, binary: str, hour: int, minute: int, path_env: str, log_path: str) -> str:
    """Render the LaunchAgent plist XML.

    Args:
        binary: Absolute path to the ``bim`` executable.
        hour: Hour of day, 0-23.
        minute: Minute, 0-59.
        path_env: The ``PATH`` captured at install time.
        log_path: File that receives both stdout and stderr of the run.

    Raises:
        ValueError: If ``hour`` or ``minute`` is out of range.
    """
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"hour must be 0-23 and minute 0-59, got {hour}:{minute}")
    command = scheduled_command(binary)
    return (
        f"{_PLIST_HEAD}"
        "<dict>\n"
        "  <key>Label</key>\n"
        f"  <string>{escape(LABEL)}</string>\n"
        "  <key>ProgramArguments</key>\n"
        "  <array>\n"
        "    <string>/bin/sh</string>\n"
        "    <string>-c</string>\n"
        f"    <string>{escape(command)}</string>\n"
        "  </array>\n"
        "  <key>EnvironmentVariables</key>\n"
        "  <dict>\n"
        "    <key>PATH</key>\n"
        f"    <string>{escape(path_env)}</string>\n"
        "  </dict>\n"
        "  <key>StartCalendarInterval</key>\n"
        "  <dict>\n"
        "    <key>Hour</key>\n"
        f"    <integer>{hour}</integer>\n"
        "    <key>Minute</key>\n"
        f"    <integer>{minute}</integer>\n"
        "  </dict>\n"
        "  <key>StandardOutPath</key>\n"
        f"  <string>{escape(log_path)}</string>\n"
        "  <key>StandardErrorPath</key>\n"
        f"  <string>{escape(log_path)}</string>\n"
        "  <key>RunAtLoad</key>\n"
        "  <false/>\n"
        "</dict>\n"
        "</plist>\n"
    )
