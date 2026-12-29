---
default_model: opus
model_tier_rationale: equivalence obligation (the text and exit codes of the reference commands) and an invented contract (the JSON view) that PRDs 00294 and 00295 consume
eligibility: test -e docs/dev/project-management/prds/done/00291-waypoint-plan-library-v1.md
---

# Waypoint 7 of 11: read-only plan commands

Source: docs/dev/project-management/intake/processed/00286-waypoint-plans-and-decisions/discovery.md
(requirement C1, the read-only part of L1, and L2 without the edit side). Builds on PRD 00291
(the format library and the shipped rules). It writes no plan file: edits and wait checks are
PRD 00293.

## Overview

### Problem Statement

PRD 00291 gives gems the plan format as a library. Nothing can use it yet from a shell. Agents
read their plan with `node ~/.config/herdr-app/bin/plan.mjs show` and `check`, which live in the
Herdr app home. This PRD gives the tool the same two commands, a JSON view for programs, and the
rule that finds the plan of a folder.

### Target Users

- Coding agents, which read their plan with `waypoint show` and `waypoint check`.
- PRDs 00293 to 00296, which build on the plan of a folder and on the JSON view.

### Success Metrics

- `uv run pytest tests/tools/waypoint/adapters/test_cli_plan_read.py` passes.
- `uv run waypoint check` exits 1 on a plan with a fault and prints the reference's sentences (test "check_exits_1_with_reference_sentences").

## Functional Decomposition

### Capability: Plan of a folder

#### Feature: Locate
- **Description**: The plan file of the checkout that holds a folder (C1).
- **Inputs**: A folder.
- **Outputs**: A record with the root, the branch (or null), whether it is in Git, and the file path. Nothing outside a project.
- **Behavior**: The root comes from the one rule of PRD 00286 (`project_root` in `src/tools/waypoint/adapters/gitrepo.py`); its third case (no Git, no project tree) gives no plan. As `locate` of the reference (`mods/tab-notes/plan.js` of the Herdr home): the Git top level and branch; the file is `next-<branch>.md` in the folder `docs/dev/project-management/plans` of the root, with each `/` of the branch as `-`; a detached HEAD gives the file `next.md`; outside Git the nearest folder above with a `docs/dev/project-management` tree is the root, and the file is `next.md`. Git runs with fixed arguments, `GIT_OPTIONAL_LOCKS=0` and a limit of 5 seconds.

#### Feature: Read with a sum
- **Description**: The text of a plan and a sum that names this exact text.
- **Inputs**: The file path.
- **Outputs**: The text and the SHA-256 of the file's bytes in hexadecimal; for a missing file, no text and no sum.
- **Behavior**: A file that is not UTF-8 is an error that names the file.

### Capability: Read-only commands

#### Feature: `show` and `check`
- **Description**: What `plan.mjs show` and `plan.mjs check` print.
- **Inputs**: `waypoint show`, `waypoint check`; each takes `--folder` (default: the working folder).
- **Outputs**: `show`: the current step with its details, as the reference prints it. `check`: the faults of the plan, one line each, and exit 1 when there is one; exit 0 with the reference's sentence when there is none.
- **Behavior**: The texts and exit codes are those of the reference for the same plan, also for a missing plan and for a folder outside a project. The tests hold the expected texts as literal strings, taken from a run of the reference when the test is written.

#### Feature: `view`
- **Description**: The plan as data, for programs.
- **Inputs**: `waypoint view --json [--folder <folder>]`.
- **Outputs**: `{"file", "exists", "sum", "steps", "current", "faults", "fixable", "waits"}`. `steps` is the library's `outline` with the `details` of each step; `current` is the index of the current step or null; `faults` is `lint`; `fixable` is true when the library's `repair` gives another text than the file holds; `waits` is `waits`.
- **Behavior**: A missing plan gives `"exists": false`, `"sum": null`, `"fixable": false`, and empty lists. Without `--json` the command prints the same data as indented JSON.

#### Feature: `spec`
- **Description**: The format rules, from the installed package.
- **Inputs**: `waypoint spec`.
- **Outputs**: The text of `src/tools/waypoint/spec/worktree-plan.md`.
- **Behavior**: Read through `importlib.resources`, so that it works from a wheel.

## Structural Decomposition

### Repository Structure

```
CHANGELOG.md
pyproject.toml                                   # the spec folder ships in the wheel
docs/source/tools/waypoint.rst
src/tools/waypoint/
├── adapters/gitrepo.py                          # Maps to: Locate
├── adapters/planfile.py                         # Maps to: Read with a sum
├── adapters/cli.py
├── dependencies.py
├── params/plan.py
└── commands/plan/
    ├── __init__.py
    └── read.py                                  # Maps to: show and check, view, spec
tests/tools/waypoint/
├── adapters/test_locate.py
├── adapters/test_planfile.py
├── adapters/test_cli_plan_read.py
└── commands/test_plan_read.py
```

