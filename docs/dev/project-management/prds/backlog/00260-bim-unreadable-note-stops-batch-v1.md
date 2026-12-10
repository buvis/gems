---
eligibility: test -f docs/dev/project-management/prds/done/00250-bim-backmatter-flags-v1.md
design: skip
default_model: sonnet
model_tier_rationale: transcription only - the same exact guard in four loops, a new test file that pins each command, and one CHANGELOG line
---

# bim: an unreadable note no longer stops a batch half done

Source: PRD 00250 review cycle 1, row R3 (`docs/dev/project-management/reviews/00250-bim-backmatter-flags-v1-review-1.md`), single-voice and discarded by the review gate, then reproduced on 2026-12-11 on branch `feature/bim-source-links`. The `eligibility:` line keeps the PRD on that branch, where it runs by filename.

## Problem

`bim edit`, `bim archive`, `bim delete` and `bim show` load each note of a batch with `self.repo.find_by_location(str(path))` and nothing around that call catches a read failure. A note file that is not UTF-8 makes the Rust parser raise `OSError: Failed to read <path>: stream did not contain valid UTF-8` (the pure-Python fallback raises `UnicodeDecodeError`). The raw exception reaches the user as a traceback, and the notes before it in the batch are already changed. Measured on 2026-12-11 with the real `MarkdownZettelRepository` over three notes `a.md`, `b.md` (bytes `b"---\nid: 1\n---\n\xff\xfe bad\n"`), `c.md`: `bim edit a.md b.md c.md --backmatter web=https://x` exits 1 with `OSError` after it rewrote `a.md`; `CommandArchiveNote` and `CommandDeleteNote` raise after `a.md` left the zettelkasten; `CommandShowNote` raises. AGENTS.md: never let raw exceptions reach the user.

- edit: `src/tools/bim/commands/edit_note/edit_note.py:35`
- archive: `src/tools/bim/commands/archive_note/archive_note.py:41`
- delete: `src/tools/bim/commands/delete_note/delete_note.py:28`
- show: `src/tools/bim/commands/show_note/show_note.py:36`

## Solution

Guard the `find_by_location` call in each of the four loops the way each command already treats a missing file or a `ValueError`: add a warning `<file name>: <error>` and go on with the next path. A batch with at least one good note then succeeds and reports the unreadable ones as warnings; a batch where no note can be read fails through each command's existing no-results branch, with the warnings as the error. The unreadable file is never written, moved or deleted.

Out of scope: the serve note route (`src/tools/bim/commands/serve/_routes.py:184`) reads one note per request and answers HTTP 500; it has no batch to leave half done.

## Requirements

### Must have
- In each of the four commands, a note that `find_by_location` cannot read (`OSError` or `UnicodeError`) adds the warning `f"{path.name}: {exc}"` and the loop goes on; the file stays byte-for-byte unchanged.
- The other notes of the batch are processed as today, and the command returns a `CommandResult` instead of raising.
- A batch whose only note is unreadable returns `success=False`, with an `error` that starts with `b.md: ` for a file named `b.md`.
- `CHANGELOG.md` `[Unreleased]` `### Fixed` gets the entry given in the Tasks section.

### Nice to have
- none

## Implementation

### Module: bim batch commands
- **Location**: `src/tools/bim/commands/edit_note/edit_note.py`, `src/tools/bim/commands/archive_note/archive_note.py`, `src/tools/bim/commands/delete_note/delete_note.py`, `src/tools/bim/commands/show_note/show_note.py`
- **Responsibility**: skip an unreadable note with a warning.
- **Exports**: `CommandEditNote.execute()`, `CommandArchiveNote.execute()`, `CommandDeleteNote.execute()`, `CommandShowNote.execute()` (signatures unchanged)

In each file, replace the line `zettel = self.repo.find_by_location(str(path))` with this block, at the same indentation:

```python
            try:
                zettel = self.repo.find_by_location(str(path))
            except (OSError, UnicodeError) as exc:  # unreadable file, e.g. not UTF-8
                warnings.append(f"{path.name}: {exc}")
                continue
```

Nothing else in the four files changes.

