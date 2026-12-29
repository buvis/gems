"""Parameters of the decision commands."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AskParams:
    """Parameters of a new decision request."""

    title: str
    question: str
    folder: Path | None
    terminal: str | None


@dataclass(frozen=True)
class AppendParams:
    """Parameters of a follow-up to a request."""

    request_id: str
    text: str


@dataclass(frozen=True)
class ReadParams:
    """Parameters to read one request."""

    request_id: str


@dataclass(frozen=True)
class WaitParams:
    """Parameters to wait for the end of a request."""

    request_id: str
    seconds: str | int = 30


@dataclass(frozen=True)
class PendingParams:
    """Parameters to list the pending requests."""


@dataclass(frozen=True)
class ReplyParams:
    """Parameters of a reply to a request."""

    request_id: str
    revision: str | int
    text: str


@dataclass(frozen=True)
class DismissParams:
    """Parameters to dismiss a request."""

    request_id: str
    revision: str | int
