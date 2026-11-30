---
default_model: opus
model_tier_rationale: destructive blast radius - the keep rule decides which legacy originals bim deletes, and the rollback paths decide what the user is told after a partial failure
---

# bim migrate-articles hardening

Source: review ledger of PRD 00152, `docs/dev/project-management/reviews/00152-bim-tiromex-mirrors-v1-ledger.json` (cycle 1, single-voice discards R7, R8, R11, R12, R18, R19).

Held in `prds/hold/` until PRD 00152 (`bim-tiromex-mirrors`, branch `feature/merge-klyreon-to-bim`) is merged to master. Move it to `backlog/` then. Every premise below names code as of that branch at e803d802; each task re-checks its premise at execution.

## Overview

### Problem Statement

`bim migrate-articles` copies legacy article originals into a git mirror, repoints note links, and deletes the originals it can prove are no longer linked. Review of PRD 00152 found five real defects that were discarded as single-voice:

1. **Stale links from archived and skipped notes (R11).** The "an unmatched link may point to it" keep rule only reads unmatched links from clean vault notes. A link in an archived note, or in a vault note skipped at plan time, that reaches an original through an older `path_articles` value or another host's path does not keep it. The original is deleted and that link goes stale.
2. **Unicode mismatch (R19).** Link-to-source matching and the suffix compare of the keep rule compare raw resolved paths, while the git path sets are NFC. An NFD file name with an NFC link (or the reverse) reads as unmatched, and the original is deleted.
3. **Unguarded rollback (R7).** When the vault commit fails, `_note_phase` restores each written note with `atomic_write_bytes`. One `OSError` there stops the loop: the rest of the notes stay rewritten and dirty, and the user sees a bare OS error instead of which notes still differ.
4. **Lost mirror-commit report (R18).** After a successful mirror commit, an error in the note phase that is not a commit error (a `dirty_paths` failure, a `UnicodeEncodeError` from `rewrite_lines`) escapes. `execute` reports only `str(exc)`, not that mirror commit `<sha>` stays and every original is kept.
5. **Duplicate git runner (R8/R12).** `plan.py` has its own `_git`, `_REDIRECT_VARS` and `path_key`. The copy is weaker than `git_commit._run`: it does not drop `GIT_ALTERNATE_OBJECT_DIRECTORIES` or `GIT_NAMESPACE`, it does not pass `-c core.fsmonitor=false`, and a timeout or a missing git escapes raw.

### Target Users

The bim user who runs `bim migrate-articles` once per host to move a legacy article archive into a tiromex mirror, and who must not lose an original that a note still links to.

### Success Metrics

- No original is deleted while any vault or archived note holds a link whose path ends with that original's path below the legacy root, in any Unicode normal form.
- Every failure after the mirror commit names the mirror commit sha and says every original is kept.
- `plan.py` holds no git subprocess call of its own.
- The tests named in the phase tasks pass.

## Functional Decomposition

### Capability: Safe original removal

Decide which legacy originals may be deleted.

#### Feature: Keep rule covers every note

- **Description**: The suffix keep rule reads links from skipped vault notes and archived notes too.
- **Inputs**: The planned sources, the clean-note unmatched links, the skipped vault notes and the archived notes found by `_linking_notes`.
- **Outputs**: `KeptLink` entries with reason `MAY_BE_UNMATCHED` for each original whose path below the legacy root ends any such link.
- **Behavior**: For a skipped vault note and for an archived note, every `article::` link that is not a `mirror:` link, is a `file://` link, and does not resolve exactly to a planned source is a stray link. `_unmatched_kept` runs over the clean-note unmatched links plus these stray links. Stray links are not added to `MigrationPlan.unmatched`, so the warnings and the `unmatched` count stay as they are.

#### Feature: NFC path matching

- **Description**: Link matching and the keep rule compare NFC paths.
- **Inputs**: Planned source paths and link targets.
- **Outputs**: The same matches for NFC and NFD spellings of one path.
- **Behavior**: `build_plan` keys `by_target` and `blocked` with `path_key`, and `_resolved_target` returns `path_key(target.expanduser())`. The suffix compare in `_unmatched_kept` normalizes both strings with `unicodedata.normalize("NFC", ...)` before `endswith`.

### Capability: Honest failure reports

Tell the user what state a failed run left.

#### Feature: Guarded note restore

- **Description**: A failed restore of one note does not stop the restore of the others, and the error names the notes that still differ.
- **Inputs**: The list of written notes and their original bytes.
- **Outputs**: An error string.
- **Behavior**: The restore loop in `_note_phase` catches `OSError` per note and collects the paths it could not restore. When the list is not empty, the returned or raised error message ends with `; could not restore <n> note(s), they still hold the new links: <path>, <path>`. The message wording before that suffix stays as it is today.

