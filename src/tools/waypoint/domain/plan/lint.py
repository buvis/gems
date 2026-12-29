"""Report, repair and renumber the format faults of a Herdr worktree plan."""

from __future__ import annotations

import re
from decimal import Decimal

from waypoint.domain.decisions import JS_TRIM
from waypoint.domain.plan.parallel import parallel_faults
from waypoint.domain.plan.shape import (
    CHECK,
    MARKER,
    POINTER,
    SPACE,
    STRAY,
    Row,
    one_line,
    parse,
    point,
    told,
    unfit,
    unstray,
    wait_at,
)

# A box with no marker before it, and a box that is neither `[ ]` nor `[x]`.
BARE_BOX = re.compile(rf"{SPACE}*(?:>>>{SPACE}*)?\[[ xX]?\](?:{SPACE}|\Z)")
BAD_BOX = re.compile(
    rf"{SPACE}*(?:>>>{SPACE}*)?{MARKER}{SPACE}+"
    rf"(?:\[[^\]A-Za-z0-9_{JS_TRIM}\U00010000-\U0010ffff]?\](?:{SPACE}|\Z)"
    rf"|\[[ xX]\](?=[^{JS_TRIM}(\[])"
    rf"|\[(?:{SPACE}{{2,3}}|{SPACE}+[xX]{SPACE}*|[xX]{SPACE}+)\])"
)
WAITING = re.compile(r"\(waiting for\b", re.ASCII | re.IGNORECASE)
DIGIT = re.compile("[0-9]")
COUNTED = re.compile(r"[0-9]+[.)]")
NUMBER = re.compile(r"[0-9]+")
NUMBER_PART = re.compile(r"[0-9]+[a-z]*")


def spanless(text: str) -> str:
    """Return the text without its code spans, for words that a span only quotes."""
    runs = [(m.start(), len(m.group())) for m in re.finditer("`+", text)]
    seen: dict[int, int] = {}
    partner = [-1] * len(runs)
    for i in range(len(runs) - 1, -1, -1):
        partner[i] = seen.get(runs[i][1], -1)
        seen[runs[i][1]] = i
    out = []
    start = 0
    a = 0
    while a < len(runs):
        b = partner[a]
        if b >= 0:
            out.append(text[start : runs[a][0]])
            start = runs[b][0] + runs[b][1]
            a = b
        a += 1
    out.append(text[start:])
    return "".join(out)


def _strays(lines: list[str], rows: list[Row]) -> tuple[list[int], str, int | None]:
    had = [i for i, line in enumerate(lines) if STRAY.match(line) and not rows[i].code]
    pointed = any(row.here and POINTER.match(lines[i]) for i, row in enumerate(rows))
    clean = "\n".join(line if rows[i].code else unstray(line) for i, line in enumerate(lines))
    now = parse(clean)
    keep = None if pointed else next((i for i in had if now[i].step and not now[i].done), None)
    return had, clean, keep


def _stray_head(line: str) -> str:
    found = STRAY.match(line)
    return found.group(1) if found else ""


def _line_faults(lines: list[str], rows: list[Row]) -> list[str]:
    out: list[str] = []
    had, _, keep = _strays(lines, rows)
    stray = set(had)
    for i, line in enumerate(lines):
        if rows[i].code:
            continue
        if i in stray:
            before = re.sub(rf"{SPACE}*(?:>>>{SPACE}*)?", "", _stray_head(line), count=1)
            marker = f"{one_line(before)} "
            if i != keep:
                out.append(f'line {i + 1}: remove the ">>>" behind "{marker}" (there it is text, not the pointer)')
            else:
                indent = ", keep the indent" if re.match(SPACE, line) else ""
                out.append(
                    f'line {i + 1}: write ">>> {marker}text", not "{marker}>>> text" '
                    f'(">>>" goes before the marker{indent})'
                )
        elif BARE_BOX.match(line):
            out.append(f'line {i + 1}: a box needs a list marker before it: write "- [ ] text"')
        elif BAD_BOX.match(line):
            out.append(f'line {i + 1}: the box must be "[ ]" or "[x]", with one blank behind it')
    pointed = [i for i, r in enumerate(rows) if r.here and POINTER.match(lines[i])]
    for i in pointed:
        if not rows[i].step:
            out.append(
                f'line {i + 1}: ">>>" must stand before a step, and a step is a list line ("1. text", "- [ ] text")'
            )
        elif rows[i].done:
            out.append(
                f'line {i + 1}: ">>>" stands on a finished step: put it before the current open step, or remove it'
            )
    if len(pointed) > 1:
        out.append(f'lines {", ".join(str(i + 1) for i in pointed)}: only one line can start with ">>>"')
    return out


