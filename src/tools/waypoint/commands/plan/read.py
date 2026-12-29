"""Read and check the plan of a checkout without changing it."""

from __future__ import annotations

from dataclasses import dataclass
from importlib.resources import files
from typing import TYPE_CHECKING

from buvis.pybase.result import CommandResult

from waypoint.domain.plan import content, lint, outline, parse, repair, waits

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from waypoint.adapters.gitrepo import PlanRef
    from waypoint.params.plan import PlanParams


@dataclass(frozen=True)
class _ReadPlan:
    params: PlanParams
    locate: Callable[[Path], PlanRef | None]
    read_plan: Callable[[Path], tuple[str | None, str | None]]

    def _snapshot(self) -> tuple[PlanRef | None, str | None, str | None]:
        plan = self.locate(self.params.folder)
        if plan is None:
            return None, None, None
        text, digest = self.read_plan(plan.file)
        return plan, text, digest

    def _read(self) -> tuple[Path | None, str | None, str | None]:
        plan, text, digest = self._snapshot()
        return (plan.file if plan else None), text, digest

    def _require_plan(self) -> tuple[Path, str]:
        path, text, _ = self._read()
        if path is None:
            raise ValueError("plan: not inside a project checkout")
        if text is None:
            raise ValueError(f"plan: no plan at {path} (do not create one unasked)")
        return path, text


class CommandShow(_ReadPlan):
    def execute(self) -> CommandResult:
        try:
            path, text = self._require_plan()
            index = next((i for i, row in enumerate(parse(text)) if row.step and row.here), None)
            step = content(text, index) if index is not None else "no open step"
            faults = "".join(f"fault: {fault}\n" for fault in lint(text))
            return CommandResult(success=True, output=f"{step}\nfile: {path}\n{faults}")
        except (OSError, ValueError) as exc:
            return CommandResult(success=False, error=str(exc))


class CommandCheck(_ReadPlan):
    def execute(self) -> CommandResult:
        try:
            _, text = self._require_plan()
            faults = lint(text)
            return CommandResult(success=not faults, output="".join(f"{fault}\n" for fault in faults))
        except (OSError, ValueError) as exc:
            return CommandResult(success=False, error=str(exc))


@dataclass(frozen=True)
class CommandView(_ReadPlan):
    freshness: Callable[[PlanRef], dict[str, object] | None]

    def execute(self) -> CommandResult:
        try:
            plan, text, digest = self._snapshot()
            path = plan.file if plan else None
            steps = outline(text) if text is not None else []
            value = {
                "file": str(path) if path is not None else None,
                "exists": text is not None,
                "sum": digest,
                "steps": [row.to_json() for row in steps],
                "current": next((i for i, row in enumerate(steps) if row.step and row.here), None),
                "faults": lint(text) if text is not None else [],
                "fixable": text is not None and repair(text) != text,
                "waits": [wait.to_json() for wait in waits(text)] if text is not None else [],
                "freshness": self.freshness(plan) if plan is not None else None,
            }
            return CommandResult(success=True, metadata={"value": value})
        except (OSError, ValueError) as exc:
            return CommandResult(success=False, error=str(exc))


class CommandSpec:
    def execute(self) -> CommandResult:
        try:
            rules = files("waypoint").joinpath("spec", "worktree-plan.md").read_bytes()
            return CommandResult(success=True, output=rules.decode("utf-8"))
        except (OSError, ValueError) as exc:
            return CommandResult(success=False, error=str(exc))
