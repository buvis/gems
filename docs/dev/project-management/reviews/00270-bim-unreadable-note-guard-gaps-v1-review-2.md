---
prd: docs/dev/project-management/prds/wip/00270-bim-unreadable-note-guard-gaps-v1.md
review: 2
date: 2026-12-27
head_sha: fe5d2d54e2ff8730fd97957e3767b15e1d319e74
codex_thread_id: 01a2b75f-d871-7863-8888-afd7f3a9c949
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: a73a1308
  carl: 4b835ffb
---

# Review: 00270-bim-unreadable-note-guard-gaps-v1

Diff range: `b5224d828052b39bcb126a7bcaaa016168b8fc6f..fe5d2d54e2ff8730fd97957e3767b15e1d319e74`

codex_rung_guard: not fired

Carl: unavailable. The runner exited 1 twice (first run and the one retry): copilot reports that the model gemini-3.8-flash is not available.

Bob ran on an inlined prompt: the context, the diff without the project-management files, and four full files at HEAD. He resumed his cycle 1 thread.

## Review Summary

Reviewed: 5 completed tasks (incremental review of the cycle 1 rework, tasks 2 to 5)
PRDs checked: 00270-bim-unreadable-note-guard-gaps-v1

Checked in this session: ruff on src/tools/bim and tests/tools/bim is clean, mypy on src/tools is clean (465 files). Fail-first replay: 10 touched tests ran, 3 failed against the base and 7 passed. No tautological test shapes.

Result: the four cycle 1 findings that were queued for rework are fixed (R1 to R4 of review 1). No critical or high finding is left. Every row below has one reviewer.

R1 was confirmed here by reading the code: `check_zettel_exists` calls `per_issuer.is_file()` with no guard, and `audit.py:78` turns the error into one failed audit. So on Python 3.11 to 3.13 the CLI stops with a failure message before it reaches the new skip in migrate_layout.py. No file moves and there is no traceback, but the second changelog line describes a skip that a CLI user does not normally get.

The one VERIFY item (R7) is not queued: it names no runnable command line.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | 🟡 | CHANGELOG says `bim doc migrate-layout` skips a note whose per-issuer target folder cannot be searched, but the CLI never gets that far. The audit that builds the legacy list calls `per_issuer.is_file()` unguarded, so `CommandAudit` returns `audit failed: denied` (probed with a monkeypatched `PermissionError`). Nothing moves, and by reading `doc_cli.py:245-247` the command exits 0. The PRD limits its requirement to `_read_frontmatter`'s own check, so this is outside the required behaviour | src/tools/bim/commands/doc/audit/pdf_checks.py:132 | general | BLAKE |
| R2 | [1/3] | 🟡 | The source-permission test checks the migration count and disappearance of both valid sources, but does not check their destinations. Assert that `o2/a.invoice.md` and `cez-as/c.invoice.md` exist, as the adjacent decoding test does. | tests/tools/bim/doc/test_migrate_layout.py:234 | 5 | BOB |
| R3 | [1/3] | 🟡 | The new migration test duplicates `_deny_is_file` from `test_note_file_guard.py:47`. Move that helper into `tests/tools/bim/unreadable_note_helpers.py` and reuse it in both files. | tests/tools/bim/doc/test_migrate_layout.py:216 | 5 | BOB |
| R4 | [1/3] | 🟡 | The interactive import test uses plain text, so removing `escape(problem)` would leave it green. Add a case with `PermissionError("[denied]")` and assert that the console receives escaped markup. | tests/tools/bim/test_note_file_guard.py:211 | 2 | BOB |
| R5 | [1/3] | 🟡 | The replay shows `test_unsearchable_legacy_note_is_skipped_and_other_files_move` passes against the incremental base. Task 5 adds coverage for a guard already implemented in cycle 1, so failure against this base is outside the task's purpose. | tests/tools/bim/doc/test_migrate_layout.py:206 | 5 | BOB, mech-check |
| R6 | [1/3] | 🟡 | Six existing batch parameters pass against the incremental base. Their implementations were fixed in cycle 1. Only the new import parameter exercises this cycle's production change, and it failed against the base. | tests/tools/bim/test_note_file_guard.py:192 | 4 | BOB, mech-check |
| R7 | [1/3] | ⚪ | The interactive import test stops at the helper. The supplied CLI caller example discards its return value. Invoke `runner.invoke(cli, ["import", str(vault.a)])` under the same permission patch and confirm exit 1, one diagnostic and no traceback. | tests/tools/bim/test_note_file_guard.py:217 | 2 | BOB |

