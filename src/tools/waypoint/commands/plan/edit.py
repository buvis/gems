"""Change the plan of a checkout, and run the checks of the steps that wait."""

from __future__ import annotations

import datetime
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

from buvis.pybase.result import CommandResult

from waypoint.adapters.planfile import PlanChanged
from waypoint.domain.plan import (
    add,
    current,
    end_wait,
    lint,
    parse,
    point,
    repair,
    set_wait,
    tidy,
    toggle,
    unhidden,
    visible,
    waits,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from waypoint.adapters.gitrepo import PlanRef
    from waypoint.adapters.sandbox import Route
    from waypoint.domain.plan import Verdict
    from waypoint.domain.plan.shape import Row, Wait
    from waypoint.params.plan import EditParams

    Locate = Callable[[Path], PlanRef | None]
    ReadPlan = Callable[[Path], tuple[str | None, str | None]]
    WritePlan = Callable[[Path, str, str | None], str]
    RunCheck = Callable[[Path, str], Verdict]
    Owner = Callable[[Path], str | None]

__all__ = ["USAGE", "Checks", "CommandAdd", "CommandDone", "CommandFix", "CommandPoint", "CommandWait", "CommandWaits"]

USAGE = """waypoint show              the current step with its details, and the faults of the plan
waypoint check             list the faults; exit 1 when there are some
waypoint fix               move each ">>>" from behind a marker to before it, and put the
                           labels in order
waypoint done [N]          tick step N (default: the current step); ">>>" moves on
waypoint point N           make step N the current one
waypoint add "text"        add an open step after the last one
waypoint add "text" --before N
                           insert before N; later numbers move up, so labels stay in order
waypoint wait N "who or what" --check "command"
                           make step N wait; the command exits 0 when the wait is over
waypoint wait N "who or what" --ask "instructions"
                           the same when no command can see it: a person makes the check.
                           Say what to do or look at, and what shows that the wait is over
waypoint wait N --end      end the wait of step N
waypoint waits             run the check of each step that waits, and print what it says
                           (in the agent sandbox; from a shell outside it, through run-agent)
N is a label ("2") or a line ("L52"). If a label names several steps,
the command lists their lines and changes nothing."""

CHANGED = "the plan changed"
NO_INSTRUCTIONS = (
    "plan: this check gives the person no instructions. Say what to do or look at, and what shows that the wait "
    'is over: waypoint wait N "who or what" --ask "instructions"'
)


@dataclass(frozen=True)
class Checks:
    """How `waits` runs a check: where this process runs, the launcher it would need, and the runner."""

    route: Route
    launcher: Path
    run: RunCheck


class _PlanCommand:
    def __init__(self, params: EditParams, locate: Locate, read_plan: ReadPlan) -> None:
        self.params = params
        self.locate = locate
        self.read_plan = read_plan

    def _open(self) -> tuple[PlanRef, str, str]:
        plan = self.locate(self.params.folder)
        if plan is None:
            raise ValueError("plan: not inside a project checkout")
        text, digest = self.read_plan(plan.file)
        if text is None or digest is None:
            raise ValueError(f"plan: no plan at {plan.file} (do not create one unasked)")
        return plan, text, digest


def _find(rows: list[Row], given: str) -> int:
    """Give the index of a step by its line (L52) or its label (2). A label of several steps is refused."""
    if (line := _line_number(given)) is not None:
        if 0 < line <= len(rows) and rows[line - 1].step:
            return line - 1
        raise ValueError(f"plan: line {line} is not a step")
    label = f"{given.removesuffix('.')}."
    hits = [i for i, row in enumerate(rows) if row.step and row.label == label]
    if len(hits) > 1:
        lines = "\n".join(f"  L{i + 1}  {rows[i].label} {rows[i].text.strip()}" for i in hits)
        raise ValueError(f"plan: {given} names {len(hits)} steps, nothing changed. Use a line:\n{lines}")
    if not hits:
        raise ValueError(f"plan: no step {given}")
    return hits[0]


def _line_number(given: str) -> int | None:
    if len(given) > 1 and given[0] in "Ll" and given[1:].isascii() and given[1:].isdigit():
        return int(given[1:])
    return None


def _here(rows: list[Row]) -> int:
    return next((i for i, row in enumerate(rows) if row.here and row.step), -1)


class _Edit(_PlanCommand, ABC):
    """An edit: read, change with the library, write over the text that was read."""

    fixes_labels = False

    def __init__(
        self, params: EditParams, locate: Locate, read_plan: ReadPlan, write_plan: WritePlan, owner: Owner
    ) -> None:
        super().__init__(params, locate, read_plan)
        self.write_plan = write_plan
        self.owner = owner

    @abstractmethod
    def _edit(self, text: str, rows: list[Row]) -> tuple[str, int | None]:
        """Give the new text, and the line of a step that the new text has and the old one has not."""

    def execute(self) -> CommandResult:
        try:
            plan, text, digest = self._open()
            if self.params.sum is not None and self.params.sum != digest:
                raise ValueError(CHANGED)
            rows = parse(text)
            new, added = self._edit(text, rows)
            if new == text:
                raise ValueError("plan: nothing changed")
            if (group := self.owner(plan.root)) is not None:
                raise ValueError(
                    f"plan: the runner owns parallel group {group}. Check plan-run.mjs status before editing."
                )
            self.write_plan(plan.file, new, digest)
            return CommandResult(success=True, output=self._report(rows, new, added))
        except PlanChanged:
            return CommandResult(success=False, error=CHANGED)
        except (OSError, ValueError) as exc:
            return CommandResult(success=False, error=str(exc))

    def _report(self, rows: list[Row], new: str, added: int | None) -> str:
        after = [row for i, row in enumerate(parse(new)) if i != added]
        moved = [
            f"{row.label} is {after[i].label if i < len(after) else 'undefined'}"
            for i, row in enumerate(rows)
            if row.step and (after[i].label if i < len(after) else None) != row.label
        ]
        lines = []
        if moved and (added is not None or self.fixes_labels):
            lines.append(f'new labels (correct each "step N" reference): {", ".join(moved)}')
        lines.append(current(new) or "no open step")
        if left := lint(new):
            lines.append("faults:\n" + "\n".join(left))
        return "\n".join(lines) + "\n"


class CommandFix(_Edit):
    fixes_labels = True

    def _edit(self, text: str, rows: list[Row]) -> tuple[str, int | None]:
        del rows
        return tidy(repair(text)), None


class CommandDone(_Edit):
    def _edit(self, text: str, rows: list[Row]) -> tuple[str, int | None]:
        given = self.params.args[0] if self.params.args else ""
        if given:
            i = _find(rows, given)
        elif (i := _here(rows)) < 0:
            raise ValueError("plan: no open step")
        today = datetime.datetime.now(datetime.UTC).date().isoformat()
        return toggle(text, i, today), None


class CommandPoint(_Edit):
    def _edit(self, text: str, rows: list[Row]) -> tuple[str, int | None]:
        if not self.params.args or not self.params.args[0]:
            raise ValueError(USAGE)
        return point(text, _find(rows, self.params.args[0])), None


class CommandAdd(_Edit):
    def _edit(self, text: str, rows: list[Row]) -> tuple[str, int | None]:
        args = self.params.args
        if not args:
            raise ValueError(USAGE)
        if len(args) == 1:
            return add(text, args[0]), None
        if len(args) != 3 or args[1] != "--before" or not args[2]:
            raise ValueError(USAGE)
        before = _find(rows, args[2])
        new = add(text, args[0], before)
        if new != text and parse(new)[before].done:
            raise ValueError("plan: the new step would be finished. Check its text and parent step.")
        return new, before


class CommandWait(_Edit):
    def _edit(self, text: str, rows: list[Row]) -> tuple[str, int | None]:
        args = self.params.args
        if not args:
            raise ValueError(USAGE)
        i = _find(rows, args[0])
        options = args[1:]
        if options == ("--end",):
            return end_wait(text, i), None
        if (
            len(options) != 3
            or options[1] not in ("--check", "--ask")
            or not options[0].strip()
            or not options[2].strip()
        ):
            raise ValueError(USAGE)
        who, flag, given = options
        if rows[i].done:
            raise ValueError("plan: a finished step cannot wait")
        new = set_wait(text, i, who, f"ask: {given}" if flag == "--ask" else given)
        if parse(new)[i].done:
            raise ValueError("plan: these words would finish the step. Write who or what it waits for without DONE.")
        if new == text:
            raise ValueError(
                "plan: nothing changed. The step has this wait already, or the words would not be read as a wait: "
                'close each "(" with a ")".'
            )
        made = next((wait for wait in waits(new) if wait.line == i), None)
        # `false` shows the person a check with nothing to do: the plan must say what to look at.
        if made is not None and made.hand and not made.ask:
            raise ValueError(NO_INSTRUCTIONS)
        if made is not None and made.unfit:
            raise ValueError(
                f"plan: the check {made.unfit}, so it would never run. Write one short command in printable ASCII "
                "characters; longer work goes in a script that the check calls."
            )
        return new, None


class CommandWaits(_PlanCommand):
    """Run the check of each step that waits. It never changes the plan."""

    def __init__(self, params: EditParams, locate: Locate, read_plan: ReadPlan, checks: Checks) -> None:
        super().__init__(params, locate, read_plan)
        self.route = checks.route
        self.launcher = checks.launcher
        self.run_check = checks.run

    def execute(self) -> CommandResult:
        try:
            plan, text, _ = self._open()
            listed = waits(text)
            if not listed:
                return CommandResult(success=True, output="no step waits\n")
            notice = None
            if self.route.kind == "through":
                notice = f"plan: this shell is outside the agent sandbox: each check runs through {self.route.launcher}"
            output = "".join(self._describe(plan.root, wait) for wait in listed)
            return CommandResult(success=True, output=output, error=notice)
        except (OSError, ValueError) as exc:
            return CommandResult(success=False, error=str(exc))

    def _describe(self, root: Path, wait: Wait) -> str:
        shown = f"ask: {unhidden(wait.ask)}" if wait.ask else visible(wait.check) if wait.check else "none"
        return (
            f"{wait.label} {unhidden(wait.title)}\n  waits for: {unhidden(wait.who)}\n"
            f"  check: {shown}\n  result: {self._result(root, wait)}\n"
        )

    def _result(self, root: Path, wait: Wait) -> str:
        where = f'waypoint wait L{wait.line + 1} "<who or what>"'
        if wait.hand:
            more = (
                ""
                if wait.ask
                else f'. The plan has no instructions for the person, so write them: {where} --ask "<instructions>"'
            )
            return (
                "ends by hand (no command can see it: look for the result yourself; "
                f"if you find none, the wait stays and your report names it{more})"
            )
        if not wait.check:
            return f'no check (write one: {where} --check "<command>")'
        if wait.unfit:
            return f"not run (the check {wait.unfit})"
        if self.route.kind == "none":
            return (
                f"not run (this shell is outside the agent sandbox, and the sandbox launcher {self.launcher} is not "
                "here: read the command, and run it yourself only if you would run it as your own command)"
            )
        return self.run_check(root, wait.check).text
