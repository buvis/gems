---
default_model: opus
model_tier_rationale: invented contract that PRD 00296 consumes, a destructive path (plan writes and commits from HTTP requests), and a shared snapshot under concurrent requests
eligibility: test -e docs/dev/project-management/prds/done/00294-waypoint-projects-v1.md
---

# Waypoint 10 of 11: projects, plans and runner over HTTP

Source: docs/dev/project-management/intake/processed/00286-waypoint-plans-and-decisions/discovery.md
(the rest of requirement S1, and S8 and S10). Builds on PRD 00287 (the server, its login and its
request rules), PRD 00288 (the inbox route, the action registry, the change events), PRD 00293
(safe write, commit, wait check) and PRD 00294 (projects, inbox). The pages are PRD 00296.

## Overview

### Problem Statement

After PRD 00288 the server gives decisions only. The person also wants to see where each project
stands and to act on a plan from the phone: tick a step, end a wait, accept the steps that a
runner holds. This PRD adds these to the API with the same rules as the decisions: each action is
one command class, a change is refused when the plan changed meanwhile, and no request can name
a path.

### Target Users

- PRD 00296, the pages for projects and plans.
- The person, through those pages.

### Success Metrics

- `uv run --extra waypoint-web pytest tests/tools/waypoint/adapters/web` passes.
- An action with an old sum answers 422 with `the plan changed`, and the file is unchanged (test "old_sum_gets_422_and_changes_nothing").
- A request cannot reach a file outside the plan files of the found projects (test "unknown_project_id_gets_404").

## Functional Decomposition

### Capability: Snapshot

#### Feature: One picture of the machine
- **Description**: The projects, sessions, runners and inbox, gathered once and shared by all requests.
- **Inputs**: The command classes of PRD 00294.
- **Outputs**: A snapshot in the app state: the project list, a map from project id to root, the inbox, and the time of each part.
- **Behavior**: A request uses the snapshot when it is at most 2 seconds old; else one request builds a new one and each other request that arrives meanwhile waits for that one (no second build at the same time). The list of roots (repository list and worktree lists) is read again at most each 30 seconds. The gathering runs in a worker thread, never in the event loop.

#### Feature: Project ids only
- **Description**: A request names a project by the id that the server gave out (S8).
- **Inputs**: An id in a path or in an action's arguments.
- **Outputs**: The root from the snapshot's map, or 404.
- **Behavior**: No route and no action takes a path, a file name or a branch. The plan file of a project is always the one that `locate` gives for its root.

### Capability: Read routes

