"""Change one step of a Herdr worktree plan and return the new text."""

from __future__ import annotations

import re
from dataclasses import dataclass

from waypoint.domain.decisions import JS_TRIM
from waypoint.domain.plan.shape import MARKER, SPACE, Row, below, end, one_line, parse, shape, told, unstamp, wait_at

__all__ = [
    "Move",
    "add",
    "end_wait",
    "follow",
    "moved",
    "point",
    "redetail",
    "remove",
    "retitle",
    "set_wait",
    "shift",
    "toggle",
]

POINTER = re.compile(rf"({SPACE}*)>>>({SPACE}*)")
STRAYS = re.compile(rf"({SPACE}*(?:>>>{SPACE}*)?{MARKER}{SPACE}+(?:\[[ xX]\]{SPACE}+)?)((?:>>>{SPACE}*)+)")
BOX_TEXT = re.compile(rf"\[[ xX]\](?:{SPACE}|\Z)")
OPEN_BOX = re.compile(r"\[[xX]\]")
LEADING_BLANK_LINES = re.compile(r"\A(?:[ \t]*\n)+")
LINE_BREAK = re.compile(rf"{SPACE}*\n{SPACE}*")
WAITING_FOR = re.compile(rf"\Awaiting for{SPACE}+", re.ASCII | re.IGNORECASE)
ASCII_DIGITS = re.compile("[0-9]+")


@dataclass
class Move:
    """A text after a step moved, and the line where the step is."""

    text: str
    line: int

    def to_json(self) -> dict[str, object]:
        return {"text": self.text, "line": self.line}


def _row(rows: list[Row], i: int) -> Row | None:
    return rows[i] if 0 <= i < len(rows) else None


def _flat(text: str) -> str:
    """Make typed text one line: a line break becomes one blank, inner blanks stay."""
    return LINE_BREAK.sub(" ", text).strip(JS_TRIM)


def _unmark(line: str) -> str:
    """Take the pointer off a line. Text that starts with ``>>>`` but is no pointer stays."""
    if not shape(line).here or not (match := POINTER.match(line)):
        return line
    return match.group(1) + match.group(2)[1:] + line[match.end() :]


def _unstray(line: str) -> str:
    """Remove each ``>>>`` behind the marker of a step."""
    while match := STRAYS.match(line):
        line = match.group(1) + re.sub(r">>>[ \t]*", "", match.group(2)) + line[match.end() :]
    return line


def _mark(line: str) -> str:
    line = _unstray(line)
    lead = line[: len(line) - len(line.lstrip(JS_TRIM))]
    return f"{lead}>>> {line[len(lead) :]}"


def _span(command: str) -> str:
    """Write a command as a code span that Markdown shows as written."""
    fence = "`" * (max((len(run) for run in re.findall("`+", command)), default=0) + 1)
    if command.startswith("`") or command.endswith("`"):
        return f"{fence} {command} {fence}"
    return fence + command + fence


def toggle(text: str, i: int, date: str) -> str:
    """Tick a step (its box, else ``DONE <date>``) or open it again.

    A tick on the current step moves ``>>>`` to the next open step of the same list. A step that is
    opened again takes ``>>>`` back from a later step.

    Args:
        text: The plan.
        i: The index of the line of the step.
        date: The date written after DONE, for a step with no box.

    Returns:
        The new plan, or the same text when line ``i`` is no step.
    """
    lines = text.split("\n")
    rows = parse(text)
    me = _row(rows, i)
    if me is None or not me.step:
        return text
    if me.own:
        lines[i] = OPEN_BOX.sub("[ ]", me.prefix, count=1) + unstamp(me.text)
        reopened = "\n".join(lines)
        now = parse(reopened)
        last = max((j for j, row in enumerate(now) if row.here), default=-1)
        # Not inside a finished step: its sub-steps stay finished with it.
        return point(reopened, i) if not now[i].done and last > i else reopened
    stop = end(rows, i)
    mine = any(row.here for row in rows[i:stop])
    for j in range(i + 1, stop):
        if rows[j].here:
            lines[j] = _unmark(lines[j])
    lines[i] = _unmark(
        me.prefix.replace("[ ]", "[x]", 1) + me.text if me.box else f"{lines[i].rstrip(JS_TRIM)} DONE {date}."
    )
    for j in range(stop, len(rows) if mine else 0):
        row = rows[j]
        if row.blank or row.indent > me.indent:
            continue
        if row.indent < me.indent:
            break
        if not row.step or row.done:
            continue
        lines[j] = _mark(_unmark(lines[j]))
        break
    return "\n".join(lines)


