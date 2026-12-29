---
design: skip
eligibility: test -z "$(rg -l _start_cache_refresh src/tools/bim/shared)"
default_model: sonnet
model_tier_rationale: two call sites with a given mechanism, and a test that parses the output
---

# bim query prints JSON that a program can parse

Source: QA run agoge 2026-12-27, finding 9. The frontmatter check keeps it after PRD 00297, which edits the same output code.

## Problem

`bim query` with `output: {format: json}` or `jsonl` prints JSON that `jq` refuses. The console wraps each line at the terminal width (80 columns in a pipe), so a long title gets a line break inside a string. A status line (`12 rows, query took 0.02s`) follows on stdout. The formats `csv` and `markdown` have the same two errors.

## Solution

Print text formats without wrapping, and send the status line to stderr. A measured check: `Console.print(Text(text), soft_wrap=True)` returns the JSON byte for byte, also with square brackets, emoji codes and control characters in a title.

## Requirements

### Must have
- For `json`, `jsonl`, `csv` and `markdown`, stdout holds the formatted text and nothing else.
- `json.loads` reads the whole stdout of a `json` query, and each line of a `jsonl` query, with a title of 300 characters, `[b]` and `:smile:` in it.
- For these four formats the row count and the time go to stderr. For the table, kanban and TUI outputs they stay where they are.
- An empty result prints `[]` for `json` and nothing for `jsonl` on stdout. The `No results` warning goes to stderr for the four formats.

### Nice to have
- None.

## Implementation

### Module: Query output
- **Location**: `src/tools/bim/shared/query_presentation.py`, `src/tools/bim/note_read_cli.py`
- **Responsibility**: `_write_output` prints through `console.console` with `Text` and `soft_wrap=True`. The status line and the `No results` warning use `console.err_console` for the four formats when no output file is set.
- **Exports**: `present_query_result`

### Module: Tests, page and changelog
- **Location**: `tests/tools/bim/test_query.py`, `docs/source/tools/bim.rst`, `CHANGELOG.md`
- **Responsibility**: Parse the real output of the command.
- **Exports**: none
- New symbols: `test_json_output_parses`, `test_jsonl_lines_parse`, `test_csv_output_parses`, `test_empty_json_result_is_an_empty_list`, `test_table_output_keeps_the_status_line`

### Dependencies
- Query output: no dependencies (foundation)
- Tests, page and changelog: depends on [Query output]

## Tasks

### Phase 0: Foundation
- [ ] Add failing tests in `tests/tools/bim/test_query.py` that run the command with separate stdout and stderr: `test_json_output_parses`, `test_jsonl_lines_parse`, `test_csv_output_parses`, `test_empty_json_result_is_an_empty_list` - they fail on the code before this PRD

### Phase 1: Core
- [ ] Print without wrapping and move the status lines (depends on: Phase 0) - the four tests pass, and `test_table_output_keeps_the_status_line` passes
- [ ] Show a `jq` example in `docs/source/tools/bim.rst` and add a Fixed line to `CHANGELOG.md` (depends on: the task before) - `rg -n 'jq' docs/source/tools/bim.rst` finds the example

## Success Criteria

- Each named test passes.
- The full test suite, ruff and mypy pass once at the end.
