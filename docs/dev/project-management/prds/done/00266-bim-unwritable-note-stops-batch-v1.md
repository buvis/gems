---
eligibility: test -f docs/dev/project-management/prds/done/00260-bim-unreadable-note-stops-batch-v1.md
default_model: sonnet
model_tier_rationale: error handling around the save and remove steps of three commands; archive needs care so a failure never leaves two copies
---

# bim: a note that cannot be written or removed stops a batch half done

Source: PRD 00260 fast-track review (2026-12-13), row R6 (`docs/dev/project-management/reviews/00260-bim-unreadable-note-stops-batch-v1-review-1.md`). The `eligibility:` line keeps the PRD on branch `feature/bim-source-links`, where it runs by filename before the PR.

## Problem

PRD 00260 made the batch commands skip a note they cannot read. A note that reads fine but cannot be written or removed still stops the batch with a traceback. The 00260 doubt review reproduced it with `b.md` in a read-only folder: `bim edit`, `bim archive` and `bim delete` raise `PermissionError` after `a.md` was already changed, and `c.md` is never reached. `bim archive` raises at the unlink, after it already wrote the copy into the archive, so the note is left in both places. Only `ValueError` is caught around the write steps (for example `src/tools/bim/commands/edit_note/edit_note.py:42`). AGENTS.md: never let raw exceptions reach the user.

## Requirements

### Must have
- `bim edit`, `bim archive` and `bim delete` report an `OSError` from the save or remove step as the warning `f"{path.name}: {exc}"` and go on with the other notes. A batch where no note succeeds fails through the command's existing no-results path.
- When the source removal fails, `bim archive` or `bim archive --undo` removes the copy it wrote. If that rollback fails too, report both errors in one warning and continue the batch.
- If a note already occupies the destination, warn and keep both existing files. This also applies when another move creates the destination while the current note is being saved.
- Tests with a real repository pin each command; `CHANGELOG.md` `[Unreleased]` `### Fixed` gets an entry.

### Nice to have
- none

Out of scope: `KeyboardInterrupt` and other `BaseException` types; they keep escaping (`tests/tools/bim/test_edit_note.py` `save-keyboard-interrupt`).

## Success Criteria

- The read-only-folder reproduction returns a `CommandResult` with one warning for `b.md`, `a.md` and `c.md` processed, and no duplicate in the archive.
- Full gate: `uv run pytest`, `uv run ruff check src/ tests/` and `uv run mypy src/lib/ src/tools/` pass.
