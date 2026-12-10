---
eligibility: test -f docs/dev/project-management/prds/done/00254-bim-tx-ingest-recovery-hardening-v1.md && test -f docs/dev/project-management/prds/done/00252-bim-tx-ingest-git-errors-v1.md
design: skip
default_model: opus
model_tier_rationale: changes the landed check that decides between keeping and rolling back a transaction (a guard on a destructive path); exact code is given, but this code regressed twice in 00153
---

# bim tx: recovery finds off-HEAD commits, journal flag, quoted citations

Source: rows raised against PRD 00254 in `docs/dev/project-management/autopilot/deferred/202611291200-deferred.json` (one `design-open-item`, severity high; two `out-of-scope-finding`, severity low; the cycle-2 cap-regression stall and its two cap-overflow rows, severity high), and the open items of `docs/dev/project-management/designs/00254-bim-tx-ingest-recovery-hardening-v1-design.md` (`## Review log`, dispatches 2 and 3). This PRD is the triage result for ledger keys c0be1f9a6290 (the design-open-item), ad583e90b208 (the stall), b8a8f96adc41 (review 2, row R1) and 3f3ddedf5f76 (review 2, row R2). User decisions 2026-12-10: options 5 and 6 of that design doc are closed as documented limits (see Capability: Documented limits). This PRD must be done before `feature/merge-klyreon-to-bim` ships.

Amended 2026-12-10, before planning: the user asked for review row R3 of `docs/dev/project-management/reviews/00254-bim-tx-ingest-recovery-hardening-v1-review-1.md` (a source that grows past the cap between the size check and the first hash) to be fixed, so Capability: Bounded source hash is added; the journal-flag test now uses two journal faults, because with one fault the retry before `b` commits and the old code passes it; the placeholder task of Phase 2 is removed. The eligibility also waits for PRD 00252, which rewrites the `if not out or not paths` line of `landed_commit` that this PRD's off-HEAD search follows.

Amended again 2026-12-10, user decision: PRD 00254 stopped at its rework cap with two high rows on the manual recovery text of `docs/source/tools/bim.rst` (rows R1 and R2 of `docs/dev/project-management/reviews/00254-bim-tx-ingest-recovery-hardening-v1-review-2.md`). PRD 00254 moved to done, its four triage stubs were removed, and this PRD took their rows, so Capability: Recovery stop instructions is added. It also takes the low rows R4 and R5 of that review, which are on the same lines.

## Overview

### Problem Statement

Five defects remain in `bim tx ingest` after PRD 00254:

1. **Recovery does not see a transaction commit off HEAD.** `landed_commit` in `src/tools/bim/shared/git_commit.py` searches only `since..HEAD`. When the user switches branch between a crash and the next run, or a branch that began on an unborn HEAD is lost, the transaction commit exists but is not in that range. Recovery then reads "not landed", restores files, deletes the manifest and stores no record. Back on the branch that holds the commit, the source is cited but unrecorded, so the next run ingests it again.
2. **`journal_pending` is never cleared** when the failed journal rides a later source commit (`_Runner.apply` in `src/tools/bim/commands/tx/shared/pipeline.py`). The run then tries an empty journal commit before every later transaction. Git refuses it, and the run adds the warning `run journal not committed: git commit failed: ` with an empty reason. Measured 2026-12-10 with three sources.
3. **A quoted citation is not a citation.** `sources()` in `src/tools/bim/commands/tx/shared/format.py` keeps single quotes: `- source:: 'mirror:git/a.md'` parses to `'mirror:git/a.md'`. A quoted entry after a comma (`x.md, "mirror:git/a.md"`) is not split, so it parses as one entry. Such a note is not seen as citing its source: provenance, same-source suppression and the move rewrite all miss it.
4. **A source can outgrow the cap between the size check and the hash.** `_scan_root` and `file_for_path` in `src/tools/bim/commands/tx/shared/sources.py` check the size with `stat`, then `_hash` reads the whole file. A file that grows to `MAX_SOURCE_BYTES + 1` bytes in between keeps the hash of those bytes, so the bounded `read_source` in `_ask_backend` matches it and the oversized source reaches the backend (review row R3). A file that grows further is hashed whole.
5. **Two manual recovery instructions can lose a transaction.** In the `HEAD named commit <sha> when the transaction began and names no commit now` stop of `docs/source/tools/bim.rst`, an empty `Tx-Id` search is read as "the transaction did not land". It only shows that no ref and no reflog holds the commit (reflogs expire, git prunes), and the next run on a branch that holds `<sha>` then undoes the transaction and deletes the manifest. In the damaged-ref stop, the `logs/HEAD` fallback takes the last tip that this worktree wrote; that tip is old when another worktree moved the branch later. The text also never says how to learn `<branch>` (`git symbolic-ref` fails in that state) or how to write the tip back, and its fallback needs a `checkout: moving from X to <branch>` line that a branch made by `git init`, a clone or `git checkout --orphan` does not have.

