---
eligibility: "grep -q 'outside the calendar range of time zone' src/lib/buvis/pybase/zettel/naive_timezone.py"
default_model: opus
model_tier_rationale: invented contract per surface (which call to guard, how the error surfaces in a TUI preview, a query refresh and a Jira pre-flight); a wrong turn writes a half-archived or half-synced note
---

# bim: report the configured-zone date-range error on every remaining surface

Source: follow-up of PRD 00247 (bim-date-range-errors), build report of 2026-12-06, branch feature/bim-naive-timezone.

## Overview

### Problem Statement

PRD 00247 made `to_naive_timezone` raise a `ValueError` with the text
`date <iso> is outside the calendar range of time zone <zone>` when a stored
instant falls outside years 1-9999 in the configured zone. It mapped that error
on four surfaces only: `bim query` (failed `CommandResult`), the serve query and
note reads (HTTP 422), and `CommandEditNote` (per-path warning, note bytes kept).

Every other surface that formats or queries notes still lets the `ValueError`
escape. The user sees a Python traceback from the CLI, a crashed TUI, or an
unhandled exception in a serve action. Verified sites (at commit de4ad46e):

- Command classes that format or save a note: `CommandShowNote`,
  `CommandFormatNote`, `CommandArchiveNote`, `CommandImportNote`,
  `CommandSyncNote`. The CLI (`bim show`, `bim format`, `bim archive`,
  `bim import`, `bim sync`), the query TUI actions and the serve
  `/actions/{action_name}` endpoints (`format`, `archive`, `import`,
  `sync_note`) all drive these classes.
- `bim import` interactive path: `interactive_import` and `_suggest_tags` in
  the import helpers.
- `-Q`/`-q` path selection: `resolve_query_paths`.
- Query background refresh: `_finish_refresh`.
- TUI previews: `EditNoteApp._update_preview`, `EditScreen._update_preview`,
  `CreateNoteApp` preview.

`CommandCreateNote.execute` already turns every exception into a failed
`CommandResult`, so `bim create` and the serve `create_note` action need no change.

Settled decisions (from PRD 00247, not reopened here): an explicit error that
names the date and the zone; no UTC fallback, no clamping, no expanded years;
note bytes stay unchanged on a failed save; successful output stays unchanged.

### Target Users

A bim user whose vault holds a note with an extreme date (for example
`9999-12-31T23:59:59Z` read in `Europe/Prague`). They need one clear error per
note and the rest of the command to keep working, never a traceback.

### Success Metrics

- Every surface listed above reports the 00247 error text for an out-of-range
  note and shows no traceback.
- The serve `format`, `archive` and `import` actions answer HTTP 422 for such
  a note, never 500.
- No out-of-range failure changes the note's bytes, creates an output file, or
  calls Jira.

## Functional Decomposition

### Capability: Command-level range errors

Command classes catch the range `ValueError` around the one call that formats
or saves, and report it in the existing per-path warning shape.

#### Feature: Per-path warning in multi-path commands
- **Description**: `CommandShowNote`, `CommandArchiveNote`, `CommandImportNote`
  and the multi-path branch of `CommandFormatNote` skip a path whose format or
  save raises `ValueError` and record a warning.
- **Inputs**: the paths of the command's params; notes with an out-of-range date.
- **Outputs**: `warnings` gains `f"{path.name}: {exc}"` for each failing path;
  other paths are processed as before.
- **Behavior**: wrap only the format or save call in `try/except ValueError`.
  Note loading (`find_by_location`, `ReadZettelUseCase.execute`) stays outside the
  `try`. When no path succeeds, each command keeps its existing "nothing done"
  result shape: `CommandShowNote`, `CommandArchiveNote` and `CommandImportNote`
  return `CommandResult(success=False, error="\n".join(warnings), warnings=warnings)`.
  The multi-path `CommandFormatNote` branch keeps returning `success=True` with
  `formatted_count` and `warnings`, as it does today for missing files.
  `CommandArchiveNote` restores `data.file_path` to the source path before
  `continue`, and never calls the delete use case for a failing path.
  `CommandImportNote` writes no output file and never removes the original for
  a failing path.

#### Feature: Failed result in single-path format
- **Description**: the single-path branch of `CommandFormatNote` returns a
  failed result when formatting raises `ValueError`.
- **Inputs**: one path, with or without `path_output`.
- **Outputs**: `CommandResult(success=False, error=str(exc))`.
- **Behavior**: guard the `printer.execute` call; nothing is written.

#### Feature: Jira pre-flight in sync
- **Description**: `CommandSyncNote` formats the project before it calls Jira,
  so a range error stops before any issue is created or updated.
- **Inputs**: a project note with an out-of-range date.
- **Outputs**: `_sync_path` returns `([], [f"{path.name}: {exc}"], 0)`.
- **Behavior**: in `_sync_path`, after the ignore-flag check and before
  `_create_issue` or `_update_existing_issue`, run
  `PrintZettelUseCase(self.formatter).execute(project.get_data())` inside
  `try/except ValueError`. The pre-flight result is discarded.

