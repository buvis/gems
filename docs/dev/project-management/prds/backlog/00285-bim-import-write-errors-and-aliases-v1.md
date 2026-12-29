---
design: skip
default_model: opus
model_tier_rationale: widens a guard on a path that overwrites notes
---

# bim import survives write errors and protects notes listed by an alias

## Problem

`CommandImportNote._import_path` (`src/tools/bim/commands/import_note/import_note.py`) does not guard `atomic_write_text` or `path.unlink()`. One `OSError` stops the whole batch with a raw exception, after earlier notes were already imported. `interactive_import` (`src/tools/bim/shared/import_helpers.py`) has the same two unguarded calls.

A second gap loses a note's place. A vault note `<A>.md` carries the id `B`. The user runs `bim import --force --remove-original` with an alias (symlink or hard link) to it, then a draft with the id `A`. The alias imports as `<B>.md` and is removed. The alias then no longer protects `<A>.md`, and the draft writes over it with no warning. The note's text survives only in `<B>.md`. Source: finding R4 in `docs/dev/project-management/reviews/00210-archive-deletes-already-archived-note-v2-review-3.md`.

Three more gaps come from the QA run of 2026-12-27 (`docs/dev/project-management/reviews/agoge-2026-12-27-triage.md`) and the undo of PRD 00271:

- Without `--force`, a note whose destination is an unreadable input of the same run gets the warning `<path> already exists`, not `<name> was skipped as unreadable and is left unchanged; not overwritten by <writer>`. No file is lost, but the warning names the wrong reason. With `--force` the right warning appears. Tests that pin it: `tests/tools/bim/test_import_note_skipped_unreadable.py` in commit 7525f4d6 (undone with 00271), class `TestForceKeepsSkippedUnreadableInput`.
- The identity checks of `_get_destination_warning` compare each destination with every listed and written path and call `stat` again each time. A forced import of 1000 notes makes about 17.5 million `lstat` calls and takes 42 to 48 s; 0.21.0 needs less than 1 s (QA finding 3).
- Multi-note `bim format` stops with a traceback on a permission error and drops the rest of the batch: `_format_many` in `src/tools/bim/commands/format_note/format_note.py` does not guard `atomic_write_text` (QA finding 16).

## Solution

Take the identity of each listed input before the batch writes or removes anything, and protect by that identity. Turn an `OSError` from a write or a removal into a warning for that input.

## Requirements

### Must have
- A forced import never writes over a file that was listed by any name, also after the same run removed that name. The run adds the existing "is an input of this import and is left unchanged" warning and keeps the later input.
- A failed write in a batch adds the warning `<input name>: <error>`. The input is not removed and does not count as imported. The batch goes on.
- A failed removal with `--remove-original` keeps the "Imported" message and count, adds the warning `<input name>: not removed: <error>` (guess), and the batch goes on.
- Interactive import prints a failure line through the console for either error, with no traceback. After a failed write it does not offer to remove the original.
- Without `--force`, an input whose destination is an unreadable input of the same run gets the warning `<name> was skipped as unreadable and is left unchanged; not overwritten by <writer>`, in any order of the inputs. The readable inputs of the run are imported.
- The identity of each listed input and each written destination is taken once, and each destination check is a set lookup. The number of `lstat` calls grows linearly with the batch size, and every existing same-id, alias and hard-link protection keeps its test passing.
- A failed write in a multi-note `bim format` adds the warning `<name>: <error>`, does not count as formatted, and the batch goes on.
- `CHANGELOG.md` has a line under `[Unreleased]` `### Fixed`.

### Nice to have
- None.

## Implementation

