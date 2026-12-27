---
default_model: opus
model_tier_rationale: equivalence obligation - each function must give the output of the JavaScript reference, byte for byte
eligibility: test -e docs/dev/project-management/prds/done/00288-waypoint-web-inbox-v1.md
---

# Waypoint 4 of 8: plan format library and read-only commands

Source: docs/dev/project-management/intake/processed/00286-waypoint-plans-and-decisions/discovery.md
(requirements F1 to F6 and C1). Builds on PRD 00286 (the tool). It writes no plan file: edits and
wait checks are PRD 00290.

## Overview

### Problem Statement

The format of a worktree plan (`docs/dev/project-management/plans/next-<branch>.md`) is defined
by one JavaScript file inside a Herdr mod: `mods/tab-notes/plan.js` in `~/.config/herdr-app`. No
program outside that folder can read a plan with the same meaning. This PRD ports the pure part
of that file to Python and proves the port against the reference, so that later PRDs can show
and edit plans in a web app.

### Target Users

- Coding agents, which read their plan with `waypoint show` and `waypoint check`.
- PRDs 00290 to 00293, which build on the library and on the JSON view.

### Success Metrics

- `uv run pytest tests/tools/waypoint/domain/plan` passes: each corpus entry gives the reference's output.
- The test "each_reference_rule_has_a_row" passes: each test name of the reference file `plan.test.mjs` is in the rule table as ported or as later.
- `uv run waypoint check` exits 1 on a plan with a fault and prints the reference's sentences.

## Functional Decomposition

### Capability: Reference corpus

#### Feature: Recorded calls
- **Description**: A committed file of inputs and expected outputs, made from the reference.
- **Inputs**: `tools/lib/gen_waypoint_plan_fixtures.py --herdr-home <folder>`. It runs Node on `tools/lib/waypoint_reference_driver.mjs`.
- **Outputs**: `tests/tools/waypoint/fixtures/reference/plan_corpus.json`: a header (the SHA-256 of `plan.js`, of `plan.test.mjs` and of `docs/worktree-plan.md`, and the Node version) and a list of entries `{"fn", "args", "result"}`. `tests/tools/waypoint/fixtures/reference/rules.json`: the test names of `plan.test.mjs`.
- **Behavior**: The driver loads the reference as `bin/plan.mjs` of the Herdr home does (a module hook gives a stand-in for the module `herdr`). A second hook wraps each exported function that is not `async`, and records the arguments and the result of each call while the reference's own test file runs. The driver then calls `parse`, `lint`, `current`, `outline` and `waits` on each example block of `docs/worktree-plan.md`, and on the trap inputs below. An exported function that is not `async` and that the test run never called gets one call with a made-up plan, so that each has an entry. Entries are made unique and sorted. An argument or a result that JSON cannot hold drops its entry. The corpus holds only text from the reference's tests and document: no plan of the person.

#### Feature: Trap inputs
- **Description**: Inputs where JavaScript and Python differ by default.
- **Inputs**: A fixed list in the driver.
- **Outputs**: Corpus entries for: a marker with a digit that is not ASCII; an indent of a no-break space and of U+FEFF; the characters `\x1c` to `\x1f` at the ends of a line; a tab indent at each column from 0 to 5; a carriage return at the end of a line; a character outside the Basic Multilingual Plane at position 159 of a check's error text (for `verdict`); a check of 300 and of 301 characters.
- **Behavior**: The port uses explicit character classes where the reference uses `\s`, `\d`, `\w` or `trim()`, and counts and cuts text in UTF-16 code units where the reference uses `length` or `slice`.

#### Feature: Local comparison on real plans
- **Description**: A check on the person's machine that commits nothing.
- **Inputs**: `tools/lib/compare_waypoint_reference.py --herdr-home <folder> <plan file>...`
- **Outputs**: For each file and each of `parse`, `lint`, `current`, `outline`, `waits`: equal or different. Exit 1 on a difference, with the function and the file.
- **Behavior**: It writes no file. It is not part of the test suite.

### Capability: Plan format library

Pure functions from text to text or data. The reference is `mods/tab-notes/plan.js`, lines 1 to 555 and `verdict` and `nudge`.

#### Feature: Read
- **Description**: The meaning of each line of a plan.
- **Inputs**: The text of a plan.
- **Outputs**: `parse`, `current`, `outline`, `content`, `details`, `waits`, `plan_path`: the same data as the reference, as dataclasses whose `to_json()` has the reference's keys.
- **Behavior**: As the reference: list markers, boxes, `DONE <date>`, the pointer at the start of a line, details below a step, code fences, tabs as indent to the next multiple of four, labels, and waits with their check lines.