### Target Users

A person who runs `bim tx ingest` on a vault under git, with more than one branch or with hand-edited `source::` lines.

### Success Metrics

- Every test named in the Implementation Phases passes.
- `rg -c "def _refuse_elsewhere" src/tools/bim/shared/git_commit.py` prints 1.
- The project's full test gate passes once, after the last task.
- `CHANGELOG.md` has three `**bim**:` Fixed entries for this PRD (recovery off HEAD; quoted citations; a source that grows past the cap).

## Functional Decomposition

### Capability: Off-HEAD transaction commits

Recovery stops, and keeps the manifest, when a commit that carries the transaction id exists outside the range it searched.

#### Feature: Search all refs and the reflog before "not landed"
- **Description**: `landed_commit` returns None only when no commit on any ref or in any reflog carries the needle.
- **Inputs**: `root`, `since`, `needle`, `paths` (unchanged signature).
- **Outputs**: unchanged on the found path; on the not-found path either None or `GitCommitError`.
- **Behavior**: When `since..HEAD` (or `HEAD`) holds no commit with the needle, and when HEAD is unborn with `since == ""`, run `git log --format=%H -E --grep=^<needle>$ --all --reflog --`. Any hit raises `GitCommitError(f"commit {hits[0]} holds the transaction but is not in {revision}; check out a branch that contains it")`, where `revision` is `f"{since}..HEAD"`, `"HEAD"`, or `"HEAD"` for the unborn case. No hit returns None as today. Callers already turn this error into `RecoveryRequiredError` and keep the manifest (`_landed` and `recover_interrupted` in `src/tools/bim/commands/tx/shared/staging.py`); they do not change. Transaction ids are unique per run, so a hit is always this transaction. Measured 2026-12-10: in a repo with no commit, this `git log` exits 0 with no output; from one worktree it also finds a commit that only another worktree's HEAD reflog holds (git 2.54).

### Capability: Journal retry

#### Feature: Clear the pending flag after any committed transaction
- **Description**: A transaction that commits also commits the current journal, so nothing is pending after it.
- **Inputs**: none.
- **Outputs**: `_Runner.journal_pending` is False after every successful `_Runner.apply`.
- **Behavior**: In `_Runner.apply`, after `self.journal_raw = journal`, add `self.journal_pending = False`. `commit_journal` keeps its own assignments.

### Capability: Quoted citations

#### Feature: Unquote source entries
- **Description**: `sources()` drops one pair of matching outer quotes from each entry, and splits before a quoted `mirror:` entry.
- **Inputs**: `ZettelData` (unchanged).
- **Outputs**: `list[str]` of unquoted citations.
- **Behavior**: `_MIRROR_SPLIT` becomes `re.compile(rf",\s*(?=[\"']?{MIRROR_PREFIX})")`. A new helper `_unquote(text: str) -> str` returns `text[1:-1].strip()` when `len(text) >= 2 and text[0] == text[-1] and text[0] in "'\""`, else `text`. `sources()` returns `[_unquote(part.strip()) for item in _strings(data.reference.get("source")) for part in _MIRROR_SPLIT.split(item)]`. An unbalanced quote (`'mirror:git/a.md`) stays as it is. `move_writes` needs no change: a quoted citation now counts as citing, and its rewrite writes the new path without quotes.

### Capability: Bounded source hash

