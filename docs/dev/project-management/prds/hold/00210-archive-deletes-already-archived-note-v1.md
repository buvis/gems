---
design: skip
default_model: sonnet
model_tier_rationale: Integrated Rust/Python parser and note preservation changes require guarded reads, exclusive publication, rollback, and forced-import protection.
---
# `bim archive` deletes a note that is already in the archive

Source: agoge run 2026-11-23, finding 1 of 21 (HIGH, verified, lane trudy), `docs/dev/project-management/audit-results/agoge-2026-11-23.md` (link-ok: the report was not kept; it was never committed).

## Problem

Archiving a note that already sits in the archive directory reports success and deletes the note. Un-archiving a note that already sits in the vault does the same. The command writes the note to its destination and then deletes the source. When both are the same file, the delete removes the only copy.

The web server's `archive` action drives the same command class, so it loses the note too and answers `"success":true`.

A user who repeats an archive command, or runs it on the wrong side, loses the note with a success message. The loss is permanent unless the vault is backed up.

## Solution

`CommandArchiveNote.execute` refuses a path whose destination is the path itself.

For each path, after the existing `is_file` check and before `self.repo.find_by_location`, compute `dest = destination / path.name`. If `dest.resolve() == path.resolve()`, skip the path: no repository call, no `mkdir`, no write, no delete.

The skipped path is recorded like a missing path is today: its message joins `warnings`, and the loop continues. The existing end of `execute` then applies unchanged: when no path was archived, the result is `CommandResult(success=False, error="\n".join(warnings), warnings=warnings)`.

Exact message text, with `{path}` as the path the caller passed:

- archive (no `--undo`): `{path} is already in the archive`
- `--undo`: `{path} is already in the zettelkasten`

Resulting behaviour:

- `bim archive <archive>/note.md` prints ` ✘ <archive>/note.md is already in the archive`, exits 1, and the file is untouched.
- `bim archive --undo <vault>/note.md` prints ` ✘ <vault>/note.md is already in the zettelkasten`, exits 1, and the file is untouched.
- `POST /api/actions/archive` for a note already in the archive answers 422 with `"success": false` and the same error text. No change is needed in `src/tools/bim/commands/serve/_actions.py`: `handle_archive` returns the command's result, and the route maps a failed result to 422.
- In a batch, a refused path beside a valid one is a warning and the valid one is still archived. This matches the missing-path rule.

The write-then-delete order for a real move stays as it is. Making the move atomic is a different option and is out of scope.

## Requirements

### Must have
- `CommandArchiveNote.execute` with one path already in `path_archive` returns `success is False`, `error == f"{path} is already in the archive"`, and never calls `repo.find_by_location`.
- `CommandArchiveNote.execute` with `undo=True` and one path already in `path_zettelkasten` returns `success is False`, `error == f"{path} is already in the zettelkasten"`, and never calls `repo.find_by_location`.
- `bim archive` on a real note file inside the archive directory, with the real repository, exits 1 and the file still exists with the same content.
- A refused path beside a valid path yields `success is True`, `metadata["count"] == 1`, and the refusal text in `warnings`.
- `CHANGELOG.md` gains this line under `[Unreleased]` / `### Fixed`: `- **bim**: \`bim archive\` on a note that is already in the archive, and \`bim archive --undo\` on a note that is already in the zettelkasten, now fails with an error and leaves the note in place. Before, both reported success and deleted the note. The web UI's archive action is covered too.`

### Nice to have
- None.

## Implementation

### Module: parser rejection and guarded reads
- **Location**: `src/rust/src/lib.rs`, `src/rust/src/parser/front_matter.rs`, `src/rust/src/parser/mod.rs`, `src/rust/src/parser/malformed_tests.rs`, `src/rust/src/pybridge.rs`, `src/rust/src/scanner.rs`, `src/rust/src/scanner_tests.rs`, `src/tools/bim/commands/show_note/show_note.py`, `src/tools/bim/commands/format_note/format_note.py`, `src/tools/bim/commands/sync_note/sync_note.py`, `src/tools/bim/commands/serve/_routes.py`, `src/tools/bim/note_read_cli.py`, `src/tools/bim/note_write_cli.py`, `src/tools/bim/shared/import_helpers.py`, `src/tools/bim/tui/query.py`
- **Responsibility**: reject malformed YAML in both parsers; warn and preserve unreadable notes across read surfaces. Reuse scoped 00265 and 00260/00264 hunks, excluding source-link features.

