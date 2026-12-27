---
default_model: opus
model_tier_rationale: invented contract that PRDs 00288 and 00292 consume, and a security boundary (login, host and origin rules)
eligibility: test -e docs/dev/project-management/prds/done/00286-waypoint-decisions-v1.md
---

# Waypoint 2 of 8: server core and decisions over HTTP

Source: docs/dev/project-management/intake/processed/00286-waypoint-plans-and-decisions/discovery.md
(requirements S2 to S9, S11, the decisions part of S1, and the decisions part of O6 and O7).
Builds on PRD 00286. The web app is PRD 00288.

## Overview

### Problem Statement

The person cannot answer the questions of agents away from the computer. PRD 00286 put the
decision store into gems. This PRD serves it over HTTP so that a phone can read and answer, with
a security model that holds when the request comes through a private network proxy. The two
existing gems servers each have a fault here: `bim serve` refuses each host name that is not
loopback, and `postup serve` serves reads without a login on another bind address.

### Target Users

- The person, on a phone, through the web app of PRD 00288.
- PRD 00292, which adds projects and plans to the same server.

### Success Metrics

- `uv run pytest -m waypoint tests/tools/waypoint/adapters/web` passes.
- Without a login, each route below `/api` except the login answers 401, also from 127.0.0.1 (test "api_needs_login_on_loopback").
- A reply sent through the API is what `waypoint decision wait` returns (test "reply_reaches_waiting_agent").

## Functional Decomposition

### Capability: Sandbox rule

#### Feature: Where this process runs
- **Description**: Says whether the process is in the agent sandbox, as `bin/sandbox.mjs` of the Herdr home does.
- **Inputs**: The home folder and the setting `sandbox_launcher` (default `~/bin/run-agent`).
- **Outputs**: One of three answers: direct (in the sandbox), through (outside it, the launcher is there and can be run), none (outside it, no launcher).
- **Behavior**: Direct when a write-access test of the home folder and of the launcher's folder each fails with the error EPERM. Each other answer of the test (allowed, no such folder, EACCES) is no proof. The test is the system call access(2) with its error number, called through `ctypes`, because `os.access` hides the error number. The function takes the test as a parameter so that a unit test can replace it.

#### Feature: Serve only in the sandbox
- **Description**: The server never runs with the rights of the person on a machine that has a launcher.
- **Inputs**: The answer above.
- **Outputs**: The server starts (direct, none), or exit 1 with one sentence on stderr (through).
- **Behavior**: The sentence is `waypoint serve runs in the agent sandbox only. Start it with: <launcher> waypoint serve`. No port is opened before this check. There is no option that skips it.

### Capability: Login

#### Feature: Token
- **Description**: One secret that the person copies to a device once.
- **Inputs**: `waypoint token show`, `waypoint token rotate`.
- **Outputs**: The token on stdout. The file `<state_dir>/serve-token` with mode 0600.
- **Behavior**: `show` makes the token when it is missing (`secrets.token_urlsafe(24)`). `rotate` writes a new one with `atomic_write`. The server reads the file again when its change time differs, so a rotation needs no restart. The token never appears in a URL, a log line or an error text.

#### Feature: Login cookie
- **Description**: A device logs in once, and the login survives a restart.
- **Inputs**: `POST /api/login` with the JSON body `{"token": "<token>"}`; `POST /api/logout`.
- **Outputs**: 204 with the cookie `waypoint_login`, or 401. Logout: 204 and the cookie removed.
- **Behavior**: The token is compared in constant time (the standard library's hmac.compare_digest). The cookie value is `<nonce>.<mac>`, where the mac is HMAC-SHA256 of the nonce with the token as key, so the server keeps no login state and a rotation ends each login. Attributes: HttpOnly, `SameSite=Strict`, `Path=/`, `Max-Age` of 400 days, and Secure when the request came over HTTPS (uvicorn's proxy headers, trusted from 127.0.0.1 only).

#### Feature: Each API request needs the login
- **Description**: No data without the cookie, on each bind address.
- **Inputs**: A request below `/api`.
- **Outputs**: 401 with `{"error": "login"}` when the cookie is missing or wrong.
- **Behavior**: The only route below `/api` without the cookie is `POST /api/login`. Loopback is not trusted. `GET /api/session` answers 200 `{"ok": true}` with a login, for the app's start. The files of the web app hold no data and need no login.

### Capability: Request rules

#### Feature: Host names
- **Description**: Only known names reach the app (protection against DNS rebinding).
- **Inputs**: The `Host` header; the setting `allowed_hosts` (a list, default empty).
- **Outputs**: 400 for each other name, on each route.
- **Behavior**: Always allowed: `127.0.0.1`, `localhost`, `[::1]`. The port is ignored. The comparison ignores case.