### Capability: Interface-level range errors

Code outside command classes catches the same `ValueError` and reports it
through the interface's own channel.

#### Feature: Interactive import
- **Description**: `interactive_import` reports the error and stops before the
  confirm prompt.
- **Inputs**: a note to import with an out-of-range date.
- **Outputs**: `console.failure(str(exc))`; no file written, original kept.
- **Behavior**: guard the formatting call in `interactive_import` and the one
  in `_suggest_tags`; on `ValueError` call `console.failure(str(exc))` and return
  without writing.

#### Feature: Query path selection
- **Description**: `resolve_query_paths` reports the error and returns `None`.
- **Inputs**: a `-Q`/`-q` query whose result rows hold an out-of-range date.
- **Outputs**: `console.failure(str(exc))`, return value `None`.
- **Behavior**: guard the `QueryZettelsUseCase(...).execute(spec)` call.

#### Feature: Query refresh
- **Description**: `_finish_refresh` reports the error instead of crashing
  after the results were shown.
- **Inputs**: a refreshed vault whose re-query raises `ValueError`.
- **Outputs**: `console.failure(str(exc))`; neither "Up to date" nor the
  stale warning is printed.
- **Behavior**: guard the `use_case.execute(spec)` call; on `ValueError`, leave
  the status block, call `console.failure(str(exc))` and return.

#### Feature: TUI previews
- **Description**: the edit and create previews show the error text instead of
  crashing the app.
- **Inputs**: form data whose formatting raises `ValueError`.
- **Outputs**: the preview `Static` shows `str(exc)`.
- **Behavior**: `EditNoteApp._update_preview` and `EditScreen._update_preview`
  catch `ValueError` from the format call and call `preview.update(str(exc))`.
  The save button stays enabled, because the user may be editing the date to
  fix it, and `CommandEditNote` already reports a failed save. `CreateNoteApp`
  moves its format call into the existing `try` around `build_data`, so the
  existing `except ValueError` branch shows the text and disables the create
  button.

## Structural Decomposition

### Repository Structure

```
src/tools/bim/
├── commands/
│   ├── show_note/show_note.py          # Per-path warning
│   ├── format_note/format_note.py      # Per-path warning + single-path failure
│   ├── archive_note/archive_note.py    # Per-path warning
│   ├── import_note/import_note.py      # Per-path warning
│   └── sync_note/sync_note.py          # Jira pre-flight
├── shared/
│   ├── import_helpers.py               # Interactive import
│   ├── query_paths.py                  # Query path selection
│   └── query_presentation.py           # Query refresh
└── tui/
    ├── edit_note.py                    # TUI previews
    └── create_note.py                  # TUI previews
tests/tools/bim/
├── date_range_cases.py                 # shared out-of-range cases (from 00247)
├── test_show_note.py
├── test_format_note.py
├── test_archive_note.py
├── test_import_note.py
├── test_sync_note.py
├── test_import_helpers.py
├── test_query_glue_date_range.py       # new: query paths + refresh
├── test_serve_actions.py
└── tui/
    ├── test_edit_note.py
    └── test_create_note.py             # new
CHANGELOG.md
docs/source/tools/bim.rst
```

### Module: Commands
- **Maps to capability**: Command-level range errors
- **Responsibility**: turn a range `ValueError` into the command's existing warning or failure shape.
- **Location**: src/tools/bim/commands/show_note/show_note.py, src/tools/bim/commands/format_note/format_note.py, src/tools/bim/commands/archive_note/archive_note.py, src/tools/bim/commands/import_note/import_note.py, src/tools/bim/commands/sync_note/sync_note.py
- **Exports**: no new symbols; `CommandShowNote.execute`, `CommandFormatNote.execute`, `CommandArchiveNote.execute`, `CommandImportNote.execute` and `CommandSyncNote._sync_path` change behavior.

### Module: Interface glue
- **Maps to capability**: Interface-level range errors
- **Responsibility**: report the range error through console output or the TUI preview.
- **Location**: src/tools/bim/shared/import_helpers.py, src/tools/bim/shared/query_paths.py, src/tools/bim/shared/query_presentation.py, src/tools/bim/tui/edit_note.py, src/tools/bim/tui/create_note.py
- **Exports**: no new symbols; `interactive_import`, `_suggest_tags`, `resolve_query_paths`, `_finish_refresh`, `EditNoteApp`, `EditScreen` and `CreateNoteApp` change behavior.

### Module: Tests
- **Maps to capability**: both
- **Responsibility**: fail-first regressions per site, reusing `DATE_RANGE` from `tests/tools/bim/date_range_cases.py`.
- **Location**: the test files in the tree above.
- **Exports**: none.

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **Commands**: needs only `to_naive_timezone`'s `ValueError` from PRD 00247 (already on the branch).

