---
prd: docs/dev/project-management/prds/wip/00246-bim-primary-note-data-variable-in-zone-v1.md
review: 1
date: 2026-11-30
head_sha: 85c73f0377c4b7ce92d7b8c1813df060839e9536
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: 362fff7d
  carl: 5df7d316
---

# Review: 00246-bim-primary-note-data-variable-in-zone-v1

Diff range: `4abf9d256dc9028d29791fea1aad22d26ad00411..85c73f0377c4b7ce92d7b8c1813df060839e9536`

codex_rung_guard: not fired

## Review Summary

Reviewed: 1 completed task
PRDs checked: 00246-bim-primary-note-data-variable-in-zone-v1.md
Scope: full review (cycle 1), `review-stage --since work_start_sha` (cycle id `00246-c1-20261130`). Pack: ok. Stage errors: none. Consensus engine: legacy. Tautology check: 6 test functions in 1 file, no `[MECH]` hit. Fail-first replay: 12 touched tests ran at base `4abf9d256dc9`, 12 failed, 0 passed, 0 files not collectable, so no replay `[MECH]` line. No carry-forward (cycle 1, no earlier checks file). No settled-decisions ledger (cycle 1). Consolidation: `consolidate_findings.py` (script, not model-side). The gate was reused (`last-verification.json` at `a894c7c`; HEAD `85c73f0` adds only autopilot state files), so no suite process ran inside `review-stage` except the replay.

Mechanical facts: `_zoned_variables` 5 lines (line 303); `_zoned_data` 8 lines (line 293); the six new tests 13, 16, 17, 15, 19 and 19 lines (lines 29, 44, 62, 81, 98, 119).

Coordinator checks at HEAD `85c73f03` (all with the scratch `CARGO_HOME`, `BUVIS_SKIP_FRONTEND=1` and `BUVIS_DEV_MODE=1`):
- `uv run mypy src/lib/ src/tools/`: `Success: no issues found in 596 source files`.
- `uv run ruff check src/ tests/`: `All checks passed!`.
- `uv run ruff format --check src/ tests/`: `1203 files already formatted`.
- `_zoned_data` (line 293) copies `metadata` and `reference` through `_show_in_zone` (always a new dict or list) and copies `sections` with `list(...)`, so an expression that changes the copy never reaches the stored note.
- `_zoned_variables` is the only edit in production code. The `field: data` path (`_project`, line 239) still calls `_show_in_zone`, which returns a `ZettelData` unchanged, so that column stays raw.

Row checks: all four rows are true as stated. R1 restates a settled design choice: the design doc (line 9) moves the tests to a new file because `test_query.py` is 774 lines against the 800-line limit. R2's extra tests (expand filter, lookup match, mutation) are the ones the design's test strategy (lines 55 and 57) asks for. R3: when `rows[0]["day"] == day` holds, line 41 is the same check as line 40. R4: `_compute_lookup_context` (line 366) zones the primary variables once per primary note; other mutable flattened variables were already shared the same way before this diff. Each row is low severity with one voice; none changes behaviour or the PRD's acceptance criteria.

Verification-check queue: nothing queued this cycle, so no checks file (Bob's VERIFY bucket is empty; Eve did not run).

### Agent Status
- Alice: ✅ Available (legacy consensus engine, `autopilot:alice`, high effort)
- Blake: ✅ Available (`autopilot:blake`, high effort)
- Bob: ✅ Available through the Claude fallback. `codex-run.sh` exited 3 with `refusing nested dispatch (already inside a CLI agent)`: this session runs under a CLI controller (`CODEX_SESSION_ID` is set), so the wrapper's nested-dispatch guard refuses. Per SKILL.md step 5 (exit 3) and the operator's instruction, a separate Claude subagent (`autopilot:worker-opus`, model opus, high effort) ran Bob's exact inlined prompt. The only edits replaced the sandbox and cat/sed reading instructions with the Read tool (`docs/dev/tmp/bob-fallback-prompt-00246-c1-20261130.md`, built by `docs/dev/tmp/build_bob_prompt_00246.py`). No codex thread id this cycle.
- Carl: ⚠️ Unavailable: `gemini-run.sh` exited 3 with the same nested-dispatch guard refusal. No backend or model was selected. Exit 3 is a dispatch-guard refusal, not exit 4, so Carl is not latched as permanently unavailable for the batch. A retry would hit the same guard, so none was sent. The `ui` lens is recorded as failed.
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented.

Dispatch rows: both CLI rows (`362fff7d` bob, `5df7d316` carl) were ended with `--outcome error --detail "exit 3"`.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | ⚪ | The new tests are in a new file, not in `TestQueryConfiguredZone` in `tests/tools/bim/test_query.py` as the spec's Structural Decomposition says. The new file imports its helpers from `test_query.py`. The spec says "new tests in TestQueryConfiguredZone", so this is a layout deviation only. Behavior is covered. All 12 tests pass when I run that file. | tests/tools/bim/test_query_primary_data_zone.py:1 | general | BLAKE |
| R2 | [1/3] | ⚪ | The new tests go beyond what the spec asks for. They also cover the expand filter, the lookup match, and a test that expressions never mutate the stored note. This is extra coverage, not extra behavior. The only production change is the `_zoned_variables` branch. | tests/tools/bim/test_query_primary_data_zone.py:94 | general | BLAKE |
| R3 | [1/3] | ⚪ | Redundant assert: once `rows[0]["day"] == day` holds, `rows[1]["day"] != rows[0]["day"]` repeats `rows[1]["day"] != day` and adds nothing | tests/tools/bim/test_query_primary_data_zone.py:41 | 1 | BOB |
| R4 | [1/3] | ⚪ | `_compute_lookup_context` builds `zoned_primary` once per primary note and reuses it for every candidate, so one zoned `data` copy is shared across all `match` evaluations. A match expression that changes `data` (for example `data.metadata.update(...)`) leaks into the next candidate's evaluation. It no longer reaches the stored note, so this is strictly better than before. | src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py:366 | 1 | BOB |

## Alice

No issues. All consensus rubric rules pass.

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

Two low findings (R1, R2). He found the `_zoned_variables` branch (`query_zettels_use_case.py:303`), the runtime `ZettelData` import, `_zoned_data`'s copies, the raw `field: data` column, all four evaluation paths (filter, expand filter, column expression, lookup match), the docs sentence and the CHANGELOG line under `### Fixed`. He ran the new test file (12 passed) and relied on the gate line for the full suite.

B1: pass
B2: pass
B3: pass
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

Claude fallback (see Agent Status). Two low findings (R3, R4). FIX: the redundant assert (R3). VERIFY: none. KNOWN: the zoned primary `data` copy shared across lookup candidates (R4), out of scope because the stored note stays untouched.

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

## Carl

Not run: `gemini-run.sh` exit 3 (nested-dispatch guard, `CODEX_SESSION_ID` set). No backend or model was selected.

Verdict: 4 findings
Tests: 9993 passed, 0 failed, 17 skipped (reused from last-verification.json at a894c7c)