#### Feature: Origin of a change
- **Description**: A change from another site is refused.
- **Inputs**: A request with the method POST, PUT, PATCH or DELETE.
- **Outputs**: 403 when `Origin` is present and is not the request's own origin, or when `Sec-Fetch-Site` is present and is neither `same-origin` nor `none`.
- **Behavior**: A request with neither header passes this rule (a command-line client); it still needs the cookie.

#### Feature: Response headers
- **Description**: Safe defaults on each response.
- **Inputs**: Each response.
- **Outputs**: `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Content-Security-Policy: frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'`, and `Cache-Control: no-store` below `/api`.
- **Behavior**: The generated API documentation routes of FastAPI are off.

### Capability: Decisions API

#### Feature: Inbox of decisions
- **Description**: The pending decisions, grouped by project.
- **Inputs**: `GET /api/inbox`; `waypoint inbox` and `waypoint inbox --json`.
- **Outputs**: `{"count": <n>, "groups": [{"project": {"id", "repository", "branch", "name"}, "items": [{"id": "decision:<uuid>", "kind": "decision", "title", "created", "step": null, "decision": {"id", "revision"}}]}]}`.
- **Behavior**: The project of a decision is the folder in its `project` column. Its `id` is the first 16 hexadecimal characters of the SHA-256 of that path. `repository` is the name of the main checkout's folder (from `git rev-parse --git-common-dir`), `branch` is the branch name or null, `name` is the name of the folder. A folder that is gone keeps its group with `branch` null. A decision without a project is in the group with the id `none`. Groups are in the order of their oldest decision; items are oldest first. One command class makes this list for the CLI and the API.

#### Feature: One decision and its answer
- **Description**: Read, reply, dismiss.
- **Inputs**: `GET /api/decisions/<id>`; `POST /api/actions/decision_reply` with `{"id", "revision", "text"}`; `POST /api/actions/decision_dismiss` with `{"id", "revision"}`.
- **Outputs**: The request as PRD 00286 prints it, with the `project` object above. For an action: the `CommandResult` envelope, 200 on success and 422 on failure; 404 for an unknown action or an unknown id.
- **Behavior**: The actions run the command classes of PRD 00286 through an action registry (`ACTION_HANDLERS`, one generic route `POST /api/actions/<name>`), as the all-interface architecture asks. A handler builds params, runs the command and returns `to_dict()`; it holds no logic.

#### Feature: Change events
- **Description**: A client learns of a change without asking again and again.
- **Inputs**: `GET /api/events` (server-sent events).
- **Outputs**: The event `change` with the data `{"topics": ["inbox"]}`; a comment line each 15 seconds.
- **Behavior**: While one client or more is connected, the server reads the pending list each second and sends `change` when the set of ids or a revision differs. With no client it reads nothing.

### Capability: Serving

#### Feature: `waypoint serve`
- **Description**: Starts the server.
- **Inputs**: `--host` (setting `serve_host`, default `127.0.0.1`), `--port` (setting `serve_port`, default 8642 (guess)).
- **Outputs**: A running uvicorn server; without the extra `waypoint-web`, exit 1 with the install hint that `postup serve` prints for its extra.
- **Behavior**: The sandbox rule runs first.

#### Feature: App files and placeholder
- **Description**: The server gives the files of the web app, and each page path gives the app.
- **Inputs**: A GET outside `/api`.
- **Outputs**: The file from `src/tools/waypoint/adapters/web/frontend/build` when it exists; else that folder's `index.html`; without a build, a plain page that says that the web app is not built.
- **Behavior**: The path is confined to the build folder. A path that leaves it gets the fallback, never a file.

## Structural Decomposition

### Repository Structure

