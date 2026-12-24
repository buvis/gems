---
prd: docs/dev/project-management/prds/wip/00210-archive-deletes-already-archived-note-v2.md
review: 2
date: 2026-12-24
head_sha: 6e7740ba684811e3ec101ef8e1fb64f48bfb0911
codex_thread_id: 01a29fac-445c-7672-8b84-4158821f6f0a
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: 36f2dec7
  carl: 59f84d8f
---

# Review: 00210-archive-deletes-already-archived-note-v2

Diff range: `cfdb09e215440a7b42aeb69d4f42faefab8d1958..6e7740ba684811e3ec101ef8e1fb64f48bfb0911`

codex_rung_guard: not fired

## Review Summary

Incremental review of the cycle 1 rework. Alice, Blake (blind) and Bob (Codex) ran. Carl failed twice: copilot reports that model gemini-3.8-flash is not available (exit 1). Release gate at the reviewed commit: 11305 passed, 0 failed, 17 skipped. cargo test: 110 passed. mypy: 599 files clean. pre-commit all-files: passed.

The consolidation script auto-dismissed Blake's HIGH finding (R13) against the unrelated ledger entry "check-then-replace race". That match is wrong, so the row is restored here. The coordinator reproduced R13 at the reviewed commit: `[draft, vault note]` with `--force --remove-original` loses the vault note's text, reports success, and warns that the note "is left unchanged". The overwrite also happens at the merge base, so it is not a regression. The assumptions ledger records a narrow form of it as out of scope; that was an implementer assumption, not a user decision.

R2 was confirmed by reading only. It needs one `samefile` call to fail with an error other than "not found" and a later one to succeed.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | ⚪ | The assumptions ledger is stale: it says two ordinary inputs with the same id still overwrite each other under --force, which b14b03d7 made false, and that without --force the "already exists" refusal covers the case, which now reports "already written by this import" | docs/dev/project-management/meta/assumptions.md:10 | 2 | ALICE, BOB |
| R13 | [1/3] | 🟠 | A forced batch can destroy a readable source that is another input's destination, and reports it as left unchanged | src/tools/bim/commands/import_note/import_note.py:76 | 1 | BLAKE |
| R2 | [1/3] | 🟠 | The pre-scan silently discards every OSError from samefile(). A one-shot identity failure lets an earlier same-id writer overwrite an in-place input | src/tools/bim/commands/import_note/import_note.py:79 | 2 | BOB |
| R3 | [1/3] | 🟡 | The samestat-any expression is written three times; replace with one helper | src/tools/bim/commands/import_note/import_note.py:137 | 2 | ALICE |
| R4 | [1/3] | 🟡 | The written-destination refusal also applies without --force and changes the existing warning for a second same-id input | src/tools/bim/commands/import_note/import_note.py:149 | 2 | BOB |
| R5 | [1/3] | 🟡 | Every existing destination re-stats all written destinations (quadratic), and one inaccessible previous output blocks siblings | src/tools/bim/commands/import_note/import_note.py:141 | 2 | BOB |
| R6 | [1/3] | 🟡 | The _self_source helper duplicates setup kept in the interactive identity test | tests/tools/bim/test_import_note_identity.py:267 | 2 | BOB |
| R7 | [1/3] | 🟡 | 16 touched tests pass against the previous revision; check that the malformed-alias assertions can fail | tests/tools/bim/test_import_note_identity.py:114 | 4 | BOB, mech-check |
| R8 | [1/3] | 🟡 | The second formatter call after an accepted id change has no ValueError handler | src/tools/bim/shared/import_helpers.py:89 | general | BOB |
| R9 | [1/3] | ⚪ | Without --force the second same-id input now gets the "already written" warning, and no test covers it | src/tools/bim/commands/import_note/import_note.py:149 | 2 | ALICE |
| R10 | [1/3] | ⚪ | An OSError from the write or unlink is not caught and stops the batch. Predates the change | src/tools/bim/commands/import_note/import_note.py:113 | general | BLAKE |
| R11 | [1/3] | ⚪ | The two TestImportWritesEachNoteOnce tests omit the parser fixture | tests/tools/bim/test_import_note_identity.py:302 | 1 | BOB |
| R12 | [1/3] | ⚪ | A readable vault input stored under a different name from its id can still be overwritten by another input | docs/dev/project-management/meta/assumptions.md:9 | general | BOB |

### Auto-dismissed (ledger)

- [BLAKE] ⚪ Without `--force`, the existence check and the replacing write are separate steps (check-then-act), so a destination created between them is silently overwritten. Predates the change | File: src/tools/bim/commands/import_note/import_note.py:155 (reason: single-voice, pre-existing race)

## Alice

[ALICE] 🟡 Simplification: the samestat-any expression is written three times; replace with one helper | File: src/tools/bim/commands/import_note/import_note.py:137 | Task: 2
[ALICE] ⚪ Without --force, a second input with the same id now reports "already written by this import" instead of "already exists"; no test covers it | File: src/tools/bim/commands/import_note/import_note.py:149 | Task: 2
[ALICE] ⚪ The assumptions ledger is stale | File: docs/dev/project-management/meta/assumptions.md:10 | Task: 2

R1: fail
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

[BLAKE] 🟠 `bim import --force` can destroy a readable source that is another input's destination. Reproduced direct, through a symlink and through a case alias | File: src/tools/bim/commands/import_note/import_note.py:76 | Task: 1
[BLAKE] ⚪ An OSError from the destination write or unlink is not caught. Predates the change | File: src/tools/bim/commands/import_note/import_note.py:113 | Task: general
[BLAKE] ⚪ Without --force the existence check and the write are separate steps. Predates the change | File: src/tools/bim/commands/import_note/import_note.py:155 | Task: general

B1: fail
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
B12: fail
B13: pass
B14: fail
B15: pass
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

FIX:
[BOB] 🟠 The pre-scan silently discards every OSError from samefile() | File: src/tools/bim/commands/import_note/import_note.py:79 | Task: 2
[BOB] 🟡 The is_written refusal also applies without --force | File: src/tools/bim/commands/import_note/import_note.py:149 | Task: 2
[BOB] 🟡 Quadratic stat work over written destinations | File: src/tools/bim/commands/import_note/import_note.py:141 | Task: 2
[BOB] 🟡 _self_source duplicates setup in the interactive identity test | File: tests/tools/bim/test_import_note_identity.py:267 | Task: 2
[BOB] ⚪ The recorded assumption about same-id inputs is stale | File: docs/dev/project-management/meta/assumptions.md:10 | Task: 2

VERIFY:
[BOB] 🟡 16 passing cases against the previous revision; check the malformed-alias assertions can fail | File: tests/tools/bim/test_import_note_identity.py:114 | Task: 4
[BOB] 🟡 No visible ValueError handler on the second formatter call | File: src/tools/bim/shared/import_helpers.py:89 | Task: general
[BOB] ⚪ Two new tests omit the parser fixture | File: tests/tools/bim/test_import_note_identity.py:302 | Task: 1

KNOWN:
[BOB] ⚪ A misnamed vault input can still be overwritten by another input | File: docs/dev/project-management/meta/assumptions.md:9 | Task: general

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

Verdict: 13 findings
Tests: 11305 passed, 0 failed, 17 skipped (suite run this cycle)
