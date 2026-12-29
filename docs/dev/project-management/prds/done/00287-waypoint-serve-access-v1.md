---
default_model: opus
model_tier_rationale: a security boundary (sandbox rule, login, host and origin rules) and an invented contract that PRDs 00288 and 00289 consume
eligibility: test -e docs/dev/project-management/prds/done/00286-waypoint-decisions-v1.md
---

# Waypoint 2 of 11: server and its access rules

Source: docs/dev/project-management/intake/processed/00286-waypoint-plans-and-decisions/discovery.md
(requirements S2 to S9 and S11). Builds on PRD 00286. This PRD serves no data yet: the decisions
come with PRD 00288, and the web app starts with PRD 00289.

## Overview

### Problem Statement

The person cannot answer the questions of agents away from the computer. A phone needs a server
on the person's machine, and that server must hold when a request comes through a private
network proxy. The two existing gems servers each have a fault here: `bim serve` refuses each
host name that is not loopback, and `postup serve` serves reads without a login on another bind
address. This PRD builds the server with its access rules and nothing else, so that each rule is
reviewed before a data route exists.

### Target Users

- PRD 00288, which adds the decision routes to this server, and PRD 00289, whose login page uses the login routes.
- The person, who starts the server and copies the token to a phone once.

### Success Metrics

- `uv run --extra waypoint-web pytest -m waypoint tests/tools/waypoint/adapters/web` passes. Each test command of the server names the extra, so that no web test passes by a skip in an environment without FastAPI.
- Without a login, each route below `/api` except the login answers 401, also from 127.0.0.1 (test "api_needs_login_on_loopback").
- On a machine with a launcher, the server refuses to start outside the sandbox and opens no port (test "refuses_outside_sandbox_and_opens_no_port").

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
- **Behavior**: `show` makes the token when it is missing (`secrets.token_urlsafe(24)`). `rotate` writes a new one with `atomic_write_text`, and the file has mode 0600 after each write. The server reads the file again when its change time differs, so a rotation needs no restart. The token never appears in a URL, a log line or an error text.

#### Feature: Login cookie
- **Description**: A device logs in once, and the login survives a restart.
- **Inputs**: `POST /api/login` with the JSON body `{"token": "<token>"}`; `POST /api/logout`.
- **Outputs**: 204 with the cookie `waypoint_login`, or 401 with `{"error": "login"}`. Logout: 204 and the cookie removed.
- **Behavior**: The token is compared in constant time (the standard library's hmac.compare_digest). The cookie value is `<nonce>.<mac>`, where the mac is HMAC-SHA256 of the nonce with the token as key, so the server keeps no login state and a rotation ends each login. Attributes: HttpOnly, `SameSite=Strict`, `Path=/`, `Max-Age` of 400 days, and Secure when the request came over HTTPS (uvicorn's proxy headers, trusted from 127.0.0.1 only).

#### Feature: Each API request needs the login
- **Description**: No data without the cookie, on each bind address.
- **Inputs**: A request below `/api`.
- **Outputs**: 401 with `{"error": "login"}` when the cookie is missing or wrong.
- **Behavior**: The only route below `/api` without the cookie is `POST /api/login`. Loopback is not trusted. The rule is one dependency of the whole `/api` router, so that a route added by a later PRD cannot be without it. `GET /api/session` answers 200 `{"ok": true}` with a login, for the app's start. The files of the web app hold no data and need no login.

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
- **Behavior**: The path is confined to the build folder. A path that leaves it gets the fallback, never a file. An unknown path below `/api` gets 404 as JSON, never the app.

## Structural Decomposition

### Repository Structure

