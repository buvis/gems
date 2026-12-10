---
prd: docs/dev/project-management/prds/wip/00233-bim-show-nested-and-expression-dates-in-zone-v1.md
review: 1
date: 2026-11-30
head_sha: 93bc5de93bccde408c315c2717f13ff01724a6e2
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: 394433dc
  carl: f8216596
---

# Review: 00233-bim-show-nested-and-expression-dates-in-zone-v1

Diff range: `95c9b0d20a1ee4474c61ee6432a2e0fd9eefebb8..93bc5de93bccde408c315c2717f13ff01724a6e2`

codex_rung_guard: not fired

## Review Summary

Reviewed: 6 completed tasks
PRDs checked: 00233-bim-show-nested-and-expression-dates-in-zone-v1.md
Scope: full review (cycle 1), `review-stage --since work_start_sha` (cycle id `00233-c1-20261130`). Pack: ok. Stage errors: none. Consensus engine: legacy. Tautology check: 31 test functions in 2 files, no `[MECH]` hit. Fail-first replay: 3 touched tests ran at base `95c9b0d2`, 3 failed, 0 passed, so every new test fails against the pre-change code and no replay `[MECH]` line exists. No carry-forward (cycle 1, no earlier checks file). Consolidation: `consolidate_findings.py` (script, not model-side).

Mechanical facts: `_project` 21 lines; `_show_in_zone` 11 lines; `_serialize_value` 12 lines; `_serialize_row` 2 lines; `_serialize_dict` 2 lines.

Coordinator checks of the five rows (same HEAD):
- R1: true but accepted. Expression columns copy each lookup pool list once per row. The PRD Risks section accepts this cost ("variables are copied once per expression column per row"). The copy is a shallow rebuild of a list of Zettel references, smaller than the per-candidate `match` evaluation that `_compute_lookup_context` already runs for each row. Only Alice raised it.
- R2: true. A scratch run (`docs/dev/tmp/check_00233_expr_paths.py`, zone Prague, a note dated 2026-12-01 23:30 UTC) shows the column `str(date)[:10]` as `2026-12-02`. The filter `str(date)[:10] == '2026-12-02'` keeps 0 rows, and the same filter with `'2026-12-01'` keeps the row. The `expand.filter` on the shown day keeps 0 rows. The PRD tells task 4 not to touch `_matches` or `_expand`, so the fix is out of this PRD's scope. Follow-up backlog PRD `00243-bim-expression-filters-and-lookups-in-zone-v1` owns it and gates the branch ship.
- R3 and R4: true, one defect. Alice and Bob each raised it in their own words; the script did not merge the two paraphrases. The same scratch run shows a lookup column `str(other[0].date)[:10]` as `2026-12-01` in Prague. The PRD limits `_show_in_zone` to lists, tuples and dicts. Follow-up PRD 00243 owns it.
- R5: true but not actionable. No test covers a nested `plain` value. No note value type has a `plain` attribute: `rg` over `src` finds `.plain` only on Rich text in the dot TUI and in `_routes.py` itself. The PRD sets no contract for it. Only Bob raised it.

The same follow-up PRD also records a related docs fault found during these checks: the `datetime` example in `docs/source/bim-query-examples.md`, `(datetime.datetime.now() - date).days`, raises `TypeError: can't subtract offset-naive and offset-aware datetimes` on an aware note date. That fault predates this PRD.

Verification-check queue: none written. No Eve lane ran, and the Bob fallback's VERIFY bucket is empty.

