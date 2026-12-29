---
prd: docs/dev/project-management/prds/wip/00270-bim-unreadable-note-guard-gaps-v1.md
review: 1
date: 2026-12-27
head_sha: b5224d828052b39bcb126a7bcaaa016168b8fc6f
codex_thread_id: 01a2b75f-d871-7863-8888-afd7f3a9c949
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 94b44fa0
  carl: 02710d28
---

# Review: 00270-bim-unreadable-note-guard-gaps-v1

Diff range: `fb308c9e0da6f04dec75943085c52c12e08fead7..b5224d828052b39bcb126a7bcaaa016168b8fc6f`

codex_rung_guard: not fired

Carl: unavailable. The runner exited 1 twice (first run and the one retry): copilot reports that the model gemini-3.8-flash is not available.

Bob ran on an inlined prompt: the context, the diff without the project-management files, and four full source files at HEAD.

## Review Summary

Reviewed: 1 completed task (full review, cycle 1)
PRDs checked: 00270-bim-unreadable-note-guard-gaps-v1

Checked in this session: ruff on src/tools/bim and tests/tools/bim is clean, mypy on src/tools is clean (465 files). Fail-first replay: 17 touched tests ran, all 17 failed against the base. No tautological test shapes.

Consolidation: the script's output was merged further by hand. Three rows (one each from ALICE, BLAKE and BOB) named the same missing migrate-layout test and became R3. BLAKE's row on the missing `import` test case became part of R2, whose fix already asks for that case.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟠 | Interactive `bim import <path>` (the default, with no --tags, --force or --remove-original) still calls bare `path_note.is_file()`, so on Python 3.11-3.13 a note in an unsearchable folder ends in a PermissionError traceback. This breaks the must-have requirement for `import` and makes the new CHANGELOG line false. Reproduced with an injected PermissionError. Fix: in `_read_import_source`, use `if (problem := note_file_problem(path_note)) is not None:`, then `console.failure(escape(problem))` and keep `return False`; add a test | src/tools/bim/shared/import_helpers.py:104 | 1 | ALICE, BLAKE |
| R2 | [3/3] | 🟡 | Scripted `bim import` reports `<path> doesn't exist` for an unsearchable note, because `os.path.isfile` returns False on a stat error. The PRD requires the warning `<name>: <error>` for `import`. There is no traceback and the batch goes on, but the message is wrong. Fix: at this guard use `if (problem := note_file_problem(path)) is not None: return [], [problem], 0`, drop or reword the comment on line 80, and add `import` to the parametrized test `test_batch_skips_a_note_whose_is_file_raises` | src/tools/bim/commands/import_note/import_note.py:81 | 1 | ALICE, BLAKE, BOB |
| R3 | [3/3] | 🟡 | No test covers migrate-layout when `is_file()` raises OSError (must-have 4: skip with the helper's text, `could not read: <name>: <error>`). Reverting this guard to `if not source.is_file():` would fail no test. Add an apply test in `TestMigrateLayoutUnreadable` that raises `PermissionError("denied")` for the middle note and asserts the exact skip reason, the unchanged source and both successful moves | tests/tools/bim/doc/test_migrate_layout.py:175 | 1 | ALICE, BLAKE, BOB |
| R4 | [2/3] | 🟡 | `migrate-layout --apply` still stops with a traceback when a per-issuer target folder cannot be searched: `target.exists()` is unguarded and raises on 3.11-3.13. Reproduced with an injected PermissionError: the first note had already moved, then the run died on the second. It is not an `is_file()` site, but it is the same harm the PRD title says is fixed | src/tools/bim/commands/doc/migrate/migrate_layout.py:172 | general | BLAKE, BOB |
| R5 | [2/3] | 🟡 | The Phase 1 check `rg -c "migrate-layout skips a legacy note" CHANGELOG.md` prints nothing, not 1. The PRD's own changelog text puts a backtick after `migrate-layout`, and the implementation copied that text exactly. The defect is in the PRD check; the entry itself is correct | CHANGELOG.md:38 | general | BLAKE, BOB |
| R6 | [1/3] | 🟡 | `_read_frontmatter` catches only `yaml.YAMLError` around `safe_load`. Frontmatter with an impossible date (`d: 2024-13-45`) raises ValueError, which escapes and stops an --apply run after earlier moves. Reproduced. It is outside the PRD's listed requirements, in the same function | src/tools/bim/commands/doc/migrate/migrate_layout.py:160 | general | BLAKE |
| R7 | [1/3] | 🟡 | The Jira fixture patches all six command cases and yields a mock that no test reads. Replace it with a conditional `monkeypatch.setattr` for the sync case and remove the unused fixture and `Iterator` import | tests/tools/bim/test_note_file_guard.py:171 | 1 | BOB |
| R8 | [1/3] | ⚪ | `_Vault` repeats the `show`, `delete`, `edit` and `archive` command builders of `_Batch` in tests/tools/bim/test_unreadable_note_batch.py:47; a shared helper would remove the second copy | tests/tools/bim/test_note_file_guard.py:106 | 1 | ALICE |
| R9 | [1/3] | ⚪ | Cannot statically verify the lint and type-check gates. Confirm zero exit codes from `uv run ruff check src/tools/bim tests/tools/bim` and `uv run mypy src/tools/` | N/A | 1 | BOB |

## Alice

[ALICE] 🟠 Interactive `bim import <path>` still calls bare `path_note.is_file()`, so on Python 3.11-3.13 a note in an unsearchable folder ends in a PermissionError traceback. The PRD site list and the task premise only checked import_note.py | File: src/tools/bim/shared/import_helpers.py:104 | Task: 1
[ALICE] 🟡 Scripted `bim import` reports `<path> doesn't exist` for an unsearchable note, because `os.path.isfile` returns False on a stat error. The PRD requires `<name>: <error>` | File: src/tools/bim/commands/import_note/import_note.py:81 | Task: 1
[ALICE] 🟡 No test covers migrate-layout when `is_file()` raises OSError (must-have 4) | File: src/tools/bim/commands/doc/migrate/migrate_layout.py:148 | Task: 1
[ALICE] ⚪ `_Vault` repeats the command builders of `_Batch` in tests/tools/bim/test_unreadable_note_batch.py:47 | File: tests/tools/bim/test_note_file_guard.py:106 | Task: 1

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

[BLAKE] 🟡 Plain `bim import <path>` still calls `path_note.is_file()` with no guard, so PermissionError escapes as a traceback on Python 3.11-3.13. Reproduced with an injected PermissionError | File: src/tools/bim/shared/import_helpers.py:104 | Task: general
[BLAKE] 🟡 Scripted and batch `bim import` never uses `note_file_problem`; an unsearchable note is reported as "<path> doesn't exist" | File: src/tools/bim/commands/import_note/import_note.py:81 | Task: general
[BLAKE] 🟡 `migrate-layout --apply` still stops with a traceback when a per-issuer target folder cannot be searched. Reproduced with an injected PermissionError | File: src/tools/bim/commands/doc/migrate/migrate_layout.py:172 | Task: general
[BLAKE] 🟡 `_read_frontmatter` lets the ValueError of an impossible YAML date escape. Reproduced | File: src/tools/bim/commands/doc/migrate/migrate_layout.py:160 | Task: general
[BLAKE] 🟡 `test_batch_skips_a_note_whose_is_file_raises` leaves out `import` | File: tests/tools/bim/test_note_file_guard.py:177 | Task: general
[BLAKE] ⚪ No test makes `is_file()` raise inside `migrate-layout` | File: tests/tools/bim/doc/test_migrate_layout.py:175 | Task: general
[BLAKE] ⚪ The Phase 1 changelog check in the PRD cannot match the PRD's own changelog text | File: CHANGELOG.md:38 | Task: general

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
B12: pass
B13: pass
B14: fail
B15: fail
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

FIX:
- [BOB] 🟡 The migration test covers decoding errors but never exercises the new `is_file()` error branch. Add an apply test that raises `PermissionError("denied")` for the middle note and asserts the exact skip reason, unchanged source and both successful moves. | File: tests/tools/bim/doc/test_migrate_layout.py:176 | Task: 1
- [BOB] 🟡 The Jira fixture patches all six command cases and yields a mock that no test reads. Replace it with a conditional `monkeypatch.setattr` for the sync case and remove the unused fixture and `Iterator` import. | File: tests/tools/bim/test_note_file_guard.py:171 | Task: 1
- [BOB] 🟡 The prescribed changelog check omits the closing Markdown backtick after `migrate-layout`, so it cannot match the required entry. | File: CHANGELOG.md:38 | Task: general

VERIFY:
- [BOB] ⚪ Cannot statically verify the lint and type-check gates. (Both ran clean in this session.) | File: N/A | Task: 1

KNOWN:
- [BOB] ⚪ Import reports an inaccessible input as missing because `os.path.isfile` suppresses filesystem errors. The task explicitly excludes this existing implementation despite the original PRD's uniform warning requirement. | File: src/tools/bim/commands/import_note/import_note.py:81 | Task: general
- [BOB] ⚪ An inaccessible destination directory can still abort migration when `target.exists()` raises `PermissionError` on Python 3.11-3.13. This pre-existing destination check falls outside the specified source-file guards. | File: src/tools/bim/commands/doc/migrate/migrate_layout.py:172 | Task: general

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
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 9 findings
Tests: 12069 passed, 0 failed, 17 skipped (reused from last-verification.json at 8fe66bc)