### Module: safe note mutation
- **Location**: `src/tools/bim/commands/archive_note/archive_note.py`, `src/tools/bim/commands/delete_note/delete_note.py`, `src/tools/bim/commands/edit_note/edit_note.py`, `tests/tools/bim/test_archive_note.py`, `tests/tools/bim/test_delete_note.py`, `tests/tools/bim/test_edit_note.py`, `tests/tools/bim/test_note_write_cli_exit_code.py`
- **Responsibility**: enforce the 00210 pre-load same-file guard and exact messages; preserve sources and destinations across save/remove errors and concurrent replacement. Reuse 00266 exclusive publication and rollback logic; extend source-replacement protection with regression tests.

### Module: forced import preservation
- **Location**: `src/tools/bim/commands/import_note/import_note.py`, `tests/tools/bim/test_import_note.py`
- **Responsibility**: protect malformed inputs before any forced destination overwrite, in both input orders; resolve source follow-up 00267 without importing unrelated source features.

### Module: safety regression and release gates
- **Location**: `tests/lib/zettel/parity/test_rust_python_parity.py`, `tests/lib/zettel/infrastructure/persistence/test_markdown_zettel_repository_reader.py`, `tests/tools/bim/test_unreadable_note_batch.py`, `tests/tools/bim/test_unreadable_note_batch_more.py`, `tests/tools/bim/unreadable_note_helpers.py`, `tests/tools/bim/test_bim_cli_handlers.py`, `tests/tools/bim/test_bim_cli_handlers_literal.py`, `tests/tools/bim/test_import_helpers.py`, `tests/tools/bim/test_interactive_import_unreadable.py`, `tests/tools/bim/test_serve_zettels.py`, `tests/tools/bim/test_show_note.py`, `tests/tools/bim/test_format_note.py`, `tests/tools/bim/test_sync_note.py`, `tests/tools/bim/tui/test_unreadable_note_edit.py`, `docs/source/tools/bim.rst`, `CHANGELOG.md`
- **Responsibility**: observe regressions fail before fixes, rebuild Rust and verify parity, document attribution and user-visible protections, run every integrated release gate, then hand off to a fresh review session.

### Dependencies
- Parser rejection and guarded reads precede safe mutation and forced import protection.
- Release gates follow all implementation tasks. The original 00210 tasks below remain acceptance checks within the integrated sequence, not a separate release scope.

## Test Strategy

Command-level tests go in `tests/tools/bim/test_archive_note.py`, class `TestCommandArchiveNote`, with the existing `repo_mocks` fixture. Each creates a real file inside the destination directory, runs the command, and asserts the failed result, the exact error text, `repo.find_by_location.assert_not_called()`, and that the file still exists.

The mock repository never deletes a file, so one CLI test uses the real repository to prove the file survives. It goes in `tests/tools/bim/test_note_write_cli_exit_code.py`, class `TestArchiveExitCode`. It writes the `minimal_zettel` fixture text to `tmp_path / "archive" / "20261116120003.md"`, patches only `bim.note_write_cli.get_settings` with `_settings(tmp_path)`, runs `bim archive <that file>`, and asserts exit code 1, `is already in the archive` in the output, and the file content unchanged. On the unmodified code this test fails because the file is gone.

The serve action is covered at the command level: `handle_archive` builds the same `CommandArchiveNote` and returns its result.

Evidence from the report, verbatim:

```
**Evidence** (confirmed). `bim archive <S>/archive/20261116120003.md` -> rc 0,
` ✔ Archived 20261116120003.md`; the archive directory is then empty and the file is nowhere in
the scratch tree. `bim archive --undo <S>/vault/20261116120001.md` -> ` ✔ Unarchived`, vault empty.
`POST /api/actions/archive` with a valid token -> 200 `"success":true`, file gone. Not checked:
whether this predates the range.
```

## Tasks

### Phase 0: Fix
- [x] Add `test_refuses_to_archive_a_note_already_in_the_archive`, `test_refuses_to_unarchive_a_note_already_in_the_zettelkasten` and `test_already_archived_note_beside_a_real_one_is_a_warning` to `tests/tools/bim/test_archive_note.py`, and `test_archive_of_note_already_in_the_archive_exits_nonzero_and_keeps_the_file` to `tests/tools/bim/test_note_write_cli_exit_code.py`; watch them fail - Acceptance: `uv run pytest tests/tools/bim/test_archive_note.py tests/tools/bim/test_note_write_cli_exit_code.py -k "refuses_to or already_archived_note or already_in_the_archive"` fails on the unmodified code.
- [x] Add the same-file guard to `CommandArchiveNote.execute` with the two exact messages (depends on: previous task) - Acceptance: `uv run pytest tests/tools/bim/test_archive_note.py tests/tools/bim/test_note_write_cli_exit_code.py` passes.
- [x] Add the `### Fixed` line to `CHANGELOG.md` under `[Unreleased]` (depends on: previous task) - Acceptance: `rg -n "already in the archive" CHANGELOG.md` prints one line.

