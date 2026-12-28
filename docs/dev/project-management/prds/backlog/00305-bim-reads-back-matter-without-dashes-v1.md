---
design: skip
default_model: opus
model_tier_rationale: a new classification rule in two parsers that must agree, on a path that hides or loses notes
---

# bim reads back matter fields that have no list dash

Priority: high. Run it by name, before the next release.

Source: check of a real vault during the triage of QA run agoge 2026-12-27.

## Problem

The back matter of a note is a list of fields (`- parent:: [[x]]`). Notes from Obsidian often have the fields without the dash (`parent:: [[x]]`), which Dataview reads too. Release 0.21.0 loads such a note without its back matter, and a save deletes the fields. The version on `master` refuses the note (`expected a list, got dict`), which protects the text but takes the note out of every query, edit and web view. A real vault that began in Obsidian has many such notes, and the next release would hide them.

## Solution

Read the back matter as a list when each line is a field without a dash and at least one line uses the Dataview form `key::`. Both parsers add the dash to each line before they parse the YAML. A trial of this rule on that vault read every note that uses the `::` form in this way, and no field line was lost. A save writes the fields in the list form.

Kept as it is: back matter that has only `key: value` lines stays refused. PRD 00273 pins this, because one line of prose such as `Note: call back` after a rule looks the same.

## Requirements

### Must have
- The rule applies when, after the last rule of the note, every line that is not blank starts in the first column with a key, one or two colons and then a space or the line end, and at least one line has two colons. A key has no colon and does not start with a space, `#`, `-` or `:`.
- A repeated key gives a list of its values, in order, as in the list form.
- Keys, values, links and dates are equal to those of the same note in the list form.
- After a save the back matter has the list form with every field. A second save changes nothing.
- Prose, indented lines, and lines that are only `key: value` are refused with the message of today, and the file is unchanged.
- Both parsers give equal results.

### Nice to have
- None.

## Implementation

### Module: Python back matter parser
- **Location**: `src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py`
- **Responsibility**: `extract_reference` passes the raw text through `list_dashless_fields` before `BMPreprocessor.preprocess`.
- **Exports**: `extract_reference`, `list_dashless_fields`
- New symbols: `list_dashless_fields`

### Module: Rust back matter parser
- **Location**: `src/rust/src/parser/back_matter.rs`
- **Responsibility**: The same function before `fix_dataview_keys`.
- **Exports**: `extract_reference`

### Module: Tests, page and changelog
- **Location**: `tests/lib/zettel/test_markdown_helpers.py`, `tests/lib/zettel/parity/test_rust_python_parity.py`, `src/rust/src/parser/malformed_tests.rs`, `tests/tools/bim/test_format_note.py`, `docs/source/tools/bim.rst`, `CHANGELOG.md`
- **Responsibility**: Prove the rule in both parsers and through one save.
- **Exports**: none
- New symbols: `test_fields_without_a_dash_are_read_as_a_list`, `test_dashless_back_matter_parity`, `test_save_writes_dashless_fields_as_a_list`

### Dependencies
- Python back matter parser: no dependencies (foundation)
- Rust back matter parser: no dependencies (foundation)
- Tests, page and changelog: depends on [Python back matter parser, Rust back matter parser]

## Tasks

### Phase 0: Foundation
- [ ] Add failing tests: `test_fields_without_a_dash_are_read_as_a_list` in `tests/lib/zettel/test_markdown_helpers.py` and `test_dashless_back_matter_parity` in `tests/lib/zettel/parity/test_rust_python_parity.py`, with one field, five fields, a repeated key, an empty value, a link, a date, and `::` mixed with `:` - they fail on the code before this PRD with `expected a list, got dict`
- [ ] Add the rule to both parsers and rebuild `_core` - both tests pass, and the existing tests that refuse `key: value` and prose pass without a change

### Phase 1: Core
- [ ] Add `test_save_writes_dashless_fields_as_a_list` in `tests/tools/bim/test_format_note.py` (depends on: Phase 0) - it passes with both parsers, no field is lost, and a second save changes nothing
- [ ] Describe the accepted form in `docs/source/tools/bim.rst` and add a Fixed line to `CHANGELOG.md` (depends on: Phase 0) - `rg -n 'without the dash' docs/source/tools/bim.rst CHANGELOG.md` finds a line in both files

## Success Criteria

- Each named test passes in both parsers.
- The full test suite, ruff and mypy pass once at the end.
