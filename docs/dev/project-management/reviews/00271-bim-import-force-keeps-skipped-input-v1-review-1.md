---
prd: docs/dev/project-management/prds/wip/00271-bim-import-force-keeps-skipped-input-v1.md
review: 1
date: 2026-12-27
head_sha: b9c9f79585760048d3be7d0c7b89f6e49dcdb469
codex_thread_id: 01a2b77a-8ae6-72d1-946c-2ef5f5a29df2
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 91f70d41
  carl: e7dab98e
---

# Review: 00271-bim-import-force-keeps-skipped-input-v1

Diff range: `a117df60a934b7b6f6ce84d0c22029b826435b16..b9c9f79585760048d3be7d0c7b89f6e49dcdb469`

codex_rung_guard: not fired

Carl: unavailable. The runner exited 1 twice (first run and the one retry): copilot reports that the model gemini-3.8-flash is not available.

Bob ran on an inlined prompt: the context, the diff without the project-management files, and two full source files at HEAD.

## Review Summary

Reviewed: 1 completed task (full review, cycle 1)
PRDs checked: 00271-bim-import-force-keeps-skipped-input-v1

Checked in this session: ruff on the two changed Python files is clean, mypy on src/tools is clean (465 files). Fail-first replay: the two force tests pass against the base, the no-force test fails against it. The replay line is merged into R5 (mech-check). No tautological test shapes.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | 🟡 | With `--force`, a readable existing destination that is also listed as an input is not replaced. This contradicts must-have 3 and the PRD test "same setup with a readable destination; the file is replaced". Reproduced with `[<id>.md, writer]`: the destination is unchanged, `success` is False, and the warning is "is an input of this import". The shipped test passes only `[writer]` (tests/tools/bim/test_import_note_skipped_unreadable.py:76), so it avoids the specified case. CHANGELOG.md:52 documents the protection as intended, so the PRD and that behavior conflict | src/tools/bim/commands/import_note/import_note.py:152 | 1 | BLAKE |
| R2 | [1/3] | 🟡 | With `--force`, one listed input that cannot be stat'ed (unsearchable parent folder, or a symlink loop) blocks overwriting an unrelated, readable, unlisted destination. Reproduced both cases: the valid note fails with `writer.md: [Errno 13]` or `[Errno 62]` naming the other file, nothing is imported, and `success` is False. `_is_any_of` re-raises for any candidate once the destination exists. No data is lost, but `--force` no longer does its job for that batch | src/tools/bim/commands/import_note/import_note.py:181 | 1 | BLAKE |
| R3 | [1/3] | 🟡 | The non-force path scans every listed input for each destination and reads matching destinations again. An unrelated symlink loop can replace the required warning with a resolution error. Remove the early return in `_scan_unreadable_inputs`, update its docstring, and delete both `is_unforced_input` blocks as Task 1 specifies. | src/tools/bim/commands/import_note/import_note.py:138 | 1 | BOB |
| R4 | [1/3] | 🟡 | The new destination read can forget an earlier read failure. If the skipped file becomes readable before the collision, the command reports `already exists` instead of the required warning. Add a regression test with a transient read failure and preserve the skipped path in `unreadable_paths`. | src/tools/bim/commands/import_note/import_note.py:146 | 1 | BOB |
| R5 | [1/3] | 🟡 | Four parameterized force cases pass against the base revision. Task 1 explicitly requires these existing-behavior checks because commit `0dab13fa` already protects forced imports. Both non-force regression cases fail against the base as intended. | tests/tools/bim/test_import_note_skipped_unreadable.py:48 | 1 | BOB, mech-check |

## Alice

[ALICE] ✅ No issues found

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

[BLAKE] 🟡 With `--force`, a readable existing destination that is also listed as an input is not replaced. This contradicts must-have 3 and the PRD test "same setup with a readable destination; the file is replaced". Reproduced with `[<id>.md, writer]`: the destination is unchanged, `success` is False, and the warning is "is an input of this import". The shipped test passes only `[writer]` (tests/tools/bim/test_import_note_skipped_unreadable.py:76), so it avoids the specified case. CHANGELOG.md:52 documents the protection as intended, so the PRD and that behavior conflict | File: src/tools/bim/commands/import_note/import_note.py:152 | Task: import guard test
[BLAKE] 🟡 With `--force`, one listed input that cannot be stat'ed (unsearchable parent folder, or a symlink loop) blocks overwriting an unrelated, readable, unlisted destination. Reproduced both cases: the valid note fails with `writer.md: [Errno 13]` or `[Errno 62]` naming the other file, nothing is imported, and `success` is False. `_is_any_of` re-raises for any candidate once the destination exists. No data is lost, but `--force` no longer does its job for that batch | File: src/tools/bim/commands/import_note/import_note.py:181 | Task: import guard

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
B12: pass
B13: pass
B14: pass
B15: pass
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

FIX:
- [BOB] 🟡 The non-force path scans every listed input for each destination and reads matching destinations again. An unrelated symlink loop can replace the required warning with a resolution error. Remove the early return in `_scan_unreadable_inputs`, update its docstring, and delete both `is_unforced_input` blocks as Task 1 specifies. | File: src/tools/bim/commands/import_note/import_note.py:138 | Task: 1
- [BOB] 🟡 The new destination read can forget an earlier read failure. If the skipped file becomes readable before the collision, the command reports `already exists` instead of the required warning. Add a regression test with a transient read failure and preserve the skipped path in `unreadable_paths`. | File: src/tools/bim/commands/import_note/import_note.py:146 | Task: 1

VERIFY:
- (none)

KNOWN:
- [BOB] 🟡 Four parameterized force cases pass against the base revision. Task 1 explicitly requires these existing-behavior checks because commit `0dab13fa` already protects forced imports. Both non-force regression cases fail against the base as intended. | File: tests/tools/bim/test_import_note_skipped_unreadable.py:48 | Task: 1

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

Verdict: 5 findings
Tests: 12085 passed, 0 failed, 17 skipped (reused from last-verification.json at d37a95e)
