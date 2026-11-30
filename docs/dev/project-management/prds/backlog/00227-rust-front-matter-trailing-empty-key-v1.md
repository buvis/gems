---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
design: skip
default_model: sonnet
model_tier_rationale: transcription - the one-line fix is given verbatim, and each acceptance criterion is a named Rust or parity test that fails loudly, including the block-scalar guard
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

Canonical rule (decided here): PyYAML's result. Parse the block as captured; only when that fails, parse it again with one `"\n"` appended. A block that parses today is untouched, so block-scalar values cannot change. A block that fails because its last line is a bare key ends in a null, not a block scalar, so the added newline changes no value.

### Target Users
BIM users whose notes end their front matter with an empty field (for example a template that leaves `tags:` or `parent:` blank).

### Success Metrics
- `cargo test --manifest-path src/rust/Cargo.toml trailing_` passes.
- `test_rust_python_trailing_front_matter_parity` passes against the rebuilt extension for all its cases.

## Functional Decomposition

### Capability: Front-matter parsing

#### Feature: Retry a failed parse with a final newline
- **Description**: Recover the serde_yml bare-key-at-end failure without touching blocks that already parse.
- **Inputs**: The preprocessed front-matter text.
- **Outputs**: The parsed mapping, or no metadata when both attempts fail (as today).
- **Behavior**: First `serde_yml::from_str(&preprocessed)`; on `Err`, `serde_yml::from_str(&format!("{preprocessed}\n"))`; on a second `Err`, return `(None, content.to_string())` as today.

## Structural Decomposition

### Repository Structure

```
src/rust/src/parser/front_matter.rs              # retry on failure, Rust tests
tests/lib/zettel/parity/test_rust_python_parity.py
tests/lib/zettel/parity/test_cache_zone.py
CHANGELOG.md
```

### Module: Rust front matter
- **Maps to capability**: Front-matter parsing
- **Location**: `src/rust/src/parser/front_matter.rs`
- **Responsibility**: Parse with one retry.
- **Exports**:
  - `extract_metadata` - unchanged signature
- New symbols: `trailing_bare_key_parses_as_null`, `trailing_nested_bare_key_parses_as_null`, `trailing_block_scalar_gains_no_newline`, `test_rust_python_trailing_front_matter_parity`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **Rust front matter**: retry and cache-version premise.

### Core Layer (Phase 1)
- **Parity test**: Depends on [Rust front matter].

### Integration Layer (Phase 2)
- **Changelog**: Depends on [Rust front matter].

## Implementation Phases

### Phase 0: Foundation
**Goal**: Rust parses a front matter that ends in an empty key.

**Tasks**:
- [ ] In `extract_metadata` in `src/rust/src/parser/front_matter.rs` replace the parse expression with
  `serde_yml::from_str(&preprocessed).or_else(|_| serde_yml::from_str(&format!("{preprocessed}\n")))`, keeping the existing `Err(_) => return (None, content.to_string())` arm. Write the tests first and watch the first two fail before the change. (no deps) - Acceptance: Rust tests pass: `trailing_bare_key_parses_as_null` (`---\nid: 1\nempty:\n---\n`: metadata present, `id` is 1, `empty` is `YamlValue::Null`); `trailing_nested_bare_key_parses_as_null` (`---\nid: 1\nparent:\n  child:\n---\n`: `parent` is a dict whose `child` is `YamlValue::Null`); `trailing_block_scalar_gains_no_newline` (`---\nid: 1\nnote: |\n  ends with:\n---\n` gives `note` == `"ends with:"`, and the same with `note: >`).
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
- **Error case**: front matter that is invalid YAML for another reason -> both attempts fail and Rust returns no metadata, as today.

Rebuild `_core` (maturin, then ad hoc `codesign`) before the parity tests; they skip without the extension, so a skip is a failure to report, not a pass.

## Risks

- **Retry cost**: a failing block is parsed twice. Accepted: failures are rare and the block is small.
- **A block that fails for another reason and parses only with the newline** could still end in a block scalar. The parity test cases fence the known shapes; any new divergence shows there first.
- **Cache**: no follow-up of PRD 00165 bumps `CACHE_VERSION`: format 6 has not shipped and the branch ships only after every follow-up, so every user rebuilds cold once. A dev-build cache is dropped when `00235-bim-cache-records-tzdb-release-v1` changes the file body.