### Module: tests
- **Location**: `tests/tools/bim/test_unreadable_note_batch.py` (new)
- **Responsibility**: pin the rule for each command with the real repository, no mocks.
- **Exports**: none
- New symbols: `test_unreadable_note_batch.py`, `TestUnreadableNoteInBatch`, `test_edit_skips_unreadable_note_and_updates_the_rest`, `test_archive_skips_unreadable_note_and_archives_the_rest`, `test_delete_skips_unreadable_note_and_deletes_the_rest`, `test_show_skips_unreadable_note_and_shows_the_rest`, `test_only_unreadable_note_fails_without_touching_it`

A fixture writes `tmp_path / "zettelkasten"` with `a.md` and `c.md` holding a valid note (frontmatter `id`, `title`, `date`, `type: note`, `tags: []`, `publish: false`, `processed: false`, then `# <title>` and a body; titles `Good` and `Last`) and `b.md` holding the bytes `b"---\nid: 1\n---\n\xff\xfe bad\n"`. Every command gets `repo=MarkdownZettelRepository()` (`buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository`). Each batch test passes the paths `[a, b, c]` and asserts no exception, `success is True`, `b.md` bytes unchanged, exactly one warning, and that warning starts with `b.md: `:

- `test_edit_skips_unreadable_note_and_updates_the_rest`: `CommandEditNote(EditNoteParams(paths=[a, b, c], changes={"web": "https://example.com"}, target="reference"), repo=...)`; `a.md` and `c.md` both contain `- web:: https://example.com`.
- `test_archive_skips_unreadable_note_and_archives_the_rest`: `CommandArchiveNote(ArchiveNoteParams(paths=[a, b, c]), path_archive=tmp_path / "archive", path_zettelkasten=tmp_path / "zettelkasten", repo=...)`; `archive/a.md` and `archive/c.md` exist, and `b.md` is still in the zettelkasten.
- `test_delete_skips_unreadable_note_and_deletes_the_rest`: `CommandDeleteNote(DeleteNoteParams(paths=[a, b, c], force=True), repo=...)`; `a.md` and `c.md` are gone, `b.md` exists.
- `test_show_skips_unreadable_note_and_shows_the_rest`: `CommandShowNote(ShowNoteParams(paths=[a, b, c]), repo=..., formatter=get_formatter())` (`bim.dependencies`); the output contains `Good` and `Last`.
- `test_only_unreadable_note_fails_without_touching_it`, parametrized over the four commands built as above with `paths=[b]`: `success is False`, `error` starts with `b.md: `, `b.md` bytes unchanged.

### Dependencies
- tests: No dependencies (foundation)
- bim batch commands: Depends on [tests]

## Tasks

### Phase 0: Foundation
- [ ] Write `tests/tools/bim/test_unreadable_note_batch.py` as the tests Module specifies - Acceptance: `uv run pytest tests/tools/bim/test_unreadable_note_batch.py` collects 8 tests, and every one fails on today's code with `OSError`.

### Phase 1: Core
- [ ] Add the guard block to the four command files and add to `CHANGELOG.md` `[Unreleased]` `### Fixed` the line `- **bim**: \`bim edit\`, \`bim archive\`, \`bim delete\` and \`bim show\` skip a note they cannot read (for example one that is not UTF-8) with a warning and go on with the other notes, instead of stopping with a traceback after the earlier notes were already changed` (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/bim/test_unreadable_note_batch.py tests/tools/bim/test_edit_note.py tests/tools/bim/test_archive_note.py tests/tools/bim/test_delete_note.py tests/tools/bim/test_show_note.py` passes, and `rg -l "except \(OSError, UnicodeError\)" src/tools/bim/commands` lists exactly the four command files.

## Success Criteria

- The five tests of `tests/tools/bim/test_unreadable_note_batch.py` pass (8 cases with the parametrization).
- `rg -n "cannot read" CHANGELOG.md` finds the new entry under `[Unreleased]`.
- Full gate, once at the end: `uv run pytest`, `uv run ruff check src/ tests/` and `uv run mypy src/lib/ src/tools/` pass.
- Risk: backlog PRD 00210 adds a check in `archive_note.py` right before the same `find_by_location` call. If both land, keep both: 00210's skip first, then this guard.
