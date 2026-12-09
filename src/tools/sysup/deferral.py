"""Remember failed interpreter moves so a tool is retried weekly, not on every run."""

from __future__ import annotations

import json
import os
from datetime import date, timedelta
from pathlib import Path

from buvis.pybase.filesystem.atomic_write import atomic_write_text

from sysup.step_result import StepResult

__all__ = ["Deferrals"]

_RETRY_AFTER = timedelta(days=7)


class Deferrals:
    """Dated failures for one capability, stored under ``$XDG_STATE_HOME/sysup``."""

    def __init__(self: Deferrals, name: str) -> None:
        self._name = name

    @property
    def _path(self: Deferrals) -> Path:
        xdg = os.environ.get("XDG_STATE_HOME")
        base = Path(xdg) if xdg else Path.home() / ".local" / "state"
        return base / "sysup" / f"{self._name}_deferred.json"

    def _read(self: Deferrals) -> dict[str, str]:
        try:
            data = json.loads(self._path.read_text())
        except (OSError, ValueError):
            return {}
        if not isinstance(data, dict):
            return {}
        return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)}

    def _write(self: Deferrals, data: dict[str, str]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(self._path, json.dumps(data, indent=2))

    def hold(self: Deferrals, key: str, label: str, kept: str, target: str) -> StepResult | None:
        """Return a non-red step while ``key`` failed less than a week ago, else ``None``."""
        since = self._read().get(key)
        if since is None:
            return None
        try:
            retry_on = date.fromisoformat(since) + _RETRY_AFTER
        except ValueError:
            return None
        if date.today() >= retry_on:
            return None
        message = f"{kept}, python {target} install failed {since}; retry {retry_on}"
        return StepResult(label, success=True, status="warned", message=message)

    def record(self: Deferrals, key: str) -> None:
        self._write({**self._read(), key: date.today().isoformat()})

    def clear(self: Deferrals, key: str) -> None:
        data = self._read()
        if data.pop(key, None) is not None:
            self._write(data)
