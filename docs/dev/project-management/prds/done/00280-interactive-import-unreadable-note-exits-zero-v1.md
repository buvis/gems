---
design: skip
default_model: sonnet
model_tier_rationale: Return values and exact test changes; every check fails loudly.
---
# Interactive `bim import` exits 0 when the note cannot be read or formatted

Source: the review of PRD 00212 (2026-12-27).

## Problem

PRD 00212 made interactive `bim import` exit 1 for a missing path and for a note with no ID. Three other failure paths still print a failure line and exit 0: an unreadable or malformed note, a `ValueError` from the first format, and a `ValueError` from the format after tag suggestion. The scripted form (`--force`) exits 1 for the same unreadable note, so `bim import x && next-step` continues after a failed import.

## Solution

In `src/tools/bim/shared/import_helpers.py`, every path of `interactive_import` that reports with `console.failure` returns `False`. A user cancel and the warning-only returns (already at destination, destination cannot be resolved) stay `True`. Messages do not change.

## Requirements

### Must have
- `bim import <unreadable or malformed note>` with no flags exits 1 and prints no traceback.
- A formatting `ValueError` makes `interactive_import` return `False`.
- `test_bim_import_cli_skips_unreadable_note_without_traceback` and `test_bim_import_cli_skips_malformed_note_without_traceback` in `tests/tools/bim/test_interactive_import_unreadable.py` assert exit code 1.
- The `is True` assertions for formatting and load errors in `tests/tools/bim/test_import_helpers.py` become `is False`.
- The `CHANGELOG.md` line for interactive `bim import` and the sentence in `docs/source/tools/bim.rst` under "Exit codes" name the new cases.

## Implementation

### Module: interactive import outcome
- **Location**: `src/tools/bim/shared/import_helpers.py`, `tests/tools/bim/test_interactive_import_unreadable.py`, `tests/tools/bim/test_import_helpers.py`, `CHANGELOG.md`, `docs/source/tools/bim.rst`
- **Responsibility**: a failed interactive import exits 1
- **Exports**: none new

### Dependencies
- interactive import outcome: No dependencies (foundation)

## Test Strategy

Change the named assertions first, watch them fail, then change the return values.

## Tasks

### Phase 0: Fix
- [ ] Change the named assertions to expect exit 1 and `False`; watch them fail - Acceptance: `uv run pytest tests/tools/bim/test_interactive_import_unreadable.py tests/tools/bim/test_import_helpers.py` fails on the unmodified code.
- [ ] Return `False` on every `console.failure` path, update `CHANGELOG.md` and `docs/source/tools/bim.rst` (depends on: previous task) - Acceptance: `uv run pytest tests/tools/bim` passes.

## Success Criteria

- `uv run pytest` passes.
