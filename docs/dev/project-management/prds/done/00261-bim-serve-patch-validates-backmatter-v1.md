---
eligibility: test -f docs/dev/project-management/prds/done/00256-bim-backmatter-operations-v1.md
design: skip
default_model: sonnet
model_tier_rationale: one guard in one function, reusing an existing checker, plus a small test class and one CHANGELOG line
---

# bim serve: the patch action checks backmatter like the CLI does

Source: PRD 00256 review cycle 1, row R1 (`docs/dev/project-management/reviews/00256-bim-backmatter-operations-v1-review-1.md`), settled as a deferral in `docs/dev/project-management/reviews/00256-bim-backmatter-operations-v1-ledger.json`. The `eligibility:` line keeps the PRD on branch `feature/bim-source-links`, where it runs by filename. PRD 00256 review cycle 2, row R4 (the checker strips outer whitespace before its check and turns a `None` list item into text), tightened the `None` and line-break rules below.

## Problem

`bim edit --backmatter`, `--backmatter-add` and `--backmatter-del` run every key and value through `check_backmatter` / `_check_key` (`src/tools/bim/shared/edit_helpers.py`): a key must match `[a-z0-9][a-z0-9-]*`, and a value must be non-empty and on one line. The serve `patch` action (`handle_patch` in `src/tools/bim/commands/serve/_actions.py:32`, reached by `POST /api/actions/patch` and `PATCH /api/zettels/{path}`) passes `{field: value}` and `target` straight to `CommandEditNote` with no such check. For the targets `reference`, `reference_extend` and `reference_delete`, an API caller can write an empty value, a value with a newline, or a key that breaks the `- key:: value` line format. Example: `reference_extend` with `field: "us"`, `value: ""` on a note holding `- us:: A` adds an empty `- us::` slot. The `reference` target has the same gap since before PRD 00256; PRD 00256 scoped API-boundary validation out and added `reference_extend` and `reference_delete` to the same unchecked path.

## Solution

In `handle_patch`, when `target` is `reference` or `reference_extend`, run `check_backmatter({field: value})` and use its result as `changes`; when `target` is `reference_delete`, run `_check_key` on the field (the value is ignored, as today). On `ValueError`, return `CommandResult(success=False, error=str(exc)).to_dict()` without calling `CommandEditNote`; the route already maps a failed result to HTTP 422. Other targets (`metadata`, `section`) are unchanged. The CLI path is unchanged.

Out of scope: validating `metadata` or `section` patches; the TUI.

## Requirements

### Must have
- A `patch` with target `reference` or `reference_extend` and an empty or whitespace-only value, a value with a line break inside it, or a key that fails `_BACKMATTER_KEY` returns `success=False` (HTTP 422 on the route) and leaves the note file byte-for-byte unchanged. Whitespace around a value, line breaks included, is stripped before the check and before the write, as the CLI does: the value `"B\n"` is stored as `B`.
- A `patch` with target `reference_delete` and a key that fails `_BACKMATTER_KEY` returns `success=False` and leaves the note unchanged.
- A `patch` with a valid key and value behaves as today. A list value is checked item by item, as the CLI does. A `None` value, and a list value that holds a `None` item, are rejected for the checked targets.
- `CHANGELOG.md` `[Unreleased]` `### Fixed` gets the entry given in the Tasks section.

### Nice to have
- none

## Implementation

### Module: serve actions
- **Location**: `src/tools/bim/commands/serve/_actions.py`
- **Responsibility**: validate backmatter patches before the edit command runs.
- **Exports**: `handle_patch` (signature unchanged)

In `handle_patch`, import `check_backmatter` and `_check_key` lazily from `bim.shared.edit_helpers` with the other function-level imports, and `CommandResult` from `buvis.pybase.result`. Rename `_check_key` to a public name only if the repo style forbids importing a private name across modules; then update its callers in `edit_helpers.py`. Replace `changes = {args["field"]: args["value"]}` by a guarded block: for the three backmatter targets compute `changes` as above inside `try` / `except ValueError as exc`, returning the failed `CommandResult` dict; for other targets keep the current line. Reject `None`, and a list that holds `None`, before calling `check_backmatter` (it stringifies each item, so it would otherwise store the text `None`).

### Module: tests
- **Location**: `tests/tools/bim/test_serve_actions.py`
- **Responsibility**: pin the rule through the real route with a real note, no mocks of the command.
- **Exports**: none
- New symbols: `TestPatchBackmatterValidation`, `test_rejects_empty_value_for_reference_extend`, `test_rejects_multiline_value_for_reference`, `test_rejects_bad_key_for_reference_delete`, `test_rejects_none_value`, `test_rejects_none_list_item`, `test_stores_value_without_outer_line_break`, `test_accepts_valid_extend_and_delete`

Each test posts to `/api/actions/patch` (same shape as `test_patch_action_extends_backmatter`) over a note holding `- us:: A`. Each reject test asserts the note bytes are unchanged and the response reports `success` false. `test_rejects_none_list_item` posts the value `["B", null]` with target `reference_extend`. `test_stores_value_without_outer_line_break` uses a note that holds `- us:: A` then `- psd:: P`, posts the value `"B\n"` for `us` with target `reference`, and asserts that the file contains `- us:: B\n- psd:: P`. The accept test extends `us` with `B` and deletes `us` in a second call.

### Dependencies
- tests: No dependencies (foundation)
- serve actions: Depends on [tests]

## Tasks

### Phase 0: Foundation
- [ ] Write the `TestPatchBackmatterValidation` tests as the tests Module specifies - Acceptance: `uv run pytest tests/tools/bim/test_serve_actions.py -k TestPatchBackmatterValidation` collects 7 tests, and every test except `test_accepts_valid_extend_and_delete` fails on today's code.

### Phase 1: Core
- [ ] Add the guard to `handle_patch` and add to `CHANGELOG.md` `[Unreleased]` `### Fixed` the line `- **bim**: the serve \`patch\` action rejects an empty, multi-line or badly keyed backmatter value, as \`bim edit\` does, instead of writing it into the note` (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/bim/test_serve_actions.py tests/tools/bim/test_edit_note_backmatter.py` passes.

## Success Criteria

- The seven tests of `TestPatchBackmatterValidation` pass.
- `rg -n "rejects an empty, multi-line" CHANGELOG.md` finds the new entry under `[Unreleased]`.
- Full gate, once at the end: `uv run pytest`, `uv run ruff check src/ tests/` and `uv run mypy src/lib/ src/tools/` pass.
- Risk: a front end that sends a number for `reference` now gets it stored as its text form (`check_backmatter` stringifies). Check `src/tools/bim/commands/serve/frontend` for patch calls with non-string values before building.
