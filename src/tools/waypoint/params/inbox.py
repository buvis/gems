"""Parameters of the inbox command."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class InboxParams:
    """Parameters to list what needs the person."""
