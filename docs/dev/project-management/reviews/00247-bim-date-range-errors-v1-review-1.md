---
prd: docs/dev/project-management/prds/wip/00247-bim-date-range-errors-v1.md
review: 1
date: 2026-12-07
head_sha: de4ad46e7fb08d294ed24322dcf42a19247d1830
codex_thread_id: 01a252b3-0c67-7bb0-a163-46b0e3703c4a
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
  eve: disabled
dispatch_rows:
  bob: b7a54c95
  carl: 18770de0
---

# Review: 00247-bim-date-range-errors-v1

Diff range: `ecce349c..de4ad46e7fb08d294ed24322dcf42a19247d1830`

codex_rung_guard: not fired

## Review Summary

Reviewed: 4 completed tasks
PRDs checked: 00247-bim-date-range-errors-v1.md
Scope: full review (cycle 1), `review-stage --since work_start_sha` (cycle id `00247c1`). Pack: ok. Stage errors: none. Consensus engine: legacy. Tautology check: 85 test functions in 6 files, no `[MECH]` hit. Fail-first replay: 18 touched tests ran at base `ecce349c445b`, 12 failed, 6 passed. 3 test files could not be collected at base. Two replay `[MECH]` lines were absorbed (R3, R16). No carry-forward (cycle 1). No settled-decisions ledger (cycle 1). The gate was reused (`last-verification.json` at `024ae9a`). HEAD `de4ad46` adds only autopilot state files.

Consolidation: `consolidate_findings.py` produced 17 rows. Two same-defect pairs that the script left apart were merged model-side. Script rows R7 (Bob) and R10 (Alice) are the same claim (edit guard tests pass at base, `test_edit_note.py:139`). They are now R3. Script rows R11 (Alice) and R14 (Blake) are the same claim (the broad `ValueError` capture in query and `_run_query`). They are now R4. Every other row is the script's output, renumbered.

Coordinator checks at HEAD `de4ad46e` (scratch `CARGO_HOME`, `BUVIS_SKIP_FRONTEND=1`, `BUVIS_DEV_MODE=1`):
- `uv run mypy src/lib/ src/tools/`: `Success: no issues found in 599 source files`.
- `uv run ruff check src/ tests/`: `All checks passed!`.
- `uv run ruff format --check src/ tests/`: `1219 files already formatted`.
- R1/R2: `rg` confirms that `TestQueryConfiguredZone` is in both `test_query.py:280` and `test_query_date_range.py:37`. It also confirms the duplicate builders `test_query_date_range.py:19` `_zettel` and `test_serve_queries.py:480` `_note`.
- R9: `git show ecce349c:docs/dev/project-management/meta/assumptions.md` holds sections for PRDs 00246, 00237, 00158 and 00196. Commit `024ae9a3` replaced all four with the 00247 section (25 insertions, 107 deletions). The claim is true.

Verification-check queue: nothing queued. Eve did not run, and Bob's VERIFY bucket does not feed the queue (`output-formats.md`, source `bob` reserved).