```
pyproject.toml                                   # extra waypoint-web, and in "all"
uv.lock
CHANGELOG.md
docs/source/tools/waypoint.rst
src/tools/waypoint/
├── manifest.toml                                # rest = true
├── settings.py                                  # serve_host, serve_port, allowed_hosts, sandbox_launcher
├── dependencies.py
├── adapters/
│   ├── cli.py                                   # serve, token
│   ├── sandbox.py                               # Maps to: Sandbox rule
│   └── web/
│       ├── __init__.py
│       ├── app.py                               # Maps to: Serving
│       ├── _auth.py                             # Maps to: Login
│       ├── _security.py                         # Maps to: Request rules
│       └── placeholder.html
├── params/serve.py
└── commands/
    ├── serve/__init__.py
    ├── serve/serve.py
    ├── token/__init__.py
    └── token/token.py
tests/tools/waypoint/
├── test_settings.py
├── adapters/test_sandbox.py
├── adapters/test_cli_serve.py
├── commands/test_serve.py
├── commands/test_token.py
└── adapters/web/
    ├── __init__.py
    ├── conftest.py
    ├── test_auth.py
    ├── test_security.py
    └── test_static.py
```

### Module: adapters.sandbox
- **Location**: `src/tools/waypoint/adapters/sandbox.py`
- **Maps to capability**: Sandbox rule
- **Responsibility**: The one place that knows how to see the sandbox.
- **Exports**:
  - `route(home, launcher, access)` - a `Route` with its kind (direct, through or none) and the launcher's path (or null)
- **New symbols**: `route`, `Route`, `sandbox_launcher`

### Module: adapters.web
- **Location**: `src/tools/waypoint/adapters/web/__init__.py`, `src/tools/waypoint/adapters/web/app.py`, `src/tools/waypoint/adapters/web/_auth.py`, `src/tools/waypoint/adapters/web/_security.py`, `src/tools/waypoint/adapters/web/placeholder.html`
- **Maps to capability**: Login, Request rules, Serving
- **Responsibility**: The FastAPI adapter. No business logic.
- **Exports**:
  - `create_app(state)` - the app; `state` is an `AppState` with the settings and the token file
  - `api_router` in `app.py` - the router below `/api` with the login rule; later PRDs add their routes to it
  - `TokenFile` - read, make and rotate the token
- **New symbols**: `create_app`, `api_router`, `TokenFile`, `AppState`, `waypoint_login`, `allowed_hosts`, `serve_host`, `serve_port`

### Module: commands
- **Location**: `src/tools/waypoint/commands/serve/__init__.py`, `src/tools/waypoint/commands/serve/serve.py`, `src/tools/waypoint/commands/token/__init__.py`, `src/tools/waypoint/commands/token/token.py`, `src/tools/waypoint/params/serve.py`, `src/tools/waypoint/adapters/cli.py`, `src/tools/waypoint/dependencies.py`, `src/tools/waypoint/settings.py`, `src/tools/waypoint/manifest.toml`, `pyproject.toml`, `uv.lock`
- **Maps to capability**: Serving, Login
- **Responsibility**: The command classes and their wiring.
- **Exports**:
  - `CommandServe`, `CommandTokenShow`, `CommandTokenRotate`
- **New symbols**: `CommandServe`, `CommandTokenShow`, `CommandTokenRotate`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **adapters.sandbox**: where the process runs
- **settings**: the four new settings
- **the extra**: FastAPI and uvicorn in the environment

### Core Layer (Phase 1)
- **adapters.web login and request rules**: Depends on [settings, the extra]

### Integration Layer (Phase 2)
- **adapters.web app files**: Depends on [login and request rules]
- **commands serve and CLI**: Depends on [adapters.sandbox, adapters.web]

## Implementation Phases

### Phase 0: Foundation
**Goal**: The sandbox test and the settings.

**Tasks**:
- [ ] Write `adapters/sandbox.py` (no deps) - Acceptance: `uv run pytest tests/tools/waypoint/adapters/test_sandbox.py` passes, with tests named "direct_when_both_writes_get_eperm", "through_when_home_is_writable_and_launcher_runs", "none_without_launcher", "eacces_is_no_proof".
- [ ] Add the four settings (no deps) - Acceptance: `uv run pytest tests/tools/waypoint/test_settings.py` passes, with tests named "allowed_hosts_defaults_to_empty", "serve_host_defaults_to_loopback".
- [ ] Add the extra `waypoint-web` with `fastapi>=0.115,<1` and `uvicorn[standard]>=0.34,<1` (the two packages of the extra `postup-web` that this server uses) to `pyproject.toml` and to the extra "all", and refresh `uv.lock` with `uv lock` (no deps) - Acceptance: `uv lock --check` exits 0, and `uv run --extra waypoint-web python -c "import fastapi, uvicorn"` exits 0.

