---
prd: docs/dev/project-management/prds/wip/00248-bim-date-range-remaining-surfaces-v1.md
review: 1
date: 2026-12-10
head_sha: 3b7fbcad9f70064fd2d4b3a40137d42df2b6abf0
codex_thread_id: 01a26136-cbd2-74c0-8857-514907a7aca9
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
  eve: disabled
dispatch_rows:
  bob: 080e1d69
  carl: 110312fc
---

# Review: 00248-bim-date-range-remaining-surfaces-v1

Diff range: `4624b935c5b2bf83ad63d4a45d4410a5454d09cd..3b7fbcad9f70064fd2d4b3a40137d42df2b6abf0`

codex_rung_guard: not fired

## Review Summary

Reviewed: 8 completed tasks
PRDs checked: 00248-bim-date-range-remaining-surfaces-v1.md
Scope: full review (cycle 1), `review-stage --since work_start_sha` (cycle id `00248-c1`). Pack: ok. Stage errors: none. Consensus engine: legacy. Tautology check: 167 test functions in 11 files, two `[MECH]` hits (`test_cancel_exits` in both TUI test files). Fail-first replay by `review-stage`: 6 touched tests ran at base `4624b935c5b2`, 2 failed, 4 passed. 10 test files could not be collected at base, because they import helpers that this diff adds to `tests/tools/bim/date_range_cases.py`. One replay `[MECH]` line was absorbed (R3). No carry-forward (cycle 1). No settled-decisions ledger (cycle 1). The gate was reused (`last-verification.json` at `582e54f`). HEAD `3b7fbcad` adds only a ledger note and autopilot state files after `582e54f`.

Consolidation: `consolidate_findings.py` produced 12 rows. Two same-defect pairs that the script left apart were merged model-side. Script rows R6 (Bob) and R8 (Carl) are the same claim at the same line (`test_cancel_exits`, `tests/tools/bim/tui/test_create_note.py:73`). They are now R6. Script rows R7 (Bob) and R9 (Carl) are the same claim at `tests/tools/bim/tui/test_edit_note.py:130`. They are now R7. Both rows also match a `[MECH]` line. Every other row is the script's output, renumbered.

Coordinator checks at HEAD `3b7fbcad`:
- R4, base replay by hand. A scratch worktree at `4624b935` got HEAD's `tests/tools/bim` (with `date_range_cases.py`) and the unchanged Rust extension. `pytest tests/tools/bim -k date_range`: 219 tests collected, 90 failed at base, 129 passed at base. Failures at base per touched file: `test_archive_note` 7, `test_format_note` 16, `test_import_helpers` 5, `test_import_note` 12, `test_query_glue_date_range` 11, `test_serve_actions` 3, `test_show_note` 6, `test_sync_note` 16, `tui/test_create_note` 2, `tui/test_edit_note` 12. Each guarded surface has tests that fail on the old code. The tests that pass at base are near-miss cases, propagation pins, load-error pins and the PRD 00247 tests.
- R3, mutation check. With `except ValueError` widened to `except Exception` in `src/tools/bim/tui/create_note.py`, all four `test_date_range_guard_lets_non_value_errors_propagate` cases fail (`DID NOT RAISE`). The mutation was reverted.
- R1, premise check. `JiraAdapter.__init__` (`src/lib/buvis/pybase/adapters/jira/jira.py:78`) builds the `JIRA` client, which reads server info. `CommandSyncNote.execute` builds the adapter before the loop (`src/tools/bim/commands/sync_note/sync_note.py:50`). The premise is true.
- R10, premise check. `resolve_query_paths` calls `resolve_query_file` with no handler (`src/tools/bim/shared/query_paths.py:50`). The sibling `bim query` handler catches `FileNotFoundError` (`src/tools/bim/note_read_cli.py:168`). The claim is true.

Verification-check queue: nothing queued. Eve did not run. Bob's VERIFY item names a procedure, not one runnable command (not queued: command shape). The coordinator ran it by hand (R4 above).

