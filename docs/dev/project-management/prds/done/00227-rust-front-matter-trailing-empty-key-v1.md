---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
design: skip
default_model: sonnet
model_tier_rationale: focused correction to the existing Rust YAML parser path with named Rust and Python parity tests
---

# Rust keeps front matter whose last line is an empty key

Source: follow-up of PRD 00165-bim-naive-timezone-v1 (`docs/dev/project-management/meta/assumptions.md` section 5, first bullet: Ivan's finding, Pat MEDIUM on the reverted fix). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Overview

### Problem Statement
The front-matter regex captures the block without its final newline:

src/rust/src/parser/front_matter.rs:9

serde_yml 0.0.13 then fails on a block whose last line is a bare key such as `empty:` (a null value), and `extract_metadata` returns no metadata:

src/rust/src/parser/front_matter.rs:26-29

So the Rust parser (the production read path whenever `_core` imports) loses the whole note's metadata, while PyYAML parses the same text. During PRD 00165 an always-appended `"\n"` fixed it but broke block-scalar parity: a literal or folded block on the last line gained a trailing newline in Rust and not in Python (Pat MEDIUM), so the change was reverted.

Canonical rule: match PyYAML for the terminal empty-key and block-scalar cases below. The existing parser accepts some of these inputs with different values, so correcting only failed parses is insufficient. Preserve already-correct values, including quoted strings ending in a colon and intentional block-scalar line breaks.

### Target Users
BIM users whose notes end their front matter with an empty field (for example a template that leaves `tags:` or `parent:` blank).

### Success Metrics
- `cargo test --manifest-path src/rust/Cargo.toml trailing_` passes.
- `test_rust_python_trailing_front_matter_parity` passes against the rebuilt extension for all its cases.

## Functional Decomposition

### Capability: Front-matter parsing

#### Feature: Preserve trailing front matter with Python parity
- **Description**: Correct the existing parser's end-of-input handling for a bare key and for literal or folded block scalars.
- **Inputs**: The preprocessed front-matter text.
- **Outputs**: The parsed mapping, or no metadata when both attempts fail (as today).
- **Behavior**: Recognize terminal mapping keys even when the first parse succeeds. For a terminal block scalar, distinguish an unterminated content line from a real line break. Keep serde_yml and retain the existing result for invalid YAML.

## Structural Decomposition

### Repository Structure

```
src/rust/src/parser/front_matter.rs              # terminal YAML correction, Rust tests
tests/lib/zettel/parity/test_rust_python_parity.py
tests/lib/zettel/parity/test_cache_zone.py
CHANGELOG.md
```

### Module: Rust front matter
- **Maps to capability**: Front-matter parsing
- **Location**: `src/rust/src/parser/front_matter.rs`
- **Responsibility**: Parse front matter with a targeted correction at end of input.
- **Exports**:
  - `extract_metadata` - unchanged signature
- New symbols: `trailing_bare_key_parses_as_null`, `trailing_nested_bare_key_parses_as_null`, `trailing_block_scalar_gains_no_newline`, `test_rust_python_trailing_front_matter_parity`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **Rust front matter**: terminal YAML correction and cache-version premise.

### Core Layer (Phase 1)
- **Parity test**: Depends on [Rust front matter].

### Integration Layer (Phase 2)
- **Changelog**: Depends on [Rust front matter].

## Implementation Phases

### Phase 0: Foundation
**Goal**: Rust parses a front matter that ends in an empty key.

**Tasks**:
- [ ] In `extract_metadata` in `src/rust/src/parser/front_matter.rs`, correct the terminal-key and block-scalar cases through the existing serde_yml parser path. Retain the invalid-YAML result. Verify the original failure before applying the fix. (no deps) - Acceptance: Rust tests pass: `trailing_bare_key_parses_as_null` (`---\nid: 1\nempty:\n---\n`: metadata present, `id` is 1, `empty` is `YamlValue::Null`); `trailing_nested_bare_key_parses_as_null` (`---\nid: 1\nparent:\n  child:\n---\n`: `parent` is a dict whose `child` is `YamlValue::Null`); `trailing_block_scalar_gains_no_newline` (`---\nid: 1\nnote: |\n  ends with:\n---\n` gives `note` == `"ends with:"`, and the same with `note: >`). Add regression coverage for a quoted terminal string ending in a colon and block scalars with intentional line breaks.
- [ ] Leave `CACHE_VERSION` in `src/rust/src/scanner.rs` unchanged: released format-5 caches that lost metadata are already rebuilt by the unreleased move to format 6. Premise: `git show origin/master:src/rust/src/scanner.rs` declares a lower `CACHE_VERSION` than this branch; if not, stop and report. (no deps) - Acceptance: `uv run pytest tests/lib/zettel/parity/test_cache_zone.py` still passes against the rebuilt extension.

**Exit Criteria**: `cargo test --manifest-path src/rust/Cargo.toml` passes.

### Phase 1: Core
**Goal**: Parity with PyYAML is pinned through the real extension.

**Tasks**:
- [ ] Add `test_rust_python_trailing_front_matter_parity` to `tests/lib/zettel/parity/test_rust_python_parity.py`, parametrized over front-matter bodies (each starts with `title: x\nid: 20200101000000\n`): `empty:` last; `parent:\n  child:` last; `note: |\n  ends with:` last; `note: >\n  folded line` last; `note: |\n  two\n  lines` last. For each, write the note, parse it with `ZettelFileParser.from_file` and with `parse_file`, and assert the Python and Rust values of the last key are equal (`None`, `{"child": None}`, or the block text with no trailing newline). (depends on: Phase 0) - Acceptance: `uv run pytest tests/lib/zettel/parity/test_rust_python_parity.py -k trailing_front_matter` passes with no skip, and the first two cases fail against the pre-fix extension.

**Exit Criteria**: Python and Rust return the same metadata for every case.

### Phase 2: Integration
**Goal**: Users learn about the fix.

**Tasks**:
- [ ] Add to `CHANGELOG.md` `[Unreleased]` `### Fixed`: `- **bim**: keep a note's front matter when its last line is an empty field such as `tags:`; the Rust parser dropped all of it` (no deps) - Acceptance: `rg -n "last line is an empty field" CHANGELOG.md` finds one line.

**Exit Criteria**: full gate: `uv run pytest`, `uv run mypy src/lib/ src/tools/`, ruff, and `cargo test --manifest-path src/rust/Cargo.toml` pass, with skips reported.

## Test Strategy

### Critical Scenarios
- **Happy path**: `empty:` as the last front-matter line -> Rust and Python both return the full metadata with `empty` = null.
- **Edge case**: a literal or folded block scalar on the last line -> the value has no trailing newline in either runtime (the guard Pat asked for).
- **Error case**: front matter that is invalid YAML for another reason -> Rust returns no metadata, as today.

Rebuild `_core` (maturin, then ad hoc `codesign`) before the parity tests; they skip without the extension, so a skip is a failure to report, not a pass.

## Risks

- **Additional parsing**: limit syntax inspection to candidate front matter. A colon in a quoted string or scalar body does not identify a mapping key.
- **Cache**: no follow-up of PRD 00165 bumps `CACHE_VERSION`: format 6 has not shipped and the branch ships only after every follow-up, so every user rebuilds cold once. A dev-build cache is dropped when `00235-bim-cache-records-tzdb-release-v1` changes the file body.

## Build finding and decision

The prescribed retry passes the top-level `empty:` case. The same Rust test run reports 2 passed and 2 failed (80 filtered out). Both failures also reproduce before the retry:

- serde_yml accepts the nested `child:` as the string `"child:"`, so an error-only retry cannot make it a mapping with a null value.
- serde_yml returns `"ends with:\n"` for the terminal literal block scalar. The acceptance test requires PyYAML's `"ends with:"`.

The cache premise holds. `origin/master` uses cache version 5 and this branch uses 6.

The user chose to keep the parity requirements and allow a targeted Rust correction. The existing serde_yml parser path remains in scope.
