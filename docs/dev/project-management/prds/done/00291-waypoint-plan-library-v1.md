---
default_model: opus
model_tier_rationale: equivalence obligation - each function must give the output of the JavaScript reference, byte for byte
eligibility: test -e docs/dev/project-management/prds/done/00290-waypoint-web-inbox-v1.md
---

# Waypoint 6 of 11: plan format library

Source: docs/dev/project-management/intake/processed/00286-waypoint-plans-and-decisions/discovery.md
(requirements F1 to F6). Builds on PRD 00286 (the tool). It reads and writes no plan file: the
read-only commands are PRD 00292, and edits and wait checks are PRD 00293.

## Overview

### Problem Statement

The format of a worktree plan (a file `next-<branch>.md` in the folder
`docs/dev/project-management/plans` of a checkout) is defined by one JavaScript file inside a
Herdr mod: `mods/tab-notes/plan.js` in `~/.config/herdr-app`. No program outside that folder can
read a plan with the same meaning. This PRD ports the pure part of that file to Python and proves
the port against the reference, so that later PRDs can show and edit plans in a web app.

### Target Users

- PRDs 00292 to 00296, which build on the library.

### Success Metrics

- `uv run pytest tests/tools/waypoint/domain/plan` passes: each corpus entry gives the reference's output.
- The test "each_reference_rule_has_a_row" passes: each test name of the reference file `plan.test.mjs` is in the rule table as ported or as later.
- The test "corpus_covers_each_pure_export" passes: no pure function of the reference is without an entry.

## Functional Decomposition

### Capability: Reference corpus

#### Feature: Recorded calls
- **Description**: A committed file of inputs and expected outputs, made from the reference.
- **Inputs**: `tools/lib/gen_waypoint_plan_fixtures.py --herdr-home <folder>`. It runs Node on `tools/lib/waypoint_reference_driver.mjs`.
- **Outputs**: `tests/tools/waypoint/fixtures/reference/plan_corpus.json`: a header (the SHA-256 of `plan.js`, of `plan.test.mjs` and of `docs/worktree-plan.md`, and the Node version) and a list `entries` of `{"fn", "args", "result"}`. `tests/tools/waypoint/fixtures/reference/rules.json`: the test names of `plan.test.mjs`.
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
- **Behavior**: It reads the files that it is given, and writes no file. It is not part of the test suite.

### Capability: Plan format library

Pure functions from text to text or data. The reference is `mods/tab-notes/plan.js`, lines 1 to 555, and its functions `verdict` and `nudge`.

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

### Capability: Format rules

#### Feature: Format rules in the package
- **Description**: The rules ship with the tool, and their examples are tests.
- **Inputs**: `docs/worktree-plan.md` of the Herdr home.
- **Outputs**: `src/tools/waypoint/spec/worktree-plan.md`: a copy under one comment line that names its source.
- **Behavior**: Premise: the document holds only rules and made-up examples, no text of a real plan; read it before the copy, and when it holds a real repository name or a real plan, stop this task and report it. A test runs each example block by its mark (`good`, `bad`, `done`, `open`, `wait`) with the meaning that the reference's test file gives the mark.

## Structural Decomposition

### Repository Structure

```
docs/source/tools/waypoint.rst
tools/lib/gen_waypoint_plan_fixtures.py          # Maps to: Recorded calls
tools/lib/waypoint_reference_driver.mjs          # Maps to: Recorded calls, Trap inputs
tools/lib/compare_waypoint_reference.py          # Maps to: Local comparison on real plans
src/tools/waypoint/
├── spec/worktree-plan.md                        # Maps to: Format rules in the package
└── domain/plan/
    ├── __init__.py                              # the public names
    ├── shape.py                                 # Maps to: Read
    ├── lint.py                                  # Maps to: Lint and repair
    ├── edit.py                                  # Maps to: Edit
    └── checks.py                                # Maps to: Check text rules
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
└── test_spec_examples.py
```

