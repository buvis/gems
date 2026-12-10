---
eligibility: test -f src/tools/bim/commands/tx/shared/staging.py
default_model: opus
model_tier_rationale: concurrency - the index race tests depend on interleaving, and recovery must not guess; every non-test edit carries its exact expression
---

# bim tx ingest: recovery never guesses and a stopped run stays stopped

Source: `docs/dev/project-management/reviews/00153-bim-tiromex-ingest-v1-review-2.md`, rows R1 to R4 (high) and R6, R7, R9, R10, R11, R12, R14, R16, R19. User decision 2026-12-09: one follow-up PRD on `feature/merge-klyreon-to-bim`. PRD 00153 moves from `prds/hold/` to `prds/done/` when this PRD is done. This PRD is the triage result for ledger keys abd79d8db4a5, 075400f8f766, a55032f0cd1e, 113d13d78bd2 and 5cf1cd36bcdd in `docs/dev/project-management/autopilot/deferred/202611291200-deferred.json`.

Amended 2026-12-10, before planning, after design review dispatch 1 (the Review log of `docs/dev/project-management/designs/00254-bim-tx-ingest-recovery-hardening-v1-design.md`): the move guard reads the parsed citations and no split helper is added; the explicit PATH error also covers a file in an unreadable directory; two tests are added. Row R15 moved to PRD 00252.

Amended again 2026-12-10, before planning, after design review dispatches 2 and 3 (same Review log; each fault was measured on git 2.56.1 and Python 3.11 to 3.15): the HEAD probe has three steps and `landed_commit` refuses an unborn HEAD when `since` names a commit; `file_for_path` reads `path.stat()`, because `is_file()` hides an unreadable directory on Python 3.14; the documented limit names the file mode; the docs say how to clear each stop; three tests are added and the R14 test is renamed. Three gaps stay open for a follow-up PRD (design doc, end of the Review log).

## Overview

### Problem Statement
`bim tx ingest` writes notes into the user's vault and commits them with git. Review cycle 2 of PRD 00153 found four high faults in the code that decides if a commit landed and if a run may continue. Three of them came from the cycle 1 rework.

1. R1. A failed journal commit can set the run's stop flag, but `_commit_source` and `_move` then still start a new transaction while an old manifest waits for recovery.
2. R2. Another writer can stage a change to a target in two short windows, and the ingest commit then replaces that index entry.
3. R3. A commit that carries the transaction id but lacks a planned file is read as "no commit". Recovery then puts old bytes over files that the commit already holds, and deletes the manifest.
4. R4. `landed_commit` reads every failure of its HEAD probe as "no commit yet". A git timeout after a landed commit starts a rollback. `unstage_paths` has the same fault: after a failed probe it removes index entries instead of resetting them.

Five cheaper rows sit in the same code: an unreadable target ends the whole run (R6), an unreadable explicit PATH raises a traceback (R9), a source that grows after the scan is read whole (R10), the move guard matches a citation by substring (R11), and the docs do not describe several refusals (R16, R19).

Rows of that review that this PRD does not change:
- R5: PRD 00252 (`bim-tx-ingest-git-errors`) owns it.
- R8: closed by a new run of `tools/lib/qualify_bim_tx.py` after this PRD, before PRD 00153 moves to `prds/done/`.
- R13, R22: replay notes about control tests. The fault tests of this PRD each fail against the old code.
- R15: PRD 00252 owns it (user decision 2026-12-10).
- R17, R18, R20: closed without a change. The conflict-only qualification fixtures, the two size caps and the exit 0 on a busy lock are deliberate and documented.
- R21: PRD 00154 owns the lock that maintain shares.

### Target Users
The vault owner who runs `bim tx ingest` by hand or from a scheduler while an editor, a sync tool or another agent uses the same git repository.

### Success Metrics
- The tests named in the Implementation Phases pass, and each fault test fails against the code before this PRD.
- The project's full test gate and `uv run mypy src/lib/ src/tools/` pass once, after the last task.
- `CHANGELOG.md` has `**bim**:` Fixed entries for the user-visible changes.

## Functional Decomposition

### Capability: Git state probes
Git helpers tell "HEAD has no commit" apart from "git failed", and report a partial commit as a failure.

