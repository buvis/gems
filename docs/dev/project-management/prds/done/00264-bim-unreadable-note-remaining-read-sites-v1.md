---
eligibility: test -f docs/dev/project-management/prds/done/00260-bim-unreadable-note-stops-batch-v1.md
default_model: sonnet
model_tier_rationale: the 00260 guard repeated at more read sites, plus one TUI error path; no new design
---

# bim: the other commands also stop on a note they cannot read

Source: PRD 00260 fast-track review (2026-12-13), rows R1, R4, R5/R11 (`docs/dev/project-management/reviews/00260-bim-unreadable-note-stops-batch-v1-review-1.md`). The `eligibility:` line keeps the PRD on branch `feature/bim-source-links`, where it runs by filename before the PR.

## Problem

PRD 00260 guarded `find_by_location` in `bim edit`, `bim archive`, `bim delete` and `bim show`. The same unguarded read remains elsewhere, and the new guard has a gap in its tests:

- `bim format a.md b.md c.md` raises `OSError` after it rewrote `a.md` (`src/tools/bim/commands/format_note/format_note.py:42`, and the single-path `read_text` at `:60`). Reproduced by the 00260 doubt review with `b.md` holding `b"---\nid: 1\n---\n\xff\xfe bad\n"`.
- `bim import` raises after it imported `a.md` (`src/tools/bim/commands/import_note/import_note.py:44`). Reproduced.
- `bim sync` has the same unguarded read (`src/tools/bim/commands/sync_note/sync_note.py:83`), after earlier notes already created Jira issues (code reading only).
- The TUI read sites raise the raw `OSError`: `bim edit b.md` with no change flags opens `EditNoteApp`, whose `_load_zettel` (`src/tools/bim/tui/edit_note.py:20`) raises; the same call is at `src/tools/bim/tui/query.py:258` and `:527`. The 00260 CHANGELOG line says `bim edit` skips such a note, which is true only with change flags.
- The `UnicodeError` half of the 00260 guard has no test. The Rust parser raises `OSError` for a non-UTF-8 note; only the pure-Python fallback raises `UnicodeDecodeError` (`markdown_zettel_repository.py:91`). Removing `UnicodeError` from the four tuples leaves every test green.

## Requirements

### Must have
- `bim format`, `bim import` and `bim sync` skip a note that cannot be read (`OSError` or `UnicodeError`) with the warning `f"{path.name}: {exc}"`, go on with the other notes, and leave the unreadable file byte-for-byte unchanged, matching the four 00260 commands. A batch whose only note is unreadable fails through the command's existing no-results path.
- The TUI read sites show a failure message for an unreadable note and do not raise a traceback.
- A test runs each of the four 00260 commands and the three commands above with the pure-Python parser (patch `markdown_zettel_repository._HAS_RUST` to `False`; precedent `tests/lib/zettel/infrastructure/persistence/test_markdown_zettel_repository_reader.py:71`) and asserts the same skip of `b.md`, so removing `UnicodeError` from any guard fails a test.
- `CHANGELOG.md` `[Unreleased]` `### Fixed` names `bim format`, `bim import`, `bim sync` and the TUI.

### Nice to have
- none

Out of scope: a `ValueError` from `find_by_location` (malformed front matter on the pure-Python parser). Existing tests pin that it escapes on purpose (`tests/tools/bim/test_archive_note.py:273`, `tests/tools/bim/test_show_note.py:200`), and PRD 00265 decides how a malformed note loads. The serve note route (`src/tools/bim/commands/serve/_routes.py:184`) answers HTTP 500 for one note and stays as is.

## Success Criteria

- `rg -n "except \(OSError, UnicodeError\)" src/tools/bim/commands` lists the four 00260 files plus `format_note.py`, `import_note.py` and `sync_note.py`.
- The new tests fail on today's code and pass after the change.
- Full gate: `uv run pytest`, `uv run ruff check src/ tests/` and `uv run mypy src/lib/ src/tools/` pass.