### Agent Status
- Alice: ✅ Available (legacy consensus engine, `autopilot:alice`). Reported no issues. The rubric has no R5, so R1-R4 and R6-R13 is the complete verdict set.
- Blake: ✅ Available (`autopilot:blake`). B1-B19 all pass. His narrow run (`-k date_range`, 219 tests) passed.
- Bob: ✅ Available (codex, exit 0, first run, inlined prompt). Thread id captured.
- Carl: ✅ Available (`gemini-run.sh` exit 0, backend `copilot`, model `gemini-3.8-flash`).
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/4] | 🟠 | Jira initializes before the date check. The design records a network handshake during construction, so an unavailable Jira server can prevent the local date warning and an all-invalid batch can still contact Jira. | src/tools/bim/commands/sync_note/sync_note.py:47 | 3 | BOB |
| R2 | [1/4] | 🟡 | The archive failure test checks disk state only. It still passes if the command leaves the loaded note's `file_path` set to the destination after a failed save. | tests/tools/bim/test_archive_note.py:149 | 1 | BOB |
| R3 | [1/4] | 🟡 | All four create-preview exception cases in the fail-first replay pass against the base. Fold the propagation check into the regression that exercises the new preview error and recovery. | tests/tools/bim/tui/test_create_note.py:286 | 7 | BOB, mech-check |
| R4 | [1/4] | 🟡 | Ten test files failed collection in the base replay. They import helpers added to `date_range_cases.py` in this diff, so the replay did not reach their behavioral assertions. | tests/tools/bim/date_range_cases.py:35 | general | BOB |
| R5 | [1/4] | 🟡 | Show and archive duplicate the dated-note fixture and Prague constants. Move the identical setup into the existing shared date-range test module. | tests/tools/bim/test_show_note.py:19 | general | BOB |
| R6 | [2/4] | 🟡 | `test_cancel_exits` has no assertion that the create app exits. It only proves the code does not raise. | tests/tools/bim/tui/test_create_note.py:73 | general | BOB, CARL, mech-check |
| R7 | [2/4] | 🟡 | `test_cancel_exits` has no assertion that the edit app exits. It only proves the code does not raise. | tests/tools/bim/tui/test_edit_note.py:130 | general | BOB, CARL, mech-check |
| R8 | [1/4] | 🟡 | Duplicated test helper _write_dated_note across test files; extract to date_range_cases.py | tests/tools/bim/test_format_note.py:284 | general | CARL |
| R9 | [1/4] | ⚪ | Unrequested behavior-preserving extraction of `_write_output` from the single-path format branch (the PRD only asked to guard `printer.execute`). Harmless, but it is a diff line not traceable to the spec | src/tools/bim/commands/format_note/format_note.py:77 | 2 | BLAKE |
| R10 | [1/4] | ⚪ | A missing `-Q` query file still raises `FileNotFoundError` before the query runs. | src/tools/bim/shared/query_paths.py:50 | general | BOB |

## Dispositions (decision gate, cycle 1)

No 🔴 row. The one 🟠 row (R1) is discarded with a verified reason, so no unresolved CRITICAL or HIGH remains and the cycle converges. The Medium/Low tail is swept.

- R1: discarded, verified reason. The premise is true, but the code obeys the contract. (1) The PRD feature text says a range error "stops before any issue is created or updated", and the acceptance test asserts no `create_from_project` and no `update_description_from_project` call. The tests pin both. (2) The design Review log (dispatch 1) recorded the construction handshake as an accepted non-blocker: "no Jira call" means no issue create or update. (3) Backlog PRD 00211 specifies the adapter construction at the start of `execute` inside one `try` and tests an invalid config with no dependence on the notes. A lazy adapter would contradict that contract. (4) The handshake only reads server info. Residual action by the coordinator (docs only): the sentence in `docs/source/tools/bim.rst` and the CHANGELOG entry said that `bim sync` "stops before it calls Jira". They now say that it stops before it creates or updates a Jira issue.
- R6, R7: swept (two voices and the mechanical check).
- R10: fixed directly by the coordinator. The tail sweep refuses single-voice rows. The claim is verified and the user sees a traceback, so it is fixed with the pattern of the sibling handler (`console.panic(str(exc))`) and a regression test that fails first. Logged in `autonomous_decisions`.
- R3: discarded. The four cases are propagation pins. They pass on the old code by design, because the old code also let those errors escape. The mutation check shows that they fail when the guard is widened.
- R4: discarded, verified. The hand replay with the shared helper collected every file. 90 tests fail at base, and each of the ten touched files has failing tests there.
- R2: discarded (single voice). After a failed save the loop continues and drops the loaded note, so the restored `file_path` is not observable. The disk-state assertions pin the PRD's intent: source bytes kept, no archive file, no delete.
- R5, R8: discarded (single voice each). The duplication is in test setup only and changes no behavior.
- R9: discarded (single voice). The assumptions ledger (task 2) records the reason: the extraction keeps `execute` within the return-count lint limit after the new early return.