#### Feature: HEAD probe
- **Description**: One private helper answers whether HEAD names a commit.
- **Inputs**: The repository root.
- **Outputs**: True, False for an unborn HEAD, or `GitCommitError`.
- **Behavior**: `_run` gets a keyword `ok_codes: frozenset[int] = frozenset()` and raises only when `completed.returncode != 0 and completed.returncode not in ok_codes`. New `_has_head(root: Path) -> bool` runs up to three probes, each through `_run` with `ok_codes=frozenset({1})` where exit 1 is an answer. Probe 1, `rev-parse --verify -q HEAD^{commit}`: exit 0 returns True. Probe 2, `symbolic-ref -q HEAD` (plain `_run`): a failure raises `GitCommitError(f"cannot tell an unborn HEAD from a broken branch ref: {exc}")`. Probe 3, `rev-parse --verify -q HEAD`: exit 0 raises `GitCommitError("HEAD names an object that is not a commit")`; exit 1 returns False. Git 2.56 exits 1 on probe 1 for an unborn HEAD, for an empty branch ref file and for a branch ref that holds a tree id, and 128 outside a repository; probes 2 and 3 tell those apart (measured 2026-12-10, table in the design doc). `landed_commit` replaces its `try`/`except` probe with: when `_has_head(root)` is False, raise `GitCommitError(f"HEAD named commit {since} when the transaction began and names no commit now")` if `since` is not empty, else return None. `unstage_paths` picks `reset` when `_has_head(root)` and `rm --cached` otherwise; a failed probe now raises before any index write. `head_sha` keeps its contract (it returns an empty string on any failure; a wider search in `landed_commit` is the only effect).

#### Feature: Partial commit is an error
- **Description**: `landed_commit` raises when the commit with the transaction id did not change every given path.
- **Inputs**: `root`, `since`, `needle`, `paths`.
- **Outputs**: The sha, None when no commit has the needle, or `GitCommitError`.
- **Behavior**: After the log lookup: `if not out: return None`, then `if not paths: return out[0]`. Then compute `changed` as today and `missing = [str(path) for path in paths if _nfc(path.resolve()) not in changed]`. When `missing` is not empty, raise `GitCommitError(f"commit {out[0]} holds only part of the transaction; it lacks: {', '.join(missing)}")`. Otherwise return `out[0]`. The docstring says so.

### Capability: Staging and recovery
The apply and the recovery keep the manifest and touch nothing when git cannot give a clear answer.

#### Feature: Changed targets only
- **Description**: Only writes that change bytes must be in the landed commit.
- **Inputs**: The write set, or the manifest entries.
- **Outputs**: The path list given to `landed_commit`.
- **Behavior**: In `apply_and_commit`, pass `[target for target in targets if write_set.writes[target] != write_set.originals[target]]` to `_landed`. In `recover_interrupted`, pass `[target for target, (original, sha256, _) in journal.targets.items() if original is None or hashlib.sha256(original).hexdigest() != sha256]`. A partial commit reaches both callers as `GitCommitError`; their existing handlers turn it into `RecoveryRequiredError` with the manifest kept, no file restored and no index entry changed.

#### Feature: Index baseline before the plan check
- **Description**: An index entry that another writer stages after the plan check is refused at commit time.
- **Inputs**: The write set.
- **Outputs**: The `expected` map for `commit_paths`.
- **Behavior**: In `_begin`, read `planned = index_blobs(top, targets)` first, then call `_check_plan`, then `head_sha`. A stage before the read makes the target dirty in `_check_plan`. A stage after the read that changes the blob id is not in `expected`, so `commit_paths` raises `IndexChangedError`. The same `try` gets `except OSError as exc: raise ApplyError(f"cannot read the targets: {exc}") from exc`, so an unreadable target fails one source (R6).

#### Feature: Documented limit
- **Description**: One window stays open by decision.
- **Inputs**: None.
- **Outputs**: A paragraph in the `commit_paths` docstring and in `docs/source/tools/bim.rst`.
- **Behavior**: Git has no compare-and-stage command. A stage made between the last `index_blobs` call in `commit_paths` and git's own index lock is replaced by the commit. The replaced blob stays in the object store until git prunes it. The `expected` check compares blob ids only, so a stage that changes only the file mode is not seen and is replaced too. Closing the window needs bim to write the index under git's lock file by hand; a crash there leaves the vault's git locked. Decision 2026-12-09: document the window, do not close it.

