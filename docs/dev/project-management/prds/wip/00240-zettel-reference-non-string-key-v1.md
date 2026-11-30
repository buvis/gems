---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
design: skip
default_model: sonnet
model_tier_rationale: one guard and one annotation in a helper, pinned by one fail-first test with exact text
---
# Report a non-string back-matter key as a parse error

Source: follow-up of PRD 00225-zettel-extract-reference-split-v1, review docs/dev/project-management/reviews/00225-zettel-extract-reference-split-v1-review-1.md (Bob's R3 row, verified 2026-11-29; R2 row folded in). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Problem

A back-matter item whose key is not text (`- 1: x`, `- true: x`) reaches `key.rstrip(":")` in `_merge_reference_items` as an int or bool. Measured 2026-11-29: `extract_reference("## C\n\nB.\n\n---\n- 1: x")` raises `AttributeError: 'int' object has no attribute 'rstrip'`. The Python scan in `MarkdownZettelRepository.find_all` catches only `OSError` and `ValueError` per file (`src/lib/buvis/pybase/zettel/infrastructure/persistence/markdown_zettel_repository/markdown_zettel_repository.py:122`), so one such note stops the whole Python-path scan with a traceback instead of being reported as a per-file parse error.

The helper's parameter is also annotated `list[dict[str, Any]]`, copied from the `cast` in `extract_reference`, while its first line checks that the value is a list. The type says that guard can never fire; `test_non_list_reference_raises` shows it does (R2).

## Solution

In `_merge_reference_items`, reject a non-string key with the same `Failed to parse reference:` `ValueError` the two other guards raise. Annotate the parameter `object` and drop the `cast` around the YAML load in `extract_reference`, so the `isinstance` guards do the narrowing mypy sees. The `cast` import stays: `extract_metadata` still uses it. The YAML load call keeps its existing S506 suppression comment on the `Loader=` line, unchanged apart from indentation.

The Rust parser (`src/rust/src/parser/back_matter.rs`) is out of scope. It already drops a non-list or non-mapping back matter silently instead of failing, so the two backends differ on bad back matter today, and this PRD does not change that.

CHANGELOG, under `### Fixed` in `[Unreleased]`: `- **zettel**: a note whose back matter has a key that is not text (for example a number) is reported as a parse error instead of stopping the scan`

## Requirements

### Must have
- `extract_reference("## Content\n\nBody.\n\n---\n- 1: x")` raises `ValueError` with the message `Failed to parse reference: expected a string key, got int`.
- The nine existing tests in `TestExtractReference` stay unchanged and pass.
- `_merge_reference_items` takes `reference_raw: object`, `extract_reference` calls it without a `cast`, and `uv run mypy src/lib/ src/tools/` passes.
- `extract_reference` and `_merge_reference_items` stay under 50 lines each.
- No new lint suppression comment; the existing S506 suppression comment is not edited.

### Nice to have
- None.

## Implementation

### Module: markdown-helpers
- **Location**: `src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py`
- **Responsibility**: Parse back matter into a merged reference dict.
- **Exports**: `extract_reference`, `_merge_reference_items` (private)

### Module: markdown-helpers-tests
- **Location**: `tests/lib/zettel/test_markdown_helpers.py`
- **Responsibility**: Pin the non-string key error.
- **Exports**: one new method on `TestExtractReference`
New symbols: `test_non_string_key_raises`

### Dependencies
- markdown-helpers-tests: No dependencies (foundation)
- markdown-helpers: Depends on [markdown-helpers-tests]

## Tasks

### Phase 0: Foundation
- [ ] Append this method to `TestExtractReference` in `tests/lib/zettel/test_markdown_helpers.py`, after `test_non_mapping_item_raises`. Do not edit any existing test. - Acceptance: `uv run pytest tests/lib/zettel/test_markdown_helpers.py -k non_string_key_raises` fails on the unchanged helper (the `AttributeError` escapes `pytest.raises(ValueError)`). Exact text:

```python
    def test_non_string_key_raises(self):
        content = "## Content\n\nBody.\n\n---\n- 1: x"
        with pytest.raises(ValueError, match="Failed to parse reference: expected a string key, got int"):
            extract_reference(content)
```

### Phase 1: Core
- [ ] In `helpers.py` (Location above), make three edits. (1) Change the signature to `def _merge_reference_items(reference_raw: object) -> dict[str, Any]:`. (2) Directly after `for key, value in item.items():`, before `key = key.rstrip(":")`, insert the guard below at the loop body's indent. (3) In `extract_reference`, replace the `cast(list[dict[str, Any]], yaml.load(...) or [])` expression with `yaml.load(...) or []` wrapped in parentheses, keeping both `yaml.load` arguments and the existing S506 suppression comment on the `Loader=` line. Add the CHANGELOG line from the Solution section in the same commit. (depends on: Phase 0) - Acceptance: `uv run pytest tests/lib/zettel/test_markdown_helpers.py` passes, and `uv run mypy src/lib/ src/tools/` passes. Guard text:

```python
            if not isinstance(key, str):
                msg = f"Failed to parse reference: expected a string key, got {type(key).__name__}"
                raise ValueError(msg)
```

## Success Criteria

- `uv run pytest tests/lib/zettel/test_markdown_helpers.py` passes with every `TestExtractReference` test, old and new.
- `git diff -- tests/lib/zettel/test_markdown_helpers.py` shows only added lines.
- Full gate at the end: `uv run pytest tests/lib`, `uv run ruff check src/ tests/`, `uv run ruff format --check src/ tests/` and `uv run mypy src/lib/ src/tools/` pass.