#### Feature: Mirror commit named on any note-phase error

- **Description**: An `Exception` from the note phase after a mirror commit is reported with the mirror commit state.
- **Inputs**: The exception and `outcome.mirror_commit`.
- **Outputs**: `CommandResult(success=False, error=...)`.
- **Behavior**: `_note_phase` handles an `Exception` that is not a `GitCommitError` from the commit like this: it unstages and restores the notes as today, then returns `note update failed: <exc>; the notes were restored, mirror commit <sha> stays and every original is kept; run again to finish`. When `outcome.mirror_commit` is `None`, the text `mirror commit <sha> stays and ` is left out. A `BaseException` that is not an `Exception` (such as `KeyboardInterrupt`) still propagates after the restore.

### Capability: One git runner

Run every bim git read through `bim.shared.git_commit`.

#### Feature: Shared read helper and path key

- **Description**: `git_commit` exports a read helper and the path key; `plan.py` uses them.
- **Inputs**: A root, git arguments, optional stdin, the accepted return codes.
- **Outputs**: The `CompletedProcess`.
- **Behavior**: `read_git(root, args, *, stdin=None, ok=(0,))` calls `_run` with the same env scrubbing, `-c core.fsmonitor=false`, `GIT_OPTIONAL_LOCKS=0`, and `errors="surrogateescape"` decoding. It raises `GitCommitError` for a return code not in `ok`, a timeout, or a missing git. `path_key(path)` returns `_nfc(path.resolve())`. `_run` gains an `ok` keyword (default `(0,)`) and a `decode_errors` keyword (default `"replace"`); `_READS` gains `check-ignore` and `cat-file`. `plan._ignored` calls `read_git(root, ["check-ignore", "-z", "--stdin"], stdin=..., ok=(0, 1))`. `plan._in_head` calls `read_git(root, ["cat-file", "-e", ...], ok=(0, 1, 128))` and returns `returncode == 0`.

## Structural Decomposition

### Repository Structure

```
src/tools/bim/
├── shared/
│   └── git_commit.py                         # Maps to: Shared read helper and path key
└── commands/migrate_articles/
    ├── plan.py                               # Maps to: Keep rule covers every note, NFC path matching
    └── migrate_articles.py                   # Maps to: Guarded note restore, Mirror commit named on any note-phase error
tests/tools/bim/
├── test_git_commit.py                        # read_git and path_key
├── test_migrate_articles_plan.py             # keep rule and NFC
└── test_migrate_articles_recovery.py         # restore and failure reports
CHANGELOG.md                                  # Fixed entries
```

### Module: git_commit

- **Location**: `src/tools/bim/shared/git_commit.py`
- **Maps to capability**: One git runner
- **Responsibility**: The only place bim runs git.
- **Exports**:
  - `read_git()` - run a read-only git command with accepted return codes
  - `path_key()` - resolved, NFC path; the form the read helpers return
- New symbols: `read_git`, `decode_errors`

### Module: migrate_articles plan

- **Location**: `src/tools/bim/commands/migrate_articles/plan.py`
- **Maps to capability**: Safe original removal
- **Responsibility**: Plan copies, link edits and kept originals without writing.
- **Exports**:
  - `build_plan()` - unchanged signature
- New symbols: `_stray_links`

### Module: migrate_articles command

- **Location**: `src/tools/bim/commands/migrate_articles/migrate_articles.py`
- **Maps to capability**: Honest failure reports
- **Responsibility**: Run the plan and report the state it left.
- **Exports**:
  - `CommandMigrateArticles` - unchanged interface

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **git_commit**: `read_git` and the public `path_key`.

### Core Layer (Phase 1)
- **migrate_articles plan**: Depends on [git_commit]

### Integration Layer (Phase 2)
- **migrate_articles command**: Depends on [migrate_articles plan, git_commit]

## Implementation Phases

### Phase 0: Foundation
**Goal**: One git runner.

**Tasks**:
- [ ] Add `read_git` and `path_key` to `src/tools/bim/shared/git_commit.py`; delete `_git`, `_REDIRECT_VARS` and `path_key` from `src/tools/bim/commands/migrate_articles/plan.py`, and point `plan.py`, `migrate_articles.py` and the tests that import `path_key` from `plan` at `git_commit`. Premise: `plan.py` still defines `_git` with its own `_REDIRECT_VARS` (re-check with `rg -n "def _git|_REDIRECT_VARS" src/tools/bim/commands/migrate_articles/plan.py`; no hit means skip and report). (no deps) - Acceptance: new tests in `tests/tools/bim/test_git_commit.py` show that `read_git` drops `GIT_ALTERNATE_OBJECT_DIRECTORIES` and `GIT_NAMESPACE`, accepts a listed non-zero code, raises `GitCommitError` for an unlisted one and for a missing git; `rg -n "subprocess" src/tools/bim/commands/migrate_articles/plan.py` finds nothing; `uv run pytest tests/tools/bim/test_git_commit.py tests/tools/bim/test_migrate_articles_plan.py tests/tools/bim/test_migrate_articles_premises.py` passes.