### Capability: Run control and source reads
A run that needs recovery starts no further transaction, and source reads stay bounded.

#### Feature: Stop after a journal retry
- **Description**: A journal retry that needs recovery ends the run.
- **Inputs**: The runner state.
- **Outputs**: No further transaction.
- **Behavior**: In `_commit_source` and in `_move`, add `if runner.stopped: return` on the line after `runner.retry_journal()`.

#### Feature: Bounded source read
- **Description**: A source is never read past the size cap.
- **Inputs**: A source path.
- **Outputs**: At most `MAX_SOURCE_BYTES + 1` bytes.
- **Behavior**: New `read_source(path: Path) -> bytes` in `sources.py` opens the file in binary mode and returns `handle.read(MAX_SOURCE_BYTES + 1)`. `_move_still_valid` hashes `read_source(move.new.path)`. `_ask_backend` reads with `read_source(file.path)` (an `OSError` returns `f"unreadable: {exc}"`), then compares the hash and returns `"changed during the run"`, and only then decodes (a `UnicodeDecodeError` returns `f"unreadable: {exc}"`). A file that grew past the cap has another hash, so it reads as changed.

#### Feature: Explicit PATH errors
- **Description**: An unreadable explicit PATH is a clear error.
- **Inputs**: The PATH argument.
- **Outputs**: `SourcePathError`.
- **Behavior**: In `file_for_path`, wrap `target.stat()` and `_hash(target)` in `try` and raise `SourcePathError(f"source unreadable: {path}: {exc}")` on `OSError`. The opening `path.is_file()` probe becomes `S_ISREG(path.stat().st_mode)` in its own `try`: `FileNotFoundError`, `NotADirectoryError` and `ValueError` keep the `source not found` error, and any other `OSError` raises the `source unreadable` error. `is_file()` cannot be used: for a file in a directory without search permission it raises `PermissionError` on Python 3.11 to 3.13 and returns False on Python 3.14.

#### Feature: Whole-citation move guard
- **Description**: The several-lines guard matches a complete citation.
- **Inputs**: The parsed citations of a note and the count of its raw source lines.
- **Outputs**: The refusal reason, or none.
- **Behavior**: In `move_writes`, replace `any(old in line for line in lines)` with `old in sources(snap.note.data)`. The guard then uses the same parse as the rewrite below it. A note that cites `mirror:git/a.md.bak` no longer blocks a move of `mirror:git/a.md`. A note that cites the old path in quotes on one of several source lines still blocks the move (a split of the raw line text would miss it).

## Structural Decomposition

### Repository Structure

```
src/tools/bim/shared/git_commit.py                  # Maps to: Git state probes
src/tools/bim/commands/tx/shared/staging.py         # Maps to: Staging and recovery
src/tools/bim/commands/tx/shared/pipeline.py        # Maps to: Run control and source reads
src/tools/bim/commands/tx/shared/sources.py         # Maps to: Run control and source reads
src/tools/bim/commands/tx/shared/ingest_steps.py    # Maps to: Run control and source reads
tests/tools/bim/test_git_commit.py
tests/tools/bim/tx/test_staging_hardening.py
tests/tools/bim/tx/test_ingest_stops.py
tests/tools/bim/tx/test_sources.py
tests/tools/bim/tx/test_move_safety.py
docs/source/tools/bim.rst
CHANGELOG.md
```

### Module: git commit helpers
- **Maps to capability**: Git state probes
- **Responsibility**: `src/tools/bim/shared/git_commit.py` - probe HEAD, find a landed commit, unstage.
- **Exports**: unchanged (`landed_commit`, `unstage_paths`, `commit_paths`, `head_sha`, `GitCommitError`).
- New symbols: `_has_head`, `ok_codes`

### Module: tx staging
- **Maps to capability**: Staging and recovery
- **Responsibility**: `src/tools/bim/commands/tx/shared/staging.py` - `_begin`, `apply_and_commit`, `recover_interrupted`.
- **Exports**: unchanged (`apply_and_commit`, `recover_interrupted`, `RecoveryRequiredError`, `ApplyError`).

