"""Inputs for reading a worktree plan."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path


@dataclass(frozen=True)
class PlanParams:
    folder: Path


@dataclass(frozen=True)
class EditParams:
    folder: Path
    args: tuple[str, ...] = ()
    sum: str | None = None