#### Feature: Lint and repair
- **Description**: The faults of a plan, in the reference's sentences, and the two repairs.
- **Inputs**: The text.
- **Outputs**: `lint` (a list of sentences), `repair` and `tidy` (the new text).
- **Behavior**: As the reference.

#### Feature: Edit
- **Description**: Each edit as a function from text to text.
- **Inputs**: The text, the index of a step, and the values of the edit.
- **Outputs**: `toggle`, `point`, `retitle`, `add`, `redetail`, `remove`, `shift`, `moved`, `follow`, `set_wait`, `end_wait`.
- **Behavior**: As the reference. No function reads a clock: `toggle` takes the date.

#### Feature: Check text rules
- **Description**: What a wait check may be, and how its result reads.
- **Inputs**: A command; the result of a run.
- **Outputs**: `unfit`, `visible`, `unhidden`, `literal`, `unpointed`, `verdict`, `nudge`, and the constants `CHECK_MAX` (300) and `WAIT_MS` (30000).
- **Behavior**: As the reference. This PRD runs no check.

### Capability: Read-only commands

#### Feature: Plan of a folder
- **Description**: The plan file of the checkout that holds a folder (C1).
- **Inputs**: A folder.
- **Outputs**: Root, branch, whether it is in Git, and the file path. Nothing outside a project.
- **Behavior**: As `locate` of the reference: the Git top level and branch; a detached HEAD gives the file `next.md`; outside Git the nearest folder above with a `docs/dev/project-management` tree. Git runs with fixed arguments, `GIT_OPTIONAL_LOCKS=0` and a limit of 5 seconds.

#### Feature: `show`, `check`, `view`, `spec`
- **Description**: Four commands that change nothing.
- **Inputs**: `waypoint show`, `waypoint check`, `waypoint view --json`, `waypoint spec`; each plan command takes `--folder` (default: the working folder).
- **Outputs**:
  - `show` and `check`: the text and exit code of `plan.mjs show` and `plan.mjs check` for the same plan.
  - `view --json`: `{"file", "exists", "sum", "steps", "current", "faults", "waits"}`. `sum` is the SHA-256 of the file's bytes in hexadecimal. `steps` is `outline` with the `details` of each step; `faults` is `lint`; `waits` is `waits`.
  - `spec`: the format rules.
- **Behavior**: A missing plan: `show` and `check` answer as the reference; `view` gives `"exists": false` with empty lists. A file that is not UTF-8 is an error that names the file.

#### Feature: Format rules in the package
- **Description**: The rules ship with the tool, and their examples are tests.
- **Inputs**: `docs/worktree-plan.md` of the Herdr home.
- **Outputs**: `src/tools/waypoint/spec/worktree-plan.md`: a copy under one comment line that names its source. Premise: the document holds only rules and made-up examples, no text of a real plan; read it before the copy, and when it holds a real repository name or a real plan, stop this task and report it.
- **Behavior**: A test runs each example block by its mark (`good`, `bad`, `done`, `open`, `wait`) with the meaning that the reference's test file gives the mark.

## Structural Decomposition

### Repository Structure

```
CHANGELOG.md
docs/source/tools/waypoint.rst
tools/lib/gen_waypoint_plan_fixtures.py          # Maps to: Recorded calls
tools/lib/waypoint_reference_driver.mjs          # Maps to: Recorded calls, Trap inputs
tools/lib/compare_waypoint_reference.py          # Maps to: Local comparison
src/tools/waypoint/
├── spec/worktree-plan.md                        # Maps to: Format rules in the package
├── domain/plan/
│   ├── __init__.py                              # the public names
│   ├── shape.py                                 # Maps to: Read
│   ├── lint.py                                  # Maps to: Lint and repair
│   ├── edit.py                                  # Maps to: Edit
│   └── checks.py                                # Maps to: Check text rules
├── adapters/gitrepo.py                          # Maps to: Plan of a folder
├── adapters/planfile.py                         # read a plan and its sum
├── adapters/cli.py
├── dependencies.py
├── params/plan.py
└── commands/plan/
    ├── __init__.py
    └── read.py                                  # Maps to: show, check, view, spec
tests/tools/waypoint/
├── fixtures/reference/plan_corpus.json
├── fixtures/reference/rules.json
├── fixtures/reference/rule_table.json           # reference test name -> pytest or "later"
├── domain/plan/__init__.py
├── domain/plan/test_corpus.py
├── domain/plan/test_shape_rules.py
├── domain/plan/test_lint_rules.py
├── domain/plan/test_edit_rules.py
├── domain/plan/test_check_rules.py
├── domain/plan/test_rule_table.py
├── test_spec_examples.py
├── adapters/test_locate.py
├── adapters/test_planfile.py
├── adapters/test_cli_plan_read.py
└── commands/test_plan_read.py
```

