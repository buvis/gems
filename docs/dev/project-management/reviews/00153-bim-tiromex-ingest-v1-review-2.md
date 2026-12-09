---
prd: docs/dev/project-management/prds/wip/00153-bim-tiromex-ingest-v1.md
review: 2
date: 2026-12-09
head_sha: c2c66b49e38ab04b70ce3df4cad3b5fa9acd4290
codex_thread_id: 01a254e8-ef12-7ee1-a3d0-966f73e8e890
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 7bda31d4
  carl: 75c27ebf
---

# Review: 00153-bim-tiromex-ingest-v1

Diff range: `e40bed3cf7928d84097df3285628c40ebb3b025e..c2c66b49e38ab04b70ce3df4cad3b5fa9acd4290`

codex_rung_guard: not fired

Autopilot run, cycle 2 (rework cap 2), incremental review scoped to the cycle 1 rework commits (`--since e40bed3c`). Loop session (`$_AUTOPILOT_LOOP` set), so a Watcher held the session open for the two CLI lanes. Consensus engine: legacy. Pack: ok. `review-stage` reported no staging errors.

Bob ran on codex with the inlined prompt (303 KB), resuming his cycle 1 thread (`--resume-thread 01a254e8`), and exited 0 with complete `R` and `D` verdict lines. Carl ran on copilot, model gemini-3.8-flash, and exited 0 with `[CARL] ✅ No issues found`.

Saved outputs: Alice's and Blake's returned text was saved verbatim except that Alice's one multi-file `File:` parenthetical (`pipeline.py:259 (same gap at :251 in _move)`) was reduced to the first path so the line parses. No finding was removed or reworded in substance.

Settled decisions: the cycle 1 ledger was passed to Alice, Bob and Carl as `--settled-ledger`, and as `--ledger --ledger-dismiss BLAKE` to consolidation. One Blake row was auto-dismissed (below).

Mechanical checks: the tautology check found no `[MECH]` line. The fail-first replay found 1 touched test in `test_move_safety.py` and 10 in `test_staging_hardening.py` passing against the base code. The `test_staging_hardening.py` line is absorbed into R13 (finders + mech-check); the `test_move_safety.py` line is R22.

Carry-forward: the cycle 1 verification-check queue (`-checks-1.json`) holds two entries, `uv run mypy src/lib/ src/tools/` and `uv run sphinx-build -b html docs/source docs/build/html`, both with `result.exit: 0`. Nothing carried forward.

Verification-check queue: Bob's VERIFY bucket is `(none)` and Eve did not run, so no `-checks-2.json` was written for this cycle.

## Review Summary

Reviewed: 14 completed tasks
PRDs checked: 00153-bim-tiromex-ingest-v1.md

### Agent Status