### Auto-dismissed (ledger)

- [BLAKE] ⚪ The Phase 1 acceptance command `rg -c "migrate-layout skips a legacy note" CHANGELOG.md` matches nothing. The changelog text the PRD mandates has a backtick between `migrate-layout` and `skips`, and the line is present as mandated, so the PRD's check is wrong and no code change is needed | File: CHANGELOG.md:38 — the PRD's own check command is wrong; the changelog entry matches the PRD text, so no file needs a change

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

[BLAKE] 🟡 CHANGELOG says `bim doc migrate-layout` skips a note whose per-issuer target folder cannot be searched, but the CLI never gets that far. The audit that builds the legacy list calls `per_issuer.is_file()` unguarded, so `CommandAudit` returns `audit failed: denied` (probed with a monkeypatched `PermissionError`). Nothing moves, and by reading `doc_cli.py:245-247` the command exits 0. The PRD limits its requirement to `_read_frontmatter`'s own check, so this is outside the required behaviour | File: src/tools/bim/commands/doc/audit/pdf_checks.py:132 | Task: general
[BLAKE] ⚪ The Phase 1 acceptance command `rg -c "migrate-layout skips a legacy note" CHANGELOG.md` matches nothing. The changelog text the PRD mandates has a backtick between `migrate-layout` and `skips`, and the line is present as mandated, so the PRD's check is wrong and no code change is needed | File: CHANGELOG.md:38 | Task: 1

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

FIX:
- [BOB] 🟡 The source-permission test checks the migration count and disappearance of both valid sources, but does not check their destinations. Assert that `o2/a.invoice.md` and `cez-as/c.invoice.md` exist, as the adjacent decoding test does. | File: tests/tools/bim/doc/test_migrate_layout.py:234 | Task: 5
- [BOB] 🟡 The new migration test duplicates `_deny_is_file` from `test_note_file_guard.py:47`. Move that helper into `tests/tools/bim/unreadable_note_helpers.py` and reuse it in both files. | File: tests/tools/bim/doc/test_migrate_layout.py:216 | Task: 5
- [BOB] 🟡 The interactive import test uses plain text, so removing `escape(problem)` would leave it green. Add a case with `PermissionError("[denied]")` and assert that the console receives escaped markup. | File: tests/tools/bim/test_note_file_guard.py:211 | Task: 2

VERIFY:
- [BOB] ⚪ The interactive import test stops at the helper. The supplied CLI caller example discards its return value. Invoke `runner.invoke(cli, ["import", str(vault.a)])` under the same permission patch and confirm exit 1, one diagnostic and no traceback. | File: tests/tools/bim/test_note_file_guard.py:217 | Task: 2

KNOWN:
- [BOB] 🟡 The replay shows `test_unsearchable_legacy_note_is_skipped_and_other_files_move` passes against the incremental base. Task 5 adds coverage for a guard already implemented in cycle 1, so failure against this base is outside the task's purpose. | File: tests/tools/bim/doc/test_migrate_layout.py:206 | Task: 5
- [BOB] 🟡 Six existing batch parameters pass against the incremental base. Their implementations were fixed in cycle 1. Only the new import parameter exercises this cycle's production change, and it failed against the base. | File: tests/tools/bim/test_note_file_guard.py:192 | Task: 4

R1: fail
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
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 7 findings
Tests: 12073 passed, 0 failed, 17 skipped (reused from last-verification.json at af9b583)