#### Feature: Hash at most the cap
- **Description**: The scan and an explicit PATH hash at most `MAX_SOURCE_BYTES + 1` bytes, and refuse a file whose read passes the cap.
- **Inputs**: A source path.
- **Outputs**: The digest, the `larger than` warning, or `SourcePathError`.
- **Behavior**: In `_scan_root`, replace `files.append(MirrorFile(name, rel, path, _hash(path), stat.st_mtime))` with `data = read_source(path)`, then `if len(data) > MAX_SOURCE_BYTES:` append `f"skipped {path}: larger than {MAX_SOURCE_BYTES} bytes"` to `warnings` and `continue`, else `files.append(MirrorFile(name, rel, path, hashlib.sha256(data).hexdigest(), stat.st_mtime))`. In `file_for_path`, replace `digest = _hash(target)` with `data = read_source(target)`, then `if len(data) > MAX_SOURCE_BYTES:` raise `SourcePathError(f"source too large: {path} is larger than {MAX_SOURCE_BYTES} bytes")` inside the same `try` (`SourcePathError` is a `ValueError`, so the `except OSError` does not catch it), then `digest = hashlib.sha256(data).hexdigest()`. Delete `_hash`, which nothing calls then. The `stat` size check stays as the cheap first refusal. A recorded hash then covers at most `MAX_SOURCE_BYTES` bytes, so the hash check in `_ask_backend` refuses any later read of `MAX_SOURCE_BYTES + 1` bytes.

### Capability: Recovery stop instructions

The manual steps of the recovery stops never lead the owner to delete a transaction that git may still hold, and never take a branch tip that hides one.

#### Feature: Keep a copy of the manifest when the search finds nothing
- **Description**: The lost-branch stop no longer reads an empty `Tx-Id` search as "did not land".
- **Inputs**: none.
- **Outputs**: `docs/source/tools/bim.rst` text.
- **Behavior**: In the entry for ``HEAD named commit <sha> when the transaction began and names no commit now``, replace the paragraph that starts `When this prints a commit, check out a branch that holds it` and ends `undoes a transaction that did not land. Do not delete the manifest.` with Block A of Module: docs, verbatim.

#### Feature: Repair a damaged branch ref without a stale tip
- **Description**: The damaged-ref stop names the HEAD file, searches for the transaction commit before it falls back to `logs/HEAD`, covers a branch without a checkout line, and says how to write the tip.
- **Inputs**: none.
- **Outputs**: `docs/source/tools/bim.rst` text.
- **Behavior**: In the entry for ``cannot tell an unborn HEAD from a broken branch ref: git symbolic-ref failed: <git error>``, replace the paragraph that starts `The text after ``git symbolic-ref failed:`` is the error of git.` and ends with the `manifest.` line before the ``HEAD names an object that is not a commit`` paragraph with Block B of Module: docs, verbatim. The ``HEAD names an object that is not a commit`` paragraph stays. With the off-HEAD search of `landed_commit`, a tip that is too old cannot hide a transaction commit that a ref or a reflog holds: ingest stops on it.

### Capability: Documented limits

#### Feature: Close options 5 and 6 of the 00254 design
- **Description**: Record the user's decisions of 2026-12-10 where a reader of the code finds them.
- **Inputs**: none.
- **Outputs**: docstring and `bim.rst` text.
- **Behavior**: Option 5 (judge "landed whole" by tree content) is closed: the `landed_commit` docstring gets the paragraph in Module: git commit helpers. Option 6 (compare the index mode) is closed: the `commit_paths` docstring and `bim.rst` already state the mode limit, and stay as they are.

## Structural Decomposition

### Repository Structure

```
src/tools/bim/shared/git_commit.py                       # Off-HEAD transaction commits; Documented limits
src/tools/bim/commands/tx/shared/pipeline.py             # Journal retry
src/tools/bim/commands/tx/shared/format.py               # Quoted citations
src/tools/bim/commands/tx/shared/sources.py              # Bounded source hash
docs/source/tools/bim.rst                                # Off-HEAD stop; Recovery stop instructions; Documented limits
CHANGELOG.md                                             # Fixed entries
tests/tools/bim/tx/test_recovery_refs.py                 # new: off-HEAD tests
tests/tools/bim/tx/test_ingest_stops.py                  # journal flag test
tests/tools/bim/tx/test_format.py                        # unquote tests
tests/tools/bim/tx/test_move_safety.py                   # quoted citation move test
```