- Alice: ✅ Available
- Blake: ✅ Available
- Bob: ✅ Available
- Carl: ✅ Available

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/4] | 🟠 | `retry_journal` can set `runner.stopped` (`commit_journal` catches RecoveryRequiredError and sets `stopped`), but `_commit_source` and `_move` ignore it and still call `transact`. A further transaction then runs while a manifest awaits recovery. The PRD says RecoveryRequiredError stops the run with no further transaction. Fix: `if runner.stopped: return` right after `retry_journal()` in both callers. Add a test where the retried journal commit raises RecoveryRequiredError and the next source must not commit. | src/tools/bim/commands/tx/shared/pipeline.py:259 | 7 | ALICE, BOB |
| R2 | [1/4] | 🟠 | The index check still leaves two windows for losing another writer's staged change. `_begin` can accept a new index entry made after `_check_plan`, and `commit_paths` can overwrite an entry made after its final `index_blobs` call but before `git add`. The new race tests cover neither window. | src/tools/bim/shared/git_commit.py:190 | 11 | BOB |
| R3 | [1/4] | 🟠 | A matching transaction commit that lacks a planned target is treated as absent. Recovery then restores pre-transaction bytes even for files already in that commit and deletes the manifest. The new test explicitly accepts a HEAD with `a.md` committed and a worktree with its old bytes. | src/tools/bim/commands/tx/shared/staging.py:363 | 11 | BOB |
| R4 | [1/4] | 🟠 | `landed_commit` treats every `GitCommitError` from the HEAD probe as unborn HEAD. A timeout after a commit landed can send recovery down the rollback path. The new HEAD test creates an unborn branch with a dirty index, so it can pass at the preflight check without exercising a failed HEAD probe. | src/tools/bim/shared/git_commit.py:169 | 11 | BOB |
| R5 | [1/4] | 🟡 | `_move` has no GitCommitError guard. `move_writes` calls `blocked_targets`, which calls `dirty_paths`, which raises GitCommitError on a git failure. `_move` and `CommandTxIngest.execute` catch only StateError, ApplyError, RecordPendingError and OSError, so the run ends in a raw traceback and later sources never run. `_ingest_one` already catches GitCommitError around the same call. Catch it in `_move` and journal `skipped move: <old> (<error>)`. The cycle 1 rework notes list this as left for this cycle. | src/tools/bim/commands/tx/shared/pipeline.py:247 | 7 | ALICE |
| R6 | [1/4] | 🟡 | `_begin` wraps `_check_plan` and `head_sha` only for GitCommitError. `_check_plan` calls `_read(target)`, which raises PermissionError for an unreadable target, an OSError that escapes per-source isolation. It reaches `execute`'s new `except OSError`, ends the whole run and mislabels the cause as "cannot use the tx state dir". Catch OSError in `_begin` and raise ApplyError, so that source fails and the next one runs. Add a test with an unreadable target. | src/tools/bim/commands/tx/shared/staging.py:231 | 3 | ALICE |
| R7 | [1/4] | 🟡 | The new journal-retry behavior is only partly tested. The folder-read-only case covers `retry_journal` through `_commit_source`, but nothing covers the `_move` call, a still-failing retry, or retry after RecoveryRequiredError. The assumptions ledger admits the `_move` gap. | tests/tools/bim/tx/test_ingest_safety.py:259 | 7 | ALICE |
| R8 | [1/4] | 🟡 | The qualification report (generated 2026-12-06T10:45Z, commit 6d066a66) predates four later commits that changed production ingest code: 13b599b2 staging hardening, 84552ecc voice symlink, c272260a move refusal, 85914a46 explicit-PATH size limit. The spec wants passing live evidence for the shipped code, and the PRD only waives a repeat run when nothing changed. Re-run `tools/lib/qualify_bim_tx.py` at HEAD. | docs/dev/project-management/reviews/00153-bim-tx-backends.md:3 | Phase 2 qualification | BLAKE |
| R9 | [1/4] | 🟡 | Expected failures still escape their intended boundaries. An `OSError` while hashing an explicit path escapes `execute`, and a `GitCommitError` while checking move targets escapes `_move`. An `OSError` from `_check_plan` reaches the outer handler and is reported as a state-directory failure. | src/tools/bim/commands/tx/ingest.py:99 | 11 | BOB |
| R10 | [1/4] | 🟡 | The explicit-path size check handles files already too large. A source that grows after the check or scan still reaches an unbounded `read_bytes()` during ingest or move validation. | src/tools/bim/commands/tx/shared/pipeline.py:273 | 14 | BOB |
| R11 | [1/4] | 🟡 | The new multi-line move guard matches raw substrings across the whole note. An unrelated citation such as `mirror:git/a.md.bak` can block a move of `mirror:git/a.md` indefinitely. | src/tools/bim/commands/tx/shared/ingest_steps.py:273 | 13 | BOB |
| R12 | [1/4] | 🟡 | The voice fallback test skips all eight cases as root, including malformed UTF-8 and mocked EIO. Only the permission case depends on the effective user. | tests/tools/bim/tx/test_staging_hardening.py:486 | 12 | BOB |
| R13 | [1/4] | 🟡 | Fail-first replay reports 11 cases passing against the base. The single-source-line case is a compatibility control. The staging matrix mixes controls with fault cases, including the purported HEAD-read failure, so the aggregate does not establish that each fix has a regression test. | tests/tools/bim/tx/test_staging_hardening.py:276 | 11 | BOB, mech-check |
| R14 | [1/4] | ⚪ | `pytest.raises((ApplyError, RecoveryRequiredError))` is an either-or hedge, so the test does not pin which error git failure raises. Per the assumptions note the code path is ApplyError; assert that. | tests/tools/bim/tx/test_staging_hardening.py:283 | 3 | ALICE |
| R15 | [1/4] | ⚪ | The generic `except OSError` returns "cannot use the tx state dir: ..." for any OSError that reaches it (source scan, id allocation, unreadable target), not only state-dir errors. A neutral message such as "filesystem error: ..." avoids misleading the user. | src/tools/bim/commands/tx/ingest.py:131 | 7 | ALICE |
| R16 | [1/4] | ⚪ | bim.rst does not describe the new user-visible behavior: `bim tx ingest PATH` refuses a file over 1 MiB (line 1455 documents only the scan skip at line 1473), `voice.md` symlink or unreadable fallback to the default voice, and the move refusal for multi-line or unreadable citing notes. The CHANGELOG has the entries. | docs/source/tools/bim.rst:1455 | 9 | ALICE |
| R17 | [1/4] | ⚪ | The qualification fixtures are conflict-only, and conflict-rejected-target expects zero shapes counted against only the rejected note. The spec says "exactly one expected conflict shape" from "converted source/conflict fixtures". Source, changed-source and move cases are not run live. | tools/lib/qualify_bim_tx.py:47 | Phase 2 qualification | BLAKE |
| R18 | [1/4] | ⚪ | A 1 MiB source-size cap (`MAX_SOURCE_BYTES`) and a 2 MB prompt cap (`MAX_PROMPT_BYTES`) are added. The spec requires neither, and both change which sources get selected. The cap skips scanned files with a warning and refuses an explicit PATH. | src/tools/bim/commands/tx/shared/sources.py:26 | general | BLAKE |
| R19 | [1/4] | ⚪ | An explicit PATH ignores the settle window and the max_sources cap. The spec says only that PATH reads a configured mirror file in place, so this bypass is undocumented. It also makes `ingest PATH` and status disagree for an unsettled file. | src/tools/bim/commands/tx/shared/pipeline.py:92 | sources | BLAKE |
| R20 | [1/4] | ⚪ | A lock held by another run returns success=True with "nothing done" and only a warning. An unattended caller sees exit 0 and can mistake a skipped run for a clean one. The spec is silent on this. | src/tools/bim/commands/tx/ingest.py:126 | run persistence | BLAKE |
| R21 | [1/4] | ⚪ | The spec says the lock is shared with maintain. This repo has only the vault-digest lock path and no maintain command using it. I could not verify the sharing, which belongs to a later PRD. | src/tools/bim/commands/tx/shared/lock.py:24 | run persistence | BLAKE |
| R22 | [1/4] | 🟡 | 1 touched test passes against the pre-change code: test_single_source_line_still_moves. | tests/tools/bim/tx/test_move_safety.py | general | mech-check |

