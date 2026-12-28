---
default_model: opus
model_tier_rationale: invented contract (the inbox shape, the action routes, the change events) that PRDs 00290, 00294 and 00295 consume
eligibility: test -e docs/dev/project-management/prds/done/00287-waypoint-serve-access-v1.md
---

# Waypoint 3 of 11: decisions over HTTP

Source: docs/dev/project-management/intake/processed/00286-waypoint-plans-and-decisions/discovery.md
(the decisions part of S1, and the decisions part of O6 and O7). Builds on PRD 00286 (the
decision store and its command classes) and PRD 00287 (the server, its login and its request
rules). The pages are PRD 00290.

## Overview

### Problem Statement

PRD 00286 put the decision store into gems, and PRD 00287 built a server that serves no data.
This PRD adds the decisions: the list of what waits for the person, one decision, the two
answers (reply, dismiss), and an event that tells a client of a change. After it, a program with
the login can answer an agent over HTTP.

### Target Users

- PRD 00290, the pages for the inbox and for a decision.
- PRDs 00294 and 00295, which add other kinds of items and other actions to the same shapes.
- The person, in a shell: `waypoint inbox`.

### Success Metrics

- `uv run --extra waypoint-web pytest tests/tools/waypoint/adapters/web/test_routes.py tests/tools/waypoint/adapters/web/test_actions.py tests/tools/waypoint/adapters/web/test_sse.py` passes.
- A reply sent through the API is what `waypoint decision wait` returns (test "reply_reaches_waiting_agent").

## Functional Decomposition

### Capability: Inbox

#### Feature: Inbox of decisions
- **Description**: The pending decisions, grouped by project.
- **Inputs**: `GET /api/inbox`; `waypoint inbox` and `waypoint inbox --json`.
- **Outputs**: `{"count": <n>, "groups": [{"project": {"id", "repository", "branch", "name"}, "items": [{"id": "decision:<uuid>", "kind": "decision", "title", "created", "step": null, "project": "<project id>", "decision": {"id", "revision"}}]}]}`. `count` is the number of items. `created` is the time of the request in milliseconds, as the store holds it.
- **Behavior**: Groups are in the order of their oldest decision; items are oldest first. One command class makes this list for the CLI and the API, so the route's JSON equals the JSON of `waypoint inbox --json`. In text mode the command prints the groups under headings, or `Nothing needs you.` for an empty inbox.

