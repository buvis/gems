"""Read the line, block and wait structure of a Herdr worktree plan."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from waypoint.domain.decisions import JS_TRIM

# Keep JavaScript whitespace even where ASCII mode restricts word boundaries and case folding.
SPACE = f"[{JS_TRIM}]"
MARKER = r"(?:[0-9]+(?:[a-z]*\.|\))|[-*+])"
POINTER = re.compile(rf"({SPACE}*)>>>({SPACE}*)")
BEFORE_STRAY = rf"\A({SPACE}*(?:>>>{SPACE}*)?{MARKER}{SPACE}+(?:\[[ xX]\]{SPACE}+)?)"
STRAY = re.compile(rf"{BEFORE_STRAY}>>>[ \t]*")
STRAYS = re.compile(rf"{BEFORE_STRAY}((?:>>>{SPACE}*)+)")
PARTS = re.compile(
    rf"({SPACE}*)(>>>{SPACE}*)?((?:#{{1,6}}|{MARKER}){SPACE}+)?(\[[ xX]\](?:{SPACE}+|\Z))?(.*)", re.DOTALL
)
STAMP = re.compile(rf"\bDONE(?: [0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}\b|[.!]?{SPACE}*\Z)", re.ASCII)
WAITS = re.compile(rf"\(waiting for{SPACE}", re.ASCII | re.IGNORECASE)
CHECK = re.compile("wait check:", re.ASCII | re.IGNORECASE)
ASK = re.compile("ask:", re.ASCII | re.IGNORECASE)
HAND = re.compile(r"(?:/usr/bin/|/bin/)?false")
FENCE = re.compile(r"(`{3,}|~{3,})(.*)", re.DOTALL)
CHECK_MAX = 300


@dataclass
class Row:
    blank: bool = False
    indent: int = 0
    kids: int = 0
    marker: str = ""
    text: str = ""
    prefix: str = ""
    head: bool = False
    step: bool = False
    box: bool = False
    here: bool = False
    current: bool = False
    own: bool = False
    done: bool = False
    code: bool = False
    label: str | None = None
    waits: str | None = None
    check: str | None = None
    checks: list[int] = field(default_factory=list)
    orphan: bool = False

    def to_json(self) -> dict[str, object]:
        if self.blank:
            return {"blank": True}
        result: dict[str, object] = {
            "indent": self.indent,
            "kids": self.kids,
            "marker": self.marker,
            "text": self.text,
            "prefix": self.prefix,
            "head": self.head,
            "step": self.step,
            "box": self.box,
            "here": self.here,
            "current": self.current,
            "own": self.own,
            "done": self.done,
            "code": self.code,
        }
        if self.step:
            result.update(label=self.label, checks=self.checks)
        if self.waits is not None:
            result["waits"] = self.waits
        if self.check is not None:
            result["check"] = self.check
        if self.orphan:
            result["orphan"] = True
        return result


@dataclass
class Wait:
    line: int
    label: str
    who: str
    check: str | None
    at: int
    hand: bool
    ask: str | None
    unfit: str | None
    title: str

    def to_json(self) -> dict[str, object]:
        return asdict(self)


@dataclass(kw_only=True)
class OutlineRow(Row):
    line: int
    details: str = ""
    wait: Wait | None = None

    def to_json(self) -> dict[str, object]:
        result = super().to_json()
        result["line"] = self.line
        if self.step:
            result["details"] = self.details
            result["wait"] = (
                None
                if self.wait is None
                else {key: value for key, value in self.wait.to_json().items() if key not in {"line", "label"}}
            )
        return result


def plan_path(root: str, branch: str | None) -> str:
    suffix = "-" + branch.replace("/", "-") if branch else ""
    return f"{root}/docs/dev/project-management/plans/next{suffix}.md"


def one_line(text: str) -> str:
    return re.sub(rf"{SPACE}+", " ", text).strip(JS_TRIM)


def unstamp(text: str) -> str:
    match = STAMP.search(text)
    return text[: match.start()].rstrip(JS_TRIM) if match else text


def wait_at(text: str) -> tuple[str, str] | None:
    """Return the name and title only for a balanced wait at the end of the line."""
    line = text.rstrip(JS_TRIM)
    if not line.endswith(")"):
        return None
    depth = 0
    for i in range(len(line) - 1, -1, -1):
        if line[i] == ")":
            depth += 1
        elif line[i] == "(":
            depth -= 1
            if depth == 0:
                match = WAITS.match(line, i)
                if match and (who := one_line(line[match.end() : -1])):
                    return who, line[:i].rstrip(JS_TRIM)
                break
    return None


def bare(written: str) -> str:
    """Remove a Markdown code span only when it wraps the whole command."""
    text = written.strip(JS_TRIM)
    size = len(text) - len(text.lstrip("`"))
    if size == len(text):
        return text if size % 2 else ""
    if not size or size != len(text) - len(text.rstrip("`")):
        return text
    inner = text[size:-size]
    if any(len(run) == size for run in re.findall("`+", inner)):
        return text
    return inner.strip(JS_TRIM)


def told(check: str | None) -> str | None:
    return check[4:].lstrip(JS_TRIM) if check and ASK.match(check) else None


def unfit(command: str) -> str | None:
    if len(command) > CHECK_MAX or len(command.encode("utf-16-le", "surrogatepass")) > 2 * CHECK_MAX:
        return f"is longer than {CHECK_MAX} characters"
    if re.search("[^ -~]", command):
        return "holds a character that is not printable ASCII"
    return None


def width(pad: str) -> int:
    cols = 0
    for char in pad:
        cols += 4 - cols % 4 if char == "\t" else 1
    return cols


def fenced(lines: list[str]) -> list[bool]:
    code = []
    mark = ""
    indent = 0
    for line in lines:
        body = line.lstrip(JS_TRIM)
        cols = width(line[: len(line) - len(body)])
        if body and cols < indent:
            mark = ""
        match = FENCE.match(body)
        code.append(bool(mark or match))
        if match:
            run, rest = match.groups()
            if not mark:
                mark, indent = run, cols
            elif run.startswith(mark) and not rest.strip(JS_TRIM):
                mark = ""
    return code


def shape(line: str, code: bool = False) -> Row:
    body = line.lstrip(JS_TRIM)
    if not body:
        return Row(blank=True)
    if code:
        lead = line[: len(line) - len(body)]
        return Row(indent=width(lead), text=body, prefix=lead, code=True)
    lead, arrow, tag, box, text = next(PARTS.finditer(line)).groups("")
    # A Python prompt in indented text does not point to a step.
    if arrow and lead and (not tag or tag.startswith("#")):
        text, arrow, tag, box = body, "", "", ""
    head = tag.startswith("#")
    marker = "" if head else tag.strip(JS_TRIM)
    own = "x" in box.lower() or (not head and bool(STAMP.search(text)))
    return Row(
        indent=width(lead) + max(0, len(arrow) - 4),
        marker=marker,
        text=text,
        prefix=lead + arrow + tag + box,
        head=head,
        step=bool(marker),
        box=bool(box),
        here=bool(arrow),
        current=bool(arrow),
        own=own,
        done=own,
    )


def end(rows: list[Row], i: int) -> int:
    """Exclude trailing blank lines from the block."""
    last = i + 1
    for j in range(last, len(rows)):
        if rows[j].blank:
            continue
        if rows[j].indent <= rows[i].indent:
            break
        last = j + 1
    return last


def parse(text: str) -> list[Row]:
    lines = text.split("\n")
    rows = [shape(line, code) for line, code in zip(lines, fenced(lines), strict=True)]
    # Remember the nearest step alongside each parent, even below several lines of prose.
    root = Row(indent=-1)
    above: list[tuple[Row, Row | None]] = [(root, None)]
    for i, row in enumerate(rows):
        if row.blank:
            continue
        while above[-1][0].indent >= row.indent:
            above.pop()
        parent, owner = above[-1]
        row.current |= parent.current
        row.done |= parent.done
        if parent is root and row.head:
            root.kids = 0
        if row.step:
            owner = row
            if not re.search("[a-z]", row.marker):
                parent.kids += 1
            row.label = row.marker if row.marker[0].isdigit() else f"{parent.kids}."
            wait = wait_at(row.text)
            row.waits = wait[0] if wait else None
        elif not row.code and not row.head and (match := CHECK.match(row.text)):
            row.check = bare(row.text[match.end() :])
            row.orphan = owner is None
            if owner:
                owner.checks.append(i)
        above.append((row, owner))

    if not any(row.here for row in rows):
        for i, row in enumerate(rows):
            if row.step and not row.done:
                row.here = True
                for child in rows[i : end(rows, i)]:
                    child.current = not child.blank
                break
    return rows


def unmark(line: str) -> str:
    """Take the pointer off a line. Text that starts with ``>>>`` but is no pointer stays."""
    if not shape(line).here or not (match := POINTER.match(line)):
        return line
    return match.group(1) + match.group(2)[1:] + line[match.end() :]


def unstray(line: str) -> str:
    """Remove each ``>>>`` behind the marker of a step."""
    while match := STRAYS.match(line):
        line = match.group(1) + re.sub(r">>>[ \t]*", "", match.group(2)) + line[match.end() :]
    return line


def mark(line: str) -> str:
    line = unstray(line)
    lead = line[: len(line) - len(line.lstrip(JS_TRIM))]
    return f"{lead}>>> {line[len(lead) :]}"


def point(text: str, i: int) -> str:
    """Make a step the current one: ``>>>`` stands before it and nowhere else."""
    rows = parse(text)
    if not 0 <= i < len(rows) or not rows[i].step:
        return text
    return "\n".join(
        line if rows[j].code else mark(unmark(line)) if j == i else unmark(line)
        for j, line in enumerate(text.split("\n"))
    )


def current(text: str) -> str | None:
    for row in parse(text):
        if row.here:
            return (f"{row.label} {row.text}" if row.step else row.text).strip(JS_TRIM)
    return None


def cut(line: str, cols: int) -> str:
    body = line.lstrip(" \t")
    return " " * max(0, width(line[: len(line) - len(body)]) - cols) + body


def below(lines: list[str], rows: list[Row], i: int) -> tuple[list[str], str, str]:
    block = lines[i + 1 : end(rows, i)]
    pads = (line[: len(line) - len(body)] for line in block if (body := line.lstrip(JS_TRIM)))
    pad = min(pads, key=width, default="")
    cols = width(pad)
    return block, pad, "\n".join(cut(line, cols) for line in block)


def details(text: str, i: int) -> str:
    rows = parse(text)
    if not 0 <= i < len(rows) or rows[i].blank:
        return ""
    return below(text.split("\n"), rows, i)[2]


def content(text: str, i: int) -> str:
    rows = parse(text)
    if not 0 <= i < len(rows) or rows[i].blank:
        return ""
    title = unstamp(rows[i].text).strip(JS_TRIM)
    body = below(text.split("\n"), rows, i)[2]
    return "\n\n".join(part for part in (title, body) if part)


def wait_of(rows: list[Row], i: int) -> Wait | None:
    row = rows[i]
    if row.done or row.label is None or (wait := wait_at(row.text)) is None:
        return None
    at = row.checks[0] if row.checks else -1
    check = (rows[at].check or None) if at >= 0 else None
    ask = told(check)
    return Wait(
        line=i,
        label=row.label,
        who=wait[0],
        check=check,
        at=at,
        hand=ask is not None or bool(HAND.fullmatch(check or "")),
        ask=ask or None,
        unfit=unfit(check) if check and ask is None else None,
        title=wait[1],
    )


def waits(text: str) -> list[Wait]:
    rows = parse(text)
    return [wait for i in range(len(rows)) if (wait := wait_of(rows, i))]


def outline(text: str) -> list[OutlineRow]:
    lines, rows = text.split("\n"), parse(text)
    result = []
    i = 0
    while i < len(rows):
        row = OutlineRow(**vars(rows[i]), line=i)
        result.append(row)
        if row.step:
            block, _, row.details = below(lines, rows, i)
            row.wait = wait_of(rows, i)
            stop = i + 1 + len(block)
            row.here |= any(child.here for child in rows[i + 1 : stop])
            row.current |= row.here
            i = stop
        else:
            i += 1
    return result