### Module: domain.plan
- **Location**: `src/tools/waypoint/domain/plan/__init__.py`, `src/tools/waypoint/domain/plan/shape.py`, `src/tools/waypoint/domain/plan/lint.py`, `src/tools/waypoint/domain/plan/edit.py`, `src/tools/waypoint/domain/plan/checks.py`
- **Maps to capability**: Plan format library
- **Responsibility**: The format, with no file, no clock and no process.
- **Exports**:
  - The functions that the four features name, under the reference's names in snake case.
- **New symbols**: `plan_path`, `set_wait`, `end_wait`, `to_json`, `redetail`, `retitle`, `unfit`, `unhidden`, `unpointed`, `CHECK_MAX`, `WAIT_MS`

### Module: reference tools
- **Location**: `tools/lib/gen_waypoint_plan_fixtures.py`, `tools/lib/waypoint_reference_driver.mjs`, `tools/lib/compare_waypoint_reference.py`
- **Maps to capability**: Reference corpus
- **Responsibility**: Run by a developer or by the implementing agent on a machine that has the Herdr home and Node 22.15 or later. Never run by the test suite.
- **Exports**:
  - `gen_waypoint_plan_fixtures.py --herdr-home <folder> [--check]` - writes the corpus and the names; with `--check`, compares and exits 1 on a difference.
  - `compare_waypoint_reference.py --herdr-home <folder> <plan file>...` - the comparison.

### Module: spec
- **Location**: `src/tools/waypoint/spec/worktree-plan.md`, `tests/tools/waypoint/test_spec_examples.py`
- **Maps to capability**: Format rules
- **Responsibility**: The rules as a file of the package, with examples that run.
- **Exports**:
  - The document; PRD 00292 prints it.

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **reference tools (generator and driver)**: the corpus and the names

### Core Layer (Phase 1)
- **domain.plan**: Depends on [reference tools (the corpus is its test)]

### Integration Layer (Phase 2)
- **rule tests and rule table**: Depends on [domain.plan]
- **spec**: Depends on [domain.plan]
- **reference tools (comparison)**: Depends on [domain.plan]

## Implementation Phases

### Phase 0: Foundation
**Goal**: The corpus exists before one line of the port.

**Tasks**:
- [ ] Write the driver and the generator, run the generator, and commit the corpus and the names (no deps). Premise: `~/.config/herdr-app/mods/tab-notes/plan.js`, its test file `plan.test.mjs` beside it, and `~/.config/herdr-app/docs/worktree-plan.md` exist, and `node --version` is 22.15 or later. Check when the task starts; when one fails, stop this PRD and report it, and write no corpus by another way - Acceptance: `uv run python tools/lib/gen_waypoint_plan_fixtures.py --herdr-home ~/.config/herdr-app --check` exits 0, and `jq -e ".entries | length > 0" tests/tools/waypoint/fixtures/reference/plan_corpus.json` exits 0.

**Exit Criteria**: The corpus and the names are in the tree.

### Phase 1: Core
**Goal**: The port gives the reference's output for each entry.

