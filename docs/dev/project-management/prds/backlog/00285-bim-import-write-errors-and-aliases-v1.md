---
design: skip
default_model: opus
model_tier_rationale: widens a guard on a path that overwrites notes
---

# bim import survives write errors and protects notes listed by an alias

## Problem

`CommandImportNote._import_path` (`src/tools/bim/commands/import_note/import_note.py`) does not guard `atomic_write_text` or `path.unlink()`. One `OSError` stops the whole batch with a raw exception, after earlier notes were already imported. `interactive_import` (`src/tools/bim/shared/import_helpers.py`) has the same two unguarded calls.

A second gap loses a note's place. A vault note `<A>.md` carries the id `B`. The user runs `bim import --force --remove-original` with an alias (symlink or hard link) to it, then a draft with the id `A`. The alias imports as `<B>.md` and is removed. The alias then no longer protects `<A>.md`, and the draft writes over it with no warning. The note's text survives only in `<B>.md`. Source: finding R4 in `docs/dev/project-management/reviews/00210-archive-deletes-already-archived-note-v2-review-3.md`.

## Solution

Take the identity of each listed input before the batch writes or removes anything, and protect by that identity. Turn an `OSError` from a write or a removal into a warning for that input.

## Requirements

### Must have
- A forced import never writes over a file that was listed by any name, also after the same run removed that name. The run adds the existing "is an input of this import and is left unchanged" warning and keeps the later input.
- A failed write in a batch adds the warning `<input name>: <error>`. The input is not removed and does not count as imported. The batch goes on.
- A failed removal with `--remove-original` keeps the "Imported" message and count, adds the warning `<input name>: not removed: <error>` (guess), and the batch goes on.
- Interactive import prints a failure line through the console for either error, with no traceback. After a failed write it does not offer to remove the original.
- `CHANGELOG.md` has a line under `[Unreleased]` `### Fixed`.

### Nice to have
- None.

## Implementation

### Module: batch import
- **Location**: `src/tools/bim/commands/import_note/import_note.py`
- **Responsibility**: in `CommandImportNote.execute`, when `force` is set, collect the resolved path and `stat` of every listed input before the loop. `_get_destination_warning` treats the destination as a listed input when it equals one of those paths or `samestat` matches one of those results, next to the existing `_is_any_of` check. An input that cannot be resolved or read by `stat` at that time adds nothing. `_import_path` catches `OSError` around `atomic_write_text` and around `path.unlink()`.
- **Exports**: `CommandImportNote`

### Module: interactive import
- **Location**: `src/tools/bim/shared/import_helpers.py`
- **Responsibility**: in `interactive_import`, catch `OSError` around `atomic_write_text` and `path_note.unlink()`, and print it with `console.failure(escape(...))`.
- **Exports**: `interactive_import`

### Module: tests
- **Location**: `tests/tools/bim/test_import_note_batch_errors.py`
- **Responsibility**: regression tests for both gaps.
- **Exports**: none

New symbols: `tests/tools/bim/test_import_note_batch_errors.py`, `test_failed_write_keeps_input_and_imports_the_next`, `test_failed_removal_warns_and_goes_on`, `test_symlink_alias_listed_first_keeps_the_note`, `test_hard_link_alias_listed_first_keeps_the_note`, `test_interactive_write_error_keeps_original`, `test_interactive_removal_error_prints_failure`

### Module: changelog
- **Location**: `CHANGELOG.md`
- **Responsibility**: one `**bim**:` line for both fixes.
- **Exports**: none

### Dependencies
- batch import: no dependencies (foundation)
- interactive import: no dependencies (foundation)
- tests: depends on [batch import, interactive import]
- changelog: depends on [batch import, interactive import]

## Tasks

### Phase 0: Foundation
- [ ] Guard the write and the removal in `_import_path` - `uv run pytest tests/tools/bim/test_import_note_batch_errors.py -k "failed_write or failed_removal"` passes.
- [ ] Protect listed inputs by the identity taken before the loop - `uv run pytest tests/tools/bim/test_import_note_batch_errors.py -k alias` passes.
- [ ] Guard the write and the removal in `interactive_import` - `uv run pytest tests/tools/bim/test_import_note_batch_errors.py -k interactive` passes.

### Phase 1: Core
- [ ] Add the changelog line (depends on: Phase 0) - `rg -c "names a failed write" CHANGELOG.md` prints 1, with the line ``- **bim**: `bim import` names a failed write or removal and goes on, and `--force` no longer overwrites a note listed by an alias``.

## Success Criteria

- `uv run pytest tests/tools/bim/test_import_note_batch_errors.py` passes.
- `uv run pytest -m bim` and `uv run mypy src/tools/` exit 0.
