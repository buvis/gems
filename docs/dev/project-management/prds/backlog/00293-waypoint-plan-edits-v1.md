---
default_model: opus
model_tier_rationale: equivalence obligation and a destructive path - plan writes, a commit, and commands that agents wrote and that must run in the sandbox only
eligibility: test -e docs/dev/project-management/prds/done/00292-waypoint-plan-read-v1.md
---

# Waypoint 8 of 11: plan edits, safe writes and wait checks

Source: docs/dev/project-management/intake/processed/00286-waypoint-plans-and-decisions/discovery.md
(requirements C2 to C7 and L1 to L3). Builds on PRD 00287 (the sandbox rule), PRD 00291 (the
format library) and PRD 00292 (`locate`, the read with a sum, the read-only commands).

## Overview

### Problem Statement

Agents change their worktree plan with `node ~/.config/herdr-app/bin/plan.mjs`, and the Herdr
panel writes and commits plans with code of its own. Both live in the Herdr app home. This PRD
gives gems the same commands and the same safe write, commit and wait check, so that the web app
(PRDs 00295 and 00296) can edit a plan while agents edit it too.

### Target Users

- Coding agents, which call `done`, `point`, `add`, `wait`, `waits` and `fix`.
- PRD 00295, which uses the write, the commit and the check from the server.

### Success Metrics

- `uv run pytest tests/tools/waypoint/adapters/test_cli_plan_edit.py` passes: the cases of the reference file `bin/plan.test.mjs`, with its outputs and exit codes.
- An edit with an old sum changes no file (test "old_sum_changes_nothing").
- No check runs with the rights of the person (tests "no_launcher_means_no_run", "runs_through_launcher_outside_sandbox").

## Functional Decomposition

### Capability: Checkout facts

#### Feature: Freshness
- **Description**: How the plan stands against the history (C2).
- **Inputs**: The plan of a folder.
- **Outputs**: `{"behind", "dirty", "head", "stale"}`: commits since the plan last changed, whether the plan has changes that no commit holds, HEAD, and stale (behind above 0 and not dirty). Null outside Git.
- **Behavior**: As `state` of the reference (`plan.js`, lines 565 to 581): `GIT_OPTIONAL_LOCKS=0`, reads only, no refresh of the index. `waypoint view --json` gains the key `freshness`.

### Capability: Safe write

#### Feature: Write over the text that was read
- **Description**: A newer file is never replaced (C3, C4).
- **Inputs**: The path, the new text, and the sum of the text that the caller read (null: the caller saw no file).
- **Outputs**: The new sum, or the error `the plan changed` when the file's sum is not the given one, or when a file exists and the caller saw none.
- **Behavior**: Read the file, compare, write a temporary file in the same folder, set the mode of the old file on it (0644 for a new file), and replace. No other work happens between the comparison and the replace. A file that is not UTF-8 is refused. The folder of a new plan is made when it is missing. No command of this PRD removes a plan file.

#### Feature: Commit the plan alone
- **Description**: One commit with the plan file and nothing else (C5).
- **Inputs**: The plan (root, branch, file).
- **Outputs**: A commit `docs(plan): update worktree plan`, or nothing when the file has no change, or an error.
- **Behavior**: As `COMMIT` of the reference (`mods/tab-notes/main.js`, lines 44 to 47): only in Git and on a branch; the error `the checkout is on another branch now, so the plan is not committed` when the branch is not the plan's; `git add` of the one path, then `git commit --no-verify` with the one path, so that what an agent staged stays staged. No CLI command of this PRD calls it: the server of PRD 00295 does.

### Capability: Wait checks

