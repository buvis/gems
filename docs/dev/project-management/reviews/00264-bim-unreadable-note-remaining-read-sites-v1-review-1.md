---
prd: docs/dev/project-management/prds/wip/00264-bim-unreadable-note-remaining-read-sites-v1.md
review: 1
date: 2026-12-13
head_sha: 6dd5c11c98a340361bea73894d290dcd1135ae12
codex_thread_id: 01a27144-59dc-7021-9cd9-1b2eba0e4c7e
reviewers: alice, blake, bob, carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 619c67f0
  carl: a8a472ff
---

# Review: 00264-bim-unreadable-note-remaining-read-sites-v1

Diff range: `854348d8f46e1d1132ab33aab64f031cfd5456d9..6dd5c11c98a340361bea73894d290dcd1135ae12`

codex_rung_guard: not fired

pack: ok. Consolidation ran through `consolidate_findings.py`. Carl ran on copilot (gemini-3.8-flash). Bob ran on codex with the inlined prompt.

## Alice

Backend: `autopilot:alice` subagent (legacy engine). No Critical or High. One Medium weak test and cleanups.

- R1 🟡 no-launch edit test passes on base.
- R2 🟡 duplicated test fixtures across two batch modules.
- R4 🟡 interactive `bim import` exits 0 on an unreadable note.
- R7 ⚪ `console.print` inside the destination `try`.
- R8 ⚪ line 21 and line 50 messages unescaped (markup).
- R9 ⚪ new helpers lack docstrings, `_prepare` mutates `note`.
- R1 ⚪ `"Traceback" not in output` assertions cannot fail.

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

Blind lens, PRD only. No spec violations. Three ⚪ observations (scope beyond the PRD named sites, unguarded `_load_zettel` constructors with guarded callers, all-unreadable format/sync returns success with warnings). B6 fails (scope beyond the PRD).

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

Backend: codex, inlined prompt. Doubt lens plus de-slop.

FIX:
- Escape the destination path before the first console message in `resolve_output_path`.
- Give both readable format inputs content that needs formatting and assert the bytes.
- Fold the no-launch assertion into the parametrized CLI test and drop the weaker duplicate.
- Share the parser fixture, exception cases and failure injection across the two batch modules.
- Update the design's module placement and test strategy.

VERIFY:
- (none)

KNOWN:
- A later forced import can overwrite a skipped input (design Risks, worktree plan step 16).
- The 37 expected base passes cover existing behavior; the assumptions ledger records the mutation check.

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

## Carl

