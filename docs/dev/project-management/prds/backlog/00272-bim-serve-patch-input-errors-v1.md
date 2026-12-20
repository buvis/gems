---
catchup: skip
design: skip
rework_cap: 2
eligibility: test -f docs/dev/project-management/prds/done/00261-bim-serve-patch-validates-backmatter-v1.md
default_model: sonnet
model_tier_rationale: transcription only - exact guard text given, additive tests that fail on today's code
---

# bim serve: bad patch and create input returns 422, not 500

Source: `docs/dev/tmp/00261-bim-serve-patch-validates-backmatter-v1-c1-fast-track-review.md` (PRD 00261 fast-track review, LOW rows and one KNOWN row)
Scope: worktree feature/bim-source-links

## Problem

PRD 00261 made `handle_patch` (`src/tools/bim/commands/serve/_actions.py`) validate backmatter edits. Its review left four rows.

1. `POST /api/actions/patch` reads `args["field"]` with no type check. A non-string `field` (a number, a list) reaches the backmatter key check and raises `TypeError`, so the server answers HTTP 500. A missing `field` or `value` key raises `KeyError`, also HTTP 500. A bad input must answer 422 with the `success: false` envelope, as every other rejected backmatter value does.
2. `handle_create_note` builds `CreateNoteParams` from request args. A `null` backmatter value (`{"backmatter": {"us": null}}`) fails the pydantic model with `ValidationError`, which nothing catches, so the server answers HTTP 500.
3. `tests/tools/bim/test_serve_actions.py` has no route test for a bad key on `reference` or `reference_extend`, and none for an empty item or a multi-line item inside a list value.
4. `test_patch_action_extends_backmatter` (in the class holding the older patch tests) repeats the first half of `test_accepts_valid_extend_and_delete`.

## Solution

Check `field` and the two required keys at the top of `handle_patch` and return the failure envelope. Catch pydantic `ValidationError` around the `CreateNoteParams` build in `handle_create_note` and return the failure envelope. Add the missing route tests. Delete the duplicate test.

## Requirements

### Must have

- `POST /api/actions/patch` with a missing `field` or `value` key, or a `field` that is not a string, answers 422 with `success: false` and an `error` text naming the problem; the note stays byte-identical.
- `POST /api/actions/create_note` with a `null` backmatter value, or any backmatter shape the params model rejects, answers 422 with `success: false`; no note is written.
- Route tests pin: a bad key on `reference` and on `reference_extend`; an empty item and a multi-line item inside a list for `reference_extend`.
- `test_patch_action_extends_backmatter` is gone; `test_accepts_valid_extend_and_delete` still covers the extend path.

### Nice to have

- None.

## Implementation

### Module: patch input guard

- **Location**: `src/tools/bim/commands/serve/_actions.py`
- **Responsibility**: turn bad request input into a failure envelope.
- **Exports**: `handle_patch`, `handle_create_note`

Premise: `handle_patch` starts with `target = args.get("target", "metadata")` then `field, value = args["field"], args["value"]`; `handle_create_note` builds `params = CreateNoteParams(` inside the function body. Re-check with `rg -n 'args\["field"\]|CreateNoteParams\(' src/tools/bim/commands/serve/_actions.py` before editing. A fact that no longer holds means stop and report; do not force.

Exact edits:

- In `handle_patch`, replace `field, value = args["field"], args["value"]` by:

```python
    field, value = args.get("field"), args.get("value")
    if not isinstance(field, str) or "value" not in args:
        return CommandResult(success=False, error="patch needs a string 'field' and a 'value'").to_dict()
```

- In `handle_create_note`, wrap the `params = CreateNoteParams(...)` statement in `try:` and add after it:

```python
    except ValidationError as exc:
        return CommandResult(success=False, error=str(exc)).to_dict()
```

- Add `from pydantic import ValidationError` to the imports.

New symbols: none.

### Module: route tests

- **Location**: `tests/tools/bim/test_serve_actions.py`
- **Responsibility**: pin the four rows.
- **Exports**: `TestPatchInputErrors`