#### Feature: Project of a decision
- **Description**: What a decision's folder is, in words that a person knows.
- **Inputs**: The folder in the `project` column of the request (PRD 00286 records the project root of the asking agent's folder).
- **Outputs**: `{"id", "repository", "branch", "name"}`.
- **Behavior**: `id` is the first 16 hexadecimal characters of the SHA-256 of the folder's path. `repository` is the name of the main checkout's folder (from `git rev-parse --git-common-dir`), so a linked worktree names its repository. `branch` is the branch name or null. `name` is the name of the folder. A folder that is gone, or that is no Git checkout, keeps its group with `repository` equal to `name` and `branch` null. A decision without a project is in the group with the id `none`, with `repository`, `branch` and `name` null; that group is last. Git runs with fixed arguments and a limit of 5 seconds.

### Capability: Decisions API

#### Feature: One decision
- **Description**: Read one request.
- **Inputs**: `GET /api/decisions/<id>`.
- **Outputs**: The request as `waypoint decision read` of PRD 00286 prints it, with one more key `project` (the object above). 404 with `{"error": "Request not found."}` for an unknown id.
- **Behavior**: A request that is answered or dismissed is given too, with its state.

#### Feature: Reply and dismiss
- **Description**: The two answers, as actions.
- **Inputs**: `POST /api/actions/decision_reply` with `{"id", "revision", "text"}`; `POST /api/actions/decision_dismiss` with `{"id", "revision"}`.
- **Outputs**: The `CommandResult` envelope (`to_dict()`): 200 on success and 422 on failure, with the store's sentence in the envelope's error. An unknown id is a failure of the command: 422 with `Request not found.` 404 is only for an unknown action name. A body that is no JSON object, or that lacks a key: 422 with an envelope that names the key.
- **Behavior**: The actions run the command classes of PRD 00286 through an action registry (`ACTION_HANDLERS`, one generic route `POST /api/actions/<name>`), as `docs/dev/architecture/all-interface-architecture.md` asks. A handler builds params, runs the command and returns the envelope; it holds no logic.

#### Feature: Change events
- **Description**: A client learns of a change without asking again and again.
- **Inputs**: `GET /api/events` (server-sent events).
- **Outputs**: The event `change` with the data `{"topics": ["inbox"]}`; a comment line each 15 seconds.
- **Behavior**: While one client or more is connected, the server reads the pending list each second and sends `change` when the set of ids or a revision differs. With no client it reads nothing. After a successful action the event is sent at once. The read interval is a parameter of the app state, so that a test sets it to a few milliseconds.

## Structural Decomposition

### Repository Structure

```
CHANGELOG.md
docs/source/tools/waypoint.rst
src/tools/waypoint/
├── dependencies.py
├── domain/inbox.py                              # Maps to: Inbox of decisions
├── adapters/
│   ├── cli.py                                   # inbox
│   ├── gitrepo.py                               # Maps to: Project of a decision
│   └── web/
│       ├── app.py                               # includes the new routes
│       ├── _routes.py                           # Maps to: Inbox of decisions, One decision
│       ├── _actions.py                          # Maps to: Reply and dismiss
│       └── _sse.py                              # Maps to: Change events
├── params/inbox.py
└── commands/
    ├── inbox/__init__.py
    └── inbox/inbox.py
tests/tools/waypoint/
├── domain/__init__.py
├── domain/test_inbox.py
├── adapters/test_gitrepo.py
├── adapters/test_cli_inbox.py
├── commands/test_inbox.py
└── adapters/web/
    ├── test_routes.py
    ├── test_actions.py
    └── test_sse.py
```

### Module: domain.inbox
- **Location**: `src/tools/waypoint/domain/inbox.py`
- **Maps to capability**: Inbox
- **Responsibility**: Pure grouping and order of inbox items.
- **Exports**:
  - `group_inbox(items, projects)` - the groups in the order of the rule
  - `InboxItem`, `ProjectRef` - the records; `project_id(path)` - the id of a folder
- **New symbols**: `group_inbox`, `InboxItem`, `ProjectRef`, `project_id`

### Module: commands inbox
- **Location**: `src/tools/waypoint/commands/inbox/__init__.py`, `src/tools/waypoint/commands/inbox/inbox.py`, `src/tools/waypoint/params/inbox.py`, `src/tools/waypoint/adapters/gitrepo.py`, `src/tools/waypoint/adapters/cli.py`, `src/tools/waypoint/dependencies.py`
- **Maps to capability**: Inbox
- **Responsibility**: Gather the pending decisions and their projects; return `CommandResult`.
- **Exports**:
  - `CommandInbox` - the inbox for the CLI and the API
  - `describe(root)` in `gitrepo.py` - the project record of a folder
- **New symbols**: `CommandInbox`, `describe`

### Module: adapters.web decisions
- **Location**: `src/tools/waypoint/adapters/web/_routes.py`, `src/tools/waypoint/adapters/web/_actions.py`, `src/tools/waypoint/adapters/web/_sse.py`, `src/tools/waypoint/adapters/web/app.py`
- **Maps to capability**: Decisions API
- **Responsibility**: Thin routes on the `/api` router of PRD 00287. No business logic.
- **Exports**:
  - `ACTION_HANDLERS` - the action registry, a mapping from an action name to a handler
  - `notify(topics)` in `_sse.py` - sends `change` to each connected client
- **New symbols**: `ACTION_HANDLERS`, `notify`, `decision_reply`, `decision_dismiss`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **domain.inbox**: grouping and order
- **project of a folder** (`describe`): the project record

### Core Layer (Phase 1)
- **commands inbox**: Depends on [domain.inbox, project of a folder, the decision store of PRD 00286]

### Integration Layer (Phase 2)
- **adapters.web decisions**: Depends on [commands inbox, the command classes of PRD 00286, the app of PRD 00287]

## Implementation Phases

### Phase 0: Foundation
**Goal**: The pure grouping, and the project record of a folder.

**Tasks**:
- [ ] Write `domain/inbox.py` and `describe` in `adapters/gitrepo.py` (no deps) - Acceptance: `uv run pytest tests/tools/waypoint/domain/test_inbox.py tests/tools/waypoint/adapters/test_gitrepo.py` passes, with tests named "groups_follow_oldest_decision", "items_are_oldest_first", "decision_without_project_is_in_group_none_and_last", "worktree_names_its_main_repository", "gone_folder_keeps_its_group", "project_id_is_16_hex_of_sha256".

**Exit Criteria**: The two test files pass.

### Phase 1: Core
**Goal**: The inbox in a shell.

**Tasks**:
- [ ] Write `CommandInbox` and wire `waypoint inbox` (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/waypoint/commands/test_inbox.py tests/tools/waypoint/adapters/test_cli_inbox.py` passes, with tests named "json_has_count_and_groups", "count_is_the_number_of_items", "empty_store_says_nothing_needs_you", "text_has_project_headings".

**Exit Criteria**: The two test files pass.

### Phase 2: Integration
**Goal**: A decision is read and answered over HTTP.

**Tasks**:
- [ ] Write `_routes.py` and `_actions.py`, and include them in `app.py` (depends on: Phase 1) - Acceptance: `uv run --extra waypoint-web pytest tests/tools/waypoint/adapters/web/test_routes.py tests/tools/waypoint/adapters/web/test_actions.py` passes, with tests named "inbox_route_equals_command_json", "decision_has_its_project", "reply_reaches_waiting_agent", "old_revision_gets_422_with_envelope", "reply_to_unknown_id_gets_422", "unknown_action_gets_404", "unknown_decision_gets_404", "body_without_key_gets_422", "each_route_of_this_prd_needs_login", "reply_from_other_origin_gets_403".
- [ ] Write `_sse.py` (depends on: the task above) - Acceptance: `uv run --extra waypoint-web pytest tests/tools/waypoint/adapters/web/test_sse.py` passes, with tests named "new_decision_sends_change", "action_sends_change_at_once", "no_client_means_no_store_read", "events_need_login". Each test gives its wait its own limit.
- [ ] Document the inbox command, the routes, the actions and the event in `docs/source/tools/waypoint.rst`, and add the `CHANGELOG.md` entry (depends on: the two tasks above) - Acceptance: `rg -n "waypoint inbox|decision_reply|/api/events" docs/source/tools/waypoint.rst` finds three lines or more.

**Exit Criteria**: `uv run --extra waypoint-web pytest -m waypoint`, `uv run mypy src/tools/waypoint`, `uv run ruff check src/tools/waypoint tests/tools/waypoint` and `uv run ruff format --check src/tools/waypoint tests/tools/waypoint` pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: log in, read the inbox, reply to a decision → Expected: 200 with the envelope, the store holds the reply, `waypoint decision wait` returns it, and the event `change` arrives.
- **Edge case**: two decisions of one worktree and one of another repository → Expected: two groups, in the order of their oldest decision, each with repository and branch.
- **Edge case**: a decision whose folder was removed → Expected: its group is there with `branch` null; the reply still works.
- **Error case**: a reply for an old revision → Expected: 422, the envelope carries the sentence of the store, the request is unchanged.
- **Error case**: a request without the cookie → Expected: 401 on each of the routes of this PRD.

## Risks

- **The event poll costs work**: one read of a small table each second, and only while a client is connected.
- **A slow Git call for a project record**: fixed arguments, a limit of 5 seconds, and the group stays with `branch` null.
- **The shapes of this PRD are a contract for five later PRDs**: each shape is written out above, and the route test compares the route's JSON with the command's JSON.
