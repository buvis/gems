"""The Linux cron artifact: a pure crontab-fragment renderer, unit-testable off-platform.

:func:`render_cron_line` returns the three-line fragment ``bim tx`` manages: a
begin marker line, the schedule entry, and an end marker line. The markers sit
on their own comment lines because cron keeps a trailing comment as part of a
value. ``PATH`` is set inline per command so no environment line leaks to the
user's own entries. It touches no ``crontab`` binary; the installer owns that.
"""

from __future__ import annotations

import shlex

__all__ = ["MANAGED_MARKER", "render_cron_line"]

MANAGED_MARKER = "# bim-tx-managed"


def render_cron_line(*, binary: str, hour: int, minute: int, path_env: str, log_path: str) -> str:
    """Render the bim-tx-managed crontab fragment.

    Args:
        binary: Absolute path to the ``bim`` executable.
        hour: Hour of day, 0-23.
        minute: Minute, 0-59.
        path_env: The ``PATH`` captured at install time.
        log_path: File that receives the run's output.

    Returns:
        Three newline-terminated lines: begin marker, entry, end marker.

    Raises:
        ValueError: If ``hour`` or ``minute`` is out of range, or if a value
            holds ``%`` (cron turns it into a newline).
    """
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"hour must be 0-23 and minute 0-59, got {hour}:{minute}")
    for value in (binary, path_env, log_path):
        if "%" in value:
            raise ValueError(f"cron cannot carry '%' in {value!r}")
    q, qp, ql = shlex.quote(binary), shlex.quote(path_env), shlex.quote(log_path)
    entry = f"{minute} {hour} * * * {{ PATH={qp} {q} tx ingest; PATH={qp} {q} tx maintain; }} >> {ql} 2>&1"
    return f"{MANAGED_MARKER} begin\n{entry}\n{MANAGED_MARKER} end\n"
