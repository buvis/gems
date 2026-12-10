---
eligibility: test -f docs/dev/project-management/prds/done/00153-bim-tiromex-ingest-v1.md
design: skip
default_model: sonnet
model_tier_rationale: transcription only - exact messages and catch sites given, each change pinned by a named regression test
---

# bim tx ingest: no raw git traceback

Source: follow-up of PRD 00153 cycle 1 rework, recorded in `docs/dev/project-management/meta/assumptions.md` (task 11 notes). Row R15 of `docs/dev/project-management/reviews/00153-bim-tiromex-ingest-v1-review-2.md` added by user decision 2026-12-10 (PRD 00254 had closed it without a change).

## Problem

`bim tx ingest` catches `GitCommitError` only inside one source's plan step (`_ingest_one` in `src/tools/bim/commands/tx/shared/pipeline.py`). A move runs `move_writes`, which calls `blocked_targets`, which calls `dirty_paths` (`git status`). When that git call fails, `GitCommitError` leaves `_move`, `run_ingest` and `CommandTxIngest._run` uncaught, and the user sees a raw Python traceback. That breaks the project rule "never let raw exceptions reach the user". The commits the run already made are not reported either. Two LOW review notes from the same rework sit in the same code: `landed_commit` tests `out` twice, and `commit_paths` raises a bare `KeyError` when `expected` omits a path. Review row R15: the run-level `except OSError` in `CommandTxIngest._run` reports every `OSError` as `cannot use the tx state dir: ...`, also when the source scan, the id allocation or a target read failed, so the message misleads the user.

## Solution

Skip a move whose git check fails, with the git message in the journal, like every other skipped move. Add one backstop in `CommandTxIngest._run` so any other `GitCommitError` becomes a failed `CommandResult`. Fix the two LOW notes in `git_commit.py` with the exact text below. Give the run-level `OSError` a neutral message (R15).

## Requirements

### Must have
- A `GitCommitError` raised while `_move` prepares a move skips only that move. The journal gets `skipped move: <old> (git failed: <message>)` and the run goes on to the next move and to the pending sources.
- Any other `GitCommitError` that leaves `run_ingest` makes `CommandTxIngest.execute` return `CommandResult(success=False, error=f"git failed: {exc}")`. No traceback reaches the CLI.
- `commit_paths` with an `expected` map that lacks one of `paths` raises `GitCommitError(f"no expected index entry for {path}")` before it reads the index. It no longer raises `KeyError`.
- `landed_commit` keeps its behavior; its early return reads `if not out: return None` then `if not paths: return out[0]`.
- An `OSError` that reaches the run-level handler of `CommandTxIngest._run` returns `CommandResult(success=False, error=f"filesystem error: {exc}")`. The text `cannot use the tx state dir` no longer appears in `src/tools/bim/commands/tx/ingest.py` (R15).

### Nice to have
- None.

## Implementation

### Module: tx pipeline
- **Location**: `src/tools/bim/commands/tx/shared/pipeline.py`
- **Responsibility**: in `_move`, wrap the `move_writes(...)` call in `try` / `except GitCommitError as exc:` and on that path run `journal.skipped.append(f"skipped move: {old} (git failed: {exc})")` then `return`.
- **Exports**: unchanged (`run_ingest`).

### Module: tx ingest command
- **Location**: `src/tools/bim/commands/tx/ingest.py`
- **Responsibility**: import `GitCommitError` from `bim.shared.git_commit`; in `CommandTxIngest._run`, add `except GitCommitError as exc: return CommandResult(success=False, error=f"git failed: {exc}")` after the `except LockBusyError` clause. `GitCommitError` is a `RuntimeError`, so it does not overlap the `OSError` clause. In the `except OSError as exc:` clause, change the error to `f"filesystem error: {exc}"` (R15).
- **Exports**: unchanged (`CommandTxIngest`, `IngestLimits`).

### Module: git commit helpers
- **Location**: `src/tools/bim/shared/git_commit.py`
- **Responsibility**: in `commit_paths`, before `index_blobs`, add `missing = [path for path in paths if path not in expected]` and `if missing: raise GitCommitError(f"no expected index entry for {missing[0]}")`. In `landed_commit`, replace `if not out or not paths: return out[0] if out else None` with the two plain checks above.
- **Exports**: unchanged (`commit_paths`, `landed_commit`, `GitCommitError`).

### Module: tests
- **Location**: `tests/tools/bim/tx/test_ingest_git_errors.py`, `tests/tools/bim/test_git_commit.py`
- **Responsibility**: regression tests for each requirement, on the scratch vault fixtures in `tests/tools/bim/tx/conftest.py`.
- **Exports**: none.
- New symbols: `tests/tools/bim/tx/test_ingest_git_errors.py`, `test_commit_paths_names_a_path_missing_from_expected`, `test_git_failure_in_a_move_skips_only_that_move`, `test_git_failure_outside_a_source_returns_a_failed_result`, `test_run_level_os_error_reports_a_filesystem_error`

### Dependencies
- git commit helpers: No dependencies (foundation)
- tx pipeline: Depends on [git commit helpers]
- tx ingest command: Depends on [tx pipeline]
- tests: Depends on [tx ingest command, tx pipeline, git commit helpers]

## Tasks

### Phase 0: Foundation
- [ ] Fix `commit_paths` and `landed_commit` in `src/tools/bim/shared/git_commit.py` - new test `test_commit_paths_names_a_path_missing_from_expected` in `tests/tools/bim/test_git_commit.py` fails on the old code (it sees `KeyError`) and passes; existing `landed_commit` tests in that file stay green.

### Phase 1: Core
- [ ] Skip a move on `GitCommitError` in `src/tools/bim/commands/tx/shared/pipeline.py` (depends on: Phase 0) - new test `test_git_failure_in_a_move_skips_only_that_move` in `tests/tools/bim/tx/test_ingest_git_errors.py` patches `bim.commands.tx.shared.ingest_steps.dirty_paths` to raise `GitCommitError("boom")`, runs an ingest with one move and one pending source, and asserts the journal holds `skipped move: <old> (git failed: boom)` and the source is committed. It fails on the old code.
- [ ] Add the `GitCommitError` backstop in `src/tools/bim/commands/tx/ingest.py` (depends on: Phase 0) - new test `test_git_failure_outside_a_source_returns_a_failed_result` in `tests/tools/bim/tx/test_ingest_git_errors.py` patches `bim.commands.tx.shared.pipeline.recover_interrupted` to raise `GitCommitError("boom")` and asserts `execute()` returns `success=False` with error `git failed: boom`. It fails on the old code.
- [ ] Neutral run-level `OSError` message in `src/tools/bim/commands/tx/ingest.py` (R15) - new test `test_run_level_os_error_reports_a_filesystem_error` in `tests/tools/bim/tx/test_ingest_git_errors.py` patches `bim.commands.tx.shared.pipeline.recover_interrupted` to raise `PermissionError("denied")` and asserts `execute()` returns `success=False` with error `filesystem error: denied`. It fails on the old code. Premise: `rg -c "cannot use the tx state dir" src/tools/bim/commands/tx/ingest.py` prints 1; when it does not, stop and report.

## Success Criteria

- `pytest tests/tools/bim/tx/test_ingest_git_errors.py tests/tools/bim/test_git_commit.py` passes.
- The project's full test gate passes once, after the last task.
- `CHANGELOG.md` has a `**bim**:` Fixed entry: `bim tx ingest` reports a git failure as an error, not a traceback, and names a filesystem error as one instead of blaming the tx state dir.