### Agent Status
- Alice: ✅ Available (legacy consensus engine, `autopilot:alice`). The rubric has no R5, so R1-R4 and R6-R13 is the complete verdict set.
- Blake: ✅ Available (`autopilot:blake`). B1-B19 all pass. His narrow run (46 tests) passed.
- Bob: ✅ Available (codex, exit 0, first run). Thread id captured.
- Carl: ✅ Available (`gemini-run.sh` exit 0, backend `copilot`, model `gemini-3.8-flash`). Reported no issues, with all R verdicts pass.
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/4] | 🟡 | PRD acceptance command no longer reaches the command test. `test_query_date_range_returns_failed_result` moved to the new `tests/tools/bim/test_query_date_range.py` (to keep `test_query.py` under 800 lines, per the assumptions ledger). `rg date_range tests/tools/bim/test_query.py` finds nothing, so `pytest tests/tools/bim/test_query.py tests/tools/bim/test_serve_queries.py tests/tools/bim/test_serve_zettels.py -k date_range` runs no query-command case. It still exits 0 through the other two files. The design also named `test_query.py::TestQueryConfiguredZone`, and that class name now exists in two modules. Fix: record the deviation in the PRD, or add the new file to the acceptance command | tests/tools/bim/test_query_date_range.py:39 | 2 | ALICE, BLAKE, BOB |
| R2 | [2/4] | 🟡 | Duplicated test helper. `_zettel` in `tests/tools/bim/test_query_date_range.py:21` and `_note` in `tests/tools/bim/test_serve_queries.py:480` are the same builder (`ZettelData`, id/title/date metadata, `Zettel(..., from_rust=True)`). `tests/tools/bim/test_query.py:44` already has a similar `_zettel`. Move one copy into `tests/tools/bim/date_range_cases.py`, which both files already import | tests/tools/bim/test_serve_queries.py:480 | 2 | ALICE, BOB |
| R3 | [2/4] | 🟡 | Five added edit cases pass against the base. The alternate-zone cases can verify recovery in the same test that first rejects the boundary date. The three propagation cases exercise existing behavior. (Alice: they are negative guards that fail if the handler widens beyond `ValueError` or if UTC/Azores conversion regresses; keep them.) | tests/tools/bim/test_edit_note.py:139 | 3 | ALICE, BOB, mech-check |
| R4 | [2/4] | ⚪ | The new `ValueError` capture in `CommandQuery.execute` and `_run_query` is broader than date range. Spec and expression `ValueError`s, `UnicodeDecodeError` and pydantic `ValidationError` (both `ValueError` subclasses) now return a failed result or HTTP 422, where they were a traceback or HTTP 500 before. The design records this as intended. The CHANGELOG line does not mention the status change for query-spec errors, which is a public API change in `exec_query` and `exec_adhoc`. Add a few words, or accept this as documented in the design only | src/tools/bim/commands/serve/_routes.py:58 | 2 | ALICE, BLAKE |
| R5 | [1/4] | 🟡 | The residual leaks are recorded only in the design doc, not in a backlog PRD. Outside this fix, a boundary date still raises a traceback or HTTP 500 in the edit TUI preview, in show/format/archive/import and their serve `/actions/*` routes, and in the `-Q/-q` path selection and query TUI refresh. The design says "record as follow-up". Per the project rule, every follow-up becomes a backlog PRD. Create that PRD before the branch ships | docs/dev/project-management/designs/00247-bim-date-range-errors-v1-design.md | general | ALICE |
| R6 | [1/4] | 🟡 | `PATCH /zettels` returning 422 on an out-of-range date has no test. The CHANGELOG entry claims "the web UI's field edit" is fixed, and docs/source/tools/bim.rst:68 says a save leaves the note unchanged. The only proof is the `CommandEditNote` unit tests. Add one `PATCH` case in the style of `tests/tools/bim/test_serve_zettels.py:124` (real repository, boundary date) that asserts 422 and unchanged bytes | tests/tools/bim/test_serve_zettels.py:124 | 3 | ALICE |
| R7 | [1/4] | 🟡 | The HTTP exception guards miss the serialization boundaries. The query `rows` case raises from `execute`, and the note case raises from `get_data` before the `try`. Both guards would pass if the serializer caught every exception. | tests/tools/bim/test_serve_queries.py:683 | 2 | BOB |
| R8 | [1/4] | 🟡 | C2 and C3 deliberately map ordinary query `ValueError`s to failed results and HTTP 422. The tests cover date errors and unrelated exception types, leaving the ordinary query error contract unpinned. | tests/tools/bim/test_query_date_range.py:39 | 2 | BOB |
| R9 | [1/4] | 🟡 | The assumptions ledger replaces entries for unrelated PRDs. Add the PRD 00247 section while retaining those records. | docs/dev/project-management/meta/assumptions.md:1 | general | BOB |
| R10 | [1/4] | 🟡 | Three test files failed collection in the base replay. Collection errors provide no evidence that the regression assertions reject the old code. | tests/tools/bim/test_query_date_range.py | general | BOB |
| R11 | [1/4] | ⚪ | Test simplification. `_post_query` in `tests/tools/bim/test_serve_queries.py` takes a three-state `rows` argument (list, Exception, or None) and builds the mocks in four branches. `test_utc_date_boundaries_still_convert` packs five unrelated assertion groups into 49 lines, one line under the 50-line limit. Splitting the CalendarDate guard into its own test would read better and would not change coverage | tests/lib/zettel/test_naive_timezone.py:468 | 1 | ALICE |
| R12 | [1/4] | ⚪ | Out-of-list source change: src/tools/bim/commands/edit_note/edit_note.py:36 now catches ValueError per path and turns it into a warning (the path is skipped). The spec's file list names no edit_note.py. The spec does ask for a failed CommandResult on a save-formatting failure, so this is a defensible reading. Side effect: a multi-path `bim edit` where one path fails still returns success=True with a warning, if any other path succeeded (edit_note.py:43-52). | src/tools/bim/commands/edit_note/edit_note.py | 3 | BLAKE |
| R13 | [1/4] | ⚪ | Other `to_naive_timezone` callers outside the spec's scope now raise ValueError instead of OverflowError and remain unmapped: src/tools/bim/commands/create_note/create_note.py:111 and src/tools/bim/commands/create_note/create_note.py:134 (note dates the zone cannot show). Not required by the spec, but the same class of unhandled failure remains. | src/tools/bim/commands/create_note/create_note.py | general | BLAKE |
| R14 | [1/4] | ⚪ | The supplied gate summary records 10,370 pytest passes and 17 skips. The PRD also requires mypy, pre-commit, locked Rust tests, the BIM frontend gate, and a Sphinx build. | N/A | general | BOB |
| R15 | [1/4] | ⚪ | Both generated dispatch ledgers exceed 800 lines. They already exceeded the limit at the base revision. | docs/dev/project-management/autopilot/dispatch-metrics.jsonl:2181 | general | BOB |
| R16 | [1/4] | 🟡 | 1 touched test(s) pass against the pre-change code: test_utc_date_boundaries_still_convert | tests/lib/zettel/test_naive_timezone.py | general | mech-check |

