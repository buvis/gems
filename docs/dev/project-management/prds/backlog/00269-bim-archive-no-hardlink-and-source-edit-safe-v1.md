---
catchup: skip
design: run
rework_cap: 3
eligibility: rg -q _publish_copy src/tools/bim/commands/archive_note/archive_note.py
default_model: opus
model_tier_rationale: invented concurrency and data-loss contract (exclusive publication, source ownership), equivalence with the 00266 rollback guarantees, no source value for the mechanism
---

# bim archive and undo: publish without hard links and keep source edits

Source: `docs/dev/project-management/reviews/00266-bim-unwritable-note-stops-batch-v1-review.md`, draft `docs/dev/tmp/discovery-bim-archive-portability-and-source-edits.md`
Scope: repo

## Problem

`bim archive` and its undo publish the complete note at the destination with `os.link` (`_publish_copy` in `src/tools/bim/commands/archive_note/archive_note.py`), then remove the source with `DeleteZettelUseCase`. The 00266 review reproduced two failures.

1. On a destination filesystem without hard links the publication raises `ENOTSUP` (unverified library claim). The destination can write and rename files, yet the note is reported as failed and stays unmoved.
2. If another process replaces the source atomically, or writes it in place, after archive has read it and before the delete, the delete removes the newer source and only the older contents survive in the archive. The edit is lost.

## Solution

Keep the staged copy and the exclusive publication, and add a publication step for filesystems that reject hard links, chosen by a capability check. Add source ownership around the delete: archive removes the source only when it still holds the bytes that archive read, and otherwise keeps the source and reports a conflict. The first task of the build is a reviewed design doc that picks the exact operations and pins the supported filesystem matrix (`design: run`).

## Requirements

### Must have

- Archive and undo publish a complete note on a writable destination filesystem that lacks hard links. Publication never overwrites an existing destination or one created while the publication runs.
- A source edit that commits after archive read the source and before archive removes it survives. This holds for atomic replacement and for an in-place write. When the move cannot include those bytes safely, archive keeps the source, keeps or removes the archived copy per the design, and the per-note warning names the paths that hold each version.
- The 00266 behavior stays: a failed note gets a warning, later notes still run, and recovery paths are reported when cleanup or restoration also fails. The existing tests in `tests/tools/bim/test_archive_note.py` pass unchanged.
- A platform that cannot give safe exclusive publication keeps the source, reports a per-note failure, and never exposes a partial note or discards a version.
- The CLI and the registered actions share one code path and return the same `CommandResult`.

### Nice to have

- None.

## Implementation

### Module: archive publication and source ownership

- **Location**: `src/tools/bim/commands/archive_note/archive_note.py`
- **Responsibility**: publish the staged note exclusively with or without hard links, and remove the source only when it still holds the bytes that archive read.
- **Exports**: `CommandArchiveNote`

Premise: `_publish_copy` publishes with `os.link(staged, dest)` and maps `FileExistsError` to `destination already exists`; `_move_note` removes the source with `DeleteZettelUseCase(self.repo).execute(zettel)` and calls `_rollback_copy` when that raises `OSError`. Re-check both with `rg -n "os.link|DeleteZettelUseCase|_rollback_copy" src/tools/bim/commands/archive_note/archive_note.py` before editing. A fact that no longer holds means stop and report; do not force.

The mechanism (which exclusive-publish operation backs the no-hard-link path, how ownership of the source is taken, and which hosts and filesystems are supported) is decided in the design doc. The design doc ends with the supported matrix as a table, and every row of it that this PRD claims has a test below.

New symbols: none are fixed by this PRD; names come from the design doc.

### Module: publication and ownership tests

- **Location**: `tests/tools/bim/test_archive_note_publication.py`
- **Responsibility**: pin publication without hard links and source-edit survival, with real Markdown repositories and deterministic filesystem faults.
- **Exports**: `TestPublicationWithoutHardLinks`, `TestSourceEditsSurviveArchive`

New symbols: `TestPublicationWithoutHardLinks`, `TestSourceEditsSurviveArchive`, `test_archive_publishes_when_hard_links_are_unsupported`, `test_undo_publishes_when_hard_links_are_unsupported`, `test_fallback_publication_keeps_a_destination_created_during_publication`, `test_archive_keeps_a_source_replaced_after_it_was_read`, `test_archive_keeps_a_source_edited_in_place_after_it_was_read`, `test_conflict_in_a_batch_lets_later_notes_succeed`

Tests, by name:

- `test_archive_publishes_when_hard_links_are_unsupported`: `os.link` raises `OSError(errno.ENOTSUP, ...)`; the archive copy has the complete note and the source is gone.
- `test_undo_publishes_when_hard_links_are_unsupported`: the same for undo.
- `test_fallback_publication_keeps_a_destination_created_during_publication`: another writer creates the destination during the fallback publication; both versions survive and the warning names the destination.
- `test_archive_keeps_a_source_replaced_after_it_was_read`: an atomic replacement of the source lands after archive read it; the latest bytes survive at the source or at a reported path.
- `test_archive_keeps_a_source_edited_in_place_after_it_was_read`: the same for an in-place write.
- `test_conflict_in_a_batch_lets_later_notes_succeed`: one note conflicts, the next notes are archived, and the warning names the paths.

### Module: changelog

- **Location**: `CHANGELOG.md`
- **Responsibility**: record the fix.
- **Exports**: none

Add under `## [Unreleased]` `### Fixed`: ``- **bim**: `bim archive` and its undo work on destinations without hard links, and an edit made to a note while it is being archived is no longer lost``

### Dependencies

- archive publication and source ownership: no dependencies (foundation)
- publication and ownership tests: depends on [archive publication and source ownership]
- changelog: no dependencies

## Tasks

### Phase 0: Tests first

- [ ] Write the six tests of "Module: publication and ownership tests" against the design doc's contract - `uv run pytest tests/tools/bim/test_archive_note_publication.py` collects 6 tests and all 6 fail on today's code.

### Phase 1: Core

- [ ] Implement exclusive publication without hard links and source ownership in `src/tools/bim/commands/archive_note/archive_note.py` (depends on: Phase 0) - `uv run pytest tests/tools/bim/test_archive_note_publication.py tests/tools/bim/test_archive_note.py` passes.
- [ ] Add the changelog line (depends on: Phase 1) - `rg -c "without hard links" CHANGELOG.md` prints 1.

## Success Criteria

- `uv run pytest tests/tools/bim/test_archive_note_publication.py tests/tools/bim/test_archive_note.py` passes.
- `uv run ruff check src/tools/bim/commands/archive_note/archive_note.py tests/tools/bim/test_archive_note_publication.py` and `uv run mypy src/tools/` exit 0.
- `uv run pytest -m bim` passes (the full gate, run once at the end).
