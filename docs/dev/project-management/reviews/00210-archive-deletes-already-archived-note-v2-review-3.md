---
prd: docs/dev/project-management/prds/wip/00210-archive-deletes-already-archived-note-v2.md
review: 3
date: 2026-12-25
head_sha: 7234393af245ccaac0f7cc7abac699f5086eaa8e
codex_thread_id: 01a29fac-445c-7672-8b84-4158821f6f0a
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: 3dd1eb0d
  carl: 1941926c
---

# Review: 00210-archive-deletes-already-archived-note-v2

Diff range: `6e7740ba684811e3ec101ef8e1fb64f48bfb0911..HEAD`

codex_rung_guard: not fired

## Review Summary

Incremental review of the cycle 2 rework. Alice, Blake (blind) and Bob (Codex) ran. Carl failed twice (exit 1): copilot reports that model gemini-3.8-flash is not available.

Consolidation was corrected by hand: the script folded five different findings into one full-consensus row and lost one of Alice's. The table below lists them separately.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | 🟠 | Forced imports reuse note contents read before the first write. If a later source is replaced during the batch, --remove-original publishes its old contents and deletes the replacement | src/tools/bim/commands/import_note/import_note.py:92 | 5 | BOB |
| R2 | [2/3] | 🟡 | A listed input whose identity cannot be checked (symlink loop) refuses other inputs' writes, including to new destinations on Python 3.11 and 3.12, instead of continuing batch siblings | src/tools/bim/commands/import_note/import_note.py:167 | 5 | ALICE, BLAKE |
| R3 | [2/3] | 🟡 | A listed path that does not exist but equals another input's destination refuses that write | src/tools/bim/commands/import_note/import_note.py:167 | 5 | BOB, BLAKE |
| R4 | [1/3] | 🟡 | With --force --remove-original, a vault note listed through a symlink or hard link before the draft is written over: the alias is unlinked, then skipped. The note's text survives under its own-date name | src/tools/bim/commands/import_note/import_note.py:110 | 5 | ALICE |
| R5 | [1/3] | 🟡 | unreadable_paths is derivable from listed_notes; two collections carry one fact | src/tools/bim/commands/import_note/import_note.py:66 | 5 | ALICE, BOB |
| R6 | [1/3] | 🟡 | An unrelated candidate's stat error replaces an already established refusal warning | src/tools/bim/commands/import_note/import_note.py:141 | 5 | BOB |
| R7 | [1/3] | 🟡 | isfile hides permission and device errors and reports that the source does not exist | src/tools/bim/commands/import_note/import_note.py:89 | 5 | BOB |
| R8 | [1/3] | 🟡 | The final path_output.is_file() repeats the destination stat outside the exception handler | src/tools/bim/commands/import_note/import_note.py:155 | 5 | BOB |
| R9 | [1/3] | 🟡 | The listed-path set is rebuilt for every input | src/tools/bim/commands/import_note/import_note.py:110 | 5 | BOB |
| R10 | [1/3] | 🟡 | 8 touched tests pass against the previous revision | tests/tools/bim/test_import_note_identity.py:392 | 5 | BOB, mech-check |
| R11 | [1/3] | ⚪ | Archive, delete and edit call Path.is_file outside any try, which before Python 3.14 ends the batch on a denied stat | src/tools/bim/commands/archive_note/archive_note.py:45 | general | BLAKE |
| R12 | [1/3] | ⚪ | Two dispatch ids have two completion records each; orchestration tooling, outside this PRD | docs/dev/project-management/autopilot/dispatch-metrics.jsonl:2336 | general | BOB |

### Auto-dismissed (ledger)

- [BLAKE] ⚪ Import write and source unlink have no error handling; a PermissionError or IsADirectoryError stops the batch. Pre-existing | File: src/tools/bim/commands/import_note/import_note.py:119 (reason: single-voice, pre-existing; separate import-write guard)
- [BLAKE] ⚪ Non-forced import checks "already exists" and then writes, so a destination created between the two is overwritten. Pre-existing | File: src/tools/bim/commands/import_note/import_note.py:155 (reason: single-voice, pre-existing race)

## Alice

[ALICE] 🟡 With `--force --remove-original`, a vault note listed through a symlink or hard link is still written over, with no warning, when the alias comes before the draft. Reproduced both link kinds; the note's text survives under its own-date name | File: src/tools/bim/commands/import_note/import_note.py:110 | Task: 5
[ALICE] 🟡 On Python 3.11 and 3.12 one listed looping symlink refuses every other input, including writes to new destinations | File: src/tools/bim/commands/import_note/import_note.py:167 | Task: 5
[ALICE] 🟡 Simplification: `_scan_protected_inputs` returns two collections where one is derivable | File: src/tools/bim/commands/import_note/import_note.py:66 | Task: 5

R1: pass
R2: pass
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

## Blake

[BLAKE] ⚪ Import write and source unlink have no error handling | File: src/tools/bim/commands/import_note/import_note.py:119 | Task: general
[BLAKE] ⚪ With --force, one listed input whose identity cannot be checked blocks forced replacement of unrelated destinations | File: src/tools/bim/commands/import_note/import_note.py:167 | Task: 1
[BLAKE] ⚪ With --force, a listed path that does not exist but equals another input's destination refuses that write | File: src/tools/bim/commands/import_note/import_note.py:153 | Task: 1
[BLAKE] ⚪ Archive, delete and edit still call Path.is_file outside any try | File: src/tools/bim/commands/archive_note/archive_note.py:45 | Task: general
[BLAKE] ⚪ Non-forced import can overwrite a destination created after the check | File: src/tools/bim/commands/import_note/import_note.py:155 | Task: general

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
B14: fail
B15: pass
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

FIX:
[BOB] 🟠 Forced imports reuse note contents read before the first write | File: src/tools/bim/commands/import_note/import_note.py:92 | Task: 5
[BOB] 🟡 A missing listed path blocks creation of that destination | File: src/tools/bim/commands/import_note/import_note.py:167 | Task: 5
[BOB] 🟡 A candidate's stat error replaces an established refusal | File: src/tools/bim/commands/import_note/import_note.py:141 | Task: 5
[BOB] 🟡 isfile hides stat errors | File: src/tools/bim/commands/import_note/import_note.py:89 | Task: 5
[BOB] 🟡 Unguarded second destination stat | File: src/tools/bim/commands/import_note/import_note.py:155 | Task: 5
[BOB] 🟡 Listed-path set rebuilt per input | File: src/tools/bim/commands/import_note/import_note.py:110 | Task: 5
[BOB] 🟡 Unreadable paths stored twice | File: src/tools/bim/commands/import_note/import_note.py:77 | Task: 5

VERIFY:
[BOB] 🟡 Eight new cases pass against the base revision | File: tests/tools/bim/test_import_note_identity.py:392 | Task: 5

KNOWN:
[BOB] ⚪ Duplicate dispatch completion records | File: docs/dev/project-management/autopilot/dispatch-metrics.jsonl:2336 | Task: general

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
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

Verdict: 12 findings
Tests: 11339 passed, 0 failed, 17 skipped (reused from last-verification.json at 0aac2a3)
