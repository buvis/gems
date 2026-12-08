---
prd: docs/dev/project-management/prds/wip/00153-bim-tiromex-ingest-v1.md
review: 1
date: 2026-12-08
head_sha: e40bed3cf7928d84097df3285628c40ebb3b025e
codex_thread_id: 01a254e8-ef12-7ee1-a3d0-966f73e8e890
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: f267f58a
  carl: 71383a26
---

# Review: 00153-bim-tiromex-ingest-v1

Diff range: `d6c02486e768577d048c9e0c6658058de2097273..e40bed3cf7928d84097df3285628c40ebb3b025e`

codex_rung_guard: not fired

Autopilot run, cycle 1 (rework cap 2), full review over the PRD work range (`work_start_sha..HEAD`). Interactive session (no `$_AUTOPILOT_LOOP`), so no Watcher was dispatched. Consensus engine: legacy. Pack: ok. The staged context labels the scope "incremental review (changes since d6c02486)" because `--since` carried `work_start_sha`; the range is the whole PRD.

Bob ran on codex with the inlined prompt (766 KB) and exited 0 with complete R and D verdict lines. Carl ran on copilot, model gemini-3.8-flash; during his review he ran `uv run pytest tests/tools/bim/tx/` and `uv run mypy src/lib/ src/tools/` in this worktree (tree stayed clean).

Saved outputs: Alice's and Blake's returned text was saved with light trimming: multi-file parentheticals in `File:` cells and trailing prose ("checked and found fine" lists) were dropped so each line parses; Blake's `Task:` cells were normalized to `general`. No finding was removed or reworded in substance.

Mechanical checks: tautology check found no `[MECH]` line. Fail-first replay found 5 touched tests in `test_new_status.py` and 3 in `test_validator.py` passing at base; both lines are absorbed into R16 (finders + mech-check) and the validator one into R20 as well.

Consolidation: the canonical script ran. It merged two pairs on file-suffix match: R2 joins Alice's multi-`source::` line finding with Bob's "move treats an unreadable note as empty" finding (different defects in the same function, both kept in scope of R2), and R3 joins Blake's and Bob's raw-exception findings; Alice's matching raw-exception finding landed separately as R9 (same defect, different file). No previous-cycle check queue (cycle 1). Bob's VERIFY bucket named two exact commands; both are queued in `00153-bim-tiromex-ingest-v1-checks-1.json`.

## Review Summary

Reviewed: 10 completed tasks
PRDs checked: 00153-bim-tiromex-ingest-v1

### Agent Status