**Exit Criteria**: `plan.py` runs no git subprocess of its own.

### Phase 1: Core
**Goal**: The keep rule sees every note and every Unicode form.

**Tasks**:
- [ ] Key `by_target` and `blocked` with `path_key`, make `_resolved_target` return `path_key(...)`, and NFC-normalize both sides of the suffix compare in `_unmatched_kept`. Premise: `build_plan` still keys `by_target` with `source.source.resolve()` (re-check by reading `build_plan`; a key already NFC means skip and report). (depends on: Phase 0) - Acceptance: tests in `tests/tools/bim/test_migrate_articles_plan.py` where the original's file name is NFD and the link is NFC (and the reverse) show the link repointed and the original not reported as unmatched; a suffix-only match in NFD keeps the original.
- [ ] Add `_stray_links` and feed the stray links of skipped vault notes and archived notes into `_unmatched_kept`. Premise: `build_plan` still calls `_unmatched_kept` with `scan.unmatched` only (re-check by reading `build_plan`; skip and report when it already reads skipped or archived notes). (depends on: Phase 0) - Acceptance: tests in `tests/tools/bim/test_migrate_articles_plan.py` show an original kept with reason `MAY_BE_UNMATCHED` when only an archived note links to it through another root, and when only an uncommitted vault note does; `plan.unmatched` stays empty in both tests.

**Exit Criteria**: No planned removal of an original that a stray link may name.

### Phase 2: Integration
**Goal**: Failure reports name the state left behind.

**Tasks**:
- [ ] Guard the restore loop in `_note_phase` and add the `could not restore` suffix. Premise: the restore loop is still the unguarded `for path, data, _edits in written: atomic_write_bytes(path, data)` (re-check by reading `_note_phase`; skip and report when it is already guarded). (depends on: Phase 1) - Acceptance: a test in `tests/tools/bim/test_migrate_articles_recovery.py` makes the vault commit fail and the restore of one of two notes raise `OSError`, and asserts the other note is restored and the error names the failed note.
- [ ] Return the `note update failed` message for a non-commit `Exception` in the note phase. Premise: `_note_phase` still re-raises such an exception (re-check by reading its `except` block). (depends on: Phase 1) - Acceptance: tests in `tests/tools/bim/test_migrate_articles_recovery.py` make `dirty_paths` raise `GitCommitError` during the note phase after a mirror commit, and assert the error holds the mirror commit sha, `every original is kept`, and that every original still exists; a second test raises `KeyboardInterrupt` and asserts it propagates with the notes restored.
- [ ] Add one Fixed entry per user-visible fix to `CHANGELOG.md` under `[Unreleased]`, prefixed `**bim**:`. Premise: `bim migrate-articles` is in a released version by then (re-check with `rg -n "migrate-articles" CHANGELOG.md`; when its only entry is under `[Unreleased]`, fold the fixes into that Added entry instead). (depends on: Phase 2 tasks above) - Acceptance: `rg -n "migrate-articles" CHANGELOG.md` shows the entries.

**Exit Criteria**: The full test gate passes once: `uv run pytest tests/tools/bim`.

## Test Strategy

### Critical Scenarios
- **Happy path**: a vault with clean notes linking to every original → Expected: every original moved and removed, as today.
- **Edge case**: an original named in NFD, the note link in NFC → Expected: link repointed, original removed only when no other link names it.
- **Edge case**: an archived note links to an original through an older archive root → Expected: original kept with `MAY_BE_UNMATCHED`.
- **Error case**: vault commit fails and one restore fails → Expected: other notes restored, error names the failed note.
- **Error case**: note phase raises after the mirror commit → Expected: error names the mirror commit sha and says every original is kept.

## Risks

- **The keep rule keeps more originals than before**: an archived note with a suffix-only match now keeps the original. That is the safe side; the original stays in the legacy archive and its bytes are also in the mirror.
- **`errors="surrogateescape"` on reads**: `git_commit` reads decode with `"replace"` today. Only `read_git` switches; `tracked_paths` and `dirty_paths` keep `"replace"`, so their behavior does not change.
- **Line drift**: PRD 00152 review cycle 2 may change these functions. Each task re-checks its premise.
