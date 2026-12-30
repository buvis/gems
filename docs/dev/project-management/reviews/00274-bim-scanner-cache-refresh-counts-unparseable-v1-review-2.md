---
prd: docs/dev/project-management/prds/wip/00274-bim-scanner-cache-refresh-counts-unparseable-v1.md
review: 2
date: 2026-12-27
head_sha: 4e205c3d696547b7d9cd4b001cd81af021693ef2
codex_thread_id: 01a2b78b-85c9-7903-9f1b-9ebf0ad2f347
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 5a864419
  carl: 8d2973f1
---

# Review: 00274-bim-scanner-cache-refresh-counts-unparseable-v1

Diff range: `3c2dd23b0fa44efbc35682b45f6331ea03ff63a9..4e205c3d696547b7d9cd4b001cd81af021693ef2`

codex_rung_guard: not fired

Carl: unavailable. The runner exited 1 twice (first run and the one retry, row ac99f6fe): copilot reports that the model gemini-3.8-flash is not available.

Bob ran on an inlined prompt: the context, the diff without the project-management files, and the four Rust files at HEAD. He resumed his cycle 1 thread.

## Review Summary

Reviewed: 3 completed tasks (incremental review of the cycle 1 rework, tasks 2 and 3)
PRDs checked: 00274-bim-scanner-cache-refresh-counts-unparseable-v1

Checked in this session at HEAD: 20 full `cargo test` runs, all passed (137 tests each; 1 of 5 failed before the rework). `uv run --no-sync mypy src/lib/ src/tools/` exits 0 (602 files). `uv run --no-sync sphinx-build -b html docs/source docs/build/html` exits 0 (pages already up to date).

Fail-first replay: skipped by the tool (the diff touches no Python test function). No tautological test shapes.

Result: both cycle 1 findings that were queued for rework (R1 and R2 of review 1) are fixed. No critical or high finding is left. Every row below has one reviewer. R3 and R4 are answered by the two checks above.

R2 was confirmed here by reading the code: `load_cached_cold` calls `collect_files_opt(directory, extensions, false)`, and its doc comment says that it does not follow symlinks. The walk predates this PRD.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | 🟡 | Six scanner tests repeat the same lock acquisition and poison recovery. Add a test-only `lock_naive_timezone()` helper returning `MutexGuard<'static, ()>` and keep the mutex private. Retain each guard for the full test. | src/rust/src/types.rs:216 | 2 | BOB |
| R2 | [1/3] | ⚪ | The docs say the run that rebuilds the cache lists an unparseable note, but the cold rebuild does not follow symlinks (src/rust/src/scanner.rs:240). Probed with a bad note behind a symlinked folder: cold filtered run 0 errors, background refresh "1 errors" (count only), unfiltered read 1 error. The walk behaviour predates this spec; only the sentence overstates it. | docs/source/tools/bim.rst:143 | docs | BLAKE |
| R3 | [1/3] | ⚪ | Prior R9 remains open. Confirm `uv run mypy src/lib/ src/tools/` exits 0. | N/A | 1 | BOB |
| R4 | [1/3] | ⚪ | Prior R10 remains open. Confirm `sphinx-build -b html docs/source docs/build/html` exits 0 with the revised wording. | docs/source/tools/bim.rst:144 | 3 | BOB |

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

[BLAKE] ⚪ The docs say the run that rebuilds the cache lists an unparseable note, but the cold rebuild does not follow symlinks (src/rust/src/scanner.rs:240). Probed with a bad note behind a symlinked folder: cold filtered run 0 errors, background refresh "1 errors" (count only), unfiltered read 1 error. The walk behaviour predates this spec; only the sentence overstates it. | File: docs/source/tools/bim.rst:143 | Task: docs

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
- [BOB] 🟡 Six scanner tests repeat the same lock acquisition and poison recovery. Add a test-only `lock_naive_timezone()` helper returning `MutexGuard<'static, ()>` and keep the mutex private. Retain each guard for the full test. | File: src/rust/src/types.rs:216 | Task: 2

VERIFY:
- [BOB] ⚪ Prior R9 remains open. Confirm `uv run mypy src/lib/ src/tools/` exits 0. | File: N/A | Task: 1
- [BOB] ⚪ Prior R10 remains open. Confirm `sphinx-build -b html docs/source docs/build/html` exits 0 with the revised wording. | File: docs/source/tools/bim.rst:144 | Task: 3

KNOWN:
- (none)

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

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 4 findings
Tests: 12085 passed, 0 failed, 17 skipped (reused from last-verification.json at c9fa76b)
