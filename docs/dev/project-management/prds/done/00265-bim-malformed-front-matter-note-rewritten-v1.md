---
eligibility: test -f docs/dev/project-management/prds/done/00260-bim-unreadable-note-stops-batch-v1.md
default_model: opus
model_tier_rationale: data loss across the Rust parser and the Python fallback; the load contract changes and pinned tests must be weighed
---

# bim: a note with malformed front matter is silently rewritten and loses its text

Source: PRD 00260 fast-track review (2026-12-13), row R7 (`docs/dev/project-management/reviews/00260-bim-unreadable-note-stops-batch-v1-review-1.md`), reproduced again by the done-gate session on 2026-12-13. The `eligibility:` line keeps the PRD on branch `feature/bim-source-links`, where it runs by filename before the PR.

## Problem

With the Rust parser active (the default build), a note whose YAML front matter does not parse loads with no error and no metadata. Every command that saves it then writes a fresh note over the file. Measured on 2026-12-13 with the real `MarkdownZettelRepository` (`_HAS_RUST` is `True`) and `b.md` holding:

```
---
id: [1
title: x
---

# X

Body.
```

`CommandEditNote(EditNoteParams(paths=[b], changes={"web": "https://example.com"}, target="reference"), repo=MarkdownZettelRepository()).execute()` returned `success=True` with no warning, and `b.md` became a new note: `id` set to the current time, `title: B` (from the file name), today's date, heading `# B`, and the backmatter line. The original title `x`, the heading `# X` and the body `Body.` are gone. The 00260 doubt review reports that `bim archive` and `bim delete` also go ahead on such a note.

Source: `src/rust/src/parser/front_matter.rs:27` returns no metadata when the parse fails. The pure-Python fallback raises `ValueError` for the same file instead, so the two parsers disagree.

## Requirements

### Must have
- Loading a note whose front matter does not parse fails on both parsers with the same exception type, and no command writes, moves or deletes that note.
- The batch commands (`bim edit`, `bim archive`, `bim delete`, `bim show`, and the commands PRD 00264 guards) report such a note as a warning `f"{path.name}: {exc}"` and go on with the other notes; the file stays byte-for-byte unchanged. Weigh the existing tests that pin a `ValueError` escaping from the load (`tests/tools/bim/test_edit_note.py` `load-value-error`, `tests/tools/bim/test_archive_note.py:273`, `tests/tools/bim/test_show_note.py:200`) and change them only with a recorded reason.
- A Rust-to-Python parity test pins the failure for the file above.
- `CHANGELOG.md` `[Unreleased]` `### Fixed` gets an entry naming the data loss.

### Nice to have
- none

The Rust task must rebuild the `_core` extension (see the project memory's rebuild workflow), or the parity test still runs the old parser.

## Success Criteria

- The reproduction above leaves `b.md` unchanged and returns `success=False` with an error that starts with `b.md: `.
- Full gate: `uv run pytest`, `uv run ruff check src/ tests/`, `uv run mypy src/lib/ src/tools/` and the Rust unit tests pass.