### Auto-dismissed (ledger)

- [BLAKE] ⚪ A draft-note doubt whose target is in the source's own provenance is not suppressed. Conflict and corroboration rows are suppressed, but `_resolve_draft_doubts` accepts any concept target. The spec says same-source matches are neither conflicts nor corroboration. | File: src/tools/bim/commands/tx/shared/conflicts.py:123 — single-voice

## Alice

Cycle 2 incremental review of the rework range. Alice ran the four touched test files (test_staging_hardening, test_ingest_safety, test_move_safety, test_sources): 118 passed. She did not run mypy, Sphinx or the full suite.

Prior-findings verification: resolved — R1 (landed needs every target, via `landed_commit(..., paths)` and `diff-tree`), R2 (moves refuse notes with several source lines or an unreadable note), R4 (PATH size limit), R5 (`voice.md` symlink and unreadable or non-UTF-8 voice fall back to the default voice), R6 (`commit_paths` `expected` index check, `IndexChangedError`), R7 (recovery unstages by index blob, whatever the worktree holds). Mostly resolved — R3/R9 (OS and git errors per source): `apply_and_commit` and the run-level `execute` now handle most of them, with the two gaps raised as R5 and R6 above. No settled item was re-raised.

Her findings are rows R1, R5, R6, R7, R14, R15, R16.