### Module: tx pipeline and sources
- **Maps to capability**: Run control and source reads
- **Responsibility**: `src/tools/bim/commands/tx/shared/pipeline.py` (`_commit_source`, `_move`, `_move_still_valid`, `_ask_backend`), `src/tools/bim/commands/tx/shared/sources.py` (`file_for_path`, `read_source`), `src/tools/bim/commands/tx/shared/ingest_steps.py` (`move_writes`).
- **Exports**: `read_source` added to `sources.py`; the rest unchanged.
- New symbols: `read_source`

### Module: tests and docs
- **Maps to capability**: all three
- **Responsibility**: regression tests in the five test files above (one new: `tests/tools/bim/tx/test_ingest_stops.py`), the ingest section of `docs/source/tools/bim.rst`, and `CHANGELOG.md`.
- **Exports**: none.
- New symbols: `tests/tools/bim/tx/test_ingest_stops.py`, `test_failed_head_probe_is_not_an_unborn_head`, `test_unstage_keeps_the_index_when_the_head_probe_fails`, `test_landed_commit_raises_for_a_commit_that_lacks_a_path`, `test_partial_commit_keeps_the_manifest_and_every_file`, `test_recovery_stops_at_a_partial_commit_until_the_manifest_is_removed`, `test_unchanged_write_does_not_make_a_landed_commit_partial`, `test_probe_failure_after_a_landed_commit_keeps_files_and_manifest`, `test_entry_staged_right_after_the_plan_check_is_refused_and_kept`, `test_unreadable_target_fails_only_that_source`, `test_journal_retry_that_needs_recovery_stops_before_the_next_source`, `test_journal_retry_that_needs_recovery_stops_before_a_move`, `test_journal_retry_that_fails_again_rides_the_next_commit`, `test_source_that_grows_after_the_scan_is_not_read_whole`, `test_unreadable_explicit_path_is_a_source_path_error`, `test_longer_citation_does_not_block_a_move`, `test_read_source_stops_one_byte_past_the_cap`, `test_quoted_citation_on_one_of_several_source_lines_blocks_the_move`, `test_broken_branch_ref_is_not_an_unborn_head`, `test_lost_branch_raises_when_the_transaction_began_on_a_commit`, `test_staged_targets_on_unborn_branch_are_refused_before_commit`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **git commit helpers**: the HEAD probe and the partial-commit error.

### Core Layer (Phase 1)
- **tx staging**: Depends on [git commit helpers]

### Integration Layer (Phase 2)
- **tx pipeline and sources**: Depends on [tx staging]
- **tests and docs**: Depends on [tx pipeline and sources, tx staging, git commit helpers]

## Implementation Phases

### Phase 0: Foundation
**Goal**: Git helpers never read a failed probe or a partial commit as "no commit".

**Tasks**:
- [ ] Add `ok_codes` and `_has_head`; use `_has_head` in `landed_commit` and `unstage_paths` (no deps) - Acceptance: `pytest tests/tools/bim/test_git_commit.py -k "test_failed_head_probe_is_not_an_unborn_head or test_unstage_keeps_the_index_when_the_head_probe_fails or test_broken_branch_ref_is_not_an_unborn_head or test_lost_branch_raises_when_the_transaction_began_on_a_commit"` passes. The first two tests make `subprocess.run` in `bim.shared.git_commit` raise `subprocess.TimeoutExpired` for the `rev-parse --verify` calls only, in a repository with one commit. The first asserts `landed_commit` raises `GitCommitError`. The second asserts `unstage_paths` raises `GitCommitError` and `git ls-files -s` output is unchanged. The third runs real git on a repository with the `files` ref backend whose branch ref file is emptied, or holds a tree id (two cases); it asserts that `landed_commit` and `unstage_paths` raise `GitCommitError` and that `git ls-files -s` output is unchanged. The fourth points HEAD at a branch with no ref after one commit; it asserts that `landed_commit` raises when `since` is that commit and returns None when `since` is empty. All four fail against the old code.
- [ ] Raise from `landed_commit` for a partial commit (no deps) - Acceptance: `pytest tests/tools/bim/test_git_commit.py -k test_landed_commit_raises_for_a_commit_that_lacks_a_path` passes: a commit with the needle that changed one of two given paths raises `GitCommitError` whose text holds the sha and the missing path. No existing test calls `landed_commit` with paths, so `pytest tests/tools/bim/tx/test_run_safety.py -k landed` stays green without an edit.

