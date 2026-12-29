---
design: skip
default_model: opus
model_tier_rationale: one shared default changes for every tool, and callers that escape today would print backslashes
---

# Console messages print names and errors as they are

Source: QA run agoge 2026-12-27, findings 17, 18 and 19.

## Problem

The console methods for messages (`success`, `warning`, `failure`, `panic`, `info`, `status`, `confirm`, `choose`) read Rich markup in the text that they get. The text is often a file name, a note title or an error of another program. A name such as `[draft] plan.md` loses `[draft]` in the message, `:smile:` becomes an emoji, and a text with `[/b]` stops the tool with a stack trace, also after the work is done. About 25 calls in bim, morph, zseq, readerctl, sysup, muc, vuc and other tools have the error, and each new call can repeat it. The query table and the kanban view read note values in the same way.

## Solution

Make the message methods print their text literally, once, in the console adapter. No call of these methods in `src/` passes markup on purpose today (checked with an AST scan of 252 calls on 2026-12-28), so no opt-in is needed. Remove the `escape` calls around the arguments, because a second escape prints a backslash.

## Requirements

### Must have
- Each message method prints square brackets and emoji codes as they are, in the message and in the details, and keeps its marker and its colour.
- No text can stop a message method with a markup error.
- `format_success`, `format_warning` and `format_failure` return markup in which the text is escaped.
- `report_result` prints the same text with `literal=True` and `literal=False`.
- `console.print` keeps its modes. A call in normal mode that prints data uses `mode="raw"`.
- The query table and the kanban view print note values and group names literally. The link on a title in the table stays.
- No message shows a backslash that is not in the text.

### Nice to have
- None.

## Implementation

### Module: Console adapter
- **Location**: `src/lib/buvis/pybase/adapters/console/console.py`
- **Responsibility**: Escape brackets and emoji codes in one private helper that every message method uses, `validate_path` included.
- **Exports**: `ConsoleAdapter`, `console`

### Module: Query formatter
- **Location**: `src/lib/buvis/pybase/zettel/infrastructure/query/output_formatter.py`
- **Responsibility**: `_cell` and `format_kanban` use `Text` for values and group names.
- **Exports**: no change

### Module: Callers
- **Location**: `src/lib/buvis/pybase/configuration/click_integration.py`, `src/tools/backup/cli.py`, `src/tools/bim/doc_cli.py`, `src/tools/bim/doc_rules_cli.py`, `src/tools/bim/note_read_cli.py`, `src/tools/bim/note_write_cli.py`, `src/tools/bim/shared/import_helpers.py`, `src/tools/bim/shared/query_paths.py`, `src/tools/braid/cli.py`, `src/tools/sysup/cli.py`, `src/tools/sysup/runner.py`, `src/lib/buvis/pybase/zettel/infrastructure/persistence/markdown_zettel_repository/markdown_zettel_repository.py`
- **Responsibility**: Remove `escape` where the text goes to a message method. Keep it where the text goes to `console.print` in normal mode or to a Rich object.
- **Exports**: no change

### Module: Tests and changelog
- **Location**: `tests/lib/pybase/adapters/test_console_adapter.py`, `tests/lib/zettel/query/test_output_formatter.py`, `tests/tools/bim/test_cli.py`, `tests/tools/bim/test_bim_cli_handlers_literal.py`, `tests/tools/sysup/test_sysup_cli.py`, `tests/tools/backup/test_backup_cli.py`, `CHANGELOG.md`
- **Responsibility**: Prove the rule for each method, and that no caller escapes twice.
- **Exports**: none
- New symbols: `test_message_methods_print_text_literally`, `test_table_prints_brackets_in_values`, `test_kanban_prints_brackets_in_values`, `test_table_title_keeps_its_link`, `test_no_caller_escapes_a_console_message`

### Dependencies
- Console adapter: no dependencies (foundation)
- Query formatter: no dependencies (foundation)
- Callers: depends on [Console adapter]
- Tests and changelog: depends on [Callers, Query formatter]

## Tasks

### Phase 0: Foundation
- [ ] Print literally in the console adapter - `test_message_methods_print_text_literally` passes for each method with `[draft] a.md`, `x [/b] y` and `:smile:`, and it fails on the code before this PRD
- [ ] Print note values literally in the table and the kanban view - `test_table_prints_brackets_in_values`, `test_kanban_prints_brackets_in_values` and `test_table_title_keeps_its_link` pass

### Phase 1: Core
- [ ] Remove the `escape` calls in the callers (depends on: Phase 0). Premise: no call passes markup on purpose; scan the calls again with `ast` before the edit, and keep the markup of a call that does through a `Text` object - `test_no_caller_escapes_a_console_message` reads `src/` with `ast` and passes
- [ ] Run one real command for each of bim, sysup and backup with a bracket in the name (depends on: the task before) - the tests check that the output has the name and no added backslash
- [ ] Add a Fixed line to `CHANGELOG.md` (depends on: the tasks before) - `rg -n 'square brackets' CHANGELOG.md` finds it

## Success Criteria

- Each named test passes.
- The full test suite, ruff and mypy pass once at the end. Snapshot tests run on the canonical environment in CI.
