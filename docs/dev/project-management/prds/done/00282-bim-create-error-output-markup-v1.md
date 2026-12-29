---
design: skip
default_model: sonnet
model_tier_rationale: Two call sites, same helper as PRD 00213.
---
# `bim create` error messages read square brackets in a file name as markup

Source: review follow-up of PRD 00268, batch 202612270031.

## Problem

In `src/tools/bim/note_write_cli.py`, the plain-mode branch of `fail` in `_create_note_scripted` and the plain-mode branch of `_parse_create_options_or_fail` call `console.panic(message)`. Rich reads the text as markup. A missing `--body-file` named `notes [final].md` prints a wrong name. A name that holds `a[/x]` raises `MarkupError`.

## Solution

Call `console.panic(escape(...))` at both sites. `escape` is already imported. `--json` output stays unchanged.

## Requirements

### Must have
- A plain-mode `bim create` error that names `notes [final].md` prints that name in full.
- `CHANGELOG.md` gains a `**bim**` line under `[Unreleased]` / `### Fixed`.

## Implementation

### Module: bim create literal error output
- **Location**: `src/tools/bim/note_write_cli.py`, `tests/tools/bim/`, `CHANGELOG.md`
- **Responsibility**: print `bim create` error messages literally
- **Exports**: none

### Dependencies
- bim create literal error output: No dependencies (foundation)

## Test Strategy

One test per site beside the existing `bim create` body and summary file error tests: pass a missing file named `notes [final].md`, assert exit code 1 and the full name in the output. Watch each fail first.

## Tasks

### Phase 0: Fix
- [ ] Add the tests, escape both error outputs, add the CHANGELOG line - Acceptance: `uv run pytest -m bim` passes.

## Success Criteria

- `uv run pytest` passes.