### Module: batch import
- **Location**: `src/tools/bim/commands/import_note/import_note.py`
- **Responsibility**: in `CommandImportNote.execute`, when `force` is set, collect the resolved path and `stat` of every listed input before the loop. `_get_destination_warning` treats the destination as a listed input when it equals one of those paths or `samestat` matches one of those results, next to the existing `_is_any_of` check. An input that cannot be resolved or read by `stat` at that time adds nothing. `_import_path` catches `OSError` around `atomic_write_text` and around `path.unlink()`. Without `force`, also check the unreadable inputs before the `already exists` check. Keep the identities (resolved path and `(st_dev, st_ino)`) of the listed, unreadable and written paths in sets, and update the written set after each write.
- **Exports**: `CommandImportNote`

### Module: interactive import
- **Location**: `src/tools/bim/shared/import_helpers.py`
- **Responsibility**: in `interactive_import`, catch `OSError` around `atomic_write_text` and `path_note.unlink()`, and print it with `console.failure(escape(...))`.
- **Exports**: `interactive_import`

### Module: batch format
- **Location**: `src/tools/bim/commands/format_note/format_note.py`
- **Responsibility**: in `_format_many`, catch `OSError` around `atomic_write_text` and add `f"{path.name}: {exc}"` to the warnings.
- **Exports**: `CommandFormatNote`

### Module: tests
- **Location**: `tests/tools/bim/test_import_note_batch_errors.py`
- **Responsibility**: regression tests for each gap. Restore the no-force cases of `tests/tools/bim/test_import_note_skipped_unreadable.py` from 7525f4d6. Count `lstat` calls for a batch of 100 and 300 notes and assert that the ratio stays below 4.
- **Exports**: none

New symbols: `tests/tools/bim/test_import_note_batch_errors.py`, `test_failed_write_keeps_input_and_imports_the_next`, `test_failed_removal_warns_and_goes_on`, `test_symlink_alias_listed_first_keeps_the_note`, `test_hard_link_alias_listed_first_keeps_the_note`, `test_interactive_write_error_keeps_original`, `test_interactive_removal_error_prints_failure`, `test_without_force_names_an_unreadable_input_destination`, `test_destination_checks_grow_linearly`, `test_format_write_error_warns_and_goes_on`

### Module: changelog
- **Location**: `CHANGELOG.md`
- **Responsibility**: one `**bim**:` line for both fixes.
- **Exports**: none

### Dependencies
- batch import: no dependencies (foundation)
- interactive import: no dependencies (foundation)
- batch format: no dependencies (foundation)
- tests: depends on [batch import, interactive import, batch format]
- changelog: depends on [batch import, interactive import, batch format]

## Tasks

### Phase 0: Foundation
- [ ] Guard the write and the removal in `_import_path` - `uv run pytest tests/tools/bim/test_import_note_batch_errors.py -k "failed_write or failed_removal"` passes.
- [ ] Protect listed inputs by the identity taken before the loop - `uv run pytest tests/tools/bim/test_import_note_batch_errors.py -k alias` passes.
- [ ] Guard the write and the removal in `interactive_import` - `uv run pytest tests/tools/bim/test_import_note_batch_errors.py -k interactive` passes.
- [ ] Name an unreadable input destination without `--force` - `uv run pytest tests/tools/bim/test_import_note_skipped_unreadable.py` passes.
- [ ] Make the destination checks linear - `uv run pytest tests/tools/bim/test_import_note_batch_errors.py -k linearly` passes.
- [ ] Guard the write in `_format_many` - `uv run pytest tests/tools/bim/test_import_note_batch_errors.py -k format` passes.

### Phase 1: Core
- [ ] Add the changelog line (depends on: Phase 0) - `rg -c "names a failed write" CHANGELOG.md` prints 1, with the line ``- **bim**: `bim import` names a failed write or removal and goes on, and `--force` no longer overwrites a note listed by an alias; a large import is fast again, and multi-note `bim format` goes on after a write error``.

## Success Criteria

- `uv run pytest tests/tools/bim/test_import_note_batch_errors.py tests/tools/bim/test_import_note_skipped_unreadable.py` passes.
- `uv run pytest -m bim` and `uv run mypy src/tools/` exit 0.
