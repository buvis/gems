---
catchup: skip
design: skip
rework_cap: 2
eligibility: test -f docs/dev/project-management/prds/done/00264-bim-unreadable-note-remaining-read-sites-v1.md
default_model: sonnet
model_tier_rationale: transcription only - exact guard text given, one regression test that fails on today's code
---

# bim import --force keeps an input it skipped as unreadable

Source: `docs/dev/tmp/discovery-import-force-overwrites-skipped-input.md` (PRD 00264 design doc, Risks section)
Scope: worktree feature/bim-source-links
Owns hold stub: `docs/dev/project-management/prds/hold/00267-triage-scripted-bim-import-force-can-overwrite-v1.md` (ledger_key: 528066ad145b, ledger: deferred/202612110007-deferred.json); the stub is removed on the branch in the commit that merges this PRD in, because this PRD now owns the finding.

## Problem

`CommandImportNote.execute` (`src/tools/bim/commands/import_note/import_note.py`) skips an unreadable input with a warning and leaves it unchanged (PRD 00264). The destination of a note is `<zettelkasten>/<note.id>.md`. With `--force`, the `path_output.is_file() and not self.params.force` check does not stop on an existing destination, and `atomic_write_text(path_output, formatted)` replaces it. When an input that was skipped as unreadable sits in the zettelkasten under the same name as a later note's destination, `--force` replaces it with the later note. The run reported the unreadable file as skipped and unchanged, so the user loses data they were told was safe. The case is reachable: a file `<id>.md` in the zettelkasten that is not UTF-8, passed as an input, followed by a second input whose id is `<id>`.

## Solution

Remember the real path of each input the run skipped as unreadable. Before the destination write, skip a note whose destination is one of those paths, with a warning, even under `--force`.

## Requirements

### Must have

- Within one `bim import` run, a destination equal to an input that was skipped as unreadable is never overwritten, with or without `--force`. The run adds the warning `<destination name> was skipped as unreadable and is left unchanged; not overwritten by <input name>` and goes on with the other notes.
- `--remove-original` does not delete the later input either when its write was refused this way.
- Overwriting a readable existing destination with `--force` stays as it is: that is the purpose of the flag.

### Nice to have

- None.

## Implementation

### Module: import guard

- **Location**: `src/tools/bim/commands/import_note/import_note.py`
- **Responsibility**: keep an unreadable skipped input safe from a later write in the same run.
- **Exports**: `CommandImportNote`

Premise: `execute` has the `except (OSError, ValueError) as exc:` branch around `reader.execute(str(path))` that appends `f"{path.name}: {exc}"` and continues, and the line `path_output = self.path_zettelkasten / f"{note.id}.md"`. Re-check with `rg -n "reader.execute|path_output =" src/tools/bim/commands/import_note/import_note.py` before editing. A fact that no longer holds means stop and report; do not force.

Exact edits in `execute`:

- Before the `for path in self.params.paths:` loop add `skipped_unreadable: set[str] = set()`.
- In the `except (OSError, ValueError) as exc:` branch, before `continue`, add `skipped_unreadable.add(os.path.realpath(path))`.
- After the line `path_output = self.path_zettelkasten / f"{note.id}.md"` add:

```python
            if os.path.realpath(path_output) in skipped_unreadable:
                warnings.append(
                    f"{path_output.name} was skipped as unreadable and is left unchanged; not overwritten by {path.name}"
                )
                continue
```

- Add `import os` to the imports if absent.

New symbols: none.

### Module: import guard test

- **Location**: `tests/tools/bim/test_import_note_skipped_unreadable.py`
- **Responsibility**: pin the guard with a real repository.
- **Exports**: `TestForceKeepsSkippedUnreadableInput`

New symbols: `TestForceKeepsSkippedUnreadableInput`, `test_force_does_not_overwrite_an_input_skipped_as_unreadable`, `test_force_still_overwrites_a_readable_existing_destination`, `tests/tools/bim/test_import_note_skipped_unreadable.py`

`test_force_does_not_overwrite_an_input_skipped_as_unreadable`: in a tmp zettelkasten, write `<id>.md` as non-UTF-8 bytes (`b"caf\xe9"`), write a second valid note elsewhere whose id is `<id>`, run `CommandImportNote` with `paths=[<id>.md in the zettelkasten, the second note]` and `force=True`, built the way the neighbouring import tests in `tests/tools/bim/` build it (find with `rg -l CommandImportNote tests/tools/bim`). Assert the `<id>.md` bytes are unchanged, the warning above is in `result.warnings`, and the second note is untouched when `remove_original` is set. Also add `test_force_still_overwrites_a_readable_existing_destination` (same setup with a readable destination; the file is replaced).

### Module: changelog

- **Location**: `CHANGELOG.md`
- **Responsibility**: record the fix.
- **Exports**: none

Add under `## [Unreleased]` `### Fixed`: ``- **bim**: `bim import --force` no longer overwrites an input it skipped as unreadable when a later note has the same id``

### Dependencies

- import guard: no dependencies (foundation)
- import guard test: depends on [import guard]
- changelog: no dependencies

## Tasks

### Phase 0: Tests first

- [ ] Write the two tests - `uv run pytest tests/tools/bim/test_import_note_skipped_unreadable.py -k test_force_does_not_overwrite_an_input_skipped_as_unreadable` collects 1 test and it fails on today's code.

### Phase 1: Core

- [ ] Apply the exact edits of "Module: import guard" (depends on: Phase 0) - `uv run pytest tests/tools/bim/test_import_note_skipped_unreadable.py` passes, 2 tests.
- [ ] Add the changelog line - `rg -c "bim import --force. no longer overwrites" CHANGELOG.md` prints 1.

## Success Criteria

- `uv run pytest tests/tools/bim/test_import_note_skipped_unreadable.py` passes.
- `uv run ruff check src/tools/bim/commands/import_note/import_note.py tests/tools/bim/test_import_note_skipped_unreadable.py` and `uv run mypy src/tools/` exit 0.
- `uv run pytest -m bim` passes (the full gate, run once at the end).