def point(text: str, i: int) -> str:
    """Make a step the current one: ``>>>`` stands before it and nowhere else."""
    rows = parse(text)
    row = _row(rows, i)
    if row is None or not row.step:
        return text
    return "\n".join(
        line if rows[j].code else _mark(_unmark(line)) if j == i else _unmark(line)
        for j, line in enumerate(text.split("\n"))
    )


def retitle(text: str, i: int, body: str) -> str:
    """Give one line new text. Its indent, ``>>>``, marker and box stay."""
    lines = text.split("\n")
    me = _row(parse(text), i)
    clean = _flat(body)
    if me is None or me.blank or not clean:
        return text
    # A box typed before the text of a step that has none would tick it: it stays text.
    guard = "\\" if me.step and not me.box and BOX_TEXT.match(clean) else ""
    lines[i] = me.prefix + guard + clean
    return "\n".join(lines)


def add(text: str, body: str, before: int | None = None) -> str:
    """Insert a sibling step before line ``before``, else append it like the last outer step."""
    from waypoint.domain.plan.lint import tidy

    clean = _flat(body)
    lines = text.split("\n")
    rows = parse(text)
    if not clean:
        return text
    if before is not None:
        target = _row(rows, before)
        if target is None or not target.step:
            return text
        box = "[ ] " if target.box else ""
        lines.insert(before, f"{' ' * target.indent}{target.marker} {box}{clean}")
        return tidy("\n".join(lines))
    steps = [row.indent for row in rows if row.step]
    if not steps:
        return f"{text.rstrip(JS_TRIM)}{chr(10) if text.strip(JS_TRIM) else ''}- [ ] {clean}\n"
    depth = min(steps)
    at = max(j for j, row in enumerate(rows) if row.step and row.indent == depth)
    last = rows[at]
    marker = ASCII_DIGITS.sub(lambda found: str(int(found.group()) + 1), last.marker, count=1)
    box = "[ ] " if last.box else ""
    lines.insert(end(rows, at), f"{' ' * depth}{marker} {box}{clean}")
    return tidy("\n".join(lines))


def redetail(text: str, i: int, body: str) -> str:
    """Replace the details of a step: the lines below it, indented like the old details."""
    lines = text.split("\n")
    rows = parse(text)
    me = _row(rows, i)
    if me is None or not me.step:
        return text
    block, pad, _ = below(lines, rows, i)
    under = pad or " " * (me.indent + len(me.marker) + 1)
    fresh = LEADING_BLANK_LINES.sub("", body).rstrip(JS_TRIM)
    # The blanks at the end of a line stay: two of them are a line break in Markdown.
    new = [under + line if line.strip(JS_TRIM) else "" for line in fresh.split("\n")] if fresh else []
    lines[i + 1 : i + 1 + len(block)] = new
    return "\n".join(lines)


def remove(text: str, i: int) -> str:
    """Remove a line and the lines indented below it."""
    lines = text.split("\n")
    rows = parse(text)
    row = _row(rows, i)
    if row is None or row.blank:
        return text
    del lines[i : end(rows, i)]
    return "\n".join(lines)


def shift(text: str, i: int, by: int) -> str:
    """Move a step before the step above it (``by`` < 0) or after the step below it."""
    return moved(text, i, by).text