### Module: git commit helpers
- **Maps to capability**: Off-HEAD transaction commits; Documented limits
- **Location**: `src/tools/bim/shared/git_commit.py`
- **Responsibility**: add `_refuse_elsewhere(root: Path, grep: str, revision: str) -> None`, which runs `_run(root, ["log", "--format=%H", "-E", grep, "--all", "--reflog", "--"])` and raises the `GitCommitError` above on a hit. In `landed_commit`, compute `grep` before the `_has_head` check; call `_refuse_elsewhere(root, grep, "HEAD")` before `return None` in the unborn branch (`since == ""`), and `_refuse_elsewhere(root, grep, revision)` before `return None` when `out` is empty. Add to the `landed_commit` docstring `Raises:` text: "or a commit outside the searched range carries ``needle`` (another branch, or only a reflog)". Add this paragraph to the docstring: "Limit: "landed whole" is judged by the changed file names of the commit, not by its content. Two rare answers are wrong: another writer who commits one target with our exact bytes during the apply makes the commit look partial (recovery stops, nothing changes), and a work-tree write in the documented index window of ``commit_paths`` is accepted as landed (the same result as a run without a crash). A content check needs blob ids that follow git's clean filters. Decision 2026-12-10: keep the name check."
- **Exports**: unchanged (`landed_commit`, `GitCommitError`).
- New symbols: `_refuse_elsewhere`

### Module: tx pipeline
- **Maps to capability**: Journal retry
- **Location**: `src/tools/bim/commands/tx/shared/pipeline.py`
- **Responsibility**: in `_Runner.apply`, add `self.journal_pending = False` after `self.journal_raw = journal`.
- **Exports**: unchanged (`run_ingest`).

### Module: tx format
- **Maps to capability**: Quoted citations
- **Location**: `src/tools/bim/commands/tx/shared/format.py`
- **Responsibility**: the `_MIRROR_SPLIT` pattern, `_unquote` and the `sources` body given in Feature: Unquote source entries; the `sources` docstring becomes "Return the ``source`` values, split before every later ``mirror:`` (quoted or not), stripped and unquoted."
- **Exports**: unchanged (`sources`).
- New symbols: `_unquote`

### Module: tx sources
- **Maps to capability**: Bounded source hash
- **Location**: `src/tools/bim/commands/tx/shared/sources.py`
- **Responsibility**: `_scan_root` and `file_for_path` hash the bounded read given in Feature: Hash at most the cap; `_hash` is removed.
- **Exports**: unchanged (`scan_mirrors`, `file_for_path`, `read_source`).

### Module: docs
- **Maps to capability**: Off-HEAD transaction commits; Recovery stop instructions; Documented limits
- **Location**: `docs/source/tools/bim.rst`, `CHANGELOG.md`
- **Responsibility**: in the "Recovery stops" list of `bim.rst`, change "Three stops need your action" to "Four stops need your action" and add an entry for ``commit <sha> holds the transaction but is not in <range>; check out a branch that contains it`` with the text: "Check out a branch that contains the named commit (``git branch --contains <sha>``) and run ``bim tx ingest`` again; it finishes the transaction there. When no branch contains it (only a reflog holds it) and you do not want the transaction, delete the named manifest file. Do not delete the manifest before that." After the list, add: "Recovery judges that a commit holds the whole transaction by the names of the files it changed. When another writer commits one of the notes with exactly bim's bytes during a run, recovery stops as partial although nothing is lost; clear it as described for that stop." Put Block A and Block B below in place, as Capability: Recovery stop instructions says. Add to `CHANGELOG.md` under `[Unreleased]` / `### Fixed`: "- **bim**: `bim tx ingest` recovery stops and keeps its manifest when the transaction commit is on another branch or only in a reflog, instead of rolling back", "- **bim**: `bim tx` reads a `source::` citation in single or double quotes as a citation" and "- **bim**: `bim tx ingest` skips a source that grows past 1 MiB while the scan reads it, instead of sending it to the backend".
- **Exports**: none.