### Module: domain.plan
- **Location**: `src/tools/waypoint/domain/plan/__init__.py`, `src/tools/waypoint/domain/plan/shape.py`, `src/tools/waypoint/domain/plan/lint.py`, `src/tools/waypoint/domain/plan/edit.py`, `src/tools/waypoint/domain/plan/checks.py`
- **Maps to capability**: Plan format library
- **Responsibility**: The format, with no file, no clock and no process.
- **Exports**:
  - The functions that the four features name, under the reference's names in snake case.
- **New symbols**: `plan_path`, `set_wait`, `end_wait`, `to_json`, `redetail`, `retitle`, `unfit`, `unhidden`, `unpointed`, `CHECK_MAX`, `WAIT_MS`, `faults`

### Module: reference tools
- **Location**: `tools/lib/gen_waypoint_plan_fixtures.py`, `tools/lib/waypoint_reference_driver.mjs`, `tools/lib/compare_waypoint_reference.py`
- **Maps to capability**: Reference corpus
- **Responsibility**: Run by hand on a machine with the Herdr home and Node 22.15 or later. Never run by the test suite.
- **Exports**:
  - `gen_waypoint_plan_fixtures.py --herdr-home <folder> [--check]` - writes the corpus and the names; with `--check`, compares and exits 1 on a difference.

### Module: read commands
- **Location**: `src/tools/waypoint/commands/plan/read.py`, `src/tools/waypoint/params/plan.py`, `src/tools/waypoint/adapters/planfile.py`, `src/tools/waypoint/adapters/gitrepo.py`, `src/tools/waypoint/adapters/cli.py`, `src/tools/waypoint/dependencies.py`
- **Maps to capability**: Read-only commands
- **Responsibility**: Command classes that return `CommandResult`; Click wiring without logic.
- **Exports**:
  - `CommandShow`, `CommandCheck`, `CommandView`, `CommandSpec`
  - `locate(folder)` in `gitrepo.py`; `read_plan(path)` in `planfile.py` - the text and its sum
- **New symbols**: `CommandShow`, `CommandCheck`, `CommandView`, `CommandSpec`, `locate`, `read_plan`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **reference tools**: the corpus and the names
- **spec document**: the copy of the rules

### Core Layer (Phase 1)
- **domain.plan**: Depends on [reference tools (the corpus is its test)]

### Integration Layer (Phase 2)
- **read commands**: Depends on [domain.plan]

## Implementation Phases

### Phase 0: Foundation
**Goal**: The corpus exists before one line of the port.

**Tasks**:
- [ ] Write the driver and the generator, run the generator, and commit the corpus and the names (no deps). Premise: `~/.config/herdr-app/mods/tab-notes/plan.js`, its test file `plan.test.mjs` beside it, and `~/.config/herdr-app/docs/worktree-plan.md` exist, and `node --version` is 22.15 or later. Check when the task starts; when one fails, stop this PRD and report it, and write no corpus by hand - Acceptance: `uv run python tools/lib/gen_waypoint_plan_fixtures.py --herdr-home ~/.config/herdr-app --check` exits 0, and `jq -e ".entries | length > 0" tests/tools/waypoint/fixtures/reference/plan_corpus.json` exits 0.
- [ ] Copy the format rules to `src/tools/waypoint/spec/worktree-plan.md` by the premise of its feature (no deps) - Acceptance: `rg -c "^\`\`\`(good|bad|done|open|wait)" src/tools/waypoint/spec/worktree-plan.md` prints a number above 0.

**Exit Criteria**: The corpus, the names and the rules are in the tree.

### Phase 1: Core
**Goal**: The port gives the reference's output for each entry.

