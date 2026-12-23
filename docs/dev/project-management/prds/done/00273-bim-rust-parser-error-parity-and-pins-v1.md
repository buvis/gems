---
catchup: skip
design: skip
rework_cap: 2
eligibility: test -f docs/dev/project-management/prds/done/00265-bim-malformed-front-matter-note-rewritten-v1.md
default_model: opus
model_tier_rationale: equivalence obligation - the Rust parser must fail exactly where the Python parser fails, and the int/float label needs a probe against a shim whose behavior is not documented
---

# Rust parser: back matter errors like Python, correct kind names, pinned empty-value rule

Source: `docs/dev/project-management/reviews/00265-bim-malformed-front-matter-note-rewritten-v1-review-1.md` (rows R3, R4, R5, R10, R11, R15, R17)
Scope: worktree feature/bim-source-links

## Problem

PRD 00265 made the Rust front matter parser reject a block that is not a mapping, as the Python parser does. Its review left follow-ups.

1. `extract_reference` (`src/rust/src/parser/back_matter.rs`) returns `(None, content)` when the back matter YAML does not parse (`Err(_) => return (None, content.to_string())`). The Python `extract_reference` (`src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py`) raises `ValueError("Failed to parse reference: ...")` there. A note with broken back matter loads on the Rust path, with the raw back matter text left in the last section body and no reference, and a later write (`bim format`, `bim edit`) rewrites it that way. Review row, not yet reproduced here: the first task proves the divergence with a test and the whole item is skipped and reported if both parsers already agree.
2. `yaml_to_map` (`src/rust/src/parser/front_matter.rs`) labels every integer block "float": the arm `Value::Number(n) if n.is_f64()` matches integers in this serde_yml shim, so the `"int"` arm never runs. The message prefix is pinned, so no test fails. Python says "int".
3. No Rust test pins the empty-in-Python's-sense rule (`0`, `0.0`, `false`, `""`, `[]` give an empty map) or the kind names (`int`, `float`, `bool`, `tagged`, `str`, `list`). No parity row has `---\n0\n---` (Ok on both) or `---\ntrue\n---` (error on both).
4. The doc comment of `from_single_document` says a `---` line inside the block triggers the document count, but the front matter regex ends the block at the first `\n---`, so only a first line can be a `---` marker.
5. `CHANGELOG.md` says malformed notes were "rewritten by ... delete". `bim delete` removed such a note. It also implies full parser parity, which holds only for inputs both YAML engines reject.

Row R15 (notes with prose between two `---` lines now refuse to load) is accepted behavior: the Python parser already refused them, a parity test covers it, and the CHANGELOG records it. It needs no work here.

## Solution

Make Rust `extract_reference` return an error for unparseable back matter, mapped to `ValueError` like front matter. Fix the integer label. Add the missing Rust and parity tests. Correct the comment and the CHANGELOG wording.

## Requirements

### Must have

- A note whose back matter YAML does not parse fails to load on the Rust path with `ValueError` whose text starts `Failed to parse reference: `, as on the Python path. Both parsers are compared in one parity test.
- `yaml_to_map` says `int` for an integer block, `float` for a non-integer number, in the error text `Failed to parse metadata: expected a mapping, got <kind>`.
- Rust unit tests pin: each of `0`, `0.0`, `false`, `""`, `[]` gives an empty map and keeps the body; each kind name appears for `5`, `1.5`, `true`, `"text"`, `[1]`, and a tagged value (`!x 1`).
- Two parity rows: `---\n0\n---` loads on both; `---\ntrue\n---` raises `ValueError` on both with the same prefix.
- The `from_single_document` comment states what the code does.
- The CHANGELOG line separates the old rewrite and delete outcomes and limits the parity claim.

### Nice to have

- None.

## Implementation

### Module: back matter error

- **Location**: `src/rust/src/parser/back_matter.rs`, `src/rust/src/parser/mod.rs`, `src/rust/src/pybridge.rs`
- **Responsibility**: carry a back matter parse failure as an error.
- **Exports**: `extract_reference`, `ParseError`

New symbols: `ParseError::BackMatter`

Premise: `extract_reference` has `Err(_) => return (None, content.to_string())` in the `serde_yml::from_str` match, `parse_content` calls it at `let (reference, remaining) = back_matter::extract_reference(&remaining);`, and `pybridge.rs` maps `ParseError::FrontMatter(msg)` to `PyValueError`. Re-check with `rg -n "extract_reference|ParseError::" src/rust/src` before editing. If a fact no longer holds, stop and report.

Edits:

- `extract_reference` returns `Result<(Option<IndexMap<String, YamlValue>>, String), String>`. The unparseable arm becomes `Err(e) => return Err(format!("Failed to parse reference: {e}"))`. The other returns wrap in `Ok(...)`. The two existing unit tests in the file unwrap the result.
- `ParseError` gains `BackMatter(String)` with doc comment `"Failed to parse reference: <yaml error>"`. `Display` gets `ParseError::BackMatter(msg)` in the same or-pattern. `parse_content` uses `back_matter::extract_reference(&remaining).map_err(ParseError::BackMatter)?`.
- `pybridge.rs` maps `ParseError::BackMatter(msg)` to `pyo3::exceptions::PyValueError::new_err(msg)` beside the `FrontMatter` arm.
- Every other caller of `extract_reference` found by the premise check gets the same `?` treatment. A caller that cannot propagate is a stop-and-report.

### Module: kind names and pins

- **Location**: `src/rust/src/parser/front_matter.rs`, `src/rust/src/parser/malformed_tests.rs`, `tests/lib/zettel/parity/test_rust_python_parity.py`
- **Responsibility**: correct the label and pin the rules.
- **Exports**: none

New symbols: `falsy_values_give_an_empty_map`, `non_mapping_kinds_are_named`, `test_zero_front_matter_loads_on_both_parsers`, `test_true_front_matter_raises_on_both_parsers`, `test_broken_back_matter_raises_on_both_parsers`

- In `yaml_to_map` put an integer test before the float arm: `Value::Number(n) if n.is_i64() || n.is_u64() => "int"`, then `Value::Number(_) => "float"`. Premise: the first Rust test (kinds) is written first and fails on `5`; if `is_i64`/`is_u64` do not exist on the shim's number type (unverified library claim), pick the shim's own integer accessor that makes the test pass and keep the arm order integer-first.
- `malformed_tests.rs`: add `falsy_values_give_an_empty_map` (table over the five values, asserts an empty map and the body kept) and `non_mapping_kinds_are_named` (table over the six inputs, asserts `got int`, `got float`, `got bool`, `got str`, `got list`, `got tagged`).
- Parity file: add the three parity tests named above, built like the neighbouring malformed-front-matter parity tests in that file (they already run both parsers and compare outcome and message prefix). The empty-front-matter test at line 596 area gets real assertions as well (both parsers return empty metadata and keep the body text) - row R1 of the review.
- Replace the doc comment on `from_single_document` by: `/// Parse one YAML document; a stream of more than one is an error, because serde_yml would silently keep only the first. A block can start with a '---' line only on its first line (the block regex ends at the first "\n---"), and a '...' line can appear anywhere; the marker check covers both.`

### Module: changelog

- **Location**: `CHANGELOG.md`
- **Responsibility**: correct and extend the entry.
- **Exports**: none

Premise: the 00265 line mentions "rewritten by" and `delete` (`rg -n "rewritten by" CHANGELOG.md` finds one line). Replace its wording so it says `bim format` and `bim edit` rewrote such a note and `bim delete` removed it, and that the two parsers agree on inputs both YAML engines reject. Add under `### Fixed`: ``- **bim**: a note with unparseable back matter now fails to load on the Rust path as it does on the Python path``

### Dependencies

- back matter error: no dependencies (foundation)
- kind names and pins: depends on [back matter error]
- changelog: no dependencies

## Tasks

### Phase 0: Tests first

- [ ] Write `test_broken_back_matter_raises_on_both_parsers`, `falsy_values_give_an_empty_map`, `non_mapping_kinds_are_named` and the two other parity tests - `non_mapping_kinds_are_named` fails on `5` (label float) and `test_broken_back_matter_raises_on_both_parsers` fails on the Rust side on today's code. If the back matter test already passes, skip the "back matter error" module and report that the divergence did not reproduce.

### Phase 1: Core

- [ ] Rebuild `_core` with the workflow in project memory (maturin, extract the `.so`, `codesign -f -s -`), apply the "back matter error" edits and the integer-first arm (depends on: Phase 0) - `cargo test --locked --manifest-path src/rust/Cargo.toml` runs with cargo's home and target directories set to scratch paths (unverified library claim) and `~/.cargo/bin` on PATH, and the new Rust tests pass.
- [ ] Run the parity tests - `uv run pytest tests/lib/zettel/parity/test_rust_python_parity.py -k "zero_front_matter or true_front_matter or broken_back_matter or empty_front_matter"` passes.
- [ ] Apply the comment and CHANGELOG edits - `rg -c "bim delete. removed" CHANGELOG.md` prints 1.

## Success Criteria

- The Rust tests named above and the parity tests named above pass.
- `uv run ruff check tests/lib/zettel` and `uv run mypy src/lib/ src/tools/` exit 0.
- `uv run pytest -m "lib or bim"` passes (the full gate, run once at the end).
