---
design: skip
default_model: opus
model_tier_rationale: the change decides when a file is deleted, on the path that already lost a note
---

# bim archive keeps the only copy when the removal fails late

Priority: high. Run it by name, before the next release.

Source: worktree plan of `bugfix/backlog-small-fixes`, finding of step 2. PRD 00269 (on hold) states the same rule as its constraint 2.

## Problem

`bim archive` links the note into the archive and then removes the source. When the removal raises an error, `_rollback_copy` deletes the archived copy, because it assumes that the source is still there. On a network or cloud folder the removal can take effect and then raise `EIO`. The rollback then deletes the only copy of the note. An injected error reproduces this for archive and for undo. The error is on `master` since pull request 374 and is not in release 0.21.0, so the next release must not ship it.

## Solution

Before the rollback, ask the file system for the source. Roll back only when `lstat` finds the source. In every other case keep the archived copy and tell the user both paths.

## Requirements

### Must have
- The archived copy is deleted only after `source.lstat()` succeeded.
- When `lstat` raises `FileNotFoundError`, the copy stays, and the result counts the note as moved with a warning that names the source, the copy and the first error.
- When `lstat` raises another `OSError`, the copy stays, and the warning names both paths and says that the source state is unknown. The note does not count as moved.
- When the source is still there, also with changed content, the rollback works as today.
- The rule holds for archive and for undo.

### Nice to have
- None.

## Implementation

### Module: Archive command
- **Location**: `src/tools/bim/commands/archive_note/archive_note.py`
- **Responsibility**: `_move_note` checks the source before it calls `_rollback_copy`.
- **Exports**: `CommandArchiveNote`

### Module: Tests and changelog
- **Location**: `tests/tools/bim/test_archive_note.py`, `CHANGELOG.md`
- **Responsibility**: Reproduce a removal that takes effect and then raises an error.
- **Exports**: none
- New symbols: `test_copy_survives_when_the_source_is_gone_after_a_failed_removal`, `test_copy_survives_when_the_source_state_is_unknown`

### Dependencies
- Archive command: no dependencies (foundation)
- Tests and changelog: depends on [Archive command]

## Tasks

### Phase 0: Foundation
- [ ] Add failing tests in `tests/tools/bim/test_archive_note.py` with a removal that unlinks the file and then raises `OSError(errno.EIO)`: `test_copy_survives_when_the_source_is_gone_after_a_failed_removal`, with one case for archive and one for undo, and `test_copy_survives_when_the_source_state_is_unknown` with an `lstat` of the source that raises `PermissionError` - each fails on the code before this PRD because no copy of the note is left

### Phase 1: Core
- [ ] Check the source before the rollback in `_move_note` (depends on: Phase 0) - the new tests pass, and the existing rollback tests in the same file pass without a change
- [ ] Add a line to `CHANGELOG.md`. Premise: the error is not in a release; when `CHANGELOG.md` has a release section newer than 0.21.0 with this code, write it under Fixed, else add it to the existing Unreleased line on archive safety - `rg -n 'only copy' CHANGELOG.md` finds the line

## Success Criteria

- In each named test one full copy of the note exists after the command.
- The full test suite, ruff and mypy pass once at the end.