#### Feature: Projects
- **Description**: The project list and one project.
- **Inputs**: `GET /api/projects`; `GET /api/projects/<id>`.
- **Outputs**: The list: `{"projects": [...], "warnings": [...]}` as `waypoint ls --json` gives it. One project: its facts, `"view"` (the JSON view of `waypoint view --json` with `sum`, `fixable` and `freshness`; in each wait the check as the library's `visible` shows it, `"can_check"`: false for a check that the library's rule for an unfit check refuses and for a check that a person makes, `"hand"`: true for a check that a person makes, and `"ask"`: its instructions as the library's `unhidden` shows them, or null), and `"inbox"` (its items).
- **Behavior**: `GET /api/inbox` now gives all kinds. The project object of `GET /api/decisions/<id>` gains `"current"`: the label and text of the project's current step, or null.

### Capability: Actions

Each action is a handler in the action registry of PRD 00288 (`ACTION_HANDLERS` in `src/tools/waypoint/adapters/web/_actions.py`). Its arguments hold `"project"` (an id) and, for a plan action, `"sum"`. A handler builds params, runs one command class and returns its envelope: 200 on success, 422 on failure.

#### Feature: Plan actions
- **Description**: The edits of the Herdr panel.
- **Inputs**: `plan_toggle {step, done}`, `plan_point {step}`, `plan_add {text, before}`, `plan_retitle {step, text}`, `plan_redetail {step, text}`, `plan_move {step, by}`, `plan_remove {step}`, `plan_fix {}`, `wait_end {step}`. `step` is the index of the step in the text that has the given sum. `before` is such an index or null. `by` is -1 or 1.
- **Outputs**: The envelope; its metadata holds the new `sum` and the new view.
- **Behavior**: Read the plan, refuse with `the plan changed` when its sum is not the given one, edit with the library, write with the safe write of PRD 00293 (in `src/tools/waypoint/adapters/planfile.py`), then commit with its plan-only commit (in `src/tools/waypoint/adapters/gitrepo.py`) when the project is in Git and on a branch. A commit that fails does not fail the action: the envelope is a success with the warning `Plan saved, but not committed: <reason>`. An edit that leaves the text unchanged writes nothing and commits nothing. A text is one line for a step and at most 8000 characters for details; control characters other than tab and line feed are refused.

#### Feature: Check a wait
- **Description**: Runs the check of one step, when the person asks.
- **Inputs**: `wait_check {step}` with project and sum.
- **Outputs**: The envelope with `{"over", "text"}`.
- **Behavior**: Runs `run_check` of PRD 00293 with the route of the server process (it is in the sandbox, or the machine has no launcher and then nothing runs). A check that the library's rule refuses, a check that a person makes, and a machine where nothing may run, are no failure of the action: the envelope is a success with `over` false and the text `still waiting (not run: <reason>)`, as `run_check` gives it, and no process starts. It writes nothing: ending the wait is the action `wait_end`. The server runs no check at any other time: not on a timer, not for a list. At most one check runs at a time for each project; a second request meanwhile gets 422 with `a check of this project runs already`.

#### Feature: Runner orders
- **Description**: The five orders of the runner.
- **Inputs**: `runner_order {order}` with project.
- **Outputs**: The envelope; on success the new runner view.
- **Behavior**: The command class `CommandRunnerOrder` sends the order through the runner protocol of PRD 00294 (in `src/tools/waypoint/adapters/runner.py`) and reads the state again. An order that is not one of the five is refused before a process starts. Without the runner setting: 422 with `no runner is configured`.

#### Feature: Request size
- **Description**: A limit for each request body.
- **Inputs**: A request with a body.
- **Outputs**: 413 above 64 KiB.
- **Behavior**: Checked before the body is parsed.

### Capability: Change events

#### Feature: Topics
- **Description**: A client learns what changed.
- **Inputs**: `GET /api/events`.
- **Outputs**: The event `change` with `{"topics": [...]}` from `inbox`, `projects` and `project:<id>`.
- **Behavior**: While one client or more is connected: the decisions each second (PRD 00288); the size and change time of each known plan file each 2 seconds; the sessions and the runner states each 3 seconds. A difference marks the snapshot as old and sends the topics that it touches. With no client the server reads nothing. After an action, its topics are sent at once.

## Structural Decomposition

### Repository Structure

```
CHANGELOG.md
docs/source/tools/waypoint.rst
src/tools/waypoint/
├── dependencies.py
├── adapters/web/
│   ├── app.py                                   # request size limit
│   ├── _snapshot.py                             # Maps to: Snapshot
│   ├── _routes.py                               # Maps to: Read routes
│   ├── _actions.py                              # Maps to: Actions
│   └── _sse.py                                  # Maps to: Change events
├── params/plan.py
├── commands/plan/
│   ├── edit.py                                  # the command class for the edits by index
│   └── check.py                                 # one check of one step
└── commands/runner/
    ├── __init__.py
    └── order.py                                 # one order to the runner
tests/tools/waypoint/
├── commands/test_plan_actions.py
├── commands/test_runner_order.py
└── adapters/web/
    ├── conftest.py
    ├── test_snapshot.py
    ├── test_routes_projects.py
    ├── test_actions_plan.py
    ├── test_actions_runner.py
    └── test_sse_topics.py
```

### Module: adapters.web snapshot
- **Location**: `src/tools/waypoint/adapters/web/_snapshot.py`
- **Maps to capability**: Snapshot
- **Responsibility**: The one shared picture, and the map from id to root.
- **Exports**:
  - `Snapshot` - `get()`, `root_of(project_id)`, `mark_old()`
- **New symbols**: `Snapshot`, `root_of`, `mark_old`

### Module: adapters.web routes and actions
- **Location**: `src/tools/waypoint/adapters/web/_routes.py`, `src/tools/waypoint/adapters/web/_actions.py`, `src/tools/waypoint/adapters/web/_sse.py`, `src/tools/waypoint/adapters/web/app.py`
- **Maps to capability**: Read routes, Actions, Change events
- **Responsibility**: Thin handlers. No rule of the plan format, of Git or of the sandbox is in this folder.
- **Exports**:
  - The handlers `plan_toggle`, `plan_point`, `plan_add`, `plan_retitle`, `plan_redetail`, `plan_move`, `plan_remove`, `plan_fix`, `wait_end`, `wait_check`, `runner_order` in the registry.
- **New symbols**: `plan_toggle`, `plan_point`, `plan_add`, `plan_retitle`, `plan_redetail`, `plan_move`, `plan_remove`, `plan_fix`, `wait_end`, `wait_check`, `runner_order`

### Module: commands.plan
- **Location**: `src/tools/waypoint/commands/plan/edit.py`, `src/tools/waypoint/commands/plan/check.py`, `src/tools/waypoint/commands/runner/__init__.py`, `src/tools/waypoint/commands/runner/order.py`, `src/tools/waypoint/params/plan.py`, `src/tools/waypoint/dependencies.py`
- **Maps to capability**: Actions
- **Responsibility**: Three command classes behind the eleven actions: one for the nine plan edits (the edit is a parameter), one for a check, one for a runner order.
- **Exports**:
  - `CommandPlanEdit` - one edit by index with sum, write and commit
  - `CommandCheckWait` - one check of one step
  - `CommandRunnerOrder` - one order, then the new runner view
- **New symbols**: `CommandPlanEdit`, `CommandCheckWait`, `CommandRunnerOrder`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **commands.plan**: the edit with commit, and the one check
- **adapters.web snapshot**: the shared picture

### Core Layer (Phase 1)
- **read routes**: Depends on [snapshot]
- **actions**: Depends on [snapshot, commands.plan]

### Integration Layer (Phase 2)
- **change events**: Depends on [snapshot, actions]
- **documents**: Depends on [read routes, actions]

## Implementation Phases

### Phase 0: Foundation
**Goal**: The edit with commit as a command class, and the snapshot.

**Tasks**:
- [ ] Write `CommandPlanEdit`, `CommandCheckWait` and `CommandRunnerOrder` (no deps) - Acceptance: `uv run pytest tests/tools/waypoint/commands/test_plan_actions.py tests/tools/waypoint/commands/test_runner_order.py` passes, with tests named "edit_writes_and_commits_the_plan_alone", "failed_commit_is_a_warning_not_a_failure", "unchanged_text_writes_and_commits_nothing", "old_sum_is_refused", "step_text_with_line_feed_is_refused", "check_writes_nothing", "unfit_check_gives_not_run_and_starts_no_process", "order_returns_the_new_runner_view", "unknown_order_starts_no_process".
- [ ] Write `_snapshot.py` (no deps) - Acceptance: `uv run --extra waypoint-web pytest tests/tools/waypoint/adapters/web/test_snapshot.py` passes, with tests named "fresh_snapshot_is_used_again", "two_requests_build_once", "marked_old_builds_again", "roots_are_read_again_after_30_seconds". The tests use a clock that they set, and each wait has its own limit.

**Exit Criteria**: The two test files pass.

### Phase 1: Core
**Goal**: Projects can be read and plans changed over HTTP.

**Tasks**:
- [ ] Write the project routes, extend the inbox route to all kinds, and add `current` to the decision's project (depends on: Phase 0) - Acceptance: `uv run --extra waypoint-web pytest tests/tools/waypoint/adapters/web/test_routes_projects.py` passes, with tests named "projects_route_equals_ls_json", "project_has_view_and_its_inbox", "unknown_project_id_gets_404", "unfit_check_has_can_check_false", "check_of_a_person_has_hand_and_its_instructions", "inbox_route_gives_each_kind_with_its_key", "decision_names_current_step_of_its_project", "project_routes_need_login".
- [ ] Write the plan handlers and `wait_check` (depends on: Phase 0) - Acceptance: `uv run --extra waypoint-web pytest tests/tools/waypoint/adapters/web/test_actions_plan.py` passes, with tests named "toggle_ticks_step_and_returns_new_sum", "old_sum_gets_422_and_changes_nothing", "wait_end_with_index_and_sum_of_an_inbox_item_ends_the_wait", "action_cannot_name_a_path", "second_check_meanwhile_is_refused", "check_outside_sandbox_without_launcher_does_not_run", "body_above_64_kib_gets_413", "plan_action_from_other_origin_gets_403".
- [ ] Write `runner_order` (depends on: Phase 0) - Acceptance: `uv run --extra waypoint-web pytest tests/tools/waypoint/adapters/web/test_actions_runner.py` passes, with tests named "accept_reaches_the_runner_command", "unknown_order_gets_422_and_starts_no_process", "no_runner_setting_gets_422".

**Exit Criteria**: The three test files pass.

### Phase 2: Integration
**Goal**: Clients follow each change.

**Tasks**:
- [ ] Extend `_sse.py` with the topics and the three poll rhythms (depends on: Phase 1) - Acceptance: `uv run --extra waypoint-web pytest tests/tools/waypoint/adapters/web/test_sse_topics.py` passes, with tests named "plan_file_change_sends_its_project_topic", "blocked_session_sends_inbox_topic", "action_sends_topics_at_once", "no_client_means_no_read_of_any_source".
- [ ] Document the routes, the actions and the event topics in `docs/source/tools/waypoint.rst`, and add the `CHANGELOG.md` entry (depends on: Phase 1) - Acceptance: `rg -n "plan_toggle|runner_order|wait_check" docs/source/tools/waypoint.rst` finds three lines or more.

**Exit Criteria**: `uv run --extra waypoint-web pytest -m waypoint`, `uv run mypy src/tools/waypoint`, `uv run ruff check src/tools/waypoint tests/tools/waypoint` and `uv run ruff format --check src/tools/waypoint tests/tools/waypoint` pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: read a project, tick its current step with the sum of the view → Expected: 200, the file holds the tick and the moved pointer, one commit holds the plan alone, and the event names the project.
- **Edge case**: an agent changes the plan between the read and the action → Expected: 422 with `the plan changed`; the agent's text is in the file; no commit.
- **Edge case**: the plan is in a folder outside Git → Expected: the action writes and does not commit; no warning.
- **Error case**: an action with a project id that the server never gave out, or with an extra key that holds a path → Expected: 404 for the id; the extra key is ignored and no file outside the project's plan is read or written.
- **Error case**: `wait_check` for a check that a person cannot read → Expected: 200 with `over` false and the text `still waiting (not run: ...)`, and no process starts; the project view says for that wait that it cannot be checked.

## Risks

- **A plan write from the network**: each write needs the login, the right origin, a known project id and the current sum; the file is always the plan of the project, never a named path.
- **A check started from the network**: only by an explicit action, only one at a time for each project, and only by the sandbox rule of PRD 00293.
- **A slow source blocks all requests**: the gathering runs in a worker thread with the time limits of the adapters, and requests share one build.
- **A commit under a working agent**: the commit of PRD 00293 (one path, no hook); a failure is a warning that the person sees.