Block A (two-space indent, as in the list item):

```rst
  When this prints a commit, check out a branch that holds it
  (``git branch --contains <commit>`` lists them; when none does, make one
  with ``git branch <name> <commit>``). Then run ``bim tx ingest`` again. It
  keeps the landed commit and stores its record.

  When it prints nothing, no ref and no reflog holds the transaction commit:
  the transaction did not land, or git expired or pruned the commit. Copy the
  manifest file to a place outside the staging directory first. Then check
  out a branch that holds ``<sha>`` and run ``bim tx ingest`` again. That run
  undoes the transaction and deletes the manifest. Do not delete the manifest
  yourself.
```

Block B (two-space indent, as in the list item):

```rst
  The text after ``git symbolic-ref failed:`` is the error of git. When it is
  ``No such ref: HEAD``, the branch ref is damaged. Repair it, then run
  ``bim tx ingest`` again. Do not delete the manifest.

  1. Find the branch name. ``git rev-parse --git-path HEAD`` prints the HEAD
     file. It holds ``ref: refs/heads/<branch>``.
  2. Find the last tip of the branch in its own reflog.
     ``git rev-parse --git-path logs/refs/heads/<branch>`` prints that file.
     Take the new-id column of its last line, whatever kind of entry it is.
  3. When that file is missing, search for the transaction commit:
     ``git log --all --reflog --format=%H -E --grep='^Tx-Id: <tx_id>$' --``,
     with ``tx_id`` from the manifest file. The search also reads the
     reflogs of the other worktrees. When it prints a commit, use that
     commit as the tip.
  4. When the search prints nothing, use ``logs/HEAD``
     (``git rev-parse --git-path logs/HEAD``). It mixes every branch that
     this worktree checked out. Find the last
     ``checkout: moving from X to <branch>`` line, or start at the first
     line when there is none (a branch made by ``git init``, a clone or
     ``git checkout --orphan``). Take the new-id column of the last line
     before the next ``checkout: moving from <branch> to ...`` line, or of
     the last line of the file. This tip is old when another worktree moved
     the branch later; ingest still stops when a ref or a reflog holds the
     transaction commit.
  5. Write the tip: ``git update-ref refs/heads/<branch> <commit>``.

  For a different git error, correct that error and run again. Do not delete
  the manifest.
```

### Module: tests
- **Maps to capability**: all
- **Location**: `tests/tools/bim/tx/test_recovery_refs.py`, `tests/tools/bim/tx/test_ingest_stops.py`, `tests/tools/bim/tx/test_format.py`, `tests/tools/bim/tx/test_move_safety.py`
- **Responsibility**: the regression tests named in the phases; each fails against the code before this PRD.
- **Exports**: none.
- New symbols: `tests/tools/bim/tx/test_recovery_refs.py`, `test_landed_commit_refuses_a_transaction_commit_on_another_branch`, `test_landed_commit_refuses_a_transaction_commit_only_in_the_reflog`, `test_landed_commit_on_an_unborn_head_refuses_a_lost_branch_commit`, `test_landed_commit_returns_none_when_no_ref_holds_the_transaction`, `test_recovery_after_a_branch_switch_keeps_the_manifest_and_files`, `test_committed_transaction_clears_the_pending_journal`, `test_sources_unquotes_each_entry`, `test_quoted_citation_moves_to_the_new_path`, `test_source_that_grows_past_the_cap_during_the_scan_is_skipped`, `test_explicit_path_that_grows_past_the_cap_is_too_large`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **git commit helpers**: the off-HEAD search.
- **tx pipeline**: the cleared flag.
- **tx format**: unquoted citations.
- **tx sources**: the bounded hash.

### Core Layer (Phase 1)
- **docs**: Depends on [git commit helpers, tx format]

### Integration Layer (Phase 2)
- **tests**: written per task with its module (test first); no separate integration step.

## Implementation Phases

### Phase 0: Foundation
**Goal**: the four code fixes, each with its regression tests.

