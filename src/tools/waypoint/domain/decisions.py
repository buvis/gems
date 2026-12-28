"""Rules for the texts and numbers of a decision request."""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass
from typing import Any

JS_TRIM = (
    "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000\ufeff"
)
TITLE_LIMIT = 120
TEXT_LIMIT = 8000
NOT_FOUND = "Request not found."
NOT_PENDING = "Request is no longer pending."
CHANGED = "The request changed. Review the latest version before trying again."

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_PREFIXED = re.compile(r"0[xX][0-9a-fA-F]+|0[oO][0-7]+|0[bB][01]+")
_MAX_REVISION = 2**53 - 1
_MAX_WAIT_SECONDS = 120


class DecisionError(Exception):
    """A rule or the store refused; the text is the sentence for the caller.

    It is no ``ValueError``: the store turns a ``ValueError`` into a
    ``DecisionError``, and the error of a rule must pass through unchanged.
    """


@dataclass(frozen=True)
class Request:
    """One decision request and its answer."""

    id: str
    terminal: str | None
    title: str
    messages: list[str]
    created: int
    revision: int
    state: str
    reply: str | None
    project: str | None
    answered: int | None

    def to_dict(self) -> dict[str, Any]:
        """Give the ten fields in their order."""
        return asdict(self)


def well_formed(value: str) -> str:
    """Replace each lone surrogate with U+FFFD, because ``sqlite3`` raises on them."""
    return value.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def require_text(value: str, label: str, limit: int) -> str:
    """Give the trimmed text, or refuse it when it is empty, too long or not plain."""
    text = well_formed(value).strip(JS_TRIM)
    # The limit counts UTF-16 units, as the length of a JavaScript string does.
    if not text or len(text.encode("utf-16-le")) // 2 > limit or _CONTROL.search(text):
        raise DecisionError(f"{label} must contain 1 to {limit} characters of plain text.")
    return text


def require_title(value: str) -> str:
    """Give the trimmed title, or refuse it when it is no plain text on one line."""
    title = require_text(value, "Title", TITLE_LIMIT)
    if "\n" in title:
        raise DecisionError("Title must fit on one line.")
    return title


def require_revision(value: str | int) -> int:
    """Give the revision as a number, or refuse it."""
    revision = _whole_number(value)
    if revision is None or not 1 <= revision <= _MAX_REVISION:
        raise DecisionError("Invalid request revision.")
    return revision


def require_wait_seconds(value: str | int) -> int:
    """Give the wait in seconds as a number, or refuse it."""
    seconds = _whole_number(value)
    if seconds is None or not 1 <= seconds <= _MAX_WAIT_SECONDS:
        raise DecisionError(f"Wait must be 1 to {_MAX_WAIT_SECONDS} seconds.")
    return seconds


def _whole_number(value: str | int) -> int | None:
    # The reference reads numbers with the Number(text) of JavaScript. The patterns come
    # first because int() and float() also accept 1_0 and the digits of other scripts.
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if not isinstance(value, str):
        return None
    text = value.strip(JS_TRIM)
    if _PREFIXED.fullmatch(text):
        return int(text, 0)
    if _DECIMAL.fullmatch(text):
        number = float(text)
        if math.isfinite(number) and number.is_integer():
            return int(number)
    return None
