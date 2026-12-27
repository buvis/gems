---
prd: docs/dev/project-management/prds/wip/00210-archive-deletes-already-archived-note-v2.md
review: 1
date: 2026-12-22
head_sha: cfdb09e215440a7b42aeb69d4f42faefab8d1958
codex_thread_id: 01a29fac-445c-7672-8b84-4158821f6f0a
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: disabled
  eve: disabled
dispatch_rows:
  bob: f7759c72
---

# Review: 00210-archive-deletes-already-archived-note-v2

Diff range: `afd3ed24fa777ffe9cb6d8cee4b28e4272ec01ac..cfdb09e215440a7b42aeb69d4f42faefab8d1958`

codex_rung_guard: not fired

## Review Summary

Reviewed the one completed task. Alice (Claude subagent), Blake (blind, PRD only) and Bob (Codex) ran. Carl was not run: no frontend change. The review diff excludes work-management files. Bob's prompt was inlined. The context pack was built. The release gate passed at the reviewed commit: 11271 passed, 0 failed, 17 skipped. Separately, cargo test passed (110), mypy passed (599 files), and pre-commit all-files passed. A whole-repo `ruff check .` reports files under docs/dev/project-management and one ARG002 in hatch_build.py; this branch changes neither, and the configured hook on src/ and tests/ passes.

v1 carryover: R1, R3 and R9 are resolved. R10 is open (this table, R2). R2 and R6 of v1 are accepted follow-ups outside this PRD.

The coordinator reproduced R1 and R4 at the reviewed commit. Direct and case-alias: the listed vault note is overwritten and the warning says it was left unchanged. Hard link: the other input's content is lost with no warning. Two ordinary inputs with one id also lose one; that is general `--force` behaviour and outside this PRD.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟠 | A forced batch can still overwrite a readable source and report it as left unchanged, when a sibling input with the same id is processed first. Only unreadable inputs are protected from a sibling's write | src/tools/bim/commands/import_note/import_note.py:112 | 1 | ALICE, BLAKE |
| R2 | [2/3] | ⚪ | Carryover R10 is still open. The malformed-alias warning assertion is satisfied by the writer's protection warning alone | tests/tools/bim/test_import_note_identity.py:104 | 1 | ALICE, BOB |
| R3 | [2/3] | ⚪ | The bim import docs do not say that a source already at its destination is left unchanged even with --force | docs/source/tools/bim.rst:396 | 1 | ALICE, BLAKE |
| R4 | [1/3] | 🟠 | Same order dependence with a hard-link alias: the other input is written, removed, and then overwritten by the alias | src/tools/bim/commands/import_note/import_note.py:93 | 1 | BLAKE |
| R5 | [1/3] | 🟡 | The new readable-alias tests give every sibling a different destination, so batch order is never exercised against the protected note | tests/tools/bim/test_import_note_identity.py:66 | 1 | BLAKE |
| R6 | [1/3] | 🟡 | Interactive import swallows FileNotFoundError from either operand of samefile | src/tools/bim/shared/import_helpers.py:112 | 1 | BOB |
| R7 | [1/3] | 🟡 | Eight identity cases pass against the base revision | tests/tools/bim/test_import_note_identity.py:195 | 1 | BOB, mech-check |
| R8 | [1/3] | 🟡 | Eight preservation cases pass against the base revision | tests/tools/bim/test_import_note_preservation.py:174 | 1 | BOB, mech-check |
| R9 | [1/3] | ⚪ | No test drives the interactive identity-check failure | src/tools/bim/shared/import_helpers.py:112 | 1 | ALICE |
| R10 | [1/3] | ⚪ | The nested try in the interactive identity check can be flattened | src/tools/bim/shared/import_helpers.py:108 | 1 | ALICE |
| R11 | [1/3] | ⚪ | v1 R2: Deleted and Formatted success toasts still render markup | src/tools/bim/tui/query.py:202 | general | ALICE |
| R12 | [1/3] | ⚪ | v1 R6: a test comment still says the Rust backend accepts malformed YAML | tests/lib/zettel/infrastructure/persistence/test_markdown_zettel_repository_reader.py:34 | general | ALICE |
| R13 | [1/3] | ⚪ | Interactive import writes content formatted before an accepted id change. Pre-existing, found by reading | src/tools/bim/shared/import_helpers.py:94 | general | BLAKE |
| R14 | [1/3] | ⚪ | Import without --force checks is_file and then replaces, so a destination created between the two is overwritten | src/tools/bim/commands/import_note/import_note.py:119 | general | BLAKE |
| R15 | [1/3] | 🟡 | Scripted import does not guard the write or the source removal, so an OSError aborts the batch. Pre-existing | src/tools/bim/commands/import_note/import_note.py:93 | general | BLAKE |

