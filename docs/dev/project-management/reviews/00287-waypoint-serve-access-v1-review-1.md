---
prd: docs/dev/project-management/prds/wip/00287-waypoint-serve-access-v1.md
review: 1
date: 2026-12-28
head_sha: 05885069493bd1b87b52486c9cc3401030821a49
codex_thread_id: 01a2bd74-0ac6-7a10-901d-291e0e9f400b
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: 64c66fa2
  carl: 5f91b129
---

# Review: 00287-waypoint-serve-access-v1

Diff range: `f3949ad2241ce572035a55c6ece1144587aaa834..05885069493bd1b87b52486c9cc3401030821a49`

codex_rung_guard: not fired

## Review Summary

Reviewed: 10 completed tasks, full review (cycle 1).

- Alice: native Claude subagent, sonnet, high effort. Consensus lens.
- Blake: native Claude subagent, sonnet, high effort. Blind lens, saw the PRD only.
- Bob: codex CLI, doubt and de-slop lens. His prompt held the context and the product diff as text, because his sandbox cannot read files. The diff he got left out `docs/dev/project-management`; the design document was in his context.
- Carl: unavailable. The copilot runner exited with code 1: `Model "gemini-3.8-flash" is not available.` The helper allows another model only when the user names one, so there was no second run. This PRD has no interface beyond a placeholder page.
- Eve: not on the roster (doubt reviewer is codex, and no task was implemented by codex).

The script `consolidate_findings.py` made the table. Then five groups of rows that name the same defect in the same place were joined by hand: the exports, the API path test, the `or` hedge, the launcher folder and the two first `token show` calls.

Checks run by the coordinator on the claims below:

- R1: probe on a loopback port with limits of 1 second. After 8 seconds, a connection with half of a second request was still open. So was a connection that sent one more byte of a body after an early 401 answer. No reviewer named the second form. An idle connection was closed by the keep-alive timeout.
- R16: the four web test modules ran 564 tests with no skip. `httpx2` is in the dependency group `test`, which CI installs with `--group test`. Without that group pytest itself is missing, so the command fails and does not skip.
- R17: a wheel built from an export of this commit holds `waypoint/adapters/web/placeholder.html`.
- R11: CI runs tests on Linux and macOS only. Windows builds a wheel and runs no test.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Found By |
|-----|-----------|----------|-------|------|----------|
| R1 | [3/3] | 🟡 | The header deadline is armed once per connection and only checks `self.cycle is None`. After one answered request (no login needed, e.g. GET /), a client can send partial headers and keep its place with no time limit, so 100 such connections refuse everyone until a restart. The same holds for a body that stalls after an early answer. Arm the deadline again for each later request (data arriving after `cycle.response_complete`) and add a test for a stalled second request | src/tools/waypoint/adapters/web/_protocol.py:22 | ALICE, BLAKE, BOB |
| R2 | [3/3] | ⚪ | The proxy instructions say the server refuses all names outside `allowed_hosts` except `127.0.0.1` and `localhost`; `[::1]` is also always allowed | docs/source/tools/waypoint.rst:261 | ALICE, BLAKE, BOB |
| R3 | [3/3] | 🟡 | The package `__init__.py` holds only a docstring. The design says it exports `AppState`, `TokenFile`, `api_router` and `create_app` (and that `_auth.py` re-exports `TokenFile`, which it imports only under TYPE_CHECKING), and AGENTS.md asks for an explicit `__all__`. Add the exports, or correct the design before PRD 00288 relies on it | src/tools/waypoint/adapters/web/__init__.py:1 | ALICE, BLAKE, BOB |
| R4 | [1/3] | 🟠 | `decision_store` can equal `<state_dir>/serve-token`. Both token commands can then replace the SQLite inbox with a token. Reject overlapping resolved paths before writing and test that the database remains unchanged. | src/tools/waypoint/dependencies.py:40 | BOB |
| R5 | [1/3] | 🟠 | `TokenFile.read` checks permissions with `lstat` and then opens the path separately. A replacement between these operations invalidates the check. Open without following links and validate the opened file with `fstat` before reading. | src/tools/waypoint/adapters/token_file.py:41 | BOB |
| R6 | [2/3] | 🟡 | The "is this an API path" test (`path == "/api" or path.startswith("/api/")`) is written twice, here and at src/tools/waypoint/adapters/web/_security.py:27. The login gate and the no-store header can drift apart; define one `is_api_path(path)` in `_security.py` and use it in both places | src/tools/waypoint/adapters/web/_auth.py:84 | ALICE, BOB |
| R7 | [2/3] | 🟡 | `test_file_of_the_build_gets_its_content_and_type` asserts `answer.is_utf8 or not answer.media_type.startswith("text/")`, an `or` hedge. It works as an implication (the status, body and type asserts still bind); write it as `if answer.media_type.startswith("text/"): assert answer.is_utf8` | tests/tools/waypoint/adapters/web/test_static.py:150 | ALICE, BOB, mech-check |
| R8 | [2/3] | 🟡 | `os.X_OK` also succeeds for searchable directories. A directory configured as the launcher produces an unusable start command. Require a regular executable file before returning `through` and test the account-launcher fallback. | src/tools/waypoint/adapters/sandbox.py:51 | BLAKE, BOB |
| R9 | [2/3] | ⚪ | Check-then-act race in `ensure`: concurrent `token show` runs on a missing file each write their own token, so all but one print a token that is already dead (200 of 200 forced-concurrency runs) | src/tools/waypoint/adapters/token_file.py:54 | BLAKE, BOB |
| R10 | [1/3] | 🟡 | Rotation unlinks valid 0400 and 0700 tokens before attempting the atomic write. A failed replacement loses the previous token. Preserve the existing regular file until the private replacement succeeds and extend the failed-write test to both modes. | src/tools/waypoint/adapters/token_file.py:61 | BOB |
| R11 | [1/3] | 🟡 | The sandbox test module imports Unix-only `pwd` unconditionally. Guard that import and mark Unix-specific tests so Windows can collect the portable tests. | tests/tools/waypoint/adapters/test_sandbox.py:7 | BOB |
| R12 | [1/3] | 🟡 | The unreadable-token test accepts either 401 or 500 despite the specified 500 for an unexpected filesystem error. Assert 500 and the exact internal-error body. | tests/tools/waypoint/adapters/web/test_auth.py:318 | BOB |
| R13 | [1/3] | 🟡 | The cache test accepts an absent `Cache-Control` header, so removing the HTML revalidation rule passes. Require an explicit `no-cache` or `no-store` directive. | tests/tools/waypoint/adapters/web/test_static.py:64 | BOB |
| R14 | [1/3] | 🟡 | The mechanical replay reports that `test_manifest_describes_the_tool` passes against the previous revision. Keep unchanged metadata checks separate from the new REST and extra assertions. | tests/tools/waypoint/adapters/test_cli_decision.py:146 | BOB, mech-check |
| R15 | [1/3] | 🟡 | The mechanical replay reports two passing pre-change cases of `test_refuses_a_change_after_creation`. Separate the existing path cases from the new settings regression cases. | tests/tools/waypoint/test_settings.py:268 | BOB, mech-check |
| R16 | [1/3] | 🟡 | The web tests use `pytest.importorskip("httpx2")`, while the extra declares FastAPI and uvicorn. Run `uv run --extra waypoint-web pytest -m waypoint tests/tools/waypoint/adapters/web -rs` in a clean environment and check that all four modules execute without dependency skips. | tests/tools/waypoint/adapters/web/test_auth.py:15 | BOB |
| R17 | [1/3] | 🟡 | The diff contains the placeholder but no wheel-content evidence. Build the wheel and verify that its archive contains `waypoint/adapters/web/placeholder.html`. | src/tools/waypoint/adapters/web/placeholder.html:1 | BOB |
| R18 | [1/3] | ⚪ | Behaviour beyond the spec: connection cap, 10 s header deadline, forced h11 protocol built on uvicorn internals, and a 4096-byte / 10 s limit on the login body | src/tools/waypoint/adapters/web/_protocol.py:16 | BLAKE |
| R19 | [1/3] | ⚪ | `token show` should make a token only when it is missing. It also replaces an existing one whose file has any group or other permission bit, is a symlink, or fails the pattern. This ends every login without a warning, and a symlink at the path is deleted (mode 0644 and symlink cases reproduced) | src/tools/waypoint/adapters/token_file.py:54 | BLAKE |
| R20 | [1/3] | ⚪ | The spec takes the launcher from the setting `sandbox_launcher`. The wiring also falls back to the account's `~/bin/run-agent` when the configured one gives "none". This is stricter than the spec (fails closed, and the docs describe it) | src/tools/waypoint/dependencies.py:37 | BLAKE |
| R21 | [1/3] | ⚪ | An unreadable token file gives 500 instead of 401, also for a request with no cookie, because the file is read before the cookie is checked for presence | src/tools/waypoint/adapters/web/_auth.py:65 | BLAKE |
| R22 | [1/3] | ⚪ | Structure differs from the spec: `TokenFile` is in `adapters/token_file.py`. The listed `tests/tools/waypoint/adapters/web/__init__.py` is absent | src/tools/waypoint/adapters/token_file.py:20 | BLAKE |
| R23 | [1/3] | ⚪ | Older Starlette versions permitted by the FastAPI dependency range may handle bracketed IPv6 hosts differently. The design explicitly accepts the locked-version behavior and defers dependency narrowing. | pyproject.toml:41 | BOB |