### Module: plan of a folder
- **Location**: `src/tools/waypoint/adapters/gitrepo.py`, `src/tools/waypoint/adapters/planfile.py`
- **Maps to capability**: Plan of a folder
- **Responsibility**: Find a plan and read it. No write.
- **Exports**:
  - `locate(folder)` - `PlanRef` or null
  - `read_plan(path)` - the text and its sum
- **New symbols**: `locate`, `PlanRef`, `read_plan`

### Module: read commands
- **Location**: `src/tools/waypoint/commands/plan/__init__.py`, `src/tools/waypoint/commands/plan/read.py`, `src/tools/waypoint/params/plan.py`, `src/tools/waypoint/adapters/cli.py`, `src/tools/waypoint/dependencies.py`
- **Maps to capability**: Read-only commands
- **Responsibility**: Command classes that return `CommandResult`; Click wiring without logic.
- **Exports**:
  - `CommandShow`, `CommandCheck`, `CommandView`, `CommandSpec`
- **New symbols**: `CommandShow`, `CommandCheck`, `CommandView`, `CommandSpec`, `faults`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **plan of a folder**: locate and read

### Core Layer (Phase 1)
- **read commands (classes)**: Depends on [plan of a folder, the library of PRD 00291]

### Integration Layer (Phase 2)
- **CLI and documents**: Depends on [read commands]

## Implementation Phases

### Phase 0: Foundation
**Goal**: A folder gives its plan and the plan's text.

**Tasks**:
- [ ] Write `locate` and `read_plan` (no deps) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/test_locate.py tests/tools/waypoint/adapters/test_planfile.py` passes, with tests named "branch_slash_becomes_dash", "detached_head_uses_next_md", "folder_outside_git_uses_project_tree_above", "worktree_uses_its_own_branch", "folder_outside_a_project_gives_nothing", "sum_is_sha256_of_the_bytes", "refuses_file_that_is_not_utf8".

**Exit Criteria**: The two test files pass.

### Phase 1: Core
**Goal**: The four commands as classes.

**Tasks**:
- [ ] Write the four command classes and their params (depends on: Phase 0). Premise: `~/.config/herdr-app/bin/plan.mjs` exists and `node --version` is 22.15 or later, so that the expected texts come from a run of the reference in a temporary checkout; when one fails, stop this PRD and report it, and invent no expected text - Acceptance: `uv run pytest tests/tools/waypoint/commands/test_plan_read.py` passes, with tests named "show_gives_current_step_and_details", "check_fails_with_reference_sentences", "view_has_sum_and_steps", "view_says_fixable_for_a_fault_that_repair_removes", "view_of_missing_plan_says_exists_false", "spec_gives_the_rules".

**Exit Criteria**: The test file passes.

### Phase 2: Integration
**Goal**: An agent reads its plan with the new command.

**Tasks**:
- [ ] Wire the four commands in `adapters/cli.py`, and make the spec folder part of the wheel in `pyproject.toml` when the wheel does not hold it already (depends on: Phase 1) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/test_cli_plan_read.py` passes, with tests named "check_exits_1_with_reference_sentences", "show_prints_current_step_and_details", "view_json_has_sum_and_steps", "missing_plan_answers_as_the_reference", "spec_prints_the_rules", and `uv run waypoint spec` prints the rules.
- [ ] Document the four commands in `docs/source/tools/waypoint.rst`, and add the `CHANGELOG.md` entry (depends on: the task above) - Acceptance: `rg -n "waypoint (show|check|view|spec)" docs/source/tools/waypoint.rst` finds four lines or more.

**Exit Criteria**: `uv run pytest -m waypoint`, `uv run mypy src/tools/waypoint`, `uv run ruff check src/tools/waypoint tests/tools/waypoint` and `uv run ruff format --check src/tools/waypoint tests/tools/waypoint` pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: a checkout on the branch `feature/x` with a plan → Expected: `locate` gives `next-feature-x.md`; `show` prints the current step; `view --json` holds the steps and the sum of the file.
- **Edge case**: a linked worktree whose tree holds the plan files of three branches → Expected: the plan of its own branch.
- **Edge case**: a folder outside Git with a project tree above it → Expected: the plan `next.md` of that tree.
- **Error case**: a plan with `2. >>> text` → Expected: `check` exits 1 with the reference's sentence for that line.
- **Error case**: a plan file with a byte that is not UTF-8 → Expected: `show` exits 1 and names the file; nothing is written.

## Risks

- **The texts of the reference commands change**: the tests hold them as literal strings; the Herdr cutover (Herdr home intake 00020) replaces the reference by this tool, so the format is frozen until then.
- **A slow Git call**: each call has a limit of 5 seconds and takes no lock.