## Alice

[ALICE] 🟠 A forced batch can still overwrite a readable source and report it as left unchanged. Reproduced with `[<vault>/<id>.md, inbox/other.md with the same id]` and `force=True, remove_original=True`, in both orders. This predates this diff, is CLI-only, and needs `--force` and an id collision. Fix by also adding a self-destination source to the protected set before any write | File: src/tools/bim/commands/import_note/import_note.py:112 | Task: 1
[ALICE] ⚪ Carryover R10 is still open | File: tests/tools/bim/test_import_note_identity.py:104 | Task: 1
[ALICE] ⚪ No test drives the interactive identity-check failure | File: src/tools/bim/shared/import_helpers.py:112 | Task: 1
[ALICE] ⚪ The import docs do not say that a source already at its destination is left unchanged even with --force | File: docs/source/tools/bim.rst:396 | Task: 1
[ALICE] ⚪ Simplification: the nested try can be flattened | File: src/tools/bim/shared/import_helpers.py:108 | Task: 1
[ALICE] ⚪ Carryover R2: success toasts still render markup | File: src/tools/bim/tui/query.py:202 | Task: general
[ALICE] ⚪ Carryover R6: stale Rust backend comment | File: tests/lib/zettel/infrastructure/persistence/test_markdown_zettel_repository_reader.py:34 | Task: general

R1: fail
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

[BLAKE] 🟠 Forced batch destroys a readable source that already sits at its destination when a sibling with the same id comes first. Reproduced with a direct path and with a case alias | File: src/tools/bim/commands/import_note/import_note.py:112 | Task: 1
[BLAKE] 🟠 Same order dependence with a hard-link alias. The other input's content is lost. Reproduced | File: src/tools/bim/commands/import_note/import_note.py:93 | Task: 1
[BLAKE] 🟡 The new readable-alias tests never exercise order dependence, and the changelog claim is false for those batches | File: tests/tools/bim/test_import_note_identity.py:66 | Task: 1
[BLAKE] 🟡 Scripted import does not guard the write or the source removal; an OSError aborts the batch | File: src/tools/bim/commands/import_note/import_note.py:93 | Task: general
[BLAKE] ⚪ Interactive import writes content formatted before an accepted id change. Appears pre-existing; not reproduced | File: src/tools/bim/shared/import_helpers.py:94 | Task: general
[BLAKE] ⚪ Import without --force has a check-then-replace window | File: src/tools/bim/commands/import_note/import_note.py:119 | Task: general
[BLAKE] ⚪ The import docs do not say that a source which is its own destination is refused | File: docs/source/tools/bim.rst:396 | Task: 1

B1: fail
B2: pass
B3: pass
B4: pass
B5: fail
B6: pass
B7: pass
B8: pass
B9: pass
B10: pass
B11: pass
B12: fail
B13: pass
B14: fail
B15: fail
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

FIX:
[BOB] 🟡 Interactive import swallows FileNotFoundError from either operand of samefile() | File: src/tools/bim/shared/import_helpers.py:112 | Task: 1
[BOB] ⚪ v1 R10 remains open. The malformed-alias test retains its loose warning assertion | File: tests/tools/bim/test_import_note_identity.py:77 | Task: 1

VERIFY:
[BOB] 🟡 Eight identity cases pass against the base revision | File: tests/tools/bim/test_import_note_identity.py:195 | Task: 1
[BOB] 🟡 Eight preservation cases pass against the base revision | File: tests/tools/bim/test_import_note_preservation.py:174 | Task: 1

KNOWN:
[BOB] ⚪ v1 R2 remains open. The PRD defers this presentation issue | File: src/tools/bim/tui/query.py | Task: general
[BOB] ⚪ v1 R6 remains open. The PRD defers this test comment correction | File: tests/lib/zettel/infrastructure/persistence/test_markdown_zettel_repository_reader.py | Task: general

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: fail
R11: pass
R12: pass
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 15 findings
Tests: 11271 passed, 0 failed, 17 skipped (suite run this cycle)
