---
prd: docs/dev/project-management/prds/wip/00210-archive-deletes-already-archived-note-v2.md
review: 4
date: 2026-12-25
head_sha: 54de90c593a75b2b33ae08f97e6b347d20db6831
codex_thread_id: 01a29fac-445c-7672-8b84-4158821f6f0a
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: cfbc0f99
  carl: ce3a4338
---

# Review: 00210-archive-deletes-already-archived-note-v2

Diff range: `7234393af245ccaac0f7cc7abac699f5086eaa8e..HEAD`

codex_rung_guard: not fired

## Review Summary

Incremental review of the cycle 3 rework. Alice, Blake (blind) and Bob (Codex) ran. Carl failed twice (exit 1): copilot reports that model gemini-3.8-flash is not available.

No CRITICAL or HIGH finding.

Consolidation was corrected by hand: the script kept Alice's finding and Bob's second finding apart because they name different files. Both report the same missing test (refusal when the destination exists and a listed path cannot be resolved), so they are one row, R2.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | 🟡 | The new exception handler also suppresses resolution failures for the active source when the destination is absent | src/tools/bim/commands/import_note/import_note.py:160 | 7 | BOB |
| R2 | [2/3] | 🟡 | No test covers the re-raise branch of the resolve guard: an existing destination with a listed path that cannot be resolved must be refused; OSError is not exercised | tests/tools/bim/test_import_note_identity.py:484 | 7 | BOB, ALICE |
| R4 | [1/3] | ⚪ | Forced-import refusals, the interactive new id and bracket rendering go beyond the PRD | src/tools/bim/commands/import_note/import_note.py:141 | general | BLAKE |
| R5 | [1/3] | ⚪ | Interactive import reads the source once; edits made while prompts are open are lost on removal. Pre-existing | src/tools/bim/shared/import_helpers.py:102 | general | BLAKE |
| R6 | [1/3] | ⚪ | Unreleased changelog entries partly repeat claims | CHANGELOG.md:37 | 1 | BLAKE |
| R7 | [1/3] | ⚪ | No test drives the API import action through an alias | tests/tools/bim/test_serve_actions.py:24 | 1 | BLAKE |

### Auto-dismissed (ledger)

- [BLAKE] 🟡 Write and remove errors on the scripted import path are not handled. Pre-existing | File: src/tools/bim/commands/import_note/import_note.py:110 (reason: single-voice, pre-existing; recorded in 00210-source-followups.md as a separate import-write guard)
- [BLAKE] ⚪ --force writes over a vault note listed through an alias when the alias comes first | File: src/tools/bim/commands/import_note/import_note.py:101 (reason: deliberate fail-safe, recorded in the assumptions ledger)
- [BLAKE] ⚪ One uncheckable listed path blocks every forced overwrite | File: src/tools/bim/commands/import_note/import_note.py:165 (reason: single-voice; refusing on a failed stat is the safe side)
- [BLAKE] ⚪ A missing listed path equal to another input's destination blocks that import | File: src/tools/bim/commands/import_note/import_note.py:166 (reason: deliberate fail-safe, recorded in the assumptions ledger)
- [BLAKE] ⚪ Front matter `id: [1]` raises TypeError and aborts the batch | File: src/tools/bim/commands/import_note/import_note.py:70 (reason: single-voice, pre-existing; recorded in 00210-source-followups.md as a separate import-write guard)

## Alice

[ALICE] ⚪ No test covers the re-raise branch of the new resolve guard (destination exists, listed path cannot be resolved): replacing `raise` with `continue` in memory leaves all 283 import tests passing. On Python 3.11 and 3.12 this branch is what refuses the overwrite for a looping listed symlink. A loop cannot be the existing destination, so a regression would break the refusal contract without losing data | File: src/tools/bim/commands/import_note/import_note.py:165 | Task: 5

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

[BLAKE] 🟡 Write and remove errors on the scripted import path are not handled | File: src/tools/bim/commands/import_note/import_note.py:110 | Task: general
[BLAKE] ⚪ --force writes over a vault note listed through an alias when the alias comes first | File: src/tools/bim/commands/import_note/import_note.py:101 | Task: general
[BLAKE] ⚪ One uncheckable listed path blocks every forced overwrite of an unrelated destination | File: src/tools/bim/commands/import_note/import_note.py:165 | Task: general
[BLAKE] ⚪ A missing listed path equal to another input's destination blocks that import | File: src/tools/bim/commands/import_note/import_note.py:166 | Task: general
[BLAKE] ⚪ Behaviour beyond the PRD | File: src/tools/bim/commands/import_note/import_note.py:141 | Task: general
[BLAKE] ⚪ Interactive source is read once and unlinked after prompts | File: src/tools/bim/shared/import_helpers.py:102 | Task: general
[BLAKE] ⚪ Front matter `id: [1]` raises TypeError and aborts the batch | File: src/tools/bim/commands/import_note/import_note.py:70 | Task: general
[BLAKE] ⚪ Unreleased changelog entries partly repeat claims | File: CHANGELOG.md:37 | Task: 1
[BLAKE] ⚪ No test drives the API import action through an alias | File: tests/tools/bim/test_serve_actions.py:24 | Task: 1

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
B14: fail
B15: pass
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

FIX:
[BOB] 🟡 The new exception handler also suppresses resolution failures for the active source when the destination is absent | File: src/tools/bim/commands/import_note/import_note.py:160 | Task: 7
[BOB] 🟡 The new symlink-loop test covers only an absent destination and RuntimeError | File: tests/tools/bim/test_import_note_identity.py:484 | Task: 7

VERIFY:
- (none)

KNOWN:
- (none)

Cycle 3 R1 and R2 are resolved for their reported reproductions.

R1: fail
R2: pass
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

Verdict: 6 findings
Tests: 11343 passed, 0 failed, 17 skipped (suite run this cycle)
