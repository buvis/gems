"""Judge and show the wait checks of a worktree plan, and word the nudge for an agent."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from waypoint.domain.plan.shape import CHECK_MAX, MARKER, SPACE, fenced, one_line, unfit

__all__ = [
    "CHECK_MAX",
    "WAIT_MS",
    "Verdict",
    "literal",
    "nudge",
    "unfit",
    "unhidden",
    "unpointed",
    "verdict",
    "visible",
]

# A wait check gets 30 seconds.
WAIT_MS = 30000
SAID_MAX = 160
HIGH = "[" + chr(0xD800) + "-" + chr(0xDBFF) + "]"
LOW = "[" + chr(0xDC00) + "-" + chr(0xDFFF) + "]"
# A character that a check must not hold, and a pair of surrogates that is one character.
SHOWN = re.compile(f"{HIGH}{LOW}|[^ -~]")
# Control and hidden characters. The last two forms are the tag characters, as one character and as a pair.
HIDDEN = re.compile(
    "[\u0000-\u001f\u007f-\u00a0\u00ad\u034f\u061c\u115f\u1160\u1680\u17b4\u17b5\u180b-\u180f"
    "\u2000-\u200f\u2028-\u202f\u205f-\u206f\u2800\u3000\u3164\ufe00-\ufe0f\ufeff\uffa0]"
    "|[\U000e0000-\U000e01ef]"
    f"|{chr(0xDB40)}[{chr(0xDC00)}-{chr(0xDDEF)}]"
)
POINT = re.compile(rf"\A({SPACE}*)>>>{SPACE}?(?={MARKER}{SPACE})")
STRAY = re.compile(rf"\A({SPACE}*(?:>>>{SPACE}*)?{MARKER}{SPACE}+(?:\[[ xX]\]{SPACE}+)?)>>>[ \t]*")
LEAD = re.compile(rf"\A({SPACE}*)(>{{3,}})")
QUOTES = re.compile(r"\A>{3,}")
UNDEFINED = object()


@dataclass
class Verdict:
    """What a wait check says: whether the wait is over, and the words for it."""

    over: bool
    text: str

    def to_json(self) -> dict[str, object]:
        """Give the two fields in their order."""
        return {"over": self.over, "text": self.text}


def units(text: str) -> int:
    """Count the UTF-16 units of a text, as the length of a JavaScript string does."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def clip(text: str, size: int) -> str:
    """Keep the first ``size`` UTF-16 units; a pair cut in the middle leaves its high half."""
    kept = []
    used = 0
    for char in text[:size]:
        step = 2 if ord(char) > 0xFFFF else 1
        if used + step > size:
            if used < size:
                kept.append(chr(0xD800 + ((ord(char) - 0x10000) >> 10)))
            break
        kept.append(char)
        used += step
    return "".join(kept)


def coded(match: re.Match[str]) -> str:
    """Show a matched character as ``<U+XXXX>``, with one code for a pair of surrogates."""
    found = match.group()
    if len(found) == 2:
        code = 0x10000 + ((ord(found[0]) - 0xD800) << 10) + (ord(found[1]) - 0xDC00)
    else:
        code = ord(found)
    return f"<U+{code:04X}>"


def visible(command: str) -> str:
    """Show a check for the eyes: each character that is not printable ASCII as its code, a long check cut."""
    text = f"{clip(command, CHECK_MAX)} ..." if units(command) > CHECK_MAX else command
    return SHOWN.sub(coded, text)


def unhidden(text: str) -> str:
    """Show each control character and hidden character as its code."""
    return HIDDEN.sub(coded, text)


def literal(text: str) -> str:
    """Escape a leading ``>>>`` so that Markdown shows it as written."""
    return QUOTES.sub(lambda marks: "\\>" * len(marks.group()), text)


def unpointed(details: str) -> str:
    """Give details as Markdown: no pointer on a sub-step, each other ``>>>`` as written, code blocks as they are."""
    lines = details.split("\n")
    code = fenced(lines)
    return "\n".join(line if code[i] else escape(line) for i, line in enumerate(lines))


def escape(line: str) -> str:
    """Drop the pointer of a sub-step and escape each other leading ``>>>`` of a line."""
    line = POINT.sub(lambda found: found.group(1), line, count=1)
    line = STRAY.sub(lambda found: f"{found.group(1)}\\>\\>\\> ", line, count=1)
    return LEAD.sub(lambda found: found.group(1) + "\\>" * len(found.group(2)), line, count=1)


def js_string(value: Any) -> str:
    """Convert a JSON value to text as JavaScript's ``String()`` does."""
    if value is UNDEFINED:
        return "undefined"
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, list):
        return ",".join("" if item is None else js_string(item) for item in value)
    return "[object Object]" if isinstance(value, dict) else str(value)


def verdict(result: Any, threw: bool = False) -> Verdict:
    """Say what the result of a wait check means.

    Exit code 0 ends the wait. Each other result leaves the step waiting, and a thrown value never
    ends a wait, whatever it holds.

    Args:
        result: What the command gave, or what it threw.
        threw: Whether ``result`` was thrown.

    Returns:
        Whether the wait is over, and the words for it.
    """
    if isinstance(result, BaseException):
        result = {"message": str(result)}
    record = result if isinstance(result, Mapping) else {}
    code = None if threw else record.get("code")
    number = isinstance(code, int | float) and not isinstance(code, bool)
    if number and code == 0:
        return Verdict(over=True, text="the wait is over")
    if number:
        raw = js_string(record.get("stderr", UNDEFINED))
    elif record.get("message") is not None:
        raw = js_string(record["message"])
    else:
        raw = result if isinstance(result, str) else ""
    said = unhidden(clip(one_line(raw), SAID_MAX))
    why = f"exit {js_string(code)}" if number else "no result"
    return Verdict(over=False, text=f"still waiting ({why}{f': {said}' if said else ''})")


def nudge(plan: Any, problems: Sequence[str] = (), stale: bool = True, unsaved: bool = False) -> str:
    """Word what an agent is told about its plan, as one line.

    Args:
        plan: The plan: a mapping or an object with ``file``, and ``git`` set to False outside git.
        problems: The lines that break the format, from lint.
        stale: Whether commits came after the plan last changed.
        unsaved: Whether the plan has edits that no commit holds.

    Returns:
        The words, with no line break.
    """
    file = plan.get("file", UNDEFINED) if isinstance(plan, Mapping) else getattr(plan, "file", UNDEFINED)
    git = plan.get("git") if isinstance(plan, Mapping) else getattr(plan, "git", None)
    name = f"The worktree plan {js_string(file)}"
    rule = 'the "Worktree plan" rule in AGENTS.md'
    if not problems and not stale and unsaved:
        return (
            f'{name} has changes that no commit holds. Commit it with the message "docs(plan): update worktree plan".'
        )
    how = (
        'tick finished steps ("[x]"; without a box: "DONE <date>" at the end of the line), start the line of the '
        'current step with >>> (">>> 2. text", never "2. >>> text"), check the PRDs that the plan names against '
        'prds/, add follow-ups as steps, verify each step that waits with "node ~/.config/herdr-app/bin/plan.mjs waits"'
    )
    commit = "" if git is False else " Then commit it."
    if not problems:
        return (
            f"{name} is older than HEAD. Update it as {rule} says: {how}.{commit} "
            "If the plan is still correct, say so and change nothing."
        )
    older = f" The plan is also older than HEAD: {how}." if stale else ""
    return one_line(f"{name} breaks its format: {'; '.join(problems)}. Fix these lines as {rule} says.{older}{commit}")
