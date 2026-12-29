"""Tell whether the plan runner of Herdr owns a plan, by its saved state."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

__all__ = ["owning_group"]


def owning_group(root: Path) -> str | None:
    """Give the name of the parallel group that a saved runner state holds for a checkout.

    The state outlives a stop: a saved group owns the plan until it is accepted or cleared.

    Args:
        root: The root of the checkout.

    Returns:
        The group name, or None when no runner state, or none with a group, is saved.

    Raises:
        ValueError: The state file cannot be read as JSON.
    """
    base = Path(os.environ.get("XDG_STATE_HOME") or Path(os.path.expanduser("~")) / ".local/state")
    file = base / "herdr-plan-runner" / re.sub(r"[^A-Za-z0-9]+", "-", str(root)) / "state.json"
    try:
        state = json.loads(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        raise ValueError(f"{file}: {exc}") from exc
    batch = state.get("batch") if isinstance(state, dict) else None
    if not batch:
        return None
    name = batch.get("name") if isinstance(batch, dict) else None
    return str(name) if name is not None else "undefined"