**Exit Criteria**: `pytest tests/tools/bim/test_git_commit.py` passes.

### Phase 1: Core
**Goal**: Apply and recovery keep the manifest when git gives no clear answer, and the index baseline predates the plan check.

**Tasks**:
- [ ] Pass changed targets only, in `apply_and_commit` and `recover_interrupted` (depends on: Phase 0) - Acceptance: `pytest tests/tools/bim/tx -k "test_partial_commit_keeps_the_manifest_and_every_file or test_recovery_stops_at_a_partial_commit_until_the_manifest_is_removed or test_unchanged_write_does_not_make_a_landed_commit_partial or test_probe_failure_after_a_landed_commit_keeps_files_and_manifest"` passes. Premise: `rg -c "test_interrupted_apply_keeps_only_a_commit_holding_every_target|test_recovery_treats_a_tx_id_commit_missing_a_target_as_not_landed" tests/tools/bim/tx/test_staging_hardening.py` prints 2; when it does not, stop and report. Those two tests keep their near-miss and every-target cases. Their two partial cases (ids `tx-id-commit-missing-a-target`, `missing-a-target` and the `unrelated-file-instead-of-a-target` ids) move to the first two new tests, which assert: `RecoveryRequiredError`; the manifest file still exists; `a.md` and `sub/n.md` hold the new bytes; HEAD is the crash commit; no record is stored; a second `recover_interrupted` call raises again; after the manifest is deleted it returns an empty list. The third new test adds a write whose bytes equal its original and asserts the commit counts as landed and the record is stored. The fourth lands the commit, then makes the HEAD probe time out during `recover_interrupted` or points HEAD at a branch with no ref (two cases), asserts `RecoveryRequiredError` with files, index and manifest kept, then removes the fault and asserts a plain second call stores the record and removes the manifest.
- [ ] Read the index baseline before `_check_plan`, and turn `OSError` into `ApplyError` in `_begin` (depends on: Phase 0) - Acceptance: `pytest tests/tools/bim/tx -k "test_entry_staged_right_after_the_plan_check_is_refused_and_kept or test_unreadable_target_fails_only_that_source"` passes. The first wraps `staging._check_plan` so that another writer stages a blob for a target right after the real check returns; it asserts `ConcurrentChangeError`, the other writer's blob still in the index, HEAD unchanged and no manifest. It fails against the old code. The second makes `staging._read` raise `PermissionError` for one target and asserts `ApplyError` that is not `RecoveryRequiredError`, with git state unchanged and no manifest. It fails against the old code, where the `PermissionError` escapes.
- [ ] Add the limit paragraph to the `commit_paths` docstring (depends on: Phase 0) - Acceptance: `rg -c "index lock" src/tools/bim/shared/git_commit.py` prints 1 or more.

**Exit Criteria**: `pytest tests/tools/bim/tx/test_staging_hardening.py tests/tools/bim/test_git_commit.py` passes.

### Phase 2: Integration
**Goal**: A stopped run starts nothing, source reads are bounded, and tests and docs match the behavior.