**Exit Criteria**: The three commands above pass.

### Phase 1: Core
**Goal**: Login and request rules work on an app with no data routes.

**Tasks**:
- [ ] Write `app.py` with `create_app` and the `/api` router, `_auth.py` with the token file and the cookie, and the commands `token show` and `token rotate` (depends on: Phase 0) - Acceptance: `uv run --extra waypoint-web pytest tests/tools/waypoint/adapters/web/test_auth.py tests/tools/waypoint/commands/test_token.py` passes, with tests named "login_survives_new_app_instance", "rotation_ends_each_login", "token_file_is_private", "wrong_token_gets_401", "token_is_in_no_log_record", "session_route_needs_login", "logout_removes_the_cookie", "route_added_to_api_router_needs_login".
- [ ] Write `_security.py` with the host rule, the origin rule and the headers (depends on: the task above) - Acceptance: `uv run --extra waypoint-web pytest tests/tools/waypoint/adapters/web/test_security.py` passes, with tests named "unknown_host_gets_400", "listed_host_passes", "change_from_other_origin_gets_403", "change_without_origin_headers_needs_cookie", "api_needs_login_on_loopback", "each_response_has_the_headers", "documentation_routes_are_off".

**Exit Criteria**: A test client can log in, and a request with a wrong host, origin or cookie is refused.

### Phase 2: Integration
**Goal**: The server starts by its rule and gives the app's files.

**Tasks**:
- [ ] Write the app files, the fallback and `placeholder.html` in `app.py` (depends on: Phase 1) - Acceptance: `uv run --extra waypoint-web pytest tests/tools/waypoint/adapters/web/test_static.py` passes, with tests named "page_path_gets_index", "path_outside_build_gets_fallback", "no_build_gets_placeholder", "unknown_api_path_gets_404_json".
- [ ] Write `CommandServe`, wire `waypoint serve` and `waypoint token` in `adapters/cli.py`, and set `rest = true` in `manifest.toml` (depends on: the task above) - Acceptance: `uv run --extra waypoint-web pytest tests/tools/waypoint/commands/test_serve.py tests/tools/waypoint/adapters/test_cli_serve.py` passes, with tests named "refuses_outside_sandbox_and_opens_no_port", "starts_without_launcher", "starts_in_the_sandbox", "missing_extra_prints_install_hint", "token_show_prints_the_token", "token_rotate_prints_a_new_token".
- [ ] Document the server, the login and the settings in `docs/source/tools/waypoint.rst`, and add the `CHANGELOG.md` entry (depends on: the task above) - Acceptance: `rg -n "waypoint serve" docs/source/tools/waypoint.rst CHANGELOG.md` finds both files.

**Exit Criteria**: `uv run --extra waypoint-web pytest -m waypoint`, `uv run mypy src/tools/waypoint`, `uv run ruff check src/tools/waypoint tests/tools/waypoint` and `uv run ruff format --check src/tools/waypoint tests/tools/waypoint` pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: `waypoint token show`, log in with the token, ask `GET /api/session` → Expected: 204 with the cookie, then 200.
- **Edge case**: a request from 127.0.0.1 with the host name of a private network (the case of a proxy on the same machine) → Expected: 400 until the name is in `allowed_hosts`, then the normal answer; 401 without the cookie in both cases.
- **Edge case**: the token is rotated while a device is logged in → Expected: its next request gets 401 with no restart.
- **Error case**: `waypoint serve` in a shell outside the sandbox on a machine with the launcher → Expected: exit 1, the sentence with the launcher command, no port opened.
- **Error case**: a POST with the cookie and an `Origin` of another site → Expected: 403, and nothing changes.

## Risks

- **Agents in the same sandbox can read the token file**: accepted in the discovery document; the API gives an agent nothing that it cannot do to the store file already.
- **A proxy that ends TLS on the same machine makes each request a loopback request**: loopback gets no trust; the host list and the cookie decide.
- **The sandbox test gives a wrong answer on another system**: the answer "none" starts the server as on each machine without a sandbox; only a found launcher makes the rule strict.
- **A later PRD adds a route without the login**: the rule is on the router, and a test adds a route to it and expects 401.