#### Feature: Run one check
- **Description**: Runs a check that an agent wrote, in the agent sandbox only (C6, C7).
- **Inputs**: The root of the checkout, the command, and the answer of `route` in `src/tools/waypoint/adapters/sandbox.py` (PRD 00287).
- **Outputs**: `{"over", "text"}` from `verdict` of the library.
- **Behavior**: As `probe` of the reference (`plan.js`, lines 599 to 639):
  - Nothing runs for a check that a person makes (the library's `hand`: `ask: <instructions>`, or the older `false`): the instructions are text for a person, and `sh` would read them as a command. The text says `still waiting (not run: a person makes this check)`.
  - Nothing runs for a check that the library's rule for an unfit check (PRD 00291) refuses, with no launcher and outside the sandbox, or through a launcher whose path is not absolute or holds `=`. The text then says `still waiting (not run: <reason>)`.
  - Direct (in the sandbox): `/bin/sh -c <RUN> sh <root> <command>` with the root as the working folder.
  - Through the launcher: `/usr/bin/env GIT_DIR=/dev/null <launcher> /bin/sh -c <RUN> sh <root> <command>`. The working folder is `/var/empty` as in the reference where that folder exists (macOS), else `/` (Linux has no such folder, and the tests run on both).
  - `RUN` is the reference's script, copied as one constant: it goes to the root, refuses with exit 126 when a terminal device opens, keeps only the variables of the reference's `KEEP` list, and runs the check with `sh -c`.
  - The child starts in a session of its own (`start_new_session=True`) and gets 30 seconds. After the limit the child's process group is ended.
  - The root and the command are arguments. No shell reads them as code before the sandbox.

### Capability: Edit commands

#### Feature: The commands of `plan.mjs`
- **Description**: Six commands with the reference's arguments, texts and exit codes (L1).
- **Inputs**: `waypoint fix`, `waypoint done [N]`, `waypoint point N`, `waypoint add "text" [--before N]`, `waypoint wait N "<who>" --check "<command>"`, `waypoint wait N "<who>" --ask "<instructions>"`, `waypoint wait N --end`, `waypoint waits`. N is a label (2) or a file line (the letter L and the line number: L52).
- **Outputs**: As `bin/plan.mjs` of the Herdr home for the same plan and arguments.
- **Behavior**: A label that names several steps lists their lines and changes nothing. The commands never create a plan and never commit. `--ask` writes `Wait check: ask: <instructions>`, a check that a person makes; `--check false` is refused with the words of the reference, because it gives the person no instructions. `done` uses today's date. `waits` runs the check of each step that waits, by "Run one check", and prints what each says. Each edit command reads, edits with the library and writes by "Write over the text that was read" with the sum that it read itself.

#### Feature: Sum for clients
- **Description**: A client that drew a plan says which text it saw (L2).
- **Inputs**: The option `--sum <hex>` on each edit command.
- **Outputs**: Exit 1 with `the plan changed` when the file's sum is another one; nothing is written.
- **Behavior**: Without the option the command uses the sum of its own read.

#### Feature: Start time
- **Description**: The JSON view is fast enough for a client that calls it for each load (L3).
- **Inputs**: A plan of 200 lines.
- **Outputs**: `waypoint view --json` takes at most 150 ms more than `waypoint --version`, as the median of five runs each.
- **Behavior**: Imports in the CLI are lazy: a plan command imports no web module and no SQLite module. The timing test is skipped when the environment variable CI is set.

## Structural Decomposition

### Repository Structure

```
CHANGELOG.md
AGENTS.md                                        # the tool's commands for agents
docs/source/tools/waypoint.rst
src/tools/waypoint/
├── spec/worktree-plan.md                        # command names
├── adapters/planfile.py                         # Maps to: Write over the text that was read
├── adapters/gitrepo.py                          # Maps to: Freshness, Commit the plan alone
├── adapters/checks.py                           # Maps to: Run one check
├── adapters/cli.py
├── dependencies.py
├── params/plan.py
└── commands/plan/
    ├── read.py                                  # view gains freshness
    └── edit.py                                  # Maps to: The commands of plan.mjs
tests/tools/waypoint/
├── fixtures/reference/rule_table.json
├── fixtures/reference/rules.json
├── domain/plan/test_rule_table.py
├── adapters/test_planfile.py
├── adapters/test_gitrepo_plan.py
├── adapters/test_checks.py
├── adapters/test_cli_plan_edit.py
├── adapters/test_cli_start_time.py
└── commands/test_plan_edit.py
tools/lib/gen_waypoint_plan_fixtures.py          # names of four more reference test files
tools/lib/waypoint_reference_driver.mjs
```

### Module: adapters.planfile
- **Location**: `src/tools/waypoint/adapters/planfile.py`
- **Maps to capability**: Safe write
- **Responsibility**: The only code that writes a plan file.
- **Exports**:
  - `write_plan(path, text, base_sum)` - the new sum, or `PlanChanged`
- **New symbols**: `write_plan`, `PlanChanged`

### Module: adapters.gitrepo
- **Location**: `src/tools/waypoint/adapters/gitrepo.py`
- **Maps to capability**: Checkout facts, Safe write
- **Responsibility**: Git with fixed arguments.
- **Exports**:
  - `freshness(plan)` - the four facts or null
  - `commit_plan(plan)` - the commit of the one file
- **New symbols**: `freshness`, `commit_plan`

### Module: adapters.checks
- **Location**: `src/tools/waypoint/adapters/checks.py`
- **Maps to capability**: Wait checks
- **Responsibility**: The only code that starts a command that an agent wrote.
- **Exports**:
  - `run_check(root, command, route)` - the verdict
- **New symbols**: `run_check`, `RUN`, `KEEP`

### Module: commands.plan.edit
- **Location**: `src/tools/waypoint/commands/plan/edit.py`, `src/tools/waypoint/commands/plan/read.py`, `src/tools/waypoint/params/plan.py`, `src/tools/waypoint/adapters/cli.py`, `src/tools/waypoint/dependencies.py`
- **Maps to capability**: Edit commands
- **Responsibility**: One command class for each command; Click wiring without logic.
- **Exports**:
  - `CommandFix`, `CommandDone`, `CommandPoint`, `CommandAdd`, `CommandWait`, `CommandWaits`
- **New symbols**: `CommandFix`, `CommandDone`, `CommandPoint`, `CommandAdd`, `CommandWait`, `CommandWaits`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **adapters.planfile**: the safe write
- **adapters.gitrepo**: freshness and commit

### Core Layer (Phase 1)
- **adapters.checks**: Depends on [the sandbox route of PRD 00287, the library of PRD 00291]
- **commands.plan.edit**: Depends on [adapters.planfile, adapters.checks]

### Integration Layer (Phase 2)
- **CLI, rule table, documents**: Depends on [commands.plan.edit]

## Implementation Phases

### Phase 0: Foundation
**Goal**: A plan can be written and committed safely by code.

**Tasks**:
- [ ] Write `write_plan` (no deps) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/test_planfile.py` passes, with tests named "old_sum_changes_nothing", "new_file_when_caller_saw_none", "existing_file_when_caller_saw_none_is_refused", "keeps_file_mode", "no_temporary_file_stays_after_failure".
- [ ] Write `freshness` and `commit_plan`, and add `freshness` to the JSON view (no deps) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/test_gitrepo_plan.py` passes, with tests named "counts_commits_since_plan_changed", "dirty_plan_is_not_stale", "commit_holds_only_the_plan_file", "staged_file_of_agent_stays_staged", "refuses_commit_after_branch_switch", "no_commit_on_detached_head", "commit_runs_no_hook".

**Exit Criteria**: The two test files pass.

### Phase 1: Core
**Goal**: Checks run by the sandbox rule, and each command works as a class.

**Tasks**:
- [ ] Write `run_check` with `RUN` and `KEEP` copied from the reference (depends on: Phase 0). Premise: `~/.config/herdr-app/mods/tab-notes/plan.js` holds `const KEEP` and `const RUN`; when it does not, stop this task and report it - Acceptance: `uv run pytest tests/tools/waypoint/adapters/test_checks.py` passes, with tests named "exit_0_ends_the_wait", "other_exit_code_keeps_waiting_with_its_text", "no_launcher_means_no_run", "runs_through_launcher_outside_sandbox", "launcher_path_with_equals_sign_is_refused", "unfit_check_never_runs", "check_of_a_person_never_runs", "check_sees_only_kept_variables", "check_cannot_open_a_terminal", "check_is_ended_after_the_time_limit". The tests give each run its own time limit and use a stand-in launcher script; the test that needs a controlling terminal starts a helper process with the pty module of the standard library (the same code on macOS and Linux), with its input from the null device.
- [ ] Write the six command classes with the sum rule (depends on: Phase 0 and the task above) - Acceptance: `uv run pytest tests/tools/waypoint/commands/test_plan_edit.py` passes, with tests named "label_of_two_steps_changes_nothing", "done_moves_the_pointer", "add_before_moves_later_labels", "wait_end_removes_wait_and_check_line", "wait_ask_writes_the_instructions", "wait_check_false_is_refused", "given_old_sum_is_refused", "never_creates_a_plan".

**Exit Criteria**: The two test files pass.

### Phase 2: Integration
**Goal**: The commands answer as the reference does, and each reference rule has its place.

**Tasks**:
- [ ] Wire the six commands and `--sum` in `adapters/cli.py`, and port each test of the reference file `bin/plan.test.mjs` to `test_cli_plan_edit.py` with the reference's test name as its docstring (depends on: Phase 1) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/test_cli_plan_edit.py` passes.
- [ ] Add the names of `bin/plan.test.mjs` and of `edit.test.mjs`, `save.test.mjs` and `run.test.mjs` (in `mods/tab-notes` of the Herdr home) to the generator's names file, and give each a row in `rule_table.json`: a pytest of this PRD or of PRD 00291 or 00292, or "left out" with a reason of one line (a rule about the Herdr view). No row keeps the value "later: 00293" (depends on: the task above). Premise: the four reference files exist; when one is missing, stop this task and report it - Acceptance: `uv run pytest tests/tools/waypoint/domain/plan/test_rule_table.py` passes, with a test named "no_row_is_later".
- [ ] Write `test_cli_start_time.py` (depends on: the first task of this phase) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/test_cli_start_time.py` passes on a machine without the variable CI, with a test named "view_adds_at_most_150_ms_to_version".
- [ ] In `src/tools/waypoint/spec/worktree-plan.md`, replace each `node ~/.config/herdr-app/bin/plan.mjs` and each bare `plan.mjs` (as in "`plan.mjs wait` writes") by the word "waypoint", and change nothing else; document the commands in `docs/source/tools/waypoint.rst`; add the tool's plan commands to `AGENTS.md`; add the `CHANGELOG.md` entry (depends on: the first task of this phase) - Acceptance: `rg -c "plan.mjs" src/tools/waypoint/spec/worktree-plan.md` finds nothing, and `uv run pytest tests/tools/waypoint/test_spec_examples.py` still passes.

**Exit Criteria**: `uv run pytest -m waypoint`, `uv run mypy src/tools/waypoint`, `uv run ruff check src/tools/waypoint tests/tools/waypoint` and `uv run ruff format --check src/tools/waypoint tests/tools/waypoint` pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: `waypoint done` on the current step → Expected: the step is ticked, the pointer is on the next open step of the same list, and the output equals the reference's.
- **Edge case**: an agent writes the plan between a client's read and its edit → Expected: the edit with the old sum exits 1 with `the plan changed`; the agent's text is in the file.
- **Edge case**: a commit while an agent has another file staged → Expected: the commit holds the plan alone, and the other file is still staged.
- **Error case**: `waypoint waits` in a shell outside the sandbox on a machine without the launcher → Expected: each step says `still waiting (not run: ...)`, and no process of a check started.
- **Error case**: a check that reads the terminal device → Expected: it gets no terminal; the result is not "over".
- **Error case**: a check that sleeps past its limit → Expected: `still waiting (no result ...)`, and no child process stays.

## Risks

- **A check with the rights of the person**: one module starts checks, and its tests cover each of the three answers of the sandbox route.
- **A write between the comparison and the replace**: the window is as short as in the Herdr panel; a lock file is not used, because agents edit the file with their own tools and would not hold it.
- **A commit under a working agent**: one path only, no hook, no refresh of the index before it.
- **The reference's `RUN` script changes**: it is one constant with its source line in a comment; the tests fix its behavior.