**Tasks**:
- [ ] Return after `retry_journal()` when the run is stopped, in `_commit_source` and `_move` (depends on: Phase 1) - Acceptance: `pytest tests/tools/bim/tx/test_ingest_stops.py -k "journal_retry"` passes. The new file reuses the bed fixtures of `tests/tools/bim/tx/conftest.py` and the helpers of `tests/tools/bim/tx/fixtures/ingest.py`. Two tests make the first journal commit fail with `ApplyError` and the retried one fail with `RecoveryRequiredError`, then assert no further commit exists and the next source (or the move) left no note and no record; both fail against the old code. The third makes the retry fail with `ApplyError` again and asserts the next source commits and its commit holds the earlier failure entry.
- [ ] Add `read_source`; use it in `_move_still_valid` and `_ask_backend` with the hash check before the decode (depends on: Phase 1) - Acceptance: `pytest tests/tools/bim/tx -k test_source_that_grows_after_the_scan_is_not_read_whole` passes: the source grows past `MAX_SOURCE_BYTES` after selection, the journal says `changed during the run`, and the backend is not called. `pytest tests/tools/bim/tx/test_sources.py -k test_read_source_stops_one_byte_past_the_cap` passes too: a file of `MAX_SOURCE_BYTES + 10` bytes gives exactly `MAX_SOURCE_BYTES + 1` bytes.
- [ ] Raise `SourcePathError` for an unreadable explicit PATH in `file_for_path` (depends on: Phase 1) - Acceptance: `pytest tests/tools/bim/tx/test_sources.py -k test_unreadable_explicit_path_is_a_source_path_error` passes (two cases: a mode 000 file, and a file in a mode 000 directory; skip as root).
- [ ] Match whole citations in the `move_writes` several-lines guard (depends on: Phase 1) - Acceptance: `pytest tests/tools/bim/tx/test_move_safety.py -k "test_longer_citation_does_not_block_a_move or test_quoted_citation_on_one_of_several_source_lines_blocks_the_move"` passes, and `test_note_with_several_source_lines_blocks_the_move_and_writes_nothing` still passes. The quoted-citation test is a pin: it passes against the old code too.
- [ ] Tighten two existing tests in `tests/tools/bim/tx/test_staging_hardening.py` (depends on: Phase 1) - Acceptance: `rg -c "pytest.raises\(\(ApplyError, RecoveryRequiredError\)\)" tests/tools/bim/tx/test_staging_hardening.py` finds no line (R14: the HEAD test asserts `ConcurrentChangeError`, which is an `ApplyError` and not a `RecoveryRequiredError`, and gets the name `test_staged_targets_on_unborn_branch_are_refused_before_commit`, because the plan check refuses it and no git call fails), and the root skip of `test_unreadable_or_non_utf8_voice_falls_back_to_the_default_with_a_warning_naming_the_file` is a `marks=` on its `unreadable` parameter only (R12). Premise: `rg -c "skipif\(AS_ROOT, reason=\"root reads mode-000 files\"\)" tests/tools/bim/tx/test_staging_hardening.py` prints 1; when it does not, stop and report.
- [ ] Document in the `bim tx ingest` section of `docs/source/tools/bim.rst`, and add the `CHANGELOG.md` entries (depends on: Phase 1) - Acceptance: `uv run sphinx-build -b html docs/source docs/build/html` exits 0, and the section states: the partial-commit stop and how to clear it (check the named commit and the notes it lacks, repair the notes first, delete the named manifest file last; the next run then takes that source again); the two stops that keep the manifest and need no deletion (HEAD lost its branch; a branch ref that git cannot read); the documented index limit, with the file-mode sentence; that PATH refuses a file over 1 MiB; that a `voice.md` symlink or an unreadable `voice.md` gives the default voice with a warning; that a move is refused for a note with several source lines or an unreadable note; that an explicit PATH skips the settle window and the source cap.

**Exit Criteria**: `pytest tests/tools/bim` passes. The project's full test gate and `uv run mypy src/lib/ src/tools/` pass once.

## Test Strategy

### Critical Scenarios
- **Happy path**: a normal ingest of two sources → Expected: two commits, two records, no manifest left.
- **Edge case**: a landed commit where one write did not change bytes → Expected: recovery keeps the commit and stores the record.
- **Edge case**: another writer stages a target right after the plan check → Expected: `ConcurrentChangeError`, their index entry kept.
- **Error case**: the HEAD probe times out after the commit landed → Expected: `RecoveryRequiredError`, files and manifest kept, the next run finishes the recovery.
- **Error case**: a commit with the transaction id lacks a changed file → Expected: every run stops with `RecoveryRequiredError` until a person removes the manifest.
- **Error case**: the branch ref is damaged, or HEAD lost its branch after the commit landed → Expected: `RecoveryRequiredError`, files, index and manifest kept; after the ref is repaired the next run finishes the recovery.
- **Error case**: the journal retry needs recovery → Expected: no further transaction in that run.

## Risks

- **The rework breaks recovery again, as cycle 1 did**: every fix has a named test that fails against the old code, and the existing staging tests stay in the gate.
- **A partial commit blocks every later run**: this is the intent; the message names the commit and the manifest, and the docs say how to clear it.
- **The index window that stays open**: documented in code and docs; the lost blob stays in the object store until git prunes it.
- **`tests/tools/bim/tx/test_staging_hardening.py` passes 800 lines**: it has 528 lines now; the pipeline tests go to the new file to keep it under the limit.
