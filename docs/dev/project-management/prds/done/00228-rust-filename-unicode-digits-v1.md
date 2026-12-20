---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
design: skip
default_model: opus
model_tier_rationale: equivalence obligation - the Rust digit value must equal Python int(c) for every Unicode decimal digit, through an invented run-walk predicate
---

# Rust reads file-name dates written with any Unicode decimal digits

Source: follow-up of PRD 00165-bim-naive-timezone-v1 (`docs/dev/project-management/meta/assumptions.md` section 2 note; design doc "Known non-goal divergences"). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Overview

### Problem Statement
PRD 00165 (R7) made the Python parser read a file-name date prefix written with any Unicode decimal digits: `_get_date_from_file` maps each digit with `int(c)`, and tests pin fullwidth and Arabic-Indic stems. The Rust parser, which is the production read path whenever `_core` imports, still rejects them:

src/rust/src/parser/enrichment.rs:12-17

`date_from_filename` returns `None` for a non-ASCII match, so the note falls back to the file system date and gets a different date and default id than the Python fallback gives it. The Rust test `test_non_ascii_digit_stem_returns_none` pins the old behavior.

Canonical rule (decided here): Python's R7 behavior. It is the newer, reviewed decision, both runtimes already match the prefix with a Unicode `\d`, and both already strip such a prefix from the title, so only the Rust date read disagrees.

### Target Users
BIM users whose note file names start with a date typed through an input method that emits non-ASCII digits (for example fullwidth digits from a CJK keyboard).

### Success Metrics
- `cargo test --manifest-path src/rust/Cargo.toml unicode_digit` passes.
- `test_rust_filename_date_utc` passes for the new fullwidth, Arabic-Indic and double-struck cases against the rebuilt extension.

## Functional Decomposition

### Capability: File-name date

#### Feature: Normalize Unicode decimal digits
- **Description**: Rust maps every digit of the matched prefix to its value, as Python `int(c)` does.
- **Inputs**: A file stem whose first 14 or 12 characters are Unicode decimal digits (general category Nd).
- **Outputs**: The same UTC date as the ASCII stem with the same digit values; `None` when the date is not a valid calendar time.
- **Behavior**: Unicode encodes Nd digits in runs of ten, 0 to 9, and adjacent runs are whole runs. So the value of digit `c` is the count of Nd code points directly before `c`, modulo 10. Build the ASCII string from these values, then run the existing seconds clamp (60-99 read as 59) and format parsing on it.

## Structural Decomposition

### Repository Structure

```
src/rust/src/parser/enrichment.rs                # digit normalization
tests/lib/zettel/parity/test_rust_python_parity.py
tests/lib/zettel/parity/test_cache_zone.py
CHANGELOG.md
```

### Module: Rust file-name date
- **Maps to capability**: File-name date
- **Location**: `src/rust/src/parser/enrichment.rs`
- **Responsibility**: Normalize the matched digits before parsing.
- **Exports**:
  - `decimal_digit_value(c: char) -> Option<u32>` - private helper, the rule above
  - `DECIMAL_DIGIT_RE` - `LazyLock<Regex>` for `^\p{Nd}$`
- New symbols: `decimal_digit_value`, `DECIMAL_DIGIT_RE`, `test_unicode_digit_stems_read_like_ascii`, `test_invalid_unicode_digit_date_returns_none`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **Rust file-name date**: helper, normalization, cache-version premise.

### Core Layer (Phase 1)
- **Parity tests**: Depends on [Rust file-name date].

### Integration Layer (Phase 2)
- **Changelog**: Depends on [Rust file-name date].

## Implementation Phases

### Phase 0: Foundation
**Goal**: Rust reads Unicode-digit stems like Python.

