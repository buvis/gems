---
eligibility: test -f docs/dev/project-management/prds/done/00254-bim-tx-ingest-recovery-hardening-v1.md
design: skip
default_model: opus
model_tier_rationale: changes the landed check that decides between keeping and rolling back a transaction (a guard on a destructive path); exact code is given, but this code regressed twice in 00153
---

# bim tx: recovery finds off-HEAD commits, journal flag, quoted citations

Source: rows raised against PRD 00254 in `docs/dev/project-management/autopilot/deferred/202611291200-deferred.json` (one `design-open-item`, severity high; two `out-of-scope-finding`, severity low), and the open items of `docs/dev/project-management/designs/00254-bim-tx-ingest-recovery-hardening-v1-design.md` (`## Review log`, dispatches 2 and 3). User decisions 2026-12-10: options 5 and 6 of that design doc are closed as documented limits (see Capability: Documented limits). This PRD must be done before `feature/merge-klyreon-to-bim` ships.

## Overview

### Problem Statement

Three defects remain in `bim tx ingest` after PRD 00254:

1. **Recovery does not see a transaction commit off HEAD.** `landed_commit` in `src/tools/bim/shared/git_commit.py` searches only `since..HEAD`. When the user switches branch between a crash and the next run, or a branch that began on an unborn HEAD is lost, the transaction commit exists but is not in that range. Recovery then reads "not landed", restores files, deletes the manifest and stores no record. Back on the branch that holds the commit, the source is cited but unrecorded, so the next run ingests it again.
2. **`journal_pending` is never cleared** when the failed journal rides a later source commit (`_Runner.apply` in `src/tools/bim/commands/tx/shared/pipeline.py`). The run then tries an empty journal commit before every later transaction. Git refuses it, and the run adds the warning `run journal not committed: git commit failed: ` with an empty reason. Measured 2026-12-10 with three sources.
3. **A quoted citation is not a citation.** `sources()` in `src/tools/bim/commands/tx/shared/format.py` keeps single quotes: `- source:: 'mirror:git/a.md'` parses to `'mirror:git/a.md'`. A quoted entry after a comma (`x.md, "mirror:git/a.md"`) is not split, so it parses as one entry. Such a note is not seen as citing its source: provenance, same-source suppression and the move rewrite all miss it.

### Target Users

A person who runs `bim tx ingest` on a vault under git, with more than one branch or with hand-edited `source::` lines.

### Success Metrics

- Every test named in the Implementation Phases passes.
- `rg -c "def _refuse_elsewhere" src/tools/bim/shared/git_commit.py` prints 1.
- The project's full test gate passes once, after the last task.
- `CHANGELOG.md` has two `**bim**:` Fixed entries for this PRD (recovery off HEAD; quoted citations).

## Functional Decomposition

### Capability: Off-HEAD transaction commits

Recovery stops, and keeps the manifest, when a commit that carries the transaction id exists outside the range it searched.

#### Feature: Search all refs and the reflog before "not landed"
- **Description**: `landed_commit` returns None only when no commit on any ref or in any reflog carries the needle.
- **Inputs**: `root`, `since`, `needle`, `paths` (unchanged signature).
- **Outputs**: unchanged on the found path; on the not-found path either None or `GitCommitError`.
- **Behavior**: When `since..HEAD` (or `HEAD`) holds no commit with the needle, and when HEAD is unborn with `since == ""`, run `git log --format=%H -E --grep=^<needle>$ --all --reflog --`. Any hit raises `GitCommitError(f"commit {hits[0]} holds the transaction but is not in {revision}; check out a branch that contains it")`, where `revision` is `f"{since}..HEAD"`, `"HEAD"`, or `"HEAD"` for the unborn case. No hit returns None as today. Callers already turn this error into `RecoveryRequiredError` and keep the manifest (`_landed` and `recover_interrupted` in `src/tools/bim/commands/tx/shared/staging.py`); they do not change. Transaction ids are unique per run, so a hit is always this transaction. Measured 2026-12-10: in a repo with no commit, this `git log` exits 0 with no output.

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
docs/source/tools/bim.rst                                # Off-HEAD stop; Documented limits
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

