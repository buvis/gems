# Decision Audit Log: 00287-waypoint-serve-access-v1

PRD: `00287-waypoint-serve-access-v1.md`
Started: 2026-12-28T17:04:01Z
Completed: 2026-12-28T17:04:01Z
Autonomous: 15  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-28T17:04:01Z

**Decision**: Design approach for the Waypoint server and its access rules

**Choice**: Request rules as ASGI middleware; login as a router dependency and as a gate before routing; token file in adapters/token_file.py without FastAPI; connection limits in a uvicorn protocol subclass; sandbox launcher also looked up through the account database

**Rationale**: Three review dispatches; all cardinal sins and blockers fixed in the design. The fixes of dispatch 3 had no further review, so named tests must prove them. Recorded only: concurrent first token show, Origin against a Host with a default port, Starlette lower bound.

### [autonomous] 2026-12-28T17:04:01Z

**Decision**: The header deadline is armed once per connection and only checks `self.cycle is None`. After one answered request (no login needed, e.g. GET /), a client can send partial headers and keep its place with no time limit, so 100 such connections refuse everyone until a restart. The same holds for a body that stalls after an early answer. Arm the deadline again for each later request (data arriving after `cycle.response_complete`) and add a test for a stalled second request

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-28T17:04:01Z

**Decision**: The proxy instructions say the server refuses all names outside `allowed_hosts` except `127.0.0.1` and `localhost`; `[::1]` is also always allowed

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-28T17:04:01Z

**Decision**: The package `__init__.py` holds only a docstring. The design says it exports `AppState`, `TokenFile`, `api_router` and `create_app` (and that `_auth.py` re-exports `TokenFile`, which it imports only under TYPE_CHECKING), and AGENTS.md asks for an explicit `__all__`. Add the exports, or correct the design before PRD 00288 relies on it

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-28T17:04:01Z

**Decision**: `decision_store` can equal `<state_dir>/serve-token`. Both token commands can then replace the SQLite inbox with a token. Reject overlapping resolved paths before writing and test that the database remains unchanged.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-28T17:04:01Z

**Decision**: `TokenFile.read` checks permissions with `lstat` and then opens the path separately. A replacement between these operations invalidates the check. Open without following links and validate the opened file with `fstat` before reading.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-28T17:04:01Z

**Decision**: The "is this an API path" test (`path == "/api" or path.startswith("/api/")`) is written twice, here and at src/tools/waypoint/adapters/web/_security.py:27. The login gate and the no-store header can drift apart; define one `is_api_path(path)` in `_security.py` and use it in both places

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-28T17:04:01Z

**Decision**: `test_file_of_the_build_gets_its_content_and_type` asserts `answer.is_utf8 or not answer.media_type.startswith("text/")`, an `or` hedge. It works as an implication (the status, body and type asserts still bind); write it as `if answer.media_type.startswith("text/"): assert answer.is_utf8`

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-28T17:04:01Z

**Decision**: `os.X_OK` also succeeds for searchable directories. A directory configured as the launcher produces an unusable start command. Require a regular executable file before returning `through` and test the account-launcher fallback.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-28T17:04:01Z

**Decision**: Two high findings came from one reviewer only: decision_store may name the token file (R4), and the token file is checked and then opened separately (R5)

**Choice**: Fix both in rework, then run review cycle 2

**Rationale**: Both are true in the code and the fixes are small. The preconditions are rare (a decision store named serve-token; write access of another user to the state folder), but this is the access boundary of the server.

### [autonomous] 2026-12-28T17:04:01Z

**Decision**: Findings of one voice with medium or low severity, and findings the design already settled (R9 to R23)

**Choice**: Discarded, each with its reason in the ledger 00287-waypoint-serve-access-v1-ledger.json

**Rationale**: Rule for single-voice findings. R16 and R17 were checked and are not true; R9, R18, R19, R20, R21 and R23 are design decisions.

### [autonomous] 2026-12-28T17:04:01Z

**Decision**: The Gemini reviewer could not run: its pinned model gemini-3.8-flash is no longer offered by copilot

**Choice**: Went on with Alice, Blake and Bob (codex)

**Rationale**: The helper takes another model only when the user names one. Codex keeps a second model family in the review, and this PRD has no user interface.

### [autonomous] 2026-12-28T17:04:01Z

**Decision**: Codex rated one finding high (cycle 2, R1): the default decision store may be a link to the token file, and token show then replaces the inbox

**Choice**: Discarded after a check, so the review converged; no code change

**Rationale**: Reproduced, but it needs a link that only the owner can make by hand in the private state folder. No code or documented step makes it. The case that a setting can cause was fixed in cycle 1.

### [autonomous] 2026-12-28T17:04:01Z

**Decision**: Findings R2 to R17 of cycle 2: one voice each, medium or low severity

**Choice**: Discarded, each with its reason in the ledger 00287-waypoint-serve-access-v1-ledger.json; no tail sweep

**Rationale**: Rule for single-voice findings. R3 and R4 were checked and fail closed; R7 to R11 pass on the old code by design; R14 to R17 are design decisions.

### [autonomous] 2026-12-28T17:04:01Z

**Decision**: The Gemini reviewer could not run in cycle 2 either: copilot no longer offers its pinned model gemini-3.8-flash

**Choice**: Went on with Alice, Blake and Bob (codex)

**Rationale**: Same configuration and same error as cycle 1. Codex keeps a second model family in the review, and this PRD has no user interface.
