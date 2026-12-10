---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
design: skip
default_model: opus
model_tier_rationale: equivalence obligation - the split must keep extract_reference behavior identical, so the escalator row applies even though the exact code is given
---
# Split extract_reference under the function size limit

Source: follow-up of PRD 00165-bim-naive-timezone-v1 (assumptions ledger docs/dev/project-management/meta/assumptions.md, task 6: style gate flags the pre-existing 52-line `extract_reference`). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Problem

The autopilot style gate flags `extract_reference` in the zettel markdown parser helpers at 52 lines, over the 50-line function limit. PRD 00165 did not touch it, so the gate failure is pre-existing and recorded only. The function mixes three jobs: find and load the back-matter YAML, validate and merge the list of single-key mappings, and strip the reference block from the content. Two of its error paths (a top-level value that is not a list, an item that is not a mapping) have no test, so a careless split could change them unseen.

## Solution

Move the validate-and-merge loop, unchanged, into a new private helper `_merge_reference_items` in the same module, and call it from the same place inside the `try` block. Keep the YAML load call (with its existing S506 suppression comment), the error messages, the regex and the content stripping byte-identical. Behavior stays the same by construction: the moved code raises `ValueError`, which the `except yaml.YAMLError` clause never caught before and does not catch now. Before the split, pin the two untested error paths with tests. Their messages were measured on 2026-11-29: a mapping back matter gives `Failed to parse reference: expected a list, got dict`, and a plain-string item gives `Failed to parse reference: expected a mapping, got str`. The Rust parser (`src/rust/src/parser/back_matter.rs`) is out of scope.

No CHANGELOG entry: a refactor with no user-visible change.

Ordering: PRD drafts `00229-zettel-date-text-parity-v1` and `00232-zettel-date-only-origin-v1` edit other parts of the same `helpers.py` (the YAML loader resolvers and `localize_front_matter`), not `extract_reference`, so either order works; whichever lands second re-reads the file.

## Requirements

### Must have
- `extract_reference` and `_merge_reference_items` are each under 50 lines (from `def` to last line).
- The seven existing tests in `TestExtractReference` stay unchanged and pass.
- Two new tests pin the non-list and non-mapping error messages, and they pass before and after the split.
- No new lint suppression comment; the existing S506 suppression line inside the YAML load call is not moved or edited.

### Nice to have
- None.

## Implementation

### Module: markdown-helpers
- **Location**: `src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py`
- **Responsibility**: Parse back matter into a merged reference dict.
- **Exports**: `extract_reference`, `_merge_reference_items` (private)
New symbols: `_merge_reference_items`

### Module: markdown-helpers-tests
- **Location**: `tests/lib/zettel/test_markdown_helpers.py`
- **Responsibility**: Pin the back-matter error paths.
- **Exports**: two new methods on `TestExtractReference`
New symbols: `test_non_list_reference_raises`, `test_non_mapping_item_raises`

### Dependencies
- markdown-helpers-tests: No dependencies (foundation)
- markdown-helpers: Depends on [markdown-helpers-tests]

## Tasks

### Phase 0: Foundation
- [ ] Append two methods to `TestExtractReference` in `tests/lib/zettel/test_markdown_helpers.py`, after `test_remaining_content_stripped`. Do not edit any existing test. Premise: `rg -c "def test_" tests/lib/zettel/test_markdown_helpers.py` prints 20 before the edit; if not, stop and report. - Acceptance: `uv run pytest tests/lib/zettel/test_markdown_helpers.py -k "non_list_reference_raises or non_mapping_item_raises"` passes on the unchanged helper, and the same count command prints 22. Exact text:

```python
    def test_non_list_reference_raises(self):
        content = "## Content\n\nBody.\n\n---\nsource: https://example.com"
        with pytest.raises(ValueError, match="Failed to parse reference: expected a list, got dict"):
            extract_reference(content)

    def test_non_mapping_item_raises(self):
        content = "## Content\n\nBody.\n\n---\n- plain text item"
        with pytest.raises(ValueError, match="Failed to parse reference: expected a mapping, got str"):
            extract_reference(content)
```

### Phase 1: Core
- [ ] In `helpers.py` (Location above), cut the block that starts at `if not isinstance(reference_raw, list):` and ends at `reference[key] = [existing, value]` (inside the `try` of `extract_reference`) and put this one line in its place at the same indent: `reference = _merge_reference_items(reference_raw)`. Then add the helper directly above `def extract_reference`, with the cut block as its body (dedented one level) plus a final `return reference`. Exact helper text below. (depends on: Phase 0) - Acceptance: `uv run pytest tests/lib/zettel/test_markdown_helpers.py` passes, and this prints `ok`: `uv run python -c "import ast,pathlib;p=pathlib.Path('src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py');f={n.name:n.end_lineno-n.lineno+1 for n in ast.parse(p.read_text()).body if isinstance(n,ast.FunctionDef)};assert f['extract_reference']<50 and f['_merge_reference_items']<50,f;print('ok')"`.

```python
def _merge_reference_items(reference_raw: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(reference_raw, list):
        msg = f"Failed to parse reference: expected a list, got {type(reference_raw).__name__}"
        raise ValueError(msg)
    reference: dict[str, Any] = {}

    for item in reference_raw:
        if not isinstance(item, dict):
            msg = f"Failed to parse reference: expected a mapping, got {type(item).__name__}"
            raise ValueError(msg)
        for key, value in item.items():
            key = key.rstrip(":")

            if key not in reference:
                reference[key] = value
            else:
                existing = reference[key]

                if isinstance(existing, list):
                    existing.append(value)
                else:
                    reference[key] = [existing, value]

    return reference
```

## Success Criteria

- `uv run pytest tests/lib/zettel/test_markdown_helpers.py` passes with every test in `TestExtractReference`, old and new.
- The ast length command in Phase 1 prints `ok`.
- `git diff -- tests/lib/zettel/test_markdown_helpers.py` shows only added lines.
- Full gate at the end: `uv run pytest tests/lib`, `uv run ruff check src/ tests/`, `uv run ruff format --check src/ tests/` and `uv run mypy src/lib/ src/tools/` pass.
