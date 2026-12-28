---
default_model: opus
model_tier_rationale: invented predicates (the status word, the inbox order) and a pool of concurrent Git calls
eligibility: test -e docs/dev/project-management/prds/done/00293-waypoint-plan-edits-v1.md
---

# Waypoint 9 of 11: projects and the full inbox

Source: docs/dev/project-management/intake/processed/00286-waypoint-plans-and-decisions/discovery.md
(requirements O1 to O8). Builds on PRDs 00286 to 00293. A project is one checkout: a repository
with one branch, in its main folder or in a worktree.

## Overview

### Problem Statement

The person oversees many agent sessions in many worktrees. Each program shows one plan or one
session at a time, so the person must visit each to learn what needs them. This PRD finds all
projects of the machine and makes two lists from them: the projects with one status word each,
and one inbox of all that needs the person. The server and the web app (PRDs 00295 and 00296)
show these lists.

### Target Users

- The person, in a shell: `waypoint ls` and `waypoint inbox`.
- PRD 00295, which serves both lists.

### Success Metrics

- `uv run pytest tests/tools/waypoint/domain/test_projects.py tests/tools/waypoint/domain/test_inbox.py` passes.
- With no `hc`, no runner command and no repository list, `waypoint ls` exits 0 and lists the project of the working folder (test "works_with_nothing_configured").

## Functional Decomposition

### Capability: Sources

Each source is one adapter that never raises for a missing program or file: it gives an empty answer and a warning of one line.

#### Feature: Registered repositories and worktrees
- **Description**: The checkouts that the machine knows (O1).
- **Inputs**: The setting `repositories_file` (default `~/.config/gita/repos.csv`); the setting `extra_folders` (a list, default empty).
- **Outputs**: A list of checkout roots without doubles (compared by real path).
- **Behavior**: The first comma-separated field of each line of the file is a path; a line whose first field is no absolute path of a folder is skipped. For each repository, one `git worktree list --porcelain` gives its linked worktrees; a worktree whose folder is gone or that is bare is left out. An extra folder counts also when it is no Git checkout.

#### Feature: Agent sessions
- **Description**: The sessions that run now, and where (O3).
- **Inputs**: The setting `hc_command` (default `hc`); it runs with `ls --json`.
- **Outputs**: For each terminal in the answer's list of terminals that has the state `live`, a `status` and an address without `/`: address, program (`agent`), name (`name`, else `where`), status (`working`, `blocked`, `done`, `idle`), and folder (`cwd`).
- **Behavior**: A limit of 5 seconds. The folder of each session is one more source of projects: its project root by the one rule of PRD 00286 (`project_root` in `src/tools/waypoint/adapters/gitrepo.py`), so that two sessions below one tree give one project. An address with `/` is a terminal of another machine and is left out.