### Module: docs
- **Maps to capability**: Off-HEAD transaction commits; Documented limits
- **Location**: `docs/source/tools/bim.rst`, `CHANGELOG.md`
- **Responsibility**: in the "Recovery stops" list of `bim.rst`, change "Three stops need your action" to "Four stops need your action" and add an entry for ``commit <sha> holds the transaction but is not in <range>; check out a branch that contains it`` with the text: "Check out a branch that contains the named commit (``git branch --contains <sha>``) and run ``bim tx ingest`` again; it finishes the transaction there. When no branch contains it (only a reflog holds it) and you do not want the transaction, delete the named manifest file. Do not delete the manifest before that." After the list, add: "Recovery judges that a commit holds the whole transaction by the names of the files it changed. When another writer commits one of the notes with exactly bim's bytes during a run, recovery stops as partial although nothing is lost; clear it as described for that stop." Add to `CHANGELOG.md` under `[Unreleased]` / `### Fixed`: "- **bim**: `bim tx ingest` recovery stops and keeps its manifest when the transaction commit is on another branch or only in a reflog, instead of rolling back" and "- **bim**: `bim tx` reads a `source::` citation in single or double quotes as a citation".
- **Exports**: none.

### Module: tests
- **Maps to capability**: all
- **Location**: `tests/tools/bim/tx/test_recovery_refs.py`, `tests/tools/bim/tx/test_ingest_stops.py`, `tests/tools/bim/tx/test_format.py`, `tests/tools/bim/tx/test_move_safety.py`
- **Responsibility**: the regression tests named in the phases; each fails against the code before this PRD.
- **Exports**: none.
- New symbols: `tests/tools/bim/tx/test_recovery_refs.py`, `test_landed_commit_refuses_a_transaction_commit_on_another_branch`, `test_landed_commit_refuses_a_transaction_commit_only_in_the_reflog`, `test_landed_commit_on_an_unborn_head_refuses_a_lost_branch_commit`, `test_landed_commit_returns_none_when_no_ref_holds_the_transaction`, `test_recovery_after_a_branch_switch_keeps_the_manifest_and_files`, `test_committed_transaction_clears_the_pending_journal`, `test_sources_unquotes_each_entry`, `test_quoted_citation_moves_to_the_new_path`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **git commit helpers**: the off-HEAD search.
- **tx pipeline**: the cleared flag.
- **tx format**: unquoted citations.

### Core Layer (Phase 1)
- **docs**: Depends on [git commit helpers, tx format]

### Integration Layer (Phase 2)
- **tests**: written per task with its module (test first); no separate integration step.

## Implementation Phases

### Phase 0: Foundation
**Goal**: the three code fixes, each with its regression tests.