Backend: copilot, gemini-3.8-flash. One 🟡 (same weak no-launch test). He ran the unreadable-note tests, ruff and mypy.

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

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Found By |
|-----|-----------|----------|-------|------|----------|
| R1 | [3/4] | 🟡 | `test_edit_never_runs_the_app_when_note_is_unreadable` passes against the pre-change code, per the fail-first replay. `CliRunner` also gives exit code 1 when the exception is uncaught, and `EditNoteApp.run` is never reached either way. The test cannot pin the new guard. Assert `isinstance(result.exception, SystemExit)` and `"c.md:" in result.output`, or drop the test. | tests/tools/bim/tui/test_unreadable_note_edit.py:125 | ALICE, BOB, CARL |
| R2 | [2/4] | 🟡 | The new test file repeats `_BAD_BYTES`, `_NOTE`, `_READ_ERRORS`, `_Batch`, the `parser` fixture and `_fail_on_b` from `test_unreadable_note_batch.py`. Move the shared pieces into one helper module or conftest. | tests/tools/bim/test_unreadable_note_batch_more.py:1 | ALICE, BOB |
| R3 | [1/4] | 🟠 | Scripted `bim import --force` can overwrite an unreadable input it just skipped when a later note resolves to that input's path. The design defers this case, but the PRD and changelog promise that skipped files keep their bytes. | src/tools/bim/commands/import_note/import_note.py:54 | BOB |
| R4 | [1/4] | 🟡 | `bim import PATH` (interactive) with an unreadable note prints the failure and returns normally, so the process exits 0. The new CLI test pins `exit_code == 0`. | src/tools/bim/shared/import_helpers.py:68 | ALICE |
| R5 | [1/4] | 🟡 | The destination preview sends the full path to Rich before the new read guard. A path containing an unmatched closing markup tag such as `[/bad]` can raise `MarkupError` before the command reports the unreadable file. | src/tools/bim/shared/import_helpers.py:21 | BOB |
| R6 | [1/4] | 🟡 | The format batch test checks titles already present in both input files. It would pass if the command incremented `formatted_count` and skipped both writes. | tests/tools/bim/test_unreadable_note_batch_more.py:124 | BOB |
| R7 | [1/4] | ⚪ | In `resolve_output_path` the `try` also wraps `console.print`, so an `OSError` raised while printing would be reported as an unreadable destination. | src/tools/bim/shared/import_helpers.py:23 | ALICE |
| R8 | [1/4] | ⚪ | In `resolve_output_path`, the failure at line 21 and the existing panic at line 50 do not escape markup, so a path with `[brackets]` still raises `MarkupError` before or after the new guard. No PRD owns the line-50 case. | src/tools/bim/shared/import_helpers.py:21 | ALICE |
| R9 | [1/4] | ⚪ | The new private helpers `CommandFormatNote._format_many` and `CommandImportNote._prepare` have no docstring, and `_prepare` mutates its `note` argument. | src/tools/bim/commands/import_note/import_note.py:34 | ALICE |
| R10 | [1/4] | ⚪ | Scope beyond the PRD: interactive `bim import` got an unreadable-note guard and `resolve_output_path` got a destination guard. Both defensible and named in the CHANGELOG. | src/tools/bim/shared/import_helpers.py:25 | BLAKE |
| R11 | [1/4] | ⚪ | The `EditNoteApp` and `EditScreen` constructors still call `_load_zettel`, which has no guard of its own. The callers guard. A future caller that skips the guard would raise again. | src/tools/bim/tui/edit_note.py:20 | BLAKE |
| R12 | [1/4] | ⚪ | `bim format` with several unreadable paths and `bim sync` with only unreadable notes return `success=True` with warnings only. Those commands have no failure path today; tests pin this. Counted compliant. | src/tools/bim/commands/format_note/format_note.py:49 | BLAKE |
| R13 | [1/4] | ⚪ | The design names one new test file and says the query and kanban cases extend existing files. The diff adds three test files. | docs/dev/project-management/designs/00264-bim-unreadable-note-remaining-read-sites-v1-design.md:20 | BOB |
| R14 | [1/4] | ⚪ | The replay records 37 expected base passes: 32 exercise guards already shipped in PRD 00260 and five preserve readable-note or cancelled-edit behavior. | N/A | BOB |
| R15 | [1/4] | 🟡 | 2 touched tests pass against the pre-change code: test_interactive_import_still_imports_a_readable_note, test_resolve_output_path_still_asks_to_overwrite_a_readable_destination (readable-path regression tests, pass by design). | tests/tools/bim/test_interactive_import_unreadable.py | mech-check |
| R16 | [1/4] | 🟡 | 32 touched tests pass against the pre-change code: test_command_skips_note_whose_read_raises +26 more (the four PRD 00260 commands under the pure-Python parser and both-arms cases, pass by design: task 4 adds coverage only). | tests/tools/bim/test_unreadable_note_batch.py | mech-check |
| R17 | [1/4] | 🟡 | 4 touched tests pass against the pre-change code: test_edit_never_runs_the_app_when_note_is_unreadable, test_query_tui_edit_on_readable_note_opens_screen_without_error, test_query_tui_edit_done_with_none_result_does_not_notify, test_kanban_tui_edit_on_readable_note_opens_screen_without_error. | tests/tools/bim/tui/test_unreadable_note_edit.py | mech-check |

Verdict: 17 findings
Tests: 11010 passed, 0 failed, 17 skipped (reused from last-verification.json at d04e52d)