## Success Criteria

- `uv run pytest tests/tools/bim/test_archive_note.py tests/tools/bim/test_note_write_cli_exit_code.py` passes; the project's full test gate (`uv run pytest`) passes.


## Release integration: BIM 0.22.0

This run also integrates the minimum independently releasable safety changes from source PRDs 00265 and 00266. Source branch: `feature/bim-source-links`. Reuse production and regression hunks from `e04decd5..3bb6f730` and `9aa251ba`, with attribution; include only necessary unreadable-note guarding dependencies from 00260/00264 (`58b3dbd7`, `088a655d` and targeted surrounding commits). Exclude source-link, create-section, backmatter features, and source workflow/capsule/plan state. Do not edit or merge the source branch. Local commits only; outer coordinator owns push and PR. Do not release, merge, select another PRD, or drain backlog.

### Integrated acceptance criteria

- Loading a note whose front matter does not parse fails on both Rust and Python parsers with the same exception type. No command writes, moves or deletes that note. Its bytes remain unchanged.
- Batch edit, archive, delete, show, format, sync, import and remaining guarded read sites warn with `f"{path.name}: {exc}"` and continue with other notes. Preserve existing format/sync success-with-warning contracts. Record the reason when changing tests that previously required a load ValueError to escape.
- A Rust-to-Python parity test pins malformed YAML failure. Rebuild the Rust extension and verify both parser paths.
- Edit, archive and delete report save/remove OSError as `f"{path.name}: {exc}"`, continue batches, and fail through the existing no-results path when no note succeeds. BaseException continues to escape.
- Archive and undo roll back the published destination when source removal fails. Report both errors if rollback fails. Preserve replacement destinations and changed published copies.
- An occupied destination, including a destination created concurrently during save, remains unchanged. Exclusive publication must prevent replacement. Keep the source on failure.
- The 00210 resolved source/destination check and exact per-direction errors happen before repository load. Preserve all 00210 regression tests, including mixed batches and real-repository CLI preservation.
- Path-resolution errors, including a Python 3.12 destination symlink-loop `RuntimeError`, preserve both entries, warn and continue the batch. Catch that error only during path resolution; unexpected repository `RuntimeError` still escapes.
- Forced import cannot overwrite a malformed note that is also an input, in either input order. Investigate source follow-up 00267 and resolve this preservation failure in the release tree.
- Investigate concurrent replacement of the archive source. Preserve a replacement source instead of deleting it; add regression coverage for the supported protection. Record residual or unrelated findings durably with evidence and action.
- Add Unreleased changelog entries describing the user-visible protections and retain source attribution.
- Observe regression tests fail before implementation. Run full pytest, cargo test, ruff, mypy, and pre-commit all-files release gates. Preserve exact counts, skips and failures.
- Hand off the completed build to a fresh session. Completion review runs all three lenses with the host model-provider independence guard.

### Integrated task sequence

- [x] Integrate malformed-note parser rejection and necessary unreadable-note guards with fail-first regression evidence.
- [x] Integrate safe archive/delete/edit writes, the 00210 pre-load guard, and concurrent source replacement protection with fail-first tests.
- [x] Protect forced-import malformed inputs in both orders with fail-first tests.
- [x] Rebuild Rust, verify both parsers, run all release gates, and prepare the fresh review handoff.

### Compatibility and deferred scope

Exclusive publication may require filesystem hard links. An unsupported filesystem must retain the source and report failure. Publication without hard links and a wider edit/move coordination protocol remain outside this release scope. Protect source replacement visible before the final removal check; do not claim an atomic move or protection for writes through already-open handles.

Unresolved questions: none. Safety checks extend only the release scope above.

### Review finding R20: file aliases in forced imports

The case-variant issue reproduced with a real repository and formatter on case-insensitive APFS. With a vault path spelled `Vault`, a malformed input under `vault` and a valid note targeting the same ID, both input orders reported success and overwrote the malformed bytes. The two paths referred to the same file but resolved to distinct strings. This is a release blocker under the existing malformed-input requirement.

- [x] Preserve malformed inputs reached through a file alias in either order. Add fail-first tests, keep readable forced replacement, and rerun the full gate before fresh cycle 2.
