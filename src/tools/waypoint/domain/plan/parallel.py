"""Read runner declarations and check groups of parallel worktree steps."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from waypoint.domain.decisions import JS_TRIM
from waypoint.domain.plan.shape import FENCE, SPACE, outline, unfit

RUNNER = re.compile(r"(run|check|agent|parallel):([^\r\u2028\u2029]*)")
PLANS = "docs/dev/project-management/plans"


@dataclass
class RunnerLines:
    run: list[str] = field(default_factory=list)
    check: list[str] = field(default_factory=list)
    agent: list[str] = field(default_factory=list)
    parallel: list[str] = field(default_factory=list)

    def to_json(self) -> dict[str, object]:
        return asdict(self)


@dataclass
class Parallel:
    name: str
    paths: list[str]

    def to_json(self) -> dict[str, object]:
        return asdict(self)


def runner_lines(details: str) -> RunnerLines:
    """Read column-zero declarations outside the runner's fenced examples."""
    found = RunnerLines()
    fence = ""
    for line in details.split("\n"):
        if mark := FENCE.match(line.lstrip(JS_TRIM)):
            run = mark.group(1)
            if not fence:
                fence = run
            elif run.startswith(fence):
                fence = ""
            continue
        if not fence and (match := RUNNER.fullmatch(line)):
            key, value = match.groups()
            value = value.strip(JS_TRIM)
            if len(value) >= 2 and value[0] == value[-1] == "`":
                value = value[1:-1].strip(JS_TRIM)
            getattr(found, key).append(value)
    return found


def _group(lines: RunnerLines) -> Parallel | None:
    if not lines.parallel:
        return None
    name, *paths = re.split(rf"{SPACE}+", lines.parallel[0])
    return Parallel(name, paths)


def parallel(details: str) -> Parallel | None:
    """Read the first parallel declaration, leaving validation to lint."""
    return _group(runner_lines(details))


def covers(path: str, file: str) -> bool:
    return file == path or file.startswith(path + "/")


def _valid_path(path: str) -> bool:
    return (
        not covers(path, PLANS)
        and not covers(PLANS, path)
        and all(
            part not in {".", "..", ".git"} and re.fullmatch(r"[\w.-]+", part, re.ASCII) for part in path.split("/")
        )
    )


@dataclass
class _Path:
    """Store first lines per prefix to avoid scanning all earlier steps for each path."""

    first: int
    exact: int | None = None
    children: dict[str, _Path] = field(default_factory=dict)

    def record(self, path: str, line: int) -> int | None:
        node = self
        earliest = line
        for part in path.split("/"):
            if node.exact is not None:
                earliest = min(earliest, node.exact)
            node = node.children.setdefault(part, _Path(line))
        node.exact = node.exact or line
        earliest = min(earliest, node.first)
        return earliest if earliest < line else None


@dataclass
class _Group:
    first: int
    last: int
    paths: _Path


def parallel_faults(text: str) -> list[str]:
    groups: dict[str, _Group] = {}
    faults: list[str] = []
    steps = [row for row in outline(text) if row.step]
    here = next((i for i, row in enumerate(steps) if row.here), -1)
    for i, row in enumerate(steps):
        if row.done:
            continue
        lines = runner_lines(row.details)
        group = _group(lines)
        if group is None:
            continue
        line = row.line + 1
        prefix = f"line {line}: parallel: "
        if not groups and here > i:
            faults.append(prefix + "keep >>> on or before the first open group member")
        name, paths = group.name, group.paths
        if (
            len(lines.parallel) != 1
            or not re.fullmatch("[a-z][a-z0-9-]{0,31}", name)
            or not paths
            or not all(_valid_path(path.lower()) for path in paths)
        ):
            faults.append(prefix + "use one group name and relative file or directory paths outside plans/")
            continue
        if (
            row.wait
            or lines.run != ["session"]
            or len(lines.check) != 1
            or not lines.check[0]
            or unfit(lines.check[0])
            or re.search(r"/autopilot:run-autopilot\b", row.text, re.ASCII)
        ):
            faults.append(prefix + "use run: session and one check: command, without a PRD or a wait")
        if name not in groups:
            groups[name] = _Group(line, i - 1, _Path(line))
        earlier = groups[name]
        if earlier.last != i - 1:
            faults.append(prefix + f"keep the steps of {name} together")
        for path in paths:
            if other := earlier.paths.record(path.lower(), line):
                faults.append(prefix + f"{path} overlaps line {other}")
        earlier.last = i
    for name, members in groups.items():
        if members.first == steps[members.last].line + 1:
            faults.append(f"line {members.first}: parallel: {name} needs at least two open steps")
    return faults