def moved(text: str, i: int, by: int) -> Move:
    """Move a step like :func:`shift` and say where the step is afterwards.

    Written numbers stay in their places: the two steps trade them.
    """
    lines = text.split("\n")
    rows = parse(text)
    me = _row(rows, i)
    if me is None or not me.step:
        return Move(text, i)
    if by < 0:
        j = i - 1
        while j >= 0 and (rows[j].blank or rows[j].indent > me.indent):
            j -= 1
    else:
        j = end(rows, i)
        while j < len(rows) and rows[j].blank:
            j += 1
    other = _row(rows, j)
    if other is None or not other.step or other.indent != me.indent:
        return Move(text, i)
    a, b = (j, i) if by < 0 else (i, j)
    upper = lines[a : end(rows, a)]
    gap = lines[end(rows, a) : b]
    lower = lines[b : end(rows, b)]
    top, bottom = rows[a], rows[b]
    if re.search("[0-9]", top.marker) and re.search("[0-9]", bottom.marker):
        upper[0] = top.prefix.replace(top.marker, bottom.marker, 1) + top.text
        lower[0] = bottom.prefix.replace(bottom.marker, top.marker, 1) + bottom.text
    lines[a : end(rows, b)] = [*lower, *gap, *upper]
    return Move("\n".join(lines), a if by < 0 else a + len(lower) + len(gap))


def follow(base: str, i: int, fresh: str) -> int:
    """Find line ``i`` of ``base`` in ``fresh``, a newer text of the same file.

    The pointer is no part of a step. Returns -1 when the line changed, is gone, or when equal
    lines came or went, so nobody can tell which one it is.
    """

    def blocks(source: str) -> list[str]:
        lines = source.split("\n")
        rows = parse(source)
        result = []
        for j, row in enumerate(rows):
            if row.blank:
                result.append("")
                continue
            kind = "step" if row.step else "code" if row.code else "line"
            result.append(f"{kind}\n" + "\n".join([_unmark(lines[j]), *lines[j + 1 : end(rows, j)]]))
        return result

    was = blocks(base)
    if not 0 <= i < len(was) or not was[i]:
        return -1
    before = [j for j, block in enumerate(was) if block == was[i]]
    after = [j for j, block in enumerate(blocks(fresh)) if block == was[i]]
    return after[before.index(i)] if len(before) == len(after) else -1


def set_wait(text: str, i: int, who: str | None, command: str | None) -> str:
    """Make an open step wait: its line ends with ``(waiting for <who>)`` and a check line follows.

    A wait that the step has is replaced. Nothing is written for a name that would not be read
    back as the wait (a parenthesis with no partner).
    """
    lines = text.split("\n")
    rows = parse(text)
    me = _row(rows, i)
    name = WAITING_FOR.sub("", one_line(who or ""), count=1)
    check = _flat(command or "")
    if me is None or not me.step or me.done or not name or not check:
        return text
    old = wait_at(me.text)
    said = f"{old[1] if old else me.text.rstrip(JS_TRIM)} (waiting for {name})"
    again = wait_at(said)
    if again is None or again[0] != name:
        return text
    _, pad, _ = below(lines, rows, i)
    for j in reversed(me.checks):
        del lines[j]
    lines[i] = me.prefix + said
    written = _span(check) if told(check) is None else check
    lines.insert(i + 1, f"{pad or ' ' * (me.indent + len(me.marker) + 1)}Wait check: {written}")
    return "\n".join(lines)


def end_wait(text: str, i: int) -> str:
    """End the wait of a step: the words leave its line, and the check leaves its details."""
    lines = text.split("\n")
    me = _row(parse(text), i)
    if me is None or not me.step or (me.waits is None and not me.checks):
        return text
    for j in reversed(me.checks):
        del lines[j]
    old = wait_at(me.text)
    lines[i] = me.prefix + (old[1] if old else me.text.rstrip(JS_TRIM))
    return "\n".join(lines)
