from __future__ import annotations

import pytest
from waypoint.domain import plan


class TestRunnerLines:
    def test_reads_only_lowercase_keys_at_column_zero_outside_fences(self):
        details = """run:  session
check: `npm test`
agent: claude opus high
parallel: panels src/list tests/list
 run: hidden
Check: ignored
myagent: ignored
Parallel: ignored
```text
run: hidden
parallel: ignored lib
```
~~~
agent: ignored
check: ignored
~~~
run: `prd 00231`
check:  npm run build
agent: `codex high`
parallel:  `docs README.md`  """
        assert plan.runner_lines(details).to_json() == {
            "run": ["session", "prd 00231"],
            "check": ["npm test", "npm run build"],
            "agent": ["claude opus high", "codex high"],
            "parallel": ["panels src/list tests/list", "docs README.md"],
        }
        group = plan.parallel(details)
        assert group is not None
        assert group.to_json() == {"name": "panels", "paths": ["src/list", "tests/list"]}
        other = plan.parallel("parallel: `docs README.md`")
        assert other is not None
        assert other.to_json() == {"name": "docs", "paths": ["README.md"]}

    @pytest.mark.parametrize("details", ["", " parallel: panels src", "~~~\nparallel: panels src\n~~~"])
    def test_absent_declarations_give_empty_lists_and_no_group(self, details):
        assert plan.runner_lines(details).to_json() == {"run": [], "check": [], "agent": [], "parallel": []}
        assert plan.parallel(details) is None

    def test_coverage_requires_the_literal_path_or_a_slash_descendant(self):
        assert plan.covers("src/ui", "src/ui") is True
        assert plan.covers("src/ui", "src/ui/list/item") is True
        assert plan.covers("lib", "lib/a") is True
        for file in ("", "src", "src/uix", "src/UI/list", "other/src/ui", "ui", "src/ui.txt"):
            assert plan.covers("src/ui", file) is False
        assert plan.covers("", "src/ui") is False


FIRST = "1. List\n   run: session\n   check: test -f list\n   parallel: panels src/list"
SECOND = "2. Tree\n   run: session\n   check: test -f tree\n   parallel: panels src/tree"
INVALID = "use one group name and relative file or directory paths outside plans/"
RUN = "use run: session and one check: command, without a PRD or a wait"


class TestParallelLint:
    def test_allows_disjoint_open_steps_and_ignores_fences_and_finished_steps(self):
        assert plan.lint(f">>> {FIRST}\n{SECOND}") == []
        assert plan.lint(f">>> - Start\n{FIRST}\n{SECOND}") == []
        assert plan.lint(f"{FIRST}\n{SECOND.replace('src/tree', 'src/listing')}") == []
        assert plan.lint("- [x] Done\n  parallel: BAD .git\n- Open\n  ~~~\n  parallel: BAD .git\n  ~~~") == []
        assert plan.lint(f"{FIRST}\n{SECOND.replace('Tree', '[x] Tree')}") == [
            "line 1: parallel: panels needs at least two open steps"
        ]

    @pytest.mark.parametrize("name", ["p", "a" + "9-" * 15 + "b"])
    def test_allows_ascii_names_up_to_32_and_multiple_relative_paths(self, name):
        text = f"{FIRST} tests/A_b-2.py .github/ci\n{SECOND} docs/dev/project-management/reviews"
        assert plan.lint(text.replace("panels", name)) == []

    @pytest.mark.parametrize(
        "declaration",
        [
            "panels",
            "Panels src",
            "a_b src",
            "á src",
            "1group src",
            "a" * 33 + " src",
            "panels /src",
            "panels src/a*",
            "panels lib/é",
            "panels src/../lib",
            "panels src .GiT/config",
            "panels docs",
            "panels DOCS/dev",
            "panels docs/dev/project-management",
            "panels docs/dev/project-management/PLANS",
            "panels docs/dev/project-management/plans/next.md",
            "panels src\n   parallel: panels tests",
        ],
    )
    def test_rejects_bad_names_unsafe_paths_and_multiple_declarations(self, declaration):
        assert plan.lint(FIRST.replace("panels src/list", declaration)) == [f"line 1: parallel: {INVALID}"]

    @pytest.mark.parametrize(
        "step",
        [
            FIRST.replace("   run: session\n", ""),
            FIRST.replace("run: session", "run: prd 00231"),
            FIRST + "\n   run: session",
            FIRST.replace("   check: test -f list\n", ""),
            FIRST + "\n   check: true",
            FIRST.replace("List", "List (waiting for review)") + "\n   Wait check: `test -f review`",
        ],
    )
    def test_requires_one_session_and_one_check_without_a_wait(self, step):
        assert plan.lint(step) == [
            f"line 1: parallel: {RUN}",
            "line 1: parallel: panels needs at least two open steps",
        ]

    def test_reports_the_late_pointer_before_the_invalid_declaration(self):
        assert plan.lint("1. List\n   parallel: BAD src\n>>> 2. Review") == [
            "line 1: parallel: keep >>> on or before the first open group member",
            f"line 1: parallel: {INVALID}",
        ]
        assert plan.lint(f"{FIRST}\n>>> {SECOND}") == [
            "line 1: parallel: keep >>> on or before the first open group member"
        ]

    @pytest.mark.parametrize("path", ["src/list", "SRC/list/item", "Src"])
    def test_reports_identical_and_nested_paths_in_both_directions_ignoring_case(self, path):
        other = SECOND.replace("src/tree", path)
        assert plan.lint(f"{FIRST}\n{other}") == [f"line 5: parallel: {path} overlaps line 1"]

    def test_reports_nonadjacency_before_overlap_then_singletons(self):
        middle = "2. Docs\n   run: session\n   check: true\n   parallel: docs readme.md"
        last = SECOND.replace("2.", "3.").replace("src/tree", "src/list")
        assert plan.lint(f"{FIRST}\n{middle}\n{last}") == [
            "line 9: parallel: keep the steps of panels together",
            "line 9: parallel: src/list overlaps line 1",
            "line 5: parallel: docs needs at least two open steps",
        ]