## Build open items (assumptions ledger, PRD 00248)

The build session listed eight open items for this review. Each has a disposition here.

1. `resolve_query_paths` does not catch `FileNotFoundError`: fixed (R10).
2. An imported note dated `9999-12-31T22:59:59+00:00` gets the file name `99991231225959.md`: rejected, intended. New ids are the UTC digits of the note date (CHANGELOG upgrade note 2).
3. Every guard catches any `ValueError` from the format or query call: accepted. It is design decision C0 and the same rule as PRD 00247 ("any other value error raised while a query runs"). The tests pin that load errors and other error types escape.
4. A `-Q`/`-q` range error exits 0 after `console.failure`: accepted as specified. The PRD prescribes `console.failure` and a `None` return, and the test pins it. The sibling failure returns in `resolve_query_paths` and `interactive_import` use the same convention. The exit status of these older glue-level failures is a question for the owner and is outside this PRD. Post-review (2026-12-10): changed to `console.panic` (exit 1), the same exit as the unknown and invalid query errors beside it; `test_query_selection_value_error_exits_one` pins it.
5. `console.failure` and `console.warning` read Rich markup: accepted, known exposure. The existing "doesn't exist" warnings share it. PRD 00216 owns the `report_result` path and names the direct `console.failure` calls as open (its finding 15).
6. Test cleanups (duplicated constants and helpers): rejected (R5, R8).
7. The preview guard is in both `EditNoteApp` and `EditScreen`: rejected. The two classes were full duplicates before this PRD, the design pins one guard per method, and no reviewer raised it.
8. `test_cancel_exits` without an assertion: fixed (R6, R7). The Pyright note about `console.info` at `query_presentation.py:180`: rejected. Pyright does not resolve the project imports in this environment; mypy is the project's type gate.

## Close-out (after the decision gate)

- R10: `3c258bfa` (`fix(bim)`). The regression test failed first with the `FileNotFoundError`. The commit also folds the last failure return of `resolve_query_paths` into `return paths or None` to stay within the return-count lint limit, and adds a test that pins that branch.
- R1 wording: `3c258bfa` (CHANGELOG) and `5142ecab` (`docs/source/tools/bim.rst`).
- R6: `038e9037` (task 9). R7: `cb289056` (task 10). Both ran in the micro lane (orchestrator edit, one line each). Each new assertion fails when the cancel action is removed (`assert None == 0`). The per-task reviewer closed both findings as resolved and reported no findings.
- Merge of `origin/master`: `7cfffc00`. The one conflict was `CHANGELOG.md`; both sides were kept.
- Final verification at `7cfffc00` (`autopilot verify`, full suite): 10565 passed, 0 failed, 17 skipped. mypy on `src/lib/` and `src/tools/`: no issues in 599 files. `ruff check src tests`: clean.

## Alice

[ALICE] ✅ No issues found. Verdicts: R1-R4 pass, R6-R13 pass.

## Blake

See consolidated row R9. B1-B19: pass. Blake confirmed every surface against the spec: only `ValueError` is caught, only around the format, save or query call; archive restores `data.file_path` in `finally` and never reaches the delete use case for a failing path; the sync pre-flight sits after the ignore check and before any Jira create or update call; the serve `format`, `archive` and `import` actions map a failed result to HTTP 422.

## Bob

See consolidated rows R1, R2, R3, R4, R5, R6, R7, R10. His buckets: FIX (R1, R2, R3, R5), VERIFY (R4), KNOWN (R6, R7, R10).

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
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

See consolidated rows R6, R7, R8. Backend `copilot`, model `gemini-3.8-flash`. Verdicts: R2 fail, every other rule pass. Carl also ran the bim tests, ruff, mypy and the Sphinx build; he reported no failure.

Verdict: 10 findings
Tests: 10553 passed, 0 failed, 17 skipped (reused from last-verification.json at 582e54f)