- Alice: ✅ Available
- Blake: ✅ Available
- Bob: ✅ Available (codex)
- Carl: ✅ Available (copilot, gemini-3.8-flash)

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/4] | 🟠 | `landed_commit` callers skip the contract's second check. The design says a commit counts as landed only if `git show --name-only --format= <sha>` lists every planned target. `_landed` in staging.py and `recover_interrupted` accept any commit whose message line matches `Tx-Id:`. A commit that carries the id and lacks a target is then treated as landed. Add the name-only check or document the deliberate drop. | src/tools/bim/commands/tx/shared/staging.py:216 | 3 | ALICE, BOB |
| R2 | [2/4] | 🟠 | `_with_source` rewrites only the last `- source::` line and puts every citation on it. If a note holds several `- source::` lines, the old citation can stay on an earlier line and the move is incomplete. Replace all lines or refuse the move for such notes. (Merged: a move treats an unreadable note as empty and can advance the source record while that note keeps the old citation.) | src/tools/bim/commands/tx/shared/ingest_steps.py:265 | 7 | ALICE, BOB |
| R3 | [2/4] | 🟠 | Unexpected OS or git errors during apply are not caught per source. A failure in `target.parent.mkdir`, `atomic_write_bytes` (ENOSPC, EACCES), `_check_plan`/`dirty_paths` or `head_sha` re-raises as a raw OSError or GitCommitError after the unwind. `_Runner.transact` only catches RecordPendingError, RecoveryRequiredError and ApplyError; `CommandTxIngest.execute` only catches StateError, ApplyError and RecordPendingError. The same gap exists for `_move` (`dirty_paths`) and `load_voice` (unreadable or non-UTF-8 voice.md). The result is a traceback, no failure journal entry, and later sources never run, contradicting "Every source failure is isolated" and the no-raw-exception rule. | src/tools/bim/commands/tx/shared/staging.py:270 | general | BLAKE, BOB |
| R4 | [2/4] | 🟡 | An explicit PATH bypasses the mirror scan limits. `file_for_path` has no `MAX_SOURCE_BYTES` check, and `_ask_backend` then calls `read_bytes()` on the whole file. A multi-GB file given as PATH is read into memory before the 2 MB prompt cap rejects it. Fix: raise SourcePathError for a PATH over the limit, with a test. | src/tools/bim/commands/tx/shared/sources.py:194 | 1 | ALICE, BOB |
| R5 | [1/4] | 🟠 | `load_voice` follows `voice.md` symlinks and sends the target contents to the backend. A symlink to a private note outside tiromex bypasses the prompt privacy boundary. | src/tools/bim/commands/tx/prompts/__init__.py:45 | 6 | BOB |
| R6 | [1/4] | 🟠 | Apply checks target cleanliness once before writing the manifest. A writer can stage different bytes afterward, and the final check reads only worktree bytes. `commit_paths` then replaces the other writer’s staged entry. | src/tools/bim/commands/tx/shared/staging.py:234 | 3 | BOB |
| R7 | [1/4] | 🟠 | Crash recovery leaves transaction-owned blobs staged when another writer changed the worktree copy. The mixed-ownership test marks recovery complete without checking the index entry for `c.md`, so a later commit can pick up the interrupted transaction’s bytes. | src/tools/bim/commands/tx/shared/staging.py:314 | 3 | BOB |
| R8 | [1/4] | 🟠 | The live gate can pass the rejected-target case with an unexpected aporia against the accepted note. A test explicitly pins that false pass, so the recorded `3/3` results do not establish the PRD’s exact-shape criterion. | tools/lib/qualify_bim_tx.py:169 | 10 | BOB |
| R9 | [1/4] | 🟡 | Disk or permission errors escape `bim tx ingest` as raw tracebacks. `CommandTxIngest.execute` and `_run` catch only StateError, ApplyError and RecordPendingError. `apply_and_commit` re-raises a plain OSError (ENOSPC, EACCES) from `_write_manifest` and from `atomic_write_bytes` after the unwind. `load_voice` raises on a non-UTF-8 or unreadable voice.md. `file_for_path` raises from `_hash` or `stat` on an unreadable explicit PATH. A mid-run OSError also drops the uncommitted run journal. Fix: catch OSError in `CommandTxIngest._run` and `execute`, return `CommandResult(success=False, error=...)`, and add a test with a full or readonly state dir. | src/tools/bim/commands/tx/ingest.py:103 | 7 | ALICE |
| R10 | [1/4] | 🟡 | The documented state rebuild promises no duplicates, but a cited source with a missing record can still commit new drafts. The recovery test only supplies edits, which leaves this behavior untested. | src/tools/bim/commands/tx/shared/pipeline.py:80 | 7 | BOB |
| R11 | [1/4] | 🟡 | The journal interpolates multiline failure details directly into Markdown and stages the result without validation. A backend error containing an H1 can make a failed source’s journal invalid. | src/tools/bim/commands/tx/shared/pipeline.py:134 | 7 | BOB |
| R12 | [1/4] | 🟡 | `_link_lines` repeats row traversal, handle conversion, provenance filtering, and rejected-target checks from `apply_links`. Record each journal entry where its link is applied so the two cannot drift. | src/tools/bim/commands/tx/shared/ingest_steps.py:216 | 7 | BOB |
| R13 | [1/4] | 🟡 | `select_sources` rescans the records and all scanned files for each new candidate, even when no record can match. Index both sets by hash once and keep the existing selection order. | src/tools/bim/commands/tx/shared/sources.py:134 | 1 | BOB |
| R14 | [1/4] | 🟡 | `select_sources` and `apply_and_commit` each measure 50 lines, at odds with the checklist’s under-50 rule. The selection lookup and transaction error handling give concrete boundaries for reducing both. | N/A | general | BOB |
| R15 | [1/4] | 🟡 | The assumptions update removes tracked decisions and open findings for PRDs 00152, 00162, and 00174. Preserve those entries and add the 00153 section. | docs/dev/project-management/meta/assumptions.md:1 | general | BOB |
| R16 | [1/4] | 🟡 | The supplied fail-first replay reports five touched cases in `test_new_status.py` and three in `test_validator.py` passing against the base. These cases do not pin the changed behavior. | tests/tools/bim/tx/test_new_status.py:165 | general | BOB, mech-check |
| R17 | [1/4] | ⚪ | `--dry-run` drops the "mirror root not on this host: <name>" warning that a real run emits from `_start`. `_selection_only` returns only `selection.warnings`, so `selection.absent_roots` is ignored. bim.rst:1765 says the selection gives that warning. | src/tools/bim/commands/tx/ingest.py:111 | 7 | ALICE |
| R18 | [1/4] | ⚪ | The reject-target check is written twice: `apply_links` (conflicts.py:161) drops a conflict whose target is already rejected, and `_link_lines` repeats `assent != REJECTED` to build the conflicts list. A change to one rule can desync the journal from the notes. Have `LinkPlan` return the landed rows. | src/tools/bim/commands/tx/shared/ingest_steps.py:216 | 5 | ALICE |
| R19 | [1/4] | ⚪ | `_scan_root` calls `os.walk` without `onerror`, so an unreadable subdirectory vanishes silently with no warning. A hash-identical copy elsewhere could then pair with the vanished record as a false move. Pass `onerror` that appends a warning. | src/tools/bim/commands/tx/shared/sources.py:86 | 1 | ALICE |
| R20 | [1/4] | ⚪ | `test_suffix_outside_the_utc_minute_or_range_fails` passes against the pre-change code (fail-first replay), because it asserts a rejection the old validator also made. It only bounds the new rule; treated as a legitimate boundary test. | tests/tools/bim/tx/test_validator.py:1284 | general | ALICE, mech-check |
| R21 | [1/4] | ⚪ | A draft doubt with `target.to` set is not screened against the source's own provenance. `_resolve_draft_doubts` accepts a doubt that points at the same source's own note and writes a disagreement doubt there, while conflict and corroboration rows to own notes are dropped. | src/tools/bim/commands/tx/shared/conflicts.py:123 | general | BLAKE |
| R22 | [1/4] | ⚪ | The "split drafting/conflict calls when payload size fails" fallback does not exist; an oversize prompt fails that source. The qualification passed 3/3, so it is not triggered. | src/tools/bim/commands/tx/prompts/__init__.py:34 | general | BLAKE |
| R23 | [1/4] | ⚪ | The "per-vault lock shared with maintain" is only half checkable: `tx_lock` is reusable but `bim tx maintain` is not in this tree. | src/tools/bim/commands/tx/shared/lock.py:30 | general | BLAKE |
| R24 | [1/4] | ⚪ | Prompt note handles are folder-relative path fragments, named "opaque" in the prompt. No vault root or absolute path reaches the backend. | src/tools/bim/commands/tx/shared/conflicts.py:54 | general | BLAKE |
| R25 | [1/4] | ⚪ | The supplied suite result covers pytest. The PRD’s mypy exit gate and Task 9’s Sphinx build have no recorded results in the review evidence. | N/A | general | BOB |

## Alice

Findings R1, R2, R4, R9, R17, R18, R19, R20 (see table). Rubric: R10 fail, all other rules pass.

## Blake

Findings R3, R21, R22, R23, R24 (see table). Blind rubric: B5 fail, B1-B4 and B6-B19 pass. He ran `.venv/bin/mypy` on the tx package, `tx_cli.py` and `git_commit.py` (no issues) and did no live probe.

## Bob

Findings R1, R2, R3, R4, R5, R6, R7, R8, R10, R11, R12, R13, R14, R15, R16, R25 (see table). Consensus rubric: R1, R2, R4, R7, R9, R10, R12 fail; R3, R6, R8, R11, R13 pass.

VERIFY bucket (queued): `uv run mypy src/lib/ src/tools/` and `uv run sphinx-build -b html docs/source docs/build/html`. KNOWN: none.

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

[CARL] ✅ No issues found. Rubric: all pass. Backend copilot, model gemini-3.8-flash.

Verdict: 25 findings
Tests: 11589 passed, 0 failed, 18 skipped (suite run this cycle)