**Tasks**:
- [ ] Off-HEAD search in `src/tools/bim/shared/git_commit.py` (no deps) - Acceptance: new file `tests/tools/bim/tx/test_recovery_refs.py` holds `test_landed_commit_refuses_a_transaction_commit_on_another_branch` (commit with `Tx-Id: t-1` on branch `a`, `git checkout -b b <base>`, `landed_commit(top, base, "Tx-Id: t-1")` raises `GitCommitError` whose text holds the commit sha and `is not in`), `test_landed_commit_refuses_a_transaction_commit_only_in_the_reflog` (same commit, then `git reset --hard <base>` on the same branch), `test_landed_commit_on_an_unborn_head_refuses_a_lost_branch_commit` (first commit on an unborn branch, then `git update-ref -d refs/heads/<branch>`, `landed_commit(top, "", needle)` raises), `test_landed_commit_returns_none_when_no_ref_holds_the_transaction` (control: returns None), and `test_recovery_after_a_branch_switch_keeps_the_manifest_and_files` (a crash after the transaction commit landed, modeled on `test_probe_failure_after_a_landed_commit_keeps_files_and_manifest` in `tests/tools/bim/tx/test_staging_hardening.py`; then a branch switch to `head_before`; `recover_interrupted` raises `RecoveryRequiredError`, the manifest file still exists, and no file is restored). Each of the first three and the fifth fails on the old code. Premise: run `pytest tests/tools/bim/tx/test_staging_hardening.py tests/tools/bim/test_git_commit.py` after the change; when an existing test pins a rollback for a transaction commit that exists off HEAD, stop and report; do not change that test.
- [ ] Clear `journal_pending` in `src/tools/bim/commands/tx/shared/pipeline.py` (no deps) - Acceptance: new test `test_committed_transaction_clears_the_pending_journal` in `tests/tools/bim/tx/test_ingest_stops.py`, built like `test_journal_retry_that_fails_again_rides_the_next_commit`, with the same two journal faults (`{JOURNAL: [ApplyError(DISK_FULL), ApplyError(UNREADABLE)]}`: the first journal commit and its retry fail, so the journal rides the `b` commit) and sources `a.md`, `b.md`, `c.md`: no apply with a `JOURNAL` subject runs between the `b` and `c` source commits (from the `seen` list of `_fault`), and `_not_committed(result) == [f"{NOT_COMMITTED} {DISK_FULL}", f"{NOT_COMMITTED} {UNREADABLE}"]`. It fails on the old code, which retries an empty journal commit before `c` and adds a third warning that ends with `git commit failed: ` (measured 2026-12-10 by the PRD 00254 task 6 test author). With one fault it cannot fail: the retry before `b` commits the journal and clears the flag in the old code too.
- [ ] Unquote citations in `src/tools/bim/commands/tx/shared/format.py` (no deps) - Acceptance: new parametrized test `test_sources_unquotes_each_entry` in `tests/tools/bim/tx/test_format.py` with the cases `"'mirror:git/a.md'"` -> `["mirror:git/a.md"]`, `'"mirror:git/a.md"'` -> `["mirror:git/a.md"]`, `'x.md, "mirror:git/a.md"'` -> `["x.md", "mirror:git/a.md"]`, `"mirror:git/a.md, 'mirror:git/b.md'"` -> `["mirror:git/a.md", "mirror:git/b.md"]`, and the unbalanced control `"'mirror:git/a.md"` -> `["'mirror:git/a.md"]`; and new test `test_quoted_citation_moves_to_the_new_path` in `tests/tools/bim/tx/test_move_safety.py`: a note committed with `_note(f"'{OLD}'")`, `move_writes(top, paths, snapshots, OLD, NEW)` returns `why is None` and a write for `NOTE_REL` whose bytes hold `f"- source:: {NEW}\n"`. Both fail on the old code. Existing tests in `tests/tools/bim/tx/test_move_safety.py` and `tests/tools/bim/tx/test_format.py` stay green; when `test_quoted_citation_of_another_path_does_not_block_a_move` or `test_quoted_citation_on_one_of_several_source_lines_blocks_the_move` goes red, stop and report; do not change it.
- [ ] Hash at most `MAX_SOURCE_BYTES + 1` bytes in `_scan_root` and `file_for_path` of `src/tools/bim/commands/tx/shared/sources.py`, and delete `_hash` (no deps) - Acceptance: new tests `test_source_that_grows_past_the_cap_during_the_scan_is_skipped` and `test_explicit_path_that_grows_past_the_cap_is_too_large` in `tests/tools/bim/tx/test_ingest_stops.py` (`tests/tools/bim/tx/test_sources.py` has 794 lines). Each writes a mirror file of `MAX_SOURCE_BYTES + 1` bytes and patches `pathlib.Path.stat` to report `st_size` 10 for that path only (the growth between the size check and the read; every other field and every other path stays real). `scan_mirrors` leaves the file out and warns `skipped <path>: larger than 1048576 bytes`; `file_for_path` raises `SourcePathError` whose text starts `source too large:`. Both fail on the old code, which hashes the whole file and keeps it. `rg -c "def _hash" src/tools/bim/commands/tx/shared/sources.py` finds no line, and `pytest tests/tools/bim/tx/test_sources.py` passes.