## Dispositions (decision gate, cycle 1)

No 🔴 or 🟠 row, so the cycle converges. The Medium/Low tail is swept.

- R1, R2, R4: swept (two or more voices, verified).
- R9: fixed directly by the coordinator. The tail sweep refuses single-voice rows (`tail_sweep_single_voice`). The coordinator verified the claim with `git show`: four PRDs' ledger records were deleted. The fix only adds text back: the base sections are appended after the 00247 section in `meta/assumptions.md`. Logged in `autonomous_decisions`.
- R3: discarded. The five cases are negative guards. The PRD's fail-first regressions are the named tests, and those failed at base (replay: 12 failed). Alice verified the guard reading.
- R16: discarded. The PRD names `test_utc_date_boundaries_still_convert` as a guard that passes on the old code by design.
- R5, R13: deferred. Backlog PRD 00248 (`bim-date-range-remaining-surfaces`, on origin/master) already covers every R5 surface. It records that `CommandCreateNote` already turns every exception into a failed result, which settles R13. PR #334 waits for 00248 to be in `done/`.
- R6, R7, R8, R10, R11, R12, R14, R15: discarded (single voice). R12 matches design C4 verbatim. R15 is pre-existing (KNOWN in Bob's own bucket). For R14, coordinator mypy and ruff are clean, and the Rust, frontend and Sphinx gates belong to the final-head checks of R3 in the contract card.

## Alice

See consolidated rows R1, R2, R3, R4, R5, R6, R11. Verdicts: R1-R4 pass, R6-R13 pass.

## Blake

See consolidated rows R1, R4, R12, R13. B1-B19: pass.

## Bob

See consolidated rows R1, R2, R3, R7, R8, R9, R10, R14, R15.

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: fail
R10: pass
R11: pass
R12: pass
R13: fail

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

[CARL] ✅ No issues found. Backend `copilot`, model `gemini-3.8-flash`. R1-R4 and R6-R13 all pass.

Verdict: 16 findings
Tests: 10370 passed, 0 failed, 17 skipped (reused from last-verification.json at 024ae9a)