R1: fail
R2: pass
R3: pass
R4: fail
R6: pass
R7: pass
R8: pass
R9: fail
R10: fail
R11: pass
R12: pass
R13: pass

## Blake

Blind review against the PRD only; Blake read the code and relied on the supplied test gate rather than rerunning the suite. He found no critical or high issue and judged the core behavior to match the spec: source selection (sorted, settle window, one pending predicate shared by state and status, move detection with ambiguity journaled), the transaction pipeline (vault lock, manifest recovery, scoped per-source commit, dirty/changed recheck, release on BaseException, journal riding each commit, no journal for a no-op, dry run writing nothing), provenance and conflicts (own-note edit scope, same-source suppression, confined targets, symlink refusal, strict payload, voice symlink refusal and placeholder replacement, handle-named notes in the backend prompt), the CLI flags, and the qualification report's PASS result.

His findings are rows R8, R17, R18, R19, R20, R21, plus one row auto-dismissed from the ledger as single-voice.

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

Doubt lens on codex, resumed from his cycle 1 thread. His findings are rows R1, R2, R3, R4, R9, R10, R11, R12, R13.

R1: fail
R2: fail
R3: fail
R4: fail
R6: pass
R7: fail
R8: pass
R9: fail
R10: fail
R11: pass
R12: pass
R13: pass

FIX:

- Guard the index comparison and staging as one operation. Use the clean baseline and test both uncovered windows. `src/tools/bim/shared/git_commit.py:190`
- Stop immediately if a journal retry requires recovery. Test that neither caller starts another transaction. `src/tools/bim/commands/tx/shared/pipeline.py:195`
- Keep the manifest and stop when a matching commit contains only part of the planned change. Exclude unchanged writes from the required changed-path set. `src/tools/bim/commands/tx/shared/staging.py:363`
- Distinguish an unborn HEAD from a failed Git probe. Test a probe failure after the commit has landed and assert that recovery preserves the files and manifest. `src/tools/bim/shared/git_commit.py:169`
- Convert explicit-path I/O errors to `SourcePathError`, and handle move and apply preflight errors at their transaction boundaries. Test that an isolated failure leaves later sources runnable. `src/tools/bim/commands/tx/ingest.py:99`
- Bound source reads during ingest and move validation. Test a file that grows after selection. `src/tools/bim/commands/tx/shared/pipeline.py:273`
- Match complete citation values within backmatter. Test that a longer, unrelated citation permits the move. `src/tools/bim/commands/tx/shared/ingest_steps.py:273`
- Apply the root skip only to the permission parameter. `tests/tools/bim/tx/test_staging_hardening.py:486`
- Separate compatibility controls from fault cases in the replay. Make each fault test assert that it reached the intended branch and fails against the base. `tests/tools/bim/tx/test_staging_hardening.py:276`

VERIFY:

- (none)

KNOWN:

- (none)

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

Ran on copilot, model gemini-3.8-flash, exit 0. Frontend and design specialist lens; this PRD ships no frontend surface.

[CARL] ✅ No issues found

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

Verdict: 22 findings
Tests: 11639 passed, 0 failed, 18 skipped (reused from last-verification.json at 5aabdfd)
