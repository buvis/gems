---
catchup: skip
design: skip
rework_cap: 2
eligibility: test -f docs/dev/project-management/prds/done/00264-bim-unreadable-note-remaining-read-sites-v1.md
default_model: sonnet
model_tier_rationale: transcription only - exact helper and exact replacement text given for every site, tests fail on today's code
---

# bim: a file that cannot be read or checked no longer stops a batch (migrate-layout and is_file)

Source: `docs/dev/tmp/discovery-unreadable-note-guard-gaps.md` (PRD 00264 design doc, Risks section; 00260 and 00264 reviews)
Scope: worktree feature/bim-source-links

## Problem

PRDs 00260 and 00264 made the bim batch commands skip a note that cannot be read, with a warning, and go on. Two gaps remain.

1. `bim doc migrate-layout` reads each legacy note in `_read_frontmatter` (`src/tools/bim/commands/doc/migrate/migrate_layout.py`) and catches only `OSError` around `read_text(encoding="utf-8")`. A file that is not UTF-8 raises `UnicodeDecodeError`, which escapes with a traceback. An `--apply` run stops after earlier files were already moved.
2. `Path.is_file()` raises `PermissionError` when a parent folder cannot be searched, on Python 3.11, 3.12 and 3.13 (measured 2026-12-20 on 3.11.18, 3.12.16 and 3.13.18; 3.14.10 returns False). The repo supports 3.11 and up. Every note guard of the form `if not path.is_file()` sits before the unreadable-note guards, so one such note stops the batch with a traceback.

## Solution

Catch `UnicodeError` beside `OSError` in `_read_frontmatter`. Add one helper, `note_file_problem`, that turns the `is_file()` answer into a warning text or `None`, and use it at every note guard of the bim batch commands.

## Requirements

### Must have

- `bim doc migrate-layout` skips a legacy note that is not UTF-8 with the reason `could not read: <error>`, keeps earlier moves, processes later files, and leaves the bad file unchanged.
- `note_file_problem(path)` returns `None` for a file, `"<path> doesn't exist"` for a missing path or a directory, and `"<name>: <error>"` when `is_file()` raises `OSError`.
- `bim show`, `delete`, `format`, `archive`, `edit`, `import` and `sync` skip a note whose `is_file()` check raises `OSError`, with the warning `<name>: <error>`, and go on with the other notes. `bim edit` with no changes (the TUI launch) and `bim format` for one note fail with the same text as one error.
- `bim doc migrate-layout`'s own `is_file()` check in `_read_frontmatter` uses the helper and skips with the helper's text.

### Nice to have

- None.

## Implementation

### Module: note file guard

- **Location**: `src/tools/bim/shared/note_files.py`
- **Responsibility**: say whether a path is a usable note file without letting `OSError` escape.
- **Exports**: `note_file_problem(path: Path) -> str | None`

New symbols: `note_file_problem`, `src/tools/bim/shared/note_files.py`

Create the file with exactly:

```python
"""Check a note path without letting a filesystem error escape."""

from __future__ import annotations

from pathlib import Path

__all__ = ["note_file_problem"]


def note_file_problem(path: Path) -> str | None:
    """Return why ``path`` is not a note file, or None when it is a file.

    ``Path.is_file`` raises ``PermissionError`` on Python 3.11 to 3.13 when a
    parent folder cannot be searched, so the answer must be caught.
    """
    try:
        return None if path.is_file() else f"{path} doesn't exist"
    except OSError as exc:
        return f"{path.name}: {exc}"
```

Premise: each site below has the guard text shown, checked 2026-12-20. Re-check with `rg -n -A1 "\.is_file\(\)" <file>` before editing. A site that no longer matches means skip that site and report it.

### Module: batch command guards

- **Location**: `src/tools/bim/commands/show_note/show_note.py`, `src/tools/bim/commands/delete_note/delete_note.py`, `src/tools/bim/commands/format_note/format_note.py`, `src/tools/bim/commands/archive_note/archive_note.py`, `src/tools/bim/commands/edit_note/edit_note.py`, `src/tools/bim/commands/import_note/import_note.py`, `src/tools/bim/commands/sync_note/sync_note.py`, `src/tools/bim/note_write_cli.py`
- **Responsibility**: use `note_file_problem` at each note guard.
- **Exports**: none

Exact replacements. Add `from bim.shared.note_files import note_file_problem` to each file's imports.

- `show_note.py`, `delete_note.py`, `archive_note.py`, `edit_note.py`, `import_note.py` (the `path.is_file()` guard on an input, not the `path_output` check) and `format_note.py` line 35: replace
  `if not path.is_file():` and its next line `warnings.append(f"{path} doesn't exist")` by
  `if (problem := note_file_problem(path)) is not None:` and `warnings.append(problem)`. The `continue` line stays.
- `format_note.py` line 65: replace `if not path.is_file():` and `return CommandResult(success=False, error=f"{path} doesn't exist")` by `if (problem := note_file_problem(path)) is not None:` and `return CommandResult(success=False, error=problem)`.
- `sync_note.py` line 80: replace `if not path.is_file():` and `return [], [f"{path} doesn't exist"], 0` by `if (problem := note_file_problem(path)) is not None:` and `return [], [problem], 0`.
- `note_write_cli.py` `_run_edit_tui`: replace `if not path.is_file():` and `console.failure(f"{path} doesn't exist")` by `if (problem := note_file_problem(path)) is not None:` and `console.failure(escape(problem))`. The `ctx.exit(1)` and `return` lines stay.