New symbols: `TestPatchInputErrors`, `test_rejects_non_string_field`, `test_rejects_missing_value_key`, `test_rejects_bad_key_for_reference_and_reference_extend`, `test_rejects_empty_and_multiline_list_items`, `test_create_note_rejects_null_backmatter_value`

Add class `TestPatchInputErrors` beside `TestPatchBackmatterValidation`, reusing its `_note`, `_patch` and `_assert_rejected` helpers by subclassing it is NOT allowed (it would rerun its tests); copy the three helper bodies into the new class. Tests:

- `test_rejects_non_string_field`: `_patch(client, note, 5, "B", "reference")` and `_patch(client, note, ["us"], "B", "reference")` are rejected (422, note unchanged).
- `test_rejects_missing_value_key`: post to `/api/actions/patch` with `args` holding `field` and `target` but no `value`; rejected.
- `test_rejects_bad_key_for_reference_and_reference_extend`: for `target` in `reference`, `reference_extend` and `key` in `Us`, `-us`, `u s`, `""`: rejected.
- `test_rejects_empty_and_multiline_list_items`: for `reference_extend`, values `["B", ""]`, `["B", "  "]`, `["B", "C\nD"]`: rejected.
- `test_create_note_rejects_null_backmatter_value`: post to `/api/actions/create_note` with `file_path` set to a note in the tmp vault, `args` `{"type": "note", "title": "T", "backmatter": {"us": None}}`; assert 422, `success` is false, and no new file in the vault directory (compare `sorted(p.name for p in dir.iterdir())` before and after). Build the request the way the neighbouring create_note route tests in `tests/tools/bim/` do (find with `rg -l "actions/create_note" tests/tools/bim`).

Delete `test_patch_action_extends_backmatter` (premise: `rg -c "def test_patch_action_extends_backmatter" tests/tools/bim/test_serve_actions.py` prints 1 and `rg -c "def test_accepts_valid_extend_and_delete" tests/tools/bim/test_serve_actions.py` prints 1; a different count means skip the deletion and report).

### Module: changelog

- **Location**: `CHANGELOG.md`
- **Responsibility**: record the fix.
- **Exports**: none

Add under `## [Unreleased]` `### Fixed`: ``- **bim**: the serve patch action rejects a non-string `field` or a missing `value`, and the create action rejects a `null` backmatter value, with HTTP 422 instead of 500``

### Dependencies

- patch input guard: no dependencies (foundation)
- route tests: depends on [patch input guard]
- changelog: no dependencies

## Tasks

### Phase 0: Tests first

- [ ] Add the four new tests - `uv run pytest tests/tools/bim/test_serve_actions.py -k TestPatchInputErrors` collects 5 test runs by name and `test_rejects_non_string_field`, `test_rejects_missing_value_key` and `test_create_note_rejects_null_backmatter_value` fail on today's code.

### Phase 1: Core

- [ ] Apply the exact edits of "Module: patch input guard" (depends on: Phase 0) - `uv run pytest tests/tools/bim/test_serve_actions.py -k "TestPatchInputErrors or TestPatchBackmatterValidation"` passes.
- [ ] Delete the duplicate test under its premise check - `rg -c "def test_patch_action_extends_backmatter" tests/tools/bim/test_serve_actions.py` prints 0 (exit 1).
- [ ] Mutation check: revert the `isinstance(field, str)` guard; `test_rejects_non_string_field` fails. Restore it. Manual, leaves the tree unchanged.
- [ ] Add the changelog line - `rg -c "serve patch action rejects a non-string" CHANGELOG.md` prints 1.

## Success Criteria

- `uv run pytest tests/tools/bim/test_serve_actions.py` passes.
- `uv run ruff check src/tools/bim/commands/serve tests/tools/bim/test_serve_actions.py` and `uv run mypy src/tools/` exit 0.
- `uv run pytest -m bim` passes (the full gate, run once at the end).
