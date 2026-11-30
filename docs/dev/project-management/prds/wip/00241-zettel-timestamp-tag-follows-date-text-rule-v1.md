---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
design: skip
default_model: sonnet
model_tier_rationale: one typed constructor registered on an existing loader, pinned by two fail-first parametrized tests with exact text
---
# Read an explicit !!timestamp tag by the shared date-text rule

Source: follow-up of PRD 00229-zettel-date-text-parity-v1, review docs/dev/project-management/reviews/00229-zettel-date-text-parity-v1-review-1.md (Bob's R9 row, verified 2026-11-30; the 00229 design doc records it as a known divergence). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Problem

PRD 00229 dropped PyYAML's implicit timestamp resolver, so untagged date text reaches `localize_front_matter` as a string and the shared rule (`parse_date_text`) decides it. An explicit `!!timestamp` tag still goes through PyYAML's timestamp constructor. Measured 2026-11-30 on HEAD c9878b57 (zone Prague), front-matter key `when`:

- `!!timestamp 2026-02-30`: Python raises a raw `ValueError` (`day 30 must be in range 1..28 for month 2 in year 2026`) out of the loader, so the note fails to load; Rust gives the string `2026-02-30`.
- `!!timestamp 2026-11-17T08:37:39` and `!!timestamp 2026-1-5`: Python gives a datetime; Rust gives the strings, as the shared rule says.
- Over the 64 texts of `DATE_TEXT_CASES` written as `when: !!timestamp <text>`, 41 differ from the untagged result in Python: 27 raise (17 `AttributeError` from PyYAML's constructor when its regex does not match, for example `2026-12-01T`; 10 `ValueError` for an invalid date or time), and 14 give a wrong value (a kept fraction, an unpadded or naive-`T` text read as a date, offset `+05:60` read as `+06:00`, a UTC year outside 1 to 9999 kept).

Rust already reads the tagged text through `DATE_TEXT_RE`, so Rust is the reference and only Python changes.

## Solution

Register a constructor for `tag:yaml.org,2002:timestamp` on `_ZettelSafeLoader` that returns the scalar text. Front matter then reaches the existing string branch of `localize_front_matter`, which applies `parse_date_text`; back matter keeps the text, as it does for untagged values. Measured 2026-11-30 with this constructor added at runtime: all 64 `DATE_TEXT_CASES` texts give the untagged result when tagged, and Python and Rust give equal values and equal types for `!!timestamp` with `2026-02-30`, `2026-11-17T08:37:39`, `2026-1-5`, `2026-11-17` and `2026-11-17T08:37:39+05:30`, in front matter and in back matter.

Leave `localize_front_matter` unchanged, including its `date` and `datetime` branches: 00232 edits that function, and removing branches is not needed for this fix. A `!!timestamp` tag on a sequence or mapping raises PyYAML's `ConstructorError`, a `yaml.YAMLError`, which `extract_metadata` already reports as `Failed to parse metadata`.

CHANGELOG, under `### Fixed` in `[Unreleased]`: `- **bim**: a note date written with an explicit !!timestamp tag follows the same date-text rule as untagged text, and an invalid one no longer stops the note from loading`

## Requirements

### Must have
- `when: !!timestamp <text>` in front matter gives, for every text in `DATE_TEXT_CASES` of `tests/lib/zettel/infrastructure/test_markdown_parser.py`, the same result as the untagged text: an accepted text gives its listed UTC instant and offset, a rejected text stays the exact string.
- Python `ZettelFileParser.from_file` and Rust `parse_file` give equal values of the same type for the five tagged texts in the Solution section.
- `uv run mypy src/lib/ src/tools/` passes; no new lint suppression comment.

### Nice to have
- None.

## Implementation

### Module: markdown-helpers
- **Location**: `src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py`
- **Responsibility**: The timestamp-free YAML loader reads a tagged timestamp as text.
- **Exports**: `_construct_timestamp_text` (private)

### Module: markdown-parser-tests
- **Location**: `tests/lib/zettel/infrastructure/test_markdown_parser.py`
- **Responsibility**: Pin the tagged form against the shared cases.
- **Exports**: one new method on `TestDateTextRule`

### Module: parity-tests
- **Location**: `tests/lib/zettel/parity/test_rust_python_parity.py`
- **Responsibility**: Pin Python and Rust parity for tagged text.
- **Exports**: one new method on `TestDateTextParity`

New symbols: `_construct_timestamp_text`, `test_explicit_timestamp_tag_follows_the_date_text_rule`, `test_rust_python_tagged_timestamp_parity`

### Dependencies
- markdown-parser-tests: No dependencies (foundation)
- parity-tests: No dependencies (foundation)
- markdown-helpers: Depends on [markdown-parser-tests, parity-tests]

## Tasks

### Phase 0: Foundation
- [ ] Append this method to `TestDateTextRule` in `tests/lib/zettel/infrastructure/test_markdown_parser.py`, after `test_back_matter_values_keep_their_text`. Do not edit any existing test. - Acceptance: `uv run pytest tests/lib/zettel/infrastructure/test_markdown_parser.py -k explicit_timestamp_tag` fails on the unchanged helper (for example the `2026-02-30` case raises `ValueError`). Exact text:

```python
    @pytest.mark.parametrize(("text", "expected"), DATE_TEXT_CASES, ids=[text for text, _ in DATE_TEXT_CASES])
    def test_explicit_timestamp_tag_follows_the_date_text_rule(
        self, text: str, expected: tuple[datetime, timedelta] | None
    ) -> None:
        value = _front_matter(f"when: !!timestamp {text}")["when"]

        if expected is None:
            assert isinstance(value, str)
            assert value == text
            return
        instant, offset = expected
        assert _utc_instant(value) == instant
        assert value.utcoffset() == offset
```

- [ ] Append this method to `TestDateTextParity` in `tests/lib/zettel/parity/test_rust_python_parity.py`, after `test_rust_python_back_matter_keeps_text`. Do not edit any existing test. Rebuild and ad hoc codesign `_core` first; a skip is a failure. - Acceptance: `uv run pytest tests/lib/zettel/parity/test_rust_python_parity.py -k tagged_timestamp` fails on the unchanged helper with zero skips. Exact text:

```python
    @pytest.mark.parametrize(
        "text", ["2026-02-30", "2026-11-17T08:37:39", "2026-1-5", "2026-11-17", "2026-11-17T08:37:39+05:30"]
    )
    def test_rust_python_tagged_timestamp_parity(self, tmp_path: Path, utc_host_zone: None, text: str):
        set_naive_timezone(PRAGUE)
        note = tmp_path / "note.md"
        note.write_text(f"---\ntitle: x\nwhen: !!timestamp {text}\n---\n\n# x\n", encoding="utf-8")

        py = ZettelFileParser.from_file(note).metadata["when"]
        rust = parse_file(str(note))["metadata"]["when"]

        assert type(py) is type(rust), f"Python={py!r} vs Rust={rust!r}"
        assert _normalize_datetime(py) == _normalize_datetime(rust), f"Python={py!r} vs Rust={rust!r}"
```

### Phase 1: Core
- [ ] In `helpers.py` (Location above), directly after the `_ZettelSafeLoader.yaml_implicit_resolvers = {...}` assignment, add the function and the registration below. Add one sentence to the `_ZettelSafeLoader` docstring: an explicit `!!timestamp` tag yields its text, so the shared rule decides it too. Add the CHANGELOG line from the Solution section in the same commit. (depends on: Phase 0) - Acceptance: both Phase 0 commands pass, `uv run pytest tests/lib/zettel/infrastructure tests/lib/zettel/parity` passes with zero parity skips, and `uv run mypy src/lib/ src/tools/` passes. Exact text (mypy-checked 2026-11-30 with `--strict`; a `yaml.Node` parameter fails `construct_scalar`'s type):

```python
def _construct_timestamp_text(loader: yaml.SafeLoader, node: yaml.ScalarNode) -> str:
    """Read an explicit !!timestamp tag as its text, so the shared date-text rule decides it."""
    return loader.construct_scalar(node)


_ZettelSafeLoader.add_constructor("tag:yaml.org,2002:timestamp", _construct_timestamp_text)
```

## Success Criteria

- Both new tests pass; `git diff` of the two test files shows only added lines.
- Full gate at the end: `uv run pytest`, `uv run ruff check src/ tests/`, `uv run ruff format --check src/ tests/` and `uv run mypy src/lib/ src/tools/` pass, with skips reported.

## Risks

- **Ordering**: 00232 edits `localize_front_matter` in the same file; this PRD does not touch that function, so either order merges cleanly.