**Tasks**:
- [ ] Write `shape.py` and the corpus test; the test has one case for each entry and fails for a function that the library does not have (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/waypoint/domain/plan/test_corpus.py -k "parse or current or outline or content or details or waits or planPath"` passes.
- [ ] Write `lint.py` (depends on: the task above) - Acceptance: `uv run pytest tests/tools/waypoint/domain/plan/test_corpus.py -k "lint or repair or tidy"` passes.
- [ ] Write `edit.py` (depends on: the first task of this phase) - Acceptance: `uv run pytest tests/tools/waypoint/domain/plan/test_corpus.py -k "toggle or point or retitle or add or redetail or remove or shift or moved or follow or setWait or endWait"` passes.
- [ ] Write `checks.py` (depends on: the first task of this phase) - Acceptance: `uv run pytest tests/tools/waypoint/domain/plan/test_corpus.py -k "unfit or visible or unhidden or literal or unpointed or verdict or nudge"` passes.
- [ ] Port the rule tests of `plan.test.mjs` that test a pure function into the four rule test files, each with the reference's test name as its docstring, and write `rule_table.json` and `test_rule_table.py`. A reference test that needs a write, a commit or a run of a check gets the table value "later: 00290" (depends on: the four tasks above) - Acceptance: `uv run pytest tests/tools/waypoint/domain/plan` passes, with tests named "each_reference_rule_has_a_row", "each_ported_row_names_a_real_test", "corpus_covers_each_pure_export".
- [ ] Write `test_spec_examples.py` (depends on: the second task of this phase) - Acceptance: `uv run pytest tests/tools/waypoint/test_spec_examples.py` passes, and it has one case for each example block.

**Exit Criteria**: `uv run pytest tests/tools/waypoint/domain/plan tests/tools/waypoint/test_spec_examples.py` passes.

### Phase 2: Integration
**Goal**: An agent reads its plan with the new command.

**Tasks**:
- [ ] Write `locate` and `read_plan` (depends on: Phase 1) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/test_locate.py tests/tools/waypoint/adapters/test_planfile.py` passes, with tests named "branch_slash_becomes_dash", "detached_head_uses_next_md", "folder_outside_git_uses_project_tree_above", "worktree_uses_its_own_branch", "refuses_file_that_is_not_utf8".
- [ ] Write the four command classes and wire them in `adapters/cli.py` (depends on: the task above) - Acceptance: `uv run pytest tests/tools/waypoint/commands/test_plan_read.py tests/tools/waypoint/adapters/test_cli_plan_read.py` passes, with tests named "check_exits_1_with_reference_sentences", "show_prints_current_step_and_details", "view_json_has_sum_and_steps", "view_of_missing_plan_says_exists_false", "spec_prints_the_rules".
- [ ] Run `tools/lib/compare_waypoint_reference.py` once on the plan files of this checkout (`docs/dev/project-management/plans/`), fix each difference in the library, and add the input of each fixed difference to the trap inputs in a made-up form (depends on: the task above) - Acceptance: `uv run python tools/lib/compare_waypoint_reference.py --herdr-home ~/.config/herdr-app docs/dev/project-management/plans/next-master.md` exits 0. Premise: that file and the Herdr home exist; when one is missing, skip this task and report it.
- [ ] Document the four commands and the reference tools in `docs/source/tools/waypoint.rst`, and add the `CHANGELOG.md` entry (depends on: the second task of this phase) - Acceptance: `rg -n "waypoint (show|check|view|spec)" docs/source/tools/waypoint.rst` finds four lines or more.

**Exit Criteria**: `uv run pytest -m waypoint`, `uv run mypy src/tools/waypoint` and `uv run ruff check src/tools/waypoint tests/tools/waypoint tools/lib` pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: a plan with a pointer, a ticked step, details and a wait → Expected: `parse`, `outline` and `waits` equal the corpus; `view --json` holds the same data and the sum of the file.
- **Edge case**: the trap inputs (a digit that is not ASCII, a no-break space, a tab indent, a carriage return, a character of two UTF-16 units at a cut) → Expected: the reference's output, which the default classes of Python's `re` module would not give.
- **Edge case**: a plan with `2. >>> text` (the pointer behind the marker) → Expected: `lint` reports the line with the reference's sentence, and `repair` moves the pointer.
- **Error case**: a function that the library lacks, or an entry whose result differs → Expected: the corpus test fails and names the function and the entry.
- **Error case**: a plan file with a byte that is not UTF-8 → Expected: `show` exits 1 and names the file; nothing is written.

## Risks

- **The reference changes while this PRD is built**: the corpus header holds the hashes; `--check` shows a change; a new run of the generator renews the corpus, and the port follows the tests.
- **A rare difference that no entry covers**: the trap inputs and the comparison on real plans add cases; each found difference becomes a corpus entry.
- **The recording hook misses a call**: the test "corpus_covers_each_pure_export" fails when an export has no entry.
- **A second implementation of the format exists until the Herdr cutover** (Herdr home intake 00020): the format is frozen for this work.
