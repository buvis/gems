"""Read a worktree plan and its checksum."""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

__all__ = ["read_plan"]


def read_plan(path: Path) -> tuple[str | None, str | None]:
    """Return UTF-8 text and the SHA-256 digest of the same bytes."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return None, None
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Plan is not valid UTF-8: {path}") from exc
    return text, hashlib.sha256(data).hexdigest()