### Module: migrate-layout guard

- **Location**: `src/tools/bim/commands/doc/migrate/migrate_layout.py`
- **Responsibility**: skip a legacy note it cannot check or decode.
- **Exports**: none

Replace in `_read_frontmatter`: `if not source.is_file():` and `return "legacy zettel not found on disk"` by `problem = note_file_problem(source)`, then `if problem is not None:` and `return "legacy zettel not found on disk" if problem.endswith("doesn't exist") else f"could not read: {problem}"`. Replace `except OSError as exc:` (the one around `read_text`) by `except (OSError, UnicodeError) as exc:`. Add the import.

### Module: tests

- **Location**: `tests/tools/bim/test_note_file_guard.py`, `tests/tools/bim/commands/doc/test_migrate_layout_unreadable.py`
- **Responsibility**: pin the helper and each guarded command.
- **Exports**: `TestNoteFileProblem`, `TestCommandsSkipUnsearchableNote`, `TestMigrateLayoutUnreadable`

New symbols: `TestNoteFileProblem`, `TestCommandsSkipUnsearchableNote`, `TestMigrateLayoutUnreadable`, `tests/tools/bim/test_note_file_guard.py`, `tests/tools/bim/commands/doc/test_migrate_layout_unreadable.py`, `test_returns_none_for_a_file`, `test_names_a_missing_path`, `test_names_a_directory_as_missing`, `test_reports_name_and_error_when_is_file_raises`, `test_batch_skips_a_note_whose_is_file_raises`, `test_single_format_and_edit_tui_fail_with_the_same_text`, `test_non_utf8_legacy_note_is_skipped_and_later_files_move`

- `TestNoteFileProblem`: `test_returns_none_for_a_file`, `test_names_a_missing_path`, `test_names_a_directory_as_missing`, `test_reports_name_and_error_when_is_file_raises` (monkeypatch `pathlib.Path.is_file` to raise `PermissionError("denied")` for one path).
- `TestCommandsSkipUnsearchableNote`: one parametrized test `test_batch_skips_a_note_whose_is_file_raises` over `show`, `delete`, `format`, `archive`, `edit`, `import`, `sync`. It creates two real notes in a tmp vault, builds each command the way that command's existing tests in `tests/tools/bim/` do, makes `Path.is_file` raise `PermissionError("denied")` for the first note only, runs the command, and asserts: the result carries the warning `<first name>: denied`, the second note was processed, and no exception escaped. A second test `test_single_format_and_edit_tui_fail_with_the_same_text` covers `format_note.py` line 65 and `_run_edit_tui`.
- `TestMigrateLayoutUnreadable`: `test_non_utf8_legacy_note_is_skipped_and_later_files_move` writes one Latin-1 note and one valid legacy note, runs the apply, and asserts the skip reason starts with `could not read:`, the Latin-1 file is byte-identical, and the valid note moved.

Put the migrate-layout tests beside the existing migrate-layout tests if a file for them already exists in `tests/tools/bim/commands/doc/` (find with `rg -l MigrateLayout tests/tools/bim`); use that file's name instead of the one above, and keep the class name.

### Module: changelog

- **Location**: `CHANGELOG.md`
- **Responsibility**: record the fix.
- **Exports**: none

Add under `## [Unreleased]` `### Fixed`: ``- **bim**: `bim doc migrate-layout` skips a legacy note that is not UTF-8, and `bim show`, `delete`, `format`, `archive`, `edit`, `import` and `sync` skip a note whose folder cannot be searched, with a warning instead of a traceback``

### Dependencies

- note file guard: no dependencies (foundation)
- batch command guards: depends on [note file guard]
- migrate-layout guard: depends on [note file guard]
- tests: depends on [note file guard, batch command guards, migrate-layout guard]
- changelog: no dependencies

## Tasks

### Phase 0: Tests first

- [ ] Write `TestNoteFileProblem`, `TestCommandsSkipUnsearchableNote` and `TestMigrateLayoutUnreadable` as specified - `uv run pytest tests/tools/bim/test_note_file_guard.py -k "TestNoteFileProblem or TestCommandsSkipUnsearchableNote"` collects 13 tests and all 13 fail on today's code, and the migrate-layout test fails.

### Phase 1: Core

- [ ] Create `src/tools/bim/shared/note_files.py` and apply the exact replacements of the three guard modules (depends on: Phase 0) - `uv run pytest tests/tools/bim/test_note_file_guard.py` and the migrate-layout test pass.
- [ ] Mutation check (depends on: Phase 1 first task): revert `UnicodeError` in `migrate_layout.py` and revert one command's guard; each revert fails one named test. Restore both. This is a manual check that changes nothing in the final tree.
- [ ] Add the changelog line - `rg -c "migrate-layout skips a legacy note" CHANGELOG.md` prints 1.

## Success Criteria

- `uv run pytest tests/tools/bim/test_note_file_guard.py` and the migrate-layout test pass.
- `uv run ruff check src/tools/bim tests/tools/bim` and `uv run mypy src/tools/` exit 0.
- `uv run pytest -m bim` passes (the full gate, run once at the end).
