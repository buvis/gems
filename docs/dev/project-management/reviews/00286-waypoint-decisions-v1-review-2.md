---
prd: docs/dev/project-management/prds/wip/00286-waypoint-decisions-v1.md
review: 2
date: 2026-12-28
head_sha: 0505bc0a0178e6dc75c3f7ff9cb9ce63d51dcdda
codex_thread_id: 01a2bc59-4b97-74a2-83bb-9c71725ff22b
reviewers: alice, blake, bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: eb4f9f81
  carl: 2053e2e6
---

# Review: 00286-waypoint-decisions-v1

Diff range: `174bc7b884d20748ecac7fd69e425e86d01db8b2..0505bc0a0178e6dc75c3f7ff9cb9ce63d51dcdda`

codex_rung_guard: not fired

pack: ok. Incremental review of the rework of cycle 1 (tasks 10, 11 and 12). Blake audited the whole tool against the PRD, as in each cycle.

Carl: failed, one-off runtime failure. The copilot backend answered `Model "gemini-3.8-flash" is not available.` twice (first run and the one retry, exit 1, 0 credits), as in cycle 1. No batch latch was set, and no other model was substituted.

Prior findings: R2, R3 and R6 of cycle 1 are fixed, and no reviewer raised them again. The queued Sphinx check (R20 of cycle 1) exited 0.

Mechanical checks: 68 test functions in 2 files have no tautological shape. The fail-first replay reported that `test_ignores_an_inherited_store_in_any_letter_case` passes at the base. This is a false positive: the fix is in `conftest.py`, and the replay overlays that file too. On a scratch copy of HEAD with only the old `conftest.py` put back, both cases fail; with the new one, both pass. This is also the check that the VERIFY item of Bob asks for. It was not queued, because it names no single command.

Checks run at HEAD by the coordinator: `ruff check` and `ruff format --check` on both folders, `mypy src/tools/waypoint` and `tools/lib/check_tool_wiring.py` are clean.

## Alice

Backend: `autopilot:alice` subagent (legacy engine). No issues found.

R1: pass
R2: pass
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

Blind lens, PRD only. Three Low: R3, R4, R5. B1 and B3 fail on these differences from the PRD text.

B1: fail
B2: pass
B3: fail
B4: pass
B5: pass
B6: pass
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

Backend: codex, inlined prompt, thread of cycle 1 resumed. Doubt lens plus de-slop.

FIX:
- The new symlink test asserts POSIX mode bits on every platform (R1).

VERIFY:
- `TestIsolation` must fail with the original `conftest.py` (R2). Checked, see "Mechanical checks" above.

KNOWN:
- (none)

R1: pass
R2: pass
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
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Found By |
|-----|-----------|----------|-------|------|----------|
| R1 | [1/3] | 🟡 | The new symlink test unconditionally asserts POSIX mode `0600`. Windows cannot represent those permission bits. Guard the mode assertion with `os.name == "posix"` and retain the target and data checks wherever symlinks are supported. | tests/tools/waypoint/adapters/test_cli_decision.py:494 | BOB |
| R2 | [1/3] | 🟡 | Both isolation cases passed the mechanical replay. The test overlay may include the corrected `conftest.py`. Replay `TestIsolation` with only the new `test_settings.py` overlaid on `174bc7b884d2`, retaining the original `conftest.py`. Both cases must fail there and pass at HEAD. | tests/tools/waypoint/test_settings.py:46 | BOB, mech-check |
| R3 | [1/3] | ⚪ | A text that is exactly `--help` or `--update` is not stored as the reference stores it: `ask "Flags" "--help"` printed Click help and exited 0 with no JSON and no request (run), and by code `--update` starts the package self-update instead (not run). The docs name this, but the PRD allows only the argument-count difference | src/tools/waypoint/adapters/cli.py:17 | BLAKE |
| R4 | [1/3] | ⚪ | `pending` fails with `no such table: requests` instead of printing `[]` when it runs while the first `ask` has made the file but not yet the table (10 of 900 concurrent reads on new stores); the reference has the same window | src/tools/waypoint/adapters/store.py:104 | BLAKE |
| R5 | [1/3] | ⚪ | `WaypointSettings.decision_store` is `None` by default, not `<state_dir>/decisions.sqlite` as the PRD states; the default is in an extra property `decision_store_path`, so a later consumer that reads `decision_store` gets `None` | src/tools/waypoint/settings.py:30 | BLAKE |

Verdict: 5 findings
Tests: 12692 passed, 0 failed, 17 skipped (reused from last-verification.json at 710b5df)