### Core Layer (Phase 1)
- **Interface glue**: Depends on [Commands] only for the shared test cases and wording; the code changes are independent.

### Integration Layer (Phase 2)
- **Docs and changelog**: Depends on [Commands, Interface glue].

## Implementation Phases

### Phase 0: Command classes
**Goal**: every command class reports the range error per path.

**Tasks**:
- [ ] Guard `CommandShowNote` and `CommandArchiveNote` (no deps) - Acceptance: new tests in `tests/tools/bim/test_show_note.py` and `tests/tools/bim/test_archive_note.py` (`-k date_range`) fail first, then pass. They show the exact 00247 warning per path. A two-path run saves the in-range note. Archive leaves the failing note's bytes at the source and creates no file in the archive directory. A patched `OSError` from save still propagates.
- [ ] Guard `CommandFormatNote` and `CommandImportNote` (no deps) - Acceptance: new tests in `tests/tools/bim/test_format_note.py` and `tests/tools/bim/test_import_note.py` (`-k date_range`) fail first, then pass. Single-path format returns `success=False` with the error text and writes nothing. Multi-path format and import record the per-path warning. Import writes no output file and keeps the original with `remove_original=True`.
- [ ] Add the Jira pre-flight to `CommandSyncNote` (no deps) - Acceptance: a new test in `tests/tools/bim/test_sync_note.py` (`-k date_range`) fails first, then passes. It shows the warning, and the mocked Jira adapter gets no call (neither `create_from_project` nor `update_description_from_project`).
- [ ] Prove the serve actions answer 422 (depends on the three tasks above) - Acceptance: a new test in `tests/tools/bim/test_serve_actions.py` (`-k date_range`) posts `/actions/format`, `/actions/archive` and `/actions/import` for an out-of-range note. It gets status 422 with the error text in the body, and the note bytes are unchanged.

**Exit Criteria**: `uv run pytest tests/tools/bim -k date_range` passes.

### Phase 1: Interface glue
**Goal**: no CLI or TUI path shows a traceback for the range error.

**Tasks**:
- [ ] Guard `interactive_import` and `_suggest_tags` (depends on: Phase 0) - Acceptance: a new test in `tests/tools/bim/test_import_helpers.py` (`-k date_range`) fails first, then passes. It shows `console.failure` called with the error text, no confirm prompt, no file written, and the original kept.
- [ ] Guard `resolve_query_paths` and `_finish_refresh` (depends on: Phase 0) - Acceptance: new tests in `tests/tools/bim/test_query_glue_date_range.py` fail first, then pass. `resolve_query_paths` returns `None` after `console.failure` with the error text. `_finish_refresh` calls `console.failure` with the error text and calls neither `console.success` nor `console.warning`.
- [ ] Guard the TUI previews (depends on: Phase 0) - Acceptance: new tests in `tests/tools/bim/tui/test_edit_note.py` and `tests/tools/bim/tui/test_create_note.py` (`-k date_range`) fail first, then pass. They use Textual's `run_test` pilot. The edit preview shows the error text and the save button stays enabled. The create preview shows the error text and the create button is disabled.

**Exit Criteria**: `uv run pytest tests/tools/bim -k date_range` passes.

### Phase 2: Docs and changelog
**Goal**: users can read which surfaces report the error.

**Tasks**:
- [ ] Update the "Dates and ids" paragraph in `docs/source/tools/bim.rst` and the bim CHANGELOG entry (depends on: Phase 1) - Acceptance: `rg -n "bim show" docs/source/tools/bim.rst` hits the date-range paragraph. The paragraph says that show, format, archive, import, sync and the TUI report the error and leave the note unchanged. The `[Unreleased]` `### Fixed` section of `CHANGELOG.md` has a `**bim**:` entry for these surfaces, added in the same commit as the first `fix` commit.

**Exit Criteria**: the full test suite, mypy and pre-commit pass once after the last task.

## Test Strategy

### Critical Scenarios
- **Happy path**: an in-range note through each surface → Expected: output byte-identical to before this PRD.
- **Edge case**: a two-path run with one out-of-range note → Expected: one warning, the other note processed.
- **Edge case**: the near-miss instants from `DATE_RANGE` (in range in the zone) → Expected: no error.
- **Error case**: out-of-range note in archive, import, format or sync → Expected: the 00247 error text; note bytes unchanged; no archive file, import file or Jira call.
- **Error case**: `OSError` or `KeyboardInterrupt` raised by save → Expected: it propagates; only `ValueError` is caught.

## Risks

- **A broad `except` hides real bugs**: catch only `ValueError`, and only around the format, save or query call; the propagation tests pin this.
- **Archive half-moves a note**: the failure must happen before the delete use case runs; the archive test asserts that the source bytes are kept and that no archive file exists.
- **Sync creates an orphan Jira issue**: the pre-flight runs before any adapter call; the sync test asserts the mock got no call.
- **Non-goals**: note migration, ID rewriting, Rust changes, Rust fmt drift, PRD 00236.