```
pyproject.toml                                   # extra waypoint-web, and in "all"
CHANGELOG.md
docs/source/tools/waypoint.rst
src/tools/waypoint/
├── manifest.toml                                # rest = true
├── settings.py                                  # serve_host, serve_port, allowed_hosts, sandbox_launcher
├── dependencies.py
├── domain/inbox.py                              # Maps to: Inbox of decisions
├── adapters/
│   ├── cli.py                                   # serve, token, inbox
│   ├── gitrepo.py                               # describe a project folder
│   ├── sandbox.py                               # Maps to: Sandbox rule
│   └── web/
│       ├── __init__.py
│       ├── app.py                               # Maps to: Serving
│       ├── _auth.py                             # Maps to: Login
│       ├── _security.py                         # Maps to: Request rules
│       ├── _routes.py                           # Maps to: Decisions API
│       ├── _actions.py                          # action registry
│       ├── _sse.py                              # Maps to: Change events
│       └── placeholder.html
├── params/serve.py
├── params/inbox.py
└── commands/
    ├── serve/__init__.py
    ├── serve/serve.py
    ├── token/__init__.py
    ├── token/token.py
    ├── inbox/__init__.py
    └── inbox/inbox.py
tests/tools/waypoint/
├── test_settings.py
├── domain/test_inbox.py
├── adapters/test_sandbox.py
├── adapters/test_gitrepo.py
├── adapters/test_cli_serve.py
├── commands/test_serve.py
├── commands/test_token.py
├── commands/test_inbox.py
└── adapters/web/
    ├── __init__.py
    ├── conftest.py
    ├── test_auth.py
    ├── test_security.py
    ├── test_routes.py
    ├── test_actions.py
    ├── test_sse.py
    └── test_static.py
```

### Module: adapters.sandbox
- **Location**: `src/tools/waypoint/adapters/sandbox.py`
- **Maps to capability**: Sandbox rule
- **Responsibility**: The one place that knows how to see the sandbox.
- **Exports**:
  - `route(home, launcher, access)` - `Route` with the kind direct, through or none
- **New symbols**: `route`, `Route`, `sandbox_launcher`

### Module: adapters.web
- **Location**: `src/tools/waypoint/adapters/web/app.py`, `src/tools/waypoint/adapters/web/_auth.py`, `src/tools/waypoint/adapters/web/_security.py`, `src/tools/waypoint/adapters/web/_routes.py`, `src/tools/waypoint/adapters/web/_actions.py`, `src/tools/waypoint/adapters/web/_sse.py`, `src/tools/waypoint/adapters/web/placeholder.html`
- **Maps to capability**: Login, Request rules, Decisions API, Serving
- **Responsibility**: The FastAPI adapter. No business logic.
- **Exports**:
  - `create_app(state)` - the app
  - `ACTION_HANDLERS` - the action registry
  - `TokenFile` - read, make and rotate the token
- **New symbols**: `create_app`, `ACTION_HANDLERS`, `TokenFile`, `AppState`, `waypoint_login`, `allowed_hosts`, `serve_host`, `serve_port`

### Module: domain.inbox
- **Location**: `src/tools/waypoint/domain/inbox.py`
- **Maps to capability**: Decisions API
- **Responsibility**: Pure grouping and order of inbox items.
- **Exports**:
  - `group_inbox(items)` - the groups in the order of the rule
  - `InboxItem`, `ProjectRef` - the records
- **New symbols**: `group_inbox`, `InboxItem`, `ProjectRef`

### Module: commands
- **Location**: `src/tools/waypoint/commands/serve/serve.py`, `src/tools/waypoint/commands/token/token.py`, `src/tools/waypoint/commands/inbox/inbox.py`, `src/tools/waypoint/params/serve.py`, `src/tools/waypoint/params/inbox.py`, `src/tools/waypoint/adapters/gitrepo.py`, `src/tools/waypoint/adapters/cli.py`, `src/tools/waypoint/dependencies.py`, `src/tools/waypoint/settings.py`
- **Maps to capability**: Serving, Login, Decisions API
- **Responsibility**: The command classes and their wiring.
- **Exports**:
  - `CommandServe`, `CommandTokenShow`, `CommandTokenRotate`, `CommandInbox`
  - `describe(root)` in `gitrepo.py` - the project record of a folder
- **New symbols**: `CommandServe`, `CommandTokenShow`, `CommandTokenRotate`, `CommandInbox`, `describe`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **adapters.sandbox**: where the process runs
- **domain.inbox**: grouping and order
- **settings**: the four new settings

### Core Layer (Phase 1)
- **adapters.web login and request rules**: Depends on [settings]
- **commands inbox and token**: Depends on [domain.inbox, settings, the decision store of PRD 00286]

### Integration Layer (Phase 2)
- **adapters.web routes, actions, events, files**: Depends on [login and request rules, commands]
- **commands serve and CLI**: Depends on [adapters.sandbox, adapters.web]

## Implementation Phases

### Phase 0: Foundation
**Goal**: The pure parts and the settings.