**Tasks**:
- [ ] Write `shape.py` and the corpus test; the test has one case for each entry, with the id `<function>-<number>` (the reference's function name), and fails for a function that the library does not have (depends on: Phase 0). Each filter below starts a name with `[`, because a bare word also matches the folder and the marker of the tool ("point" is in "waypoint") - Acceptance: `uv run pytest tests/tools/waypoint/domain/plan/test_corpus.py -k "[parse- or [current- or [outline- or [content- or [details- or [waits- or [planPath-"` passes and selects one case or more.
- [ ] Write `lint.py` (depends on: the task above) - Acceptance: `uv run pytest tests/tools/waypoint/domain/plan/test_corpus.py -k "[lint- or [repair- or [tidy-"` passes and selects one case or more.
- [ ] Write `edit.py` (depends on: the first task of this phase) - Acceptance: `uv run pytest tests/tools/waypoint/domain/plan/test_corpus.py -k "[toggle- or [point- or [retitle- or [add- or [redetail- or [remove- or [shift- or [moved- or [follow- or [setWait- or [endWait-"` passes and selects one case or more.
- [ ] Write `checks.py` (depends on: the first task of this phase) - Acceptance: `uv run pytest tests/tools/waypoint/domain/plan/test_corpus.py -k "[unfit- or [visible- or [unhidden- or [literal- or [unpointed- or [verdict- or [nudge-"` passes and selects one case or more.

**Exit Criteria**: `uv run pytest tests/tools/waypoint/domain/plan/test_corpus.py` passes with no case deselected.

### Phase 2: Integration
**Goal**: Each rule of the reference has its place, and the rules ship with the tool.

**Tasks**:
- [ ] Port the rule tests of `plan.test.mjs` that test a pure function into the four rule test files, each with the reference's test name as its docstring, and write `rule_table.json` and `test_rule_table.py`. A reference test that needs a write, a commit or a run of a check gets the table value "later: 00293" (depends on: Phase 1) - Acceptance: `uv run pytest tests/tools/waypoint/domain/plan` passes, with tests named "each_reference_rule_has_a_row", "each_ported_row_names_a_real_test", "corpus_covers_each_pure_export".
- [ ] Copy the format rules to `src/tools/waypoint/spec/worktree-plan.md` by the premise of its feature, and write `test_spec_examples.py` (depends on: Phase 1) - Acceptance: `uv run pytest tests/tools/waypoint/test_spec_examples.py` passes with one case for each example block, and `rg -c "^\`\`\`(good|bad|done|open|wait)" src/tools/waypoint/spec/worktree-plan.md` prints a number above 0.
- [ ] Write `tools/lib/compare_waypoint_reference.py`, run it once on the plan files of this checkout, fix each difference in the library, add the input of each fixed difference to the trap inputs in a made-up form, and describe the three reference tools in `docs/source/tools/waypoint.rst` (depends on: Phase 1). Premise: `docs/dev/project-management/plans/next-master.md` and the Herdr home exist; when one is missing, write the tool, skip the run and report it - Acceptance: `uv run python tools/lib/compare_waypoint_reference.py --herdr-home ~/.config/herdr-app docs/dev/project-management/plans/next-master.md` exits 0, and `rg -n "compare_waypoint_reference" docs/source/tools/waypoint.rst` finds a line.

**Exit Criteria**: `uv run pytest -m waypoint` and `uv run mypy src/tools/waypoint` pass, and `uv run ruff check` and `uv run ruff format --check` pass for `src/tools/waypoint`, `tests/tools/waypoint`, `tools/lib/gen_waypoint_plan_fixtures.py` and `tools/lib/compare_waypoint_reference.py`.

## Test Strategy

### Critical Scenarios
- **Happy path**: a plan with a pointer, a ticked step, details and a wait → Expected: `parse`, `outline` and `waits` equal the corpus.
- **Edge case**: the trap inputs (a digit that is not ASCII, a no-break space, a tab indent, a carriage return, a character of two UTF-16 units at a cut) → Expected: the reference's output, which the default classes of Python's `re` module would not give.
- **Edge case**: a plan with `2. >>> text` (the pointer behind the marker) → Expected: `lint` reports the line with the reference's sentence, and `repair` moves the pointer.
- **Error case**: a function that the library lacks, or an entry whose result differs → Expected: the corpus test fails and names the function and the entry.

## Risks

- **The reference changes while this PRD is built**: the corpus header holds the hashes; `--check` shows a change; a new run of the generator renews the corpus, and the port follows the tests.
- **A rare difference that no entry covers**: the trap inputs and the comparison on real plans add cases; each found difference becomes a corpus entry.
- **The recording hook misses a call**: the test "corpus_covers_each_pure_export" fails when an export has no entry.
- **A second implementation of the format exists until the Herdr cutover** (Herdr home intake 00020): the format is frozen for this work.
