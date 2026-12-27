---
design: skip
default_model: sonnet
model_tier_rationale: One call site, same helper as PRD 00213.
---
# `bim doc rules test` crashes on a match whose output holds square brackets

Source: supplementary doubt pass on PRD 00213, 2026-12-27.

## Problem

The match path of `bim doc rules test` calls `console.info(result.output or "")` in `src/tools/bim/doc_rules_cli.py`. Rich reads the text as markup. A matching rule with the regex `\d{2}[/.-]\d{2}[/.-]\d{4}` raises `MarkupError` and exits 1, but a match must exit 0. A matching rule with `ref [a-z0-9]+` prints `ref +`.

## Solution

Call `console.info(escape(result.output or ""))` in `doc_rules_test`. `escape` is already imported.

## Requirements

### Must have
- A successful `rules test` result whose output is `regex \d{2}[/.-]\d{2} ref [a-z0-9]+` exits 0 and prints that text in full.
- `CHANGELOG.md` gains a `**bim**` line under `[Unreleased]` / `### Fixed`.

## Implementation

### Module: doc rules literal match output
- **Location**: `src/tools/bim/doc_rules_cli.py`, `tests/tools/bim/doc/test_doc_rules_cli_exit_code.py`, `CHANGELOG.md`
- **Responsibility**: print `rules test` success output literally
- **Exports**: none

### Dependencies
- doc rules literal match output: No dependencies (foundation)

## Test Strategy

One test in `tests/tools/bim/doc/test_doc_rules_cli_exit_code.py`: patch `CommandRulesTest` to return the successful result above. Assert exit code 0 and the full text in the output.

## Tasks

### Phase 0: Fix
- [ ] Add the test and watch it fail, escape the success output, add the CHANGELOG line - Acceptance: `uv run pytest tests/tools/bim/doc/test_doc_rules_cli_exit_code.py` passes.

## Success Criteria

- `uv run pytest` passes.