**Tasks**:
- [ ] Write `adapters/sandbox.py` (no deps) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/test_sandbox.py` passes, with tests named "direct_when_both_writes_get_eperm", "through_when_home_is_writable_and_launcher_runs", "none_without_launcher", "eacces_is_no_proof".
- [ ] Write `domain/inbox.py` and `describe` in `adapters/gitrepo.py` (no deps) - Acceptance: `uv run pytest tests/tools/waypoint/domain/test_inbox.py tests/tools/waypoint/adapters/test_gitrepo.py` passes, with tests named "groups_follow_oldest_decision", "decision_without_project_is_in_group_none", "worktree_names_its_main_repository", "gone_folder_keeps_its_group".
- [ ] Add the four settings (no deps) - Acceptance: `uv run pytest tests/tools/waypoint/test_settings.py` passes, with a test named "allowed_hosts_defaults_to_empty".

**Exit Criteria**: The three test commands above pass.

### Phase 1: Core
**Goal**: Login and request rules work on an app with no data routes.

**Tasks**:
- [ ] Write `_auth.py` with the token file and the cookie, and the commands `token show` and `token rotate` (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/web/test_auth.py tests/tools/waypoint/commands/test_token.py` passes, with tests named "login_survives_new_app_instance", "rotation_ends_each_login", "token_file_is_private", "wrong_token_gets_401", "token_is_in_no_log_record".
- [ ] Write `_security.py` with the host rule, the origin rule and the headers (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/web/test_security.py` passes, with tests named "unknown_host_gets_400", "listed_host_passes", "change_from_other_origin_gets_403", "change_without_origin_headers_needs_cookie", "api_needs_login_on_loopback", "each_response_has_the_headers".
- [ ] Write `CommandInbox` and wire `waypoint inbox` (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/waypoint/commands/test_inbox.py` passes, with tests named "json_has_count_and_groups", "empty_store_says_nothing_needs_you".

**Exit Criteria**: A test client can log in, and a request with a wrong host, origin or cookie is refused.

### Phase 2: Integration
**Goal**: A decision is read and answered over HTTP, and the server starts by its rule.

**Tasks**:
- [ ] Write `_routes.py` and `_actions.py` (depends on: Phase 1) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/web/test_routes.py tests/tools/waypoint/adapters/web/test_actions.py` passes, with tests named "inbox_route_equals_command_json", "reply_reaches_waiting_agent", "old_revision_gets_422_with_envelope", "unknown_action_gets_404", "unknown_decision_gets_404".
- [ ] Write `_sse.py` (depends on: Phase 1) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/web/test_sse.py` passes, with tests named "new_decision_sends_change", "no_client_means_no_store_read".
- [ ] Write the app files, the fallback and `placeholder.html` in `app.py` (depends on: Phase 1) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/web/test_static.py` passes, with tests named "page_path_gets_index", "path_outside_build_gets_fallback", "no_build_gets_placeholder".
- [ ] Write `CommandServe`, wire `waypoint serve`, add the extra `waypoint-web` to `pyproject.toml` and to "all", and set `rest = true` in `manifest.toml` (depends on: the three tasks above) - Acceptance: `uv run pytest tests/tools/waypoint/commands/test_serve.py tests/tools/waypoint/adapters/test_cli_serve.py` passes, with tests named "refuses_outside_sandbox_and_opens_no_port", "starts_without_launcher", "missing_extra_prints_install_hint".
- [ ] Document the server, the login and the settings in `docs/source/tools/waypoint.rst`, and add the `CHANGELOG.md` entry (depends on: the task above) - Acceptance: `rg -n "waypoint serve" docs/source/tools/waypoint.rst CHANGELOG.md` finds both files.

**Exit Criteria**: `uv run pytest -m waypoint`, `uv run mypy src/tools/waypoint` and `uv run ruff check src/tools/waypoint tests/tools/waypoint` pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: log in, read the inbox, reply to a decision → Expected: 200 with the envelope, the store holds the reply, and the event `change` arrives.
- **Edge case**: a request from 127.0.0.1 with the host name of a private network (the case of a proxy on the same machine) → Expected: 400 until the name is in `allowed_hosts`, then the normal answer; 401 without the cookie in both cases.
- **Edge case**: the token is rotated while a device is logged in → Expected: its next request gets 401 with no restart.
- **Error case**: `waypoint serve` in a shell outside the sandbox on a machine with the launcher → Expected: exit 1, the sentence with the launcher command, no port opened.
- **Error case**: a reply for an old revision → Expected: 422, the envelope carries the sentence of the store, the request is unchanged.

## Risks

- **Agents in the same sandbox can read the token file**: accepted in the discovery document; the API gives an agent nothing that it cannot do to the store file already.
- **A proxy that ends TLS on the same machine makes each request a loopback request**: loopback gets no trust; the host list and the cookie decide.
- **The sandbox test gives a wrong answer on another system**: the answer "none" starts the server as on each machine without a sandbox; only a found launcher makes the rule strict.
- **The event poll costs work**: one read of a small table each second, and only while a client is connected.