**Exit Criteria**: the tests above pass.

### Phase 1: Core
**Goal**: the docs and the changelog match the new behavior, the recovery stop instructions and the two closed options.

**Tasks**:
- [ ] Docs and docstrings (depends on: Phase 0) - Acceptance: `rg -c "Four stops need your action" docs/source/tools/bim.rst` prints 1; `rg -c "check out a branch that contains it" docs/source/tools/bim.rst` prints at least 1; `rg -c "did not land; check out" docs/source/tools/bim.rst` finds no line; `rg -c "to a place outside the staging directory first" docs/source/tools/bim.rst` prints 1; `rg -c "line when there is none" docs/source/tools/bim.rst` prints 1; `rg -c "git update-ref refs/heads/<branch> <commit>" docs/source/tools/bim.rst` prints 1; `rg -c "HEAD names an object that is not a commit" docs/source/tools/bim.rst` prints 1; `rg -c "Decision 2026-12-10: keep the name check" src/tools/bim/shared/git_commit.py` prints 1; `CHANGELOG.md` holds the three Fixed lines of Module: docs; `uv run sphinx-build -b html docs/source docs/build/html` exits 0.

**Exit Criteria**: the project's full test gate passes once; mypy over `src/lib/` and `src/tools/` is clean.

### Phase 2: Integration
**Goal**: none beyond Phase 1; the tests ship with their tasks.

**Tasks**: none.

**Exit Criteria**: Phase 1 exit criteria hold.

## Test Strategy

### Critical Scenarios
- **Happy path**: a crash after a landed commit, recovery on the same branch -> Expected: the commit is kept and the record stored (existing tests stay green).
- **Edge case**: a branch switch between the crash and the next run -> Expected: `RecoveryRequiredError`, manifest kept, no file restored.
- **Edge case**: a transaction began on an unborn HEAD, the branch is lost -> Expected: `landed_commit` raises instead of returning None.
- **Edge case**: `- source:: 'mirror:git/a.md'` -> Expected: `sources()` returns `["mirror:git/a.md"]`, and a move rewrites it.
- **Error case**: a journal commit and its retry fail, then two source commits -> Expected: two warnings, no empty journal commit.
- **Error case**: a source grows past the cap between the size check and the read -> Expected: skipped with the `larger than` warning, never sent to the backend.

## Risks

- **A reflog hit stops a run the user wanted to roll back** (for example after a deliberate `git reset --hard`): the stop message and `bim.rst` tell the user to delete the manifest when the transaction is not wanted. The stop changes nothing, so this is the safe side.
- **`git log --all --reflog` reads the whole history**: it runs only when the searched range holds no transaction commit, which is the failure path of an apply or a recovery.
- **Unquoting changes which notes cite a source**: the change only adds notes that a person meant as citations; an unbalanced quote is left as it is.
- **The manual repair text follows git's reflog layout**: the `logs/HEAD` and `logs/refs/heads/<branch>` files were measured on git 2.56.1 and the cross-worktree search on git 2.54 (2026-12-10); a reftable repository has no such files, and the text then needs `git reflog show <branch>` instead.
