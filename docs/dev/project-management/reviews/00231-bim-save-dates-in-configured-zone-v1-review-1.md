---
prd: docs/dev/project-management/prds/wip/00231-bim-save-dates-in-configured-zone-v1.md
review: 1
date: 2026-11-30
head_sha: 735cf0b4a11d3afabac96331ef0933e41634e4e1
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: f5134372
  carl: 96a1430c
---

# Review: 00231-bim-save-dates-in-configured-zone-v1

Diff range: `a6384b3db28327afd6fc3a99db5991928461b50a..735cf0b4a11d3afabac96331ef0933e41634e4e1`

codex_rung_guard: not fired

## Review Summary

Reviewed: 4 completed tasks
PRDs checked: 00231-bim-save-dates-in-configured-zone-v1.md
Scope: full review (cycle 1), `review-stage --since work_start_sha` (cycle id `00231-c1-20261130`). Pack: ok. Stage errors: none. Consensus engine: legacy. Tautology check: 28 test functions in 1 file, no `[MECH]` hit. Fail-first replay: 5 touched tests ran at base `a6384b3d`, 5 failed there, 0 passed, so no replay `[MECH]` line. No carry-forward (cycle 1, no earlier checks file).

Mechanical facts: `_datetime_text` 11 lines; `test_save_writes_calendar_date_of_configured_zone` 8 lines; `test_naive_date_round_trips_with_offset` 30 lines; test file 28 functions, all under 50 lines.

Coordinator checks of the three rows (same HEAD):
- R1: true. `helpers.py:63` sets `local = to_naive_timezone(value)` and `helpers.py:66` calls `to_naive_timezone(value)` again. The PRD gave line 66 word for word. The next ordered PRD, `00232-zettel-date-only-origin-v1`, deletes `local` and the midnight block, and its own task text says to write `to_naive_timezone(value)` on any later line that reads `local`. After 00232 each path calls `to_naive_timezone` once.
- R2: true. `bim.rst:59` now says bim saves "in this zone, with the zone's offset". An LMT offset with seconds is still saved in UTC (`helpers.py:69-70`, pinned by `test_lmt_offset_with_seconds_is_written_as_utc`). The PRD gave this sentence word for word. Only LMT dates (Prague before 1891) are affected.
- R3: true. `meeting_minutes.py:35` and `project.py:28` take `datetime.now().astimezone()` and write the host date into the title and the `## Log` line, while the saved `date` now follows `id_naive_timezone`. No backlog PRD covered it (00234 covers only `create_note.py`). A scratch check under `docs/dev/tmp/followup-00242/` with host `TZ=UTC`: 4 new cases fail on the current templates and pass on patched copies; the 15 existing template tests pass.

Verification-check queue: none written. No Eve lane ran. Bob's fallback VERIFY bucket is empty.

### Agent Status
- Alice: ✅ Available (legacy consensus engine, `autopilot:alice`, high effort)
- Blake: ✅ Available (`autopilot:blake`, high effort)
- Bob: ✅ Available through the Claude fallback. `codex-run.sh` exited 3 with `refusing nested dispatch (already inside a CLI agent)`: this session runs under a codex controller (`CODEX_SESSION_ID` is set), so the wrapper's nested-dispatch guard refuses. Per SKILL.md step 5 (exit 3) and the operator's instruction, a separate Claude subagent (`autopilot:worker-opus`, model opus, high effort) ran Bob's exact inlined prompt; the only edits replaced the sandbox and cat/sed reading instructions with the Read tool (`docs/dev/tmp/bob-fallback-prompt-00231-c1-20261130.md`). No codex thread id this cycle.
- Carl: ⚠️ Unavailable: `gemini-run.sh` exited 3 with the same nested-dispatch guard refusal (backend would have been copilot, `mise which copilot` resolves; none was selected). Exit 3 is a dispatch-guard refusal, not exit 4, so Carl is not latched as permanently unavailable for the batch. A retry would hit the same guard, so none was sent. The `ui` lens is recorded as failed.
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented.

Dispatch rows: both CLI rows (`f5134372` bob, `96a1430c` carl) were ended by hand with `--outcome error --detail "exit 3"`.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟡 | `_datetime_text` calls `to_naive_timezone(value)` twice. `local` is already computed on line 63, so line 66 can read `result = local.replace(microsecond=0)`. This keeps behavior and avoids a second zone conversion. The PRD gave the line text verbatim, so this is a simplification and not a defect. | src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py:66 | 3 | ALICE, BOB |
| R2 | [1/3] | ⚪ | The new docs sentence says bim always saves a datetime "in this zone, with the zone's offset". That is not true for a date whose zone offset has seconds (LMT, for example Prague before 1891). The code still saves those in UTC, and the tests require it. The old sentence ("with an explicit offset") stayed true for those dates | docs/source/tools/bim.rst:59 | 4 | BOB |
| R3 | [1/3] | ⚪ | The same host-zone rendering still exists in the note templates. `project.py` and `meeting_minutes.py` take `datetime.now().astimezone()` and write `now:%Y-%m-%d` into the title or task text. The saved `date` now follows `id_naive_timezone`, so on a host in another zone the text date can differ from the saved date | src/lib/buvis/pybase/zettel/domain/templates/meeting_minutes.py:35 | general | BOB |

## Alice

One medium finding (R1). All twelve consensus rules pass.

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

No findings. All nineteen blind rules pass.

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

Claude fallback (see Agent Status). One medium finding (R1, same as Alice) and two low findings (R2 docs sentence leaves out the LMT rule, R3 template title and log-line dates still use the host zone). FIX: R1, R2. VERIFY: none. KNOWN: R3 (out of this PRD's scope; needs its own follow-up PRD).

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

Verdict: 3 findings
Tests: 9848 passed, 0 failed, 17 skipped (reused from last-verification.json at 971b548)