#### Feature: Plan runner
- **Description**: The state of a plan runner of a project, and its orders (O4).
- **Inputs**: The setting `runner_command` (a list, default empty: no runner part), for example `["node", "~/.config/herdr-app/bin/plan-run.mjs"]`.
- **Outputs**: From `<runner_command> status --json` with the project root as working folder: `{"live", "status", "line", "paused", "active", "held", "in_session", "locked", "log"}`, or null, or `{"error": "runner state not readable"}`.
- **Behavior**: The command prints `{"live", "state"}`. The adapter accepts a state with `version` 1 and a `root` equal to the project root, ignores keys that it does not know, takes `in_session` as false when it is missing, and keeps the last five entries of `log`. `status` is the state's word (`running`, `waiting`, `person`, `paused`, `finished`, `stopped`; another word is kept as it is). `line` is the state's text of one line, cut to 400 characters. `paused` is null or the reason as text. `held` is a list of step titles. `active` is null, or `{"label", "title", "agent", "model", "effort", "why", "started"}` from the keys `label`, `title`, `agent`, `model`, `effort` and `why` and from the start time (the key "started_at") of the state's object of that name; a missing key gives null. A question of the runner to the person is a request in the decision store (the runner asks through the decision inbox), so this view holds no question. `locked` is a list `[{"route", "until", "why"}]` from the state's object of that name (key: an agent, or an agent and a model, that stopped at a usage limit; value: the reset time in milliseconds and the provider's notice). An entry whose reset time is past is left out, a missing object gives an empty list, and `why` is cut to 200 characters. A runner that waits for such a reset is no inbox item: the person need not act. Each other answer with exit code 0 gives the error value; another exit code gives null (no runner here). An order is one of `pause`, `resume`, `accept`, `stop`, `stop-session`, sent as `<runner_command> <order>` in the project root; each other word is refused before a process starts. The adapter is one class behind one protocol (`RunnerPort`), so that another runner can replace it.

### Capability: Projects

#### Feature: Project facts
- **Description**: What each project is and where its plan stands (O2).
- **Inputs**: A checkout root.
- **Outputs**: `{"id", "repository", "branch", "name", "plan", "sessions", "runner", "status", "inbox_count"}`. `plan` is null without a plan file, else `{"done", "total", "current": {"label", "text"}, "waits": [{"label", "who", "check"}], "faults", "freshness"}`.
- **Behavior**: `id`, `repository`, `branch` and `name` as PRD 00288 defines them (`describe` in `src/tools/waypoint/adapters/gitrepo.py`). `done` and `total` count the steps of the plan, not their details. A worktree shows the plan of its own branch only, also when its tree holds plan files of other branches. A plan that is not UTF-8 counts as one fault and no steps. The Git calls of all projects run in a pool of 8 threads, each with a limit of 5 seconds; a project whose call fails is listed with `branch` null and a warning.

#### Feature: Status word
- **Description**: One word for each project (O5).
- **Inputs**: The facts above.
- **Outputs**: The first that fits: `needs you` (it has an inbox item); `working` (a session has the status `working`, or the runner is live and not paused); `waiting` (its current step waits); `idle` (an open step); `done` (a plan with no open step); `no plan`.
- **Behavior**: One pure function.

#### Feature: Project order
- **Description**: The order of the project list.
- **Inputs**: All projects.
- **Outputs**: Grouped by repository (by name); in a repository by status in the order of the list above, then by branch.
- **Behavior**: One pure function.

### Capability: Inbox

#### Feature: Items of each kind
- **Description**: All that needs the person (O6).
- **Inputs**: The decisions, the projects with their runners, sessions and plans.
- **Outputs**: Each item has the keys of PRD 00288 (`{"id", "kind", "title", "created", "step", "project"}`) and one more key with the name of its kind, which holds what the action of that kind needs:
  - `decision` (unchanged from PRD 00288): id `decision:<uuid>`; the key `decision` is `{"id", "revision"}`.
  - `runner`: the runner is live and holds steps, or is paused. Id `runner:<project id>`. Title: `<n> new steps to accept`, else the pause reason. The key `runner` is `{"held": [<step title>], "paused": <reason or null>}`.
  - `session`: a session with the status `blocked`. Id `session:<address>`. Title: `<program> is blocked`. The key `session` is `{"address", "program", "name"}`.
  - `wait`: an open step that waits with a check that a person makes (the library's `hand`: `ask: <instructions>`, or the older `false`). Id `wait:<project id>:<index>`. Title: `Waiting for <who>`. The key `wait` is `{"index", "who", "ask", "sum"}`: the index of the step in the plan's outline, the instructions as the library's `unhidden` shows them (null for `false`), and the sum of the plan text that was read (PRD 00292). The action that ends the wait (PRD 00295) needs both.
- **Behavior**: `step` is `{"label", "text"}` of the plan step for the kind `wait`, else null. `created` is a time for a decision and null for the other kinds. `project` is the project id. A runner that waits for an answer of the person is no `runner` item: its question is a `decision` item, and a prompt in its session is a `session` item. A decision without a project on record takes the project of its terminal's folder when a live session has that address; else it stays in the group `none`.

#### Feature: Order
- **Description**: The inbox is grouped by project (O7).
- **Inputs**: The items.
- **Outputs**: Groups in the order of their oldest decision; then groups without a decision, by repository and branch. In a group: decisions (oldest first), then runner, sessions, waits.
- **Behavior**: The grouping function of PRD 00288 (in `src/tools/waypoint/domain/inbox.py`) gains the three kinds and this order; its answer for decisions alone does not change.

### Capability: CLI

#### Feature: `waypoint ls` and `waypoint inbox`
- **Description**: The two lists in a shell (O8).
- **Inputs**: `waypoint ls [--json]`, `waypoint inbox [--json]`.
- **Outputs**: Text: one line for each project (status word, branch, steps done of all, current step) under repository headings; the inbox as groups. JSON: `{"projects": [...], "warnings": [...]}` and the inbox shape of PRD 00288 with the new kinds.
- **Behavior**: `ls` adds the project root of the working folder to the sources (the CLI only; a server does not) and marks that project. Warnings of the sources go to stderr in text mode.

## Structural Decomposition

### Repository Structure

```
CHANGELOG.md
docs/source/tools/waypoint.rst
src/tools/waypoint/
├── settings.py                                  # repositories_file, extra_folders, hc_command, runner_command
├── dependencies.py
├── domain/projects.py                           # Maps to: Status word, Project order
├── domain/inbox.py                              # Maps to: Items of each kind, Order
├── adapters/registry.py                         # Maps to: Registered repositories and worktrees
├── adapters/gitrepo.py                          # worktree list
├── adapters/sessions.py                         # Maps to: Agent sessions
├── adapters/runner.py                           # Maps to: Plan runner
├── adapters/cli.py
├── params/projects.py
└── commands/
    ├── projects/__init__.py
    ├── projects/projects.py                     # Maps to: Project facts, waypoint ls
    └── inbox/inbox.py                           # all kinds
tests/tools/waypoint/
├── test_settings.py
├── domain/test_projects.py
├── domain/test_inbox.py
├── adapters/test_registry.py
├── adapters/test_sessions.py
├── adapters/test_runner.py
├── adapters/test_cli_projects.py
├── commands/test_projects.py
└── commands/test_inbox.py
```

### Module: domain.projects
- **Location**: `src/tools/waypoint/domain/projects.py`
- **Maps to capability**: Projects
- **Responsibility**: Pure rules over project facts.
- **Exports**:
  - `status_word(project)` - the word
  - `order_projects(projects)` - the list in order
  - `Project`, `PlanFacts`, `Session`, `RunnerView` - the records
- **New symbols**: `status_word`, `order_projects`, `Project`, `PlanFacts`, `Session`, `RunnerView`

### Module: sources
- **Location**: `src/tools/waypoint/adapters/registry.py`, `src/tools/waypoint/adapters/sessions.py`, `src/tools/waypoint/adapters/runner.py`, `src/tools/waypoint/adapters/gitrepo.py`, `src/tools/waypoint/settings.py`
- **Maps to capability**: Sources
- **Responsibility**: One adapter for each outside source; none raises for a missing source.
- **Exports**:
  - `registered_roots(settings)` - the checkout roots
  - `live_sessions(settings)` - the sessions
  - `RunnerPort` - the protocol; `CommandRunner` - the adapter for a status command
  - `worktrees(root)` in `gitrepo.py`
- **New symbols**: `registered_roots`, `live_sessions`, `RunnerPort`, `CommandRunner`, `worktrees`, `repositories_file`, `extra_folders`, `hc_command`, `runner_command`, `in_session`, `locked`

### Module: commands
- **Location**: `src/tools/waypoint/commands/projects/projects.py`, `src/tools/waypoint/commands/inbox/inbox.py`, `src/tools/waypoint/params/projects.py`, `src/tools/waypoint/domain/inbox.py`, `src/tools/waypoint/adapters/cli.py`, `src/tools/waypoint/dependencies.py`
- **Maps to capability**: Projects, Inbox, CLI
- **Responsibility**: Gather the sources, apply the pure rules, return `CommandResult`.
- **Exports**:
  - `CommandProjects` - the project list
  - The inbox command class of PRD 00288, now with all kinds
- **New symbols**: `CommandProjects`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **domain.projects**: the status word and the order
- **domain.inbox**: the kinds and the order
- **settings**: the four new settings

### Core Layer (Phase 1)
- **sources**: Depends on [settings]

### Integration Layer (Phase 2)
- **commands and CLI**: Depends on [sources, domain.projects, domain.inbox, the plan library of PRD 00291, the plan of a folder of PRD 00292, the freshness of PRD 00293]

## Implementation Phases

### Phase 0: Foundation
**Goal**: The rules as pure functions.

**Tasks**:
- [ ] Write `domain/projects.py` (no deps) - Acceptance: `uv run pytest tests/tools/waypoint/domain/test_projects.py` passes, with tests named "inbox_item_makes_needs_you", "working_session_beats_waiting_step", "paused_runner_is_not_working", "plan_without_open_step_is_done", "no_plan_file_is_no_plan", "order_is_repository_then_status_then_branch".
- [ ] Extend `domain/inbox.py` with the kinds `runner`, `session` and `wait` and the order (no deps) - Acceptance: `uv run pytest tests/tools/waypoint/domain/test_inbox.py` passes, with tests named "decisions_come_first_in_a_group", "group_without_decision_follows_groups_with_one", "hand_wait_is_an_item_and_checked_wait_is_not", "wait_item_carries_index_and_sum", "wait_item_carries_the_instructions", "runner_with_held_steps_is_an_item", "paused_runner_is_an_item", "runner_that_waits_for_an_answer_is_no_item", "each_item_has_the_key_of_its_kind", "answer_for_decisions_alone_is_unchanged".
- [ ] Add the four settings (no deps) - Acceptance: `uv run pytest tests/tools/waypoint/test_settings.py` passes, with a test named "runner_part_is_off_by_default".

**Exit Criteria**: The three test files pass.

### Phase 1: Core
**Goal**: Each source answers, and none fails when it is missing.

**Tasks**:
- [ ] Write `adapters/registry.py` and `worktrees` (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/test_registry.py` passes, with tests named "skips_line_that_is_no_folder", "finds_linked_worktrees", "leaves_out_gone_worktree", "missing_file_gives_empty_list_and_warning", "same_folder_twice_is_one_project".
- [ ] Write `adapters/sessions.py` (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/test_sessions.py` passes, with tests named "keeps_terminals_with_a_status", "leaves_out_other_machines", "missing_program_gives_empty_list", "slow_program_is_ended_after_the_limit".
- [ ] Write `adapters/runner.py` (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/test_runner.py` passes, with tests named "accepts_version_1_of_this_root", "other_version_is_not_readable", "missing_in_session_is_false", "active_step_keeps_its_seven_keys", "missing_active_key_is_null", "past_lock_is_left_out", "missing_locked_is_empty_list", "unknown_order_starts_no_process", "no_setting_means_no_runner".

**Exit Criteria**: The three test files pass.

### Phase 2: Integration
**Goal**: The two lists in a shell.

**Tasks**:
- [ ] Write `CommandProjects` with the pool of Git calls, and extend the inbox command class to all kinds (depends on: Phase 1) - Acceptance: `uv run pytest tests/tools/waypoint/commands/test_projects.py tests/tools/waypoint/commands/test_inbox.py` passes, with tests named "worktree_shows_only_plan_of_its_branch", "session_folder_becomes_a_project", "two_sessions_below_one_tree_are_one_project", "failed_git_call_keeps_the_other_projects", "decision_without_project_takes_folder_of_its_terminal", "blocked_session_is_in_inbox", "works_with_nothing_configured".
- [ ] Wire `waypoint ls` and the extended `waypoint inbox` (depends on: the task above) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/test_cli_projects.py` passes, with tests named "ls_marks_project_of_working_folder", "ls_json_has_projects_and_warnings", "inbox_text_has_project_headings".
- [ ] Document the settings and both commands in `docs/source/tools/waypoint.rst`, and add the `CHANGELOG.md` entry (depends on: the task above) - Acceptance: `rg -n "waypoint ls|repositories_file|runner_command" docs/source/tools/waypoint.rst` finds three lines or more.

**Exit Criteria**: `uv run --extra waypoint-web pytest -m waypoint`, `uv run mypy src/tools/waypoint`, `uv run ruff check src/tools/waypoint tests/tools/waypoint` and `uv run ruff format --check src/tools/waypoint tests/tools/waypoint` pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: two repositories, one with two worktrees; one pending decision in a worktree and one blocked session in the other repository → Expected: three projects in the list, two with `needs you`; the inbox has two groups, and the group with the decision is first.
- **Edge case**: a worktree whose tree holds the plan files of three branches → Expected: the project shows the plan of its own branch.
- **Edge case**: a session in a folder that no list names → Expected: the folder is a project with `no plan` or its plan.
- **Error case**: the session program is missing, the runner prints a state of version 2, and one repository of the list is gone → Expected: exit 0, a warning for each, and each other project listed.

## Risks

- **The runner state is a format of another repository** (the fault that ended the gems tool pidash): one adapter, one accepted version, unknown keys ignored, the error value for the rest, and the part is off without its setting.
- **Many Git processes**: one worktree list for each repository and the calls of PRD 00292 and 00293 for each project, in a pool of 8, each with a time limit.
- **Private names in tests**: each test makes its own repositories in a temporary folder with made-up names; no fixture holds a real name.