## Alice

Five findings: R1, R2, R3, R6, R7. She measured R1 with limits of 3 connections and 1 second: a new client was still refused after 12 seconds.

R1: pass
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

## Blake

Nine findings, no critical or high one: R1, R2, R3 (the export), R8, R9, R18, R19, R20, R21, R22. He ran the waypoint tests with scratch state (2143 passed, 5 skipped) and held 100 stalled connections for 30 seconds (R1). His failed rule B6 (nothing beyond the PRD) is R18.

B1: pass
B2: pass
B3: pass
B4: pass
B5: pass
B6: fail
B7: pass
B8: pass
B9: pass
B10: pass
B11: pass
B12: pass
B13: pass
B14: pass
B15: pass
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

Nineteen lines in three buckets. FIX: R4, R5, R10, R3 (two lines), R8, R6, R11, R12, R13, R7, R14, R15, R2. VERIFY: R1, R16, R17. KNOWN: R9, R23.

The three VERIFY lines are not in the check queue: R1 becomes a fix with a test, and the coordinator ran the checks of R16 and R17 in this cycle (results above).

R1: fail
R2: fail
R3: pass
R4: fail
R6: pass
R7: fail
R8: pass
R9: fail
R10: fail
R11: pass
R12: pass
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Dispositions

- Fix in this cycle: R1, R2, R3, R4, R5, R6, R7, R8.
- Discard, one voice of medium or low severity: R10 to R23 except as noted here. R16 and R17 are disproved by the checks above. R11 has no effect in CI. R14 and R15 are earlier tests that this change regrouped or extended, so they pass on the old code by design.
- Discard, settled in the design: R9 (design, dispatch 2: the later token is valid and a second `show` prints it). R18, R19, R20, R21 and R23 are design decisions too.

Verdict: 23 findings
Tests: 13964 passed, 0 failed, 22 skipped (reused from last-verification.json at 3d12d9b)