def _words_faults(r: Row, n: int) -> list[str]:
    """Report a stray `(waiting for` before the end of a step line, or one that is no wait."""
    waited = wait_at(r.text)
    title = r.text if r.waits is None or waited is None else waited[1]
    if not (WAITING.search(title) and WAITING.search(spanless(title))):
        return []
    if r.waits is not None:
        return [
            f'line {n}: the line says "(waiting for" before its end too: '
            'keep one "(waiting for <who or what>)", at the end'
        ]
    if r.text.rstrip(JS_TRIM).endswith(")"):
        return [f'line {n}: end the line with "(waiting for <who or what>)": a name, and one ")" for each "(" in it']
    return [f'line {n}: write "(waiting for <who or what>)" at the end of the line of the step']


def _check_faults(rows: list[Row], i: int) -> list[str]:
    r = rows[i]
    at = [j + 1 for j in r.checks]
    out = _words_faults(r, i + 1)
    if r.waits is None:
        if at:
            out.append(
                f'line {at[0]}: "Wait check:" belongs to a step whose line ends with "(waiting for <who or what>)"'
            )
    elif not at:
        out.append(
            f'line {i + 1}: a step that waits needs the line "Wait check: <command>" in its details '
            '(exit 0: the wait is over), or "Wait check: ask: <instructions>" when only a person can check it'
        )
    elif len(at) > 1:
        out.append(
            f'lines {", ".join(str(n) for n in at)}: a step has one "Wait check:" line (join commands with "&&")'
        )
    else:
        check = rows[r.checks[0]].check
        if not check:
            out.append(
                f'line {at[0]}: "Wait check:" needs a command, or "ask: <instructions>" when only a person can check it'
            )
        elif told(check) == "":
            out.append(
                f'line {at[0]}: "Wait check: ask:" needs instructions: '
                "what the person looks at, and what shows that the wait is over"
            )
        elif told(check) is None and (bad := unfit(check)):
            out.append(
                f"line {at[0]}: the wait check {bad}: write one short command in printable ASCII characters "
                "(longer work goes in a script that the check calls)"
            )
    return out


def lint(text: str) -> list[str]:
    """Return one sentence for each fault of the plan format, or an empty list for a sound plan."""
    lines = text.split("\n")
    rows = parse(text)
    out = _line_faults(lines, rows)
    # A step that waits names its check, and a check belongs to a step that waits.
    for i, r in enumerate(rows):
        if r.blank or r.code or r.done:
            continue
        if r.orphan:
            out.append(f'line {i + 1}: "Wait check:" belongs in the details of a step that waits')
        if not r.step:
            continue
        if CHECK.match(r.text):
            out.append(
                f'line {i + 1}: "Wait check:" is a line of the details of a step: write it without a list marker'
            )
            continue
        out.extend(_check_faults(rows, i))
    if "parallel:" in text:
        out.extend(parallel_faults(text))
    return out


def repair(text: str) -> str:
    """Move each `>>>` from behind the marker of a step to where it belongs."""
    had, clean, keep = _strays(text.split("\n"), parse(text))
    if not had:
        return text
    return clean if keep is None else point(clean, keep)


def format_label(value: float) -> str:
    """Expand the shortest decimal below the JavaScript exponential notation threshold."""
    if value >= 1e21:
        return "Infinity" if value == float("inf") else str(value)
    return format(Decimal(str(value)), "f").removesuffix(".0")


def tidy(text: str) -> str:
    """Renumber the steps of each list so that their labels read in order."""
    lines = text.split("\n")
    rows = parse(text)
    lists: list[tuple[int, list[int]]] = []
    open_lists: list[tuple[int, list[int]]] = []
    for i, row in enumerate(rows):
        if row.blank or row.code:
            continue
        while open_lists and open_lists[-1][0] > row.indent:
            open_lists.pop()
        if row.head and not row.indent:
            open_lists.clear()
        if not row.step:
            continue
        if not (open_lists and open_lists[-1][0] == row.indent):
            created: tuple[int, list[int]] = (row.indent, [])
            open_lists.append(created)
            lists.append(created)
        open_lists[-1][1].append(i)
    for _, at in lists:
        first = next((n for n, i in enumerate(at) if DIGIT.search(rows[i].marker)), -1)
        if first < 0:
            continue
        counted = any(COUNTED.fullmatch(rows[i].marker) for i in at)
        first_number = NUMBER.match(rows[at[first]].marker)
        start = float(first_number.group()) if first_number else 0.0
        for place, i in enumerate(at):
            row = rows[i]
            if not DIGIT.search(row.marker):
                continue
            number = format_label(start + place - first)
            following = NUMBER_PART.sub(lambda _m: number, row.marker, count=1) if counted else "-"
            lines[i] = row.prefix.replace(row.marker, following, 1) + row.text
    return "\n".join(lines)