### Agent Status
- Alice: ✅ Available (legacy consensus engine, `autopilot:alice`, high effort)
- Blake: ✅ Available (`autopilot:blake`, high effort)
- Bob: ✅ Available through the Claude fallback. `codex-run.sh` exited 3 with `refusing nested dispatch (already inside a CLI agent)`: this session runs under a CLI controller (`CODEX_SESSION_ID` is set), so the wrapper's nested-dispatch guard refuses. Per SKILL.md step 5 (exit 3) and the operator's instruction, a separate Claude subagent (`autopilot:worker-opus`, model opus, high effort) ran Bob's exact inlined prompt. The only edits replaced the sandbox and cat/sed reading instructions with the Read tool (`docs/dev/tmp/bob-fallback-prompt-00233-c1-20261130.md`, built by `docs/dev/tmp/build_bob_prompt_00233.py`). No codex thread id this cycle.
- Carl: ⚠️ Unavailable: `gemini-run.sh` exited 3 with the same nested-dispatch guard refusal. The backend would have been copilot (`mise which copilot` resolves); no backend or model was selected. Exit 3 is a dispatch-guard refusal, not exit 4, so Carl is not latched as permanently unavailable for the batch. A retry would hit the same guard, so none was sent. The `ui` lens is recorded as failed.
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented.

Dispatch rows: both CLI rows (`394433dc` bob, `f8216596` carl) were ended by hand with `--outcome error --detail "exit 3"`.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | 🟡 | `_show_in_zone` now rebuilds every list, tuple and dict in the expression variables, for every expression column of every row. The variables include the lookup pools (`dict[str, list[Zettel]]` from `_compute_lookup_context`, merged in through `extra_variables`). Each expression column therefore copies each pool list once per row, which was free before. A query with a large or cross-joined lookup pays rows x expression columns x pool size. Return the original object when nothing inside it changed (or skip containers that hold no datetime). That keeps the behaviour and drops the copies. | src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py:245 | 4 | ALICE |
| R2 | [1/3] | 🟡 | Expression filters still run on UTC values. This covers the `_matches` expr filter (query_zettels_use_case.py:133), the `expand.filter` (query_zettels_use_case.py:221) and the lookup `match` (query_zettels_use_case.py:317). A filter that formats a date, such as `str(date)[:10] == '2026-12-02'`, now picks a different day than the same expression shows as a column. The PRD reason "filters compare instants" holds for operator filters only, not for expression filters that build text. | src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py | general | BOB |
| R3 | [1/3] | ⚪ | Datetimes read through a lookup zettel (for example `match[0].date`) still reach expressions in UTC. Only values held in dicts, lists and tuples are converted. `_show_in_zone` does not look into `Zettel` objects, and no test pins this limit. The PRD scope names lists, tuples and dicts, so this is not a defect. A one-line note in the PRD or the docs would stop it surprising users. | src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py:250 | general | ALICE |
| R4 | [1/3] | ⚪ | `_show_in_zone` goes only into lists, tuples and dicts. A Zettel object inside the expression variables (a lookup pool list, query_zettels_use_case.py:245) keeps its attributes as they are. So an expression such as `proj[0].date.strftime(...)` still shows UTC, although the PRD says every datetime an expression reads is shown in the zone. | src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py | 4 | BOB |
| R5 | [1/3] | ⚪ | No test covers the nested `plain` branch of `_serialize_value` (an object with `plain` inside a list or dict). The top-level `plain` branch had no test before this change either, and no type in lib or bim exposes `plain`. | src/tools/bim/commands/serve/_routes.py | 5 | BOB |

## Alice

One medium finding (R1, copies of lookup pools in expression variables) and one low finding (R3, lookup-note dates stay UTC). All rubric rules pass.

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

No findings. All blind-rubric rules pass.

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

Claude fallback (see Agent Status). One medium finding (R2, expression filters still read UTC) and two low findings (R4, lookup-note dates stay UTC; R5, no test for a nested `plain` value). FIX: none. VERIFY: none. KNOWN: R2 and R4 (outside this PRD's scope; need a follow-up backlog PRD), R5 (no contract, no producing type).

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

Verdict: 5 findings
Tests: 9875 passed, 0 failed, 17 skipped (reused from last-verification.json at 069949d)
