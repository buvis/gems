---
design: skip
default_model: opus
model_tier_rationale: the commands overwrite the user's PDF today, and the text rule must fit two OCR branches
---

# bim doc rule commands leave the PDF unchanged and read all its text

Source: QA run agoge 2026-12-27, findings 5, 6 and 32.

## Problem

`bim doc rules test` and `bim doc rules backtest` only try a rule, but they can change the user's file. When a PDF has a weak text layer, `OCRRunner` runs `ocrmypdf --redo-ocr` with the same path for input and output, so the test rewrites the PDF in place, and it fails on a write-protected PDF. The text that the rule then sees is only the new recognised text. The text that was already in the PDF is missing, so a rule can fail on a word that the page shows. A PDF without text leaves one temporary PDF behind for each run. One file that is not a PDF stops the whole backtest.

## Solution

Add a read-only mode to `OCRRunner` that writes the output to a temporary folder, returns the text of the output PDF, and deletes the folder. Both rule commands use it. The backtest skips a file that does not parse and names it.

## Requirements

### Must have
- After `rules test` and `rules backtest` the bytes, the mode and the modification time of the input PDF are unchanged, and no backup is written.
- Both commands work on a PDF with mode 0400.
- The text that a rule sees has the existing text layer and the recognised text.
- No temporary file is left after success or after an error.
- `rules backtest` skips a PDF that does not parse, names it in a warning, and tests the other files. `rules test` gives one line and exit code 1 for such a file.
- `ingest` and `promote` keep the in-place redo with its backup.

### Nice to have
- None.

## Implementation

### Module: OCR runner
- **Location**: `src/tools/bim/commands/doc/shared/ocr.py`
- **Responsibility**: `OCRRunner.read_text` picks the same branch as `OCRRunner.run`, sends the output to a temporary folder, and reads the text from the output PDF with `extract_text`. A PDF that does not parse raises `OCRError`.
- **Exports**: `OCRRunner`, `OCRError`
- New symbols: `OCRRunner.read_text`, `read_text`

### Module: Rule commands
- **Location**: `src/tools/bim/commands/doc/rules/test.py`, `src/tools/bim/commands/doc/rules/backtest.py`
- **Responsibility**: Call the read-only mode and report a PDF that does not parse.
- **Exports**: `CommandRulesTest`, `CommandRulesBacktest`

### Module: Tests, page and changelog
- **Location**: `tests/tools/bim/doc/test_ocr.py`, `tests/tools/bim/doc/test_rules_test_command.py`, `tests/tools/bim/doc/test_rules_backtest_command.py`, `docs/source/tools/bim.rst`, `CHANGELOG.md`
- **Responsibility**: Prove that the input stays unchanged and that both kinds of text arrive.
- **Exports**: none
- New symbols: `test_read_text_leaves_the_input_unchanged`, `test_read_text_has_existing_and_recognised_text`, `test_read_text_leaves_no_temporary_file`, `test_rule_test_does_not_change_the_pdf`, `test_backtest_does_not_change_the_pdfs`, `test_backtest_skips_and_names_a_broken_pdf`, `test_rule_test_reports_a_broken_pdf`

### Dependencies
- OCR runner: no dependencies (foundation)
- Rule commands: depends on [OCR runner]
- Tests, page and changelog: depends on [Rule commands]

## Tasks

### Phase 0: Foundation
- [ ] Add failing tests in `tests/tools/bim/doc/test_ocr.py` with a stand-in for `ocrmypdf` that writes the output PDF with both kinds of text and the sidecar with the recognised text only: `test_read_text_leaves_the_input_unchanged` (weak text layer, mode 0400), `test_read_text_has_existing_and_recognised_text`, `test_read_text_leaves_no_temporary_file` (success and error) - they fail before the new mode exists
- [ ] Add the read-only mode to `OCRRunner` - the three tests pass, and the existing tests in the file pass without a change

### Phase 1: Core
- [ ] Use the mode in both rule commands (depends on: Phase 0) - `test_rule_test_does_not_change_the_pdf` and `test_backtest_does_not_change_the_pdfs` pass
- [ ] Skip a PDF that does not parse (depends on: Phase 0) - `test_backtest_skips_and_names_a_broken_pdf` and `test_rule_test_reports_a_broken_pdf` pass
- [ ] Say in `docs/source/tools/bim.rst` that both commands leave the PDF unchanged, and add the Fixed lines to `CHANGELOG.md` (depends on: the tasks before) - `rg -n 'rules backtest' CHANGELOG.md` finds a line

## Success Criteria

- Each named test passes.
- The full test suite, ruff and mypy pass once at the end.