**Tasks**:
- [ ] Off-HEAD search in `src/tools/bim/shared/git_commit.py` (no deps) - Acceptance: new file `tests/tools/bim/tx/test_recovery_refs.py` holds `test_landed_commit_refuses_a_transaction_commit_on_another_branch` (commit with `Tx-Id: t-1` on branch `a`, `git checkout -b b <base>`, `landed_commit(top, base, "Tx-Id: t-1")` raises `GitCommitError` whose text holds the commit sha and `is not in`), `test_landed_commit_refuses_a_transaction_commit_only_in_the_reflog` (same commit, then `git reset --hard <base>` on the same branch), `test_landed_commit_on_an_unborn_head_refuses_a_lost_branch_commit` (first commit on an unborn branch, then `git update-ref -d refs/heads/<branch>`, `landed_commit(top, "", needle)` raises), `test_landed_commit_returns_none_when_no_ref_holds_the_transaction` (control: returns None), and `test_recovery_after_a_branch_switch_keeps_the_manifest_and_files` (a crash after the transaction commit landed, modeled on `test_probe_failure_after_a_landed_commit_keeps_files_and_manifest` in `tests/tools/bim/tx/test_staging_hardening.py`; then a branch switch to `head_before`; `recover_interrupted` raises `RecoveryRequiredError`, the manifest file still exists, and no file is restored). Each of the first three and the fifth fails on the old code. Premise: run `pytest tests/tools/bim/tx/test_staging_hardening.py tests/tools/bim/test_git_commit.py` after the change; when an existing test pins a rollback for a transaction commit that exists off HEAD, stop and report; do not change that test.
- [ ] Clear `journal_pending` in `src/tools/bim/commands/tx/shared/pipeline.py` (no deps) - Acceptance: new test `test_committed_transaction_clears_the_pending_journal` in `tests/tools/bim/tx/test_ingest_stops.py`, built like `test_journal_retry_that_fails_again_rides_the_next_commit` but with one journal fault (`{JOURNAL: [ApplyError(DISK_FULL)]}`) and sources `a.md`, `b.md`, `c.md`: no apply with a `JOURNAL` subject runs between the `b` and `c` source commits (from the `seen` list of `_fault`), and `_not_committed(result)` has exactly one entry, `f"{NOT_COMMITTED} {DISK_FULL}"`. It fails on the old code (a second warning ends with `git commit failed: `).
- [ ] Unquote citations in `src/tools/bim/commands/tx/shared/format.py` (no deps) - Acceptance: new parametrized test `test_sources_unquotes_each_entry` in `tests/tools/bim/tx/test_format.py` with the cases `"'mirror:git/a.md'"` -> `["mirror:git/a.md"]`, `'"mirror:git/a.md"'` -> `["mirror:git/a.md"]`, `'x.md, "mirror:git/a.md"'` -> `["x.md", "mirror:git/a.md"]`, `"mirror:git/a.md, 'mirror:git/b.md'"` -> `["mirror:git/a.md", "mirror:git/b.md"]`, and the unbalanced control `"'mirror:git/a.md"` -> `["'mirror:git/a.md"]`; and new test `test_quoted_citation_moves_to_the_new_path` in `tests/tools/bim/tx/test_move_safety.py`: a note committed with `_note(f"'{OLD}'")`, `move_writes(top, paths, snapshots, OLD, NEW)` returns `why is None` and a write for `NOTE_REL` whose bytes hold `f"- source:: {NEW}\n"`. Both fail on the old code. Existing tests in `tests/tools/bim/tx/test_move_safety.py` and `tests/tools/bim/tx/test_format.py` stay green; when `test_quoted_citation_of_another_path_does_not_block_a_move` or `test_quoted_citation_on_one_of_several_source_lines_blocks_the_move` goes red, stop and report; do not change it.

**Exit Criteria**: the tests above pass.

### Phase 1: Core
**Goal**: the docs and the changelog match the new behavior and the two closed options.

**Tasks**:
- [ ] Docs and docstrings (depends on: Phase 0) - Acceptance: `rg -c "Four stops need your action" docs/source/tools/bim.rst` prints 1; `rg -c "check out a branch that contains it" docs/source/tools/bim.rst` prints at least 1; `rg -c "Decision 2026-12-10: keep the name check" src/tools/bim/shared/git_commit.py` prints 1; `CHANGELOG.md` holds both Fixed lines of Module: docs; `uv run sphinx-build -b html docs/source docs/build/html` exits 0.

**Exit Criteria**: the project's full test gate passes once; mypy over `src/lib/` and `src/tools/` is clean.

### Phase 2: Integration
**Goal**: none beyond Phase 1; the tests ship with their tasks.

**Tasks**:
- [ ] none (depends on: Phase 1) - Acceptance: n/a.

**Exit Criteria**: Phase 1 exit criteria hold.

## Test Strategy

### Critical Scenarios
- **Happy path**: a crash after a landed commit, recovery on the same branch -> Expected: the commit is kept and the record stored (existing tests stay green).
- **Edge case**: a branch switch between the crash and the next run -> Expected: `RecoveryRequiredError`, manifest kept, no file restored.
- **Edge case**: a transaction began on an unborn HEAD, the branch is lost -> Expected: `landed_commit` raises instead of returning None.
- **Edge case**: `- source:: 'mirror:git/a.md'` -> Expected: `sources()` returns `["mirror:git/a.md"]`, and a move rewrites it.
- **Error case**: one failed journal commit, then two source commits -> Expected: one warning, no empty journal commit.

## Risks

- **A reflog hit stops a run the user wanted to roll back** (for example after a deliberate `git reset --hard`): the stop message and `bim.rst` tell the user to delete the manifest when the transaction is not wanted. The stop changes nothing, so this is the safe side.
- **`git log --all --reflog` reads the whole history**: it runs only when the searched range holds no transaction commit, which is the failure path of an apply or a recovery.
- **Unquoting changes which notes cite a source**: the change only adds notes that a person meant as citations; an unbalanced quote is left as it is.
