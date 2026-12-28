---
design: run
eligibility: rg -q LAST_HEADING_RE src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py
default_model: opus
model_tier_rationale: note loss, two parsers that must agree, and a splitter whose output many fixers read by position
---

# A saved note keeps its leading text and its first heading

Priority: high. Run it by name, before the next release, after pull request 384 is merged (the frontmatter check waits for it).

Source: QA run agoge 2026-12-27, findings 2 and 15. Items 1 and 2 of the follow-up list in PRD 00263 are the same errors.

## Problem

Three kinds of text are lost or changed when bim loads a note and saves it. Text above the first heading is dropped. A first heading that is not an H1, for example `## Tasks`, is replaced by the title. A `# ` in the middle of a line, or a comment line in a fenced code block, is read as a heading, so the text before it can be lost and blank lines appear in code. `bim format`, `edit`, `sync` and `archive` all save, so each of them can lose text. Both parsers have the errors, and release 0.21.0 has them.

## Solution

Make both splitters give every byte of the body back: a heading starts at the start of a line and outside a fenced code block, and text above the first heading becomes a section with an empty heading. Make the title fixer insert the H1 when the first heading is not an H1, instead of a replacement. An H1 that differs from the title is still replaced, because the title in the front matter decides (documented, and `bim edit --title` needs it).

## Requirements

### Must have
- Text above the first heading stays in the note, below the title heading, before the first section.
- A first heading of level 2 to 6 stays, with its text, and the title heading comes before it.
- When leading text comes before an H1 that is equal to the title, the note has that H1 once after the save, with the leading text below it.
- `Issue # 5 is open` in a line is text, not a heading.
- A line that starts with `#` in a fenced code block (three or more backticks or tildes) is code, and the save adds no blank line around it. A fence that is not closed ends at the end of the body.
- A second save changes nothing.
- Both parsers give equal sections for each case.
- Project notes keep the section order rules, and `migrate_loop_log` still finds its section.

### Nice to have
- None.

## Implementation

### Module: Section splitters
- **Location**: `src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py`, `src/rust/src/parser/sections.rs`
- **Responsibility**: `split_content_into_sections` and `split_into_sections` find headings at line starts outside fenced code, and return leading text that is not blank as a first section with the heading `""`. Blank leading text gives no section.
- **Exports**: `split_content_into_sections`, `split_into_sections`

### Module: Title fixer
- **Location**: `src/lib/buvis/pybase/zettel/domain/entities/zettel/fixers/align_h1_to_title.py`, `src/rust/src/consistency/fixers.rs`
- **Responsibility**: `align_h1_to_title` uses this table. First heading is an H1: replace it by the title heading. First heading is empty and the second heading is equal to the title heading: merge the leading text into that section. First heading is empty otherwise: give the section the title heading. First heading is of level 2 to 6: insert the title heading with an empty body before it.
- **Exports**: `align_h1_to_title`

### Module: Readers of the first section
- **Location**: `src/lib/buvis/pybase/zettel/domain/entities/zettel/fixers/set_default_title.py`, `src/rust/src/consistency/defaults.rs`, `src/lib/buvis/pybase/zettel/domain/entities/project/fixers/normalize_sections_order.py`, `src/lib/buvis/pybase/zettel/domain/entities/project/project.py`, `src/lib/buvis/pybase/zettel/domain/entities/project/upgrades/migrate_loop_log.py`, `src/rust/src/migration/project.rs`
- **Responsibility**: Each of them reads sections by position. A note without a title and with leading text takes its title from the first H1, as before. No section with an empty heading and with text is dropped.
- **Exports**: no change

### Module: Tests and changelog
- **Location**: `tests/lib/zettel/test_markdown_helpers.py`, `tests/lib/zettel/entities/zettel/test_align_h1_to_title.py`, `tests/lib/zettel/parity/test_rust_python_parity_sections.py`, `tests/lib/zettel/entities/project/test_project_zettel.py`, `tests/tools/bim/test_format_note.py`, `CHANGELOG.md`
- **Responsibility**: Prove each rule in both parsers and through one real save.
- **Exports**: none
- New symbols: `test_leading_text_is_kept`, `test_mid_line_hash_is_text`, `test_hash_in_fenced_code_is_code`, `test_unclosed_fence_runs_to_the_end`, `test_non_h1_first_heading_is_kept`, `test_leading_text_before_the_title_heading_is_merged`, `test_h1_that_differs_from_the_title_is_replaced`, `test_project_note_keeps_leading_text`, `test_default_title_comes_from_the_first_h1_after_leading_text`, `test_save_keeps_every_line_of_the_body`, `test_second_save_changes_nothing`

### Dependencies
- Section splitters: no dependencies (foundation)
- Title fixer: depends on [Section splitters]
- Readers of the first section: depends on [Section splitters]
- Tests and changelog: depends on [Title fixer, Readers of the first section]

## Tasks

### Phase 0: Foundation
- [ ] Add failing parity tests in `tests/lib/zettel/parity/test_rust_python_parity_sections.py` with one case for each Must-have line: `test_leading_text_is_kept`, `test_mid_line_hash_is_text`, `test_hash_in_fenced_code_is_code`, `test_unclosed_fence_runs_to_the_end` - each fails on the code before this PRD in both parsers
- [ ] Change both splitters and rebuild `_core` - the parity tests and `tests/lib/zettel/test_markdown_helpers.py` pass

### Phase 1: Core
- [ ] Change both title fixers by the table (depends on: Phase 0) - `test_non_h1_first_heading_is_kept`, `test_leading_text_before_the_title_heading_is_merged` and `test_h1_that_differs_from_the_title_is_replaced` pass in `tests/lib/zettel/entities/zettel/test_align_h1_to_title.py`, and the same three cases pass in `cargo test`
- [ ] Check each reader of the first section and change it where a section with an empty heading breaks it (depends on: Phase 0) - `test_project_note_keeps_leading_text` in `tests/lib/zettel/entities/project/test_project_zettel.py` and `test_default_title_comes_from_the_first_h1_after_leading_text` in `tests/lib/zettel/test_markdown_helpers.py` pass
- [ ] Add `test_save_keeps_every_line_of_the_body` and `test_second_save_changes_nothing` in `tests/tools/bim/test_format_note.py`, with both parsers, and the Fixed lines in `CHANGELOG.md` (depends on: the tasks before) - both tests pass

## Success Criteria

- Each named test passes in both parsers.
- The full test suite, ruff and mypy pass once at the end.