**Tasks**:
- [ ] In `src/rust/src/parser/enrichment.rs` add `DECIMAL_DIGIT_RE` and this helper:
  ```rust
  fn decimal_digit_value(c: char) -> Option<u32> {
      let is_nd = |x: char| DECIMAL_DIGIT_RE.is_match(x.encode_utf8(&mut [0u8; 4]));
      if !is_nd(c) {
          return None;
      }
      let mut run = 0u32;
      let mut cp = c as u32;
      while let Some(prev) = cp.checked_sub(1).and_then(char::from_u32) {
          if !is_nd(prev) {
              break;
          }
          run += 1;
          cp -= 1;
      }
      Some(run % 10)
  }
  ```
  In `date_from_filename` replace the `if !matched.is_ascii() { return None; }` block with
  `let digits: String = matched.chars().map(|c| decimal_digit_value(c).and_then(|d| char::from_digit(d, 10))).collect::<Option<String>>()?;`
  and use `digits` (not `matched`) for the clamp and the format loop. (no deps) - Acceptance: `test_unicode_digit_stems_read_like_ascii` passes for: all-fullwidth `20240115143022` -> `20240115143022`; `202401151430` + Arabic-Indic `22` (U+0662 twice) -> second 22; `2024011514306` + fullwidth `0` -> second 59; `202401151430` + double-struck `22` (U+1D7DA twice) -> second 22; all-fullwidth 12-digit `202401151430` -> `20240115143000`. `test_invalid_unicode_digit_date_returns_none` passes for fullwidth `20241315143022` and `20240230143022`.
- [ ] Remove the old test. Premise: `test_non_ascii_digit_stem_returns_none` exists in `enrichment.rs` and asserts `is_none()` for fullwidth stems; if absent, skip and report. Delete it; the two tests above replace it. (depends on: task 1) - Acceptance: `rg -c "test_non_ascii_digit_stem_returns_none" src/rust/src/parser/enrichment.rs` finds nothing, and `cargo test --manifest-path src/rust/Cargo.toml unicode_digit` passes.
- [ ] Leave `CACHE_VERSION` in `src/rust/src/scanner.rs` unchanged. Premise: `git show origin/master:src/rust/src/scanner.rs` declares a lower `CACHE_VERSION` than this branch (format 6 is unreleased, so no user holds a cache this branch wrote); if not, stop and report. (no deps) - Acceptance: `uv run pytest tests/lib/zettel/parity/test_cache_zone.py` still passes against the rebuilt extension.

**Exit Criteria**: `cargo test --manifest-path src/rust/Cargo.toml` passes.

### Phase 1: Core
**Goal**: Parity is pinned through the real extension.

**Tasks**:
- [ ] In `tests/lib/zettel/parity/test_rust_python_parity.py` add three cases to the `test_rust_filename_date_utc` parametrize list: fullwidth `20240115143022 Note.md` -> `2024-01-15 14:30:22Z`, `202401151430` + Arabic-Indic `22` + ` Note.md` -> `14:30:22Z`, `202401151430` + double-struck `22` + ` Note.md` -> `14:30:22Z`. Write the digits with `chr()` or `str.translate`, not literal characters. (depends on: Phase 0) - Acceptance: `uv run pytest tests/lib/zettel/parity/test_rust_python_parity.py -k filename_date_utc` passes with no skip.

**Exit Criteria**: Python and Rust give the same date and id for each case.

### Phase 2: Integration
**Goal**: Users learn about the change.

**Tasks**:
- [ ] Add to `CHANGELOG.md` `[Unreleased]` `### Fixed`: `- **bim**: read the date from a file name written with non-ASCII digits (for example fullwidth) in the Rust parser too, as the Python parser already does` (no deps) - Acceptance: `rg -n "non-ASCII digits" CHANGELOG.md` finds one line.

**Exit Criteria**: full gate: `uv run pytest`, `uv run mypy src/lib/ src/tools/`, ruff, and `cargo test --manifest-path src/rust/Cargo.toml` pass, with skips reported.

## Test Strategy

### Critical Scenarios
- **Happy path**: all-fullwidth `20240115143022 Note.md` -> both runtimes give `2024-01-15T14:30:22Z` and id `20240115143022`.
- **Edge case**: double-struck digits sit in a block of five adjacent runs of ten; the modulo rule must still give 2 for U+1D7DA.
- **Error case**: fullwidth month 13 -> `None` in Rust, file-system fallback in both.

Rebuild `_core` (maturin, then ad hoc `codesign`) before the parity tests; they skip without the extension, so a skip is a failure to report, not a pass.

## Risks

- **Unicode version skew**: the Rust `regex` crate and Python `unicodedata` may know different Nd sets for very new scripts. Accepted: such digits do not occur in note names, and the cases above use long-stable scripts.
- **Cache**: no follow-up of PRD 00165 bumps `CACHE_VERSION`: format 6 has not shipped and the branch ships only after every follow-up, so every user rebuilds cold once. A dev-build cache is dropped when `00235-bim-cache-records-tzdb-release-v1` changes the file body.
