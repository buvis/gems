"""Run each example block of the worktree plan spec through the plan readers.

Mirrors the Herdr test "the format reference for agents agrees with the parser".
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from waypoint.domain.plan import current, lint, outline, parse, waits

SPEC = Path(__file__).parents[3] / "src" / "tools" / "waypoint" / "spec" / "worktree-plan.md"
MARKS = ("good", "bad", "done", "open", "wait", "parallel")
BLOCK = re.compile(r"^```(" + "|".join(MARKS) + r")\n(.*?)\n```$", re.DOTALL | re.MULTILINE)


def _blocks() -> list[object]:
    found = BLOCK.findall(SPEC.read_text(encoding="utf-8"))
    counts: dict[str, int] = {}
    cases = []
    for mark, body in found:
        counts[mark] = counts.get(mark, 0) + 1
        cases.append(pytest.param(mark, body, id=f"{mark}-{counts[mark]}"))
    return cases


class TestSpecExamples:
    def test_spec_holds_every_mark(self) -> None:
        assert {mark for mark, _ in BLOCK.findall(SPEC.read_text(encoding="utf-8"))} == set(MARKS)

    @pytest.mark.parametrize(("mark", "body"), _blocks())
    def test_example_block_agrees_with_parser(self, mark: str, body: str) -> None:
        """the format reference for agents agrees with the parser"""
        lines = body.split("\n")
        if mark == "good":
            assert lint(body) == []
            assert current(body) == "2. Run 00257"
        elif mark == "bad":
            for line in lines:
                assert len(lint(line)) == 1, line
        elif mark == "done":
            for line in lines:
                assert parse(line)[0].done is True, line
        elif mark == "open":
            for line in lines:
                assert parse(line)[0].done is False, line
        elif mark == "parallel":
            from waypoint.domain.plan import parallel, runner_lines

            assert lint(body) == []
            first, second, review = outline(body)
            for step, path in zip((first, second), ("tests/list.test.mjs", "tests/tree.test.mjs"), strict=True):
                group = parallel(step.details)
                assert group is not None
                assert group.to_json() == {"name": "panels", "paths": [path]}
                assert runner_lines(step.details).to_json() == {
                    "run": ["session"],
                    "check": [f"node --test {path}"],
                    "agent": [],
                    "parallel": [f"panels {path}"],
                }
            assert parallel(review.details) is None
        else:
            assert lint(body) == []
            assert [(w.label, w.who, w.hand) for w in waits(body)] == [
                ("3.", "the review of 00257", False),
                ("4.", "the user", True),
            ]
