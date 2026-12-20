---
prd: docs/dev/project-management/prds/wip/00245-bim-lookup-note-data-dates-in-zone-v1.md
review: 1
date: 2026-11-30
head_sha: 3a1df2187bc40901a5d4a6071066906167532a5a
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: 482f2e58
  carl: 76a9582e
---

# Review: 00245-bim-lookup-note-data-dates-in-zone-v1

Diff range: `609c43d52ab66cc31ae261d3c80d52c0ba96d6f0..3a1df2187bc40901a5d4a6071066906167532a5a`

codex_rung_guard: not fired

## Review Summary

Reviewed: 1 completed task
PRDs checked: 00245-bim-lookup-note-data-dates-in-zone-v1.md
Scope: full review (cycle 1), `review-stage --since work_start_sha` (cycle id `00245-c1-20261130`). Pack: ok. Stage errors: none. Consensus engine: legacy. Tautology check: 27 test functions in 1 file, no `[MECH]` hit. Fail-first replay: 4 touched tests ran at base `609c43d52ab6`, 4 failed, 0 passed, 0 files not collectable, so no replay `[MECH]` line. No carry-forward (cycle 1, no earlier checks file). No settled-decisions ledger (cycle 1). Consolidation: `consolidate_findings.py` (script, not model-side). The first `review-stage` call exited 128 because the coordinator passed an unquoted `GIT_CONFIG_PARAMETERS` value; the rerun without it (that setting belongs to test processes only) staged cleanly. The gate was reused, so no test process ran inside `review-stage` except the replay, whose 4 tests make no git commits.

Mechanical facts: `_ZonedZettel.data` 2 lines (line 279); `_ZonedZettel.get_data` 2 lines (line 282); `_zoned_data` 8 lines (line 293); the three new tests 18, 17 and 12 lines (lines 577, 596, 614). `tests/tools/bim/test_query.py` is 774 lines.

Coordinator checks at HEAD `3a1df218` (all with the scratch `CARGO_HOME`, `BUVIS_SKIP_FRONTEND=1` and `BUVIS_DEV_MODE=1`):
- `uv run mypy src/lib/ src/tools/`: `Success: no issues found in 596 source files`.
- `uv run ruff check src/ tests/`: `All checks passed!`.
- `uv run ruff format --check src/ tests/`: `1202 files already formatted`.
- `ZettelData` has four fields (`metadata`, `reference`, `sections`, `file_path`), no `__post_init__` and no `init=False` field, so `dataclasses.replace` copies all of them. `_show_in_zone` always builds a new dict or list, so the copy never shares `metadata` or `reference` with the stored note.
- `to_naive_timezone` returns an aware datetime (`.astimezone(zone)`), so `==` on aware datetimes compares instants (R3 is true).
- The design doc says `_ZonedZettel.__getattr__` at line 11 and "The lambda/branch pair" at line 69. Its own review log (line 91) records that dispatch 2 adopted the property and method (R4 is true).

Row checks: all four rows are true as stated. Each is low severity with one voice; none changes behaviour or the PRD's acceptance criteria.

Verification-check queue: nothing queued this cycle, so no checks file (Bob's VERIFY bucket is empty; Eve did not run).

### Agent Status
- Alice: ✅ Available (legacy consensus engine, `autopilot:alice`, high effort)
- Blake: ✅ Available (`autopilot:blake`, high effort)
- Bob: ✅ Available through the Claude fallback. `codex-run.sh` exited 3 with `refusing nested dispatch (already inside a CLI agent)`: this session runs under a CLI controller (`CODEX_SESSION_ID` is set), so the wrapper's nested-dispatch guard refuses. Per SKILL.md step 5 (exit 3) and the operator's instruction, a separate Claude subagent (`autopilot:worker-opus`, model opus, high effort) ran Bob's exact inlined prompt. The only edits replaced the sandbox and cat/sed reading instructions with the Read tool (`docs/dev/tmp/bob-fallback-prompt-00245-c1-20261130.md`, built by `docs/dev/tmp/build_bob_prompt_00245.py`). No codex thread id this cycle.
- Carl: ⚠️ Unavailable: `gemini-run.sh` exited 3 with the same nested-dispatch guard refusal. The backend would have been copilot (`mise which copilot` resolves); no backend or model was selected. Exit 3 is a dispatch-guard refusal, not exit 4, so Carl is not latched as permanently unavailable for the batch. A retry would hit the same guard, so none was sent. The `ui` lens is recorded as failed.
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented.

Dispatch rows: both CLI rows (`482f2e58` bob, `76a9582e` carl) were ended with `--outcome error --detail "exit 3"`.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | ⚪ | The assert `instant.tzinfo is timezone.utc` only checks the `ZONES` fixture constant, which no code path can change. It binds nothing to the fix, and the identity asserts above it already pin the stored note. Drop it. | tests/tools/bim/test_query.py:592 | 1 | ALICE |
| R2 | [1/3] | ⚪ | The mutation test sets no zone, so it runs in the default zone. It still shows the stored note is unchanged. It would show more if it also asserted that the copy's `metadata` and `sections` are new objects (`note.get_data().metadata is not <copy>`). The replay shows the test fails at base, so this is optional. | tests/tools/bim/test_query.py:614 | 1 | ALICE |
| R3 | [1/3] | ⚪ | Stored-list check `metadata["reviews"] == [SUMMER_UTC, LATE_EVENING_UTC]` cannot catch a zone rewrite of the stored list in place, because `to_naive_timezone` returns aware datetimes and aware datetimes compare equal by instant. The `reference` check on the line before uses `is` and does not have this gap. | tests/tools/bim/test_query.py:612 | 1 | BOB |
| R4 | [1/3] | ⚪ | The new design doc describes a shape that was not built. "Module placement" says the change edits `_ZonedZettel.__getattr__`, and "Risks" says "The lambda/branch pair". The built code adds a `data` property and a `get_data` method and leaves `__getattr__` unchanged. | docs/dev/project-management/designs/00245-bim-lookup-note-data-dates-in-zone-v1-design.md:11 | 1 | BOB |

## Alice

Two low findings (R1, R2). All consensus rubric rules pass.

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

No issues. He found the `data` property and `get_data` method (`query_zettels_use_case.py:278-300`), the unchanged `_unwrap_zoned` that keeps the stored note raw outside expressions, the three new tests, the two docs sentences and the CHANGELOG line under `### Fixed`. He did not rerun the tests and relied on the gate line.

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

Claude fallback (see Agent Status). Two low findings (R3, R4). FIX: the equality-only stored-list check (R3) and the stale design-doc wording (R4). VERIFY: none. KNOWN: none.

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
Tests: 9981 passed, 0 failed, 17 skipped (reused from last-verification.json at 0c14116)
