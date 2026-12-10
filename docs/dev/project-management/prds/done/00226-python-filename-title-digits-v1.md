---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
design: skip
default_model: sonnet
model_tier_rationale: transcription - one regex literal is given verbatim, the expected titles are measured, and named unit and parity tests fail loudly on a wrong fix
---

# Python keeps digits inside a file-name title, like Rust

Source: follow-up of PRD 00165-bim-naive-timezone-v1 (found while drafting the 00165 parity follow-ups, 2026-11-29; reported to the coordinator). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Overview

### Problem Statement
The Python file-name pattern has an alternation precedence bug:

src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/zettel_file_parser.py:22

`^\d{14}|\d{12}` means "14 digits at the start" OR "12 digits anywhere". `_get_date_from_file` uses `.match`, which anchors both branches, so dates are not affected. But `_get_title_from_filename` uses `.sub`, which removes every run of 12 digits anywhere in the stem:

src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/zettel_file_parser.py:91

The Rust parser (the production read path whenever `_core` imports) uses `^(\d{14}|\d{12})` and strips only a leading date:

src/rust/src/parser/enrichment.rs:7

So a note without a front-matter title gets a different title in the Python fallback.

Measured on 2026-11-29 with the real `_get_title_from_filename` from the worktree `.venv`:

| Stem | Python today | Rust (canonical) |
|------|--------------|------------------|
| `my-note-202401151430` | `My note` | `My note 202401151430` |
| `note-202401151430-and-202401151431-x` | `Note  and  x` | `Note 202401151430 and 202401151431 x` |
| "x20240115143022" | "X22" | "X20240115143022" |
| `abc-12345678901234` | `Abc 34` | `Abc 12345678901234` |
| `20240115143022-my-note` | `My note` | `My note` |
| `2024011514302-note` | `2 note` | `2 note` |

Canonical rule (decided here): Rust's. Only a date prefix at the start of the stem is a date. Digits later in the name belong to the title.

### Target Users
BIM users whose note file names contain 12 or more digits after the start (version numbers, ticket ids, dates written later in the name), read through the Python fallback.

### Success Metrics
- `test_title_keeps_digits_after_the_start` passes and fails against the old pattern.
- `test_rust_python_title_from_filename_parity` passes against the built extension.

## Functional Decomposition

### Capability: File-name title

#### Feature: Strip only a leading date prefix
- **Description**: The title drops only the 14- or 12-digit run at the start of the stem.
- **Inputs**: A file stem.
- **Outputs**: The title from the "Rust (canonical)" column above, or `None` when nothing is left.
- **Behavior**: Group the alternation so both branches anchor at the start. Date parsing stays the same, because `.match` already anchored both branches.

## Structural Decomposition

### Repository Structure

```
src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/zettel_file_parser.py   # pattern fix
tests/lib/zettel/infrastructure/test_zettel_file_parser.py                                    # unit test
tests/lib/zettel/parity/test_rust_python_parity.py                                            # parity test
CHANGELOG.md
```

### Module: Python file-name parser
- **Maps to capability**: File-name title
- **Location**: `src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/zettel_file_parser.py`
- **Responsibility**: Anchor the date-prefix pattern.
- **Exports**:
  - `DATETIME_PATTERN` - becomes `re.compile(r"^(?:\d{14}|\d{12})")`
- New symbols: `test_title_keeps_digits_after_the_start`, `test_rust_python_title_from_filename_parity`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **Python file-name parser**: the anchored pattern.

### Core Layer (Phase 1)
- **Parity test**: Depends on [Python file-name parser].

### Integration Layer (Phase 2)
- **Changelog**: Depends on [Python file-name parser].

## Implementation Phases

### Phase 0: Foundation
**Goal**: Python strips only a leading date prefix.

**Tasks**:
- [ ] Add `test_title_keeps_digits_after_the_start` to `tests/lib/zettel/infrastructure/test_zettel_file_parser.py`. Parametrize it over the six stems in the table and assert that `_get_title_from_filename` returns the "Rust (canonical)" value. Run it and watch the first four cases fail. Premise: line 22 of `zettel_file_parser.py` still reads `DATETIME_PATTERN = re.compile(r"^\d{14}|\d{12}")`. If it does not, skip the fix and report. When the premise holds, replace that line with `DATETIME_PATTERN = re.compile(r"^(?:\d{14}|\d{12})")`. (no deps) - Acceptance: `uv run pytest tests/lib/zettel/infrastructure/test_zettel_file_parser.py` passes, including the existing Unicode-digit and suffix date tests.

**Exit Criteria**: The new test passes and no existing date test changes.

### Phase 1: Core
**Goal**: Parity is pinned through the real extension.

**Tasks**:
- [ ] Add `test_rust_python_title_from_filename_parity` to `tests/lib/zettel/parity/test_rust_python_parity.py`. Parametrize it over the six stems. For each stem, write `<stem>.md` with body `---\ndate: 2026-11-17 08:37:39\n---\n\nbody\n` (no title, no heading). Assert that `ZettelFileParser.from_file(note).metadata["title"]` equals `parse_file(str(note))["metadata"]["title"]` and equals the canonical value. (depends on: Phase 0) - Acceptance: `uv run pytest tests/lib/zettel/parity/test_rust_python_parity.py -k title_from_filename` passes with no skip.

**Exit Criteria**: Python and Rust give the same title for every stem.

### Phase 2: Integration
**Goal**: Users learn about the fix.

**Tasks**:
- [ ] Add this line to `CHANGELOG.md` under `[Unreleased]` `### Fixed`: `- **bim**: keep digits that appear later in a note's file name in the title derived from it (only a leading date is removed)` (no deps) - Acceptance: `rg -n "only a leading date is removed" CHANGELOG.md` finds one line.

**Exit Criteria**: The full gate passes: `uv run pytest`, `uv run mypy src/lib/ src/tools/`, and ruff. Report any skips.

## Test Strategy

### Critical Scenarios
- **Happy path**: `20240115143022-my-note` gives `My note` in both runtimes (no change).
- **Edge case**: `my-note-202401151430` gives `My note 202401151430`. Today Python removes the digits.
- **Error case**: "x20240115143022" gives "X20240115143022", not "X22". The date is not read (no change).

The parity test needs the built `_core`. Without it the test skips, and the implementer must report that skip as a failure, not count it as a pass.

## Risks

- **Overlap with `00228-rust-filename-unicode-digits-v1`**: that PRD changes only `src/rust/src/parser/enrichment.rs` (date digits) and the `test_rust_filename_date_utc` parameters. It does not touch `zettel_file_parser.py` or the title path. Both PRDs add tests to `tests/lib/zettel/parity/test_rust_python_parity.py` in different functions, so they can run in either order. I did not merge them: they fix different files with different fixes.
- **Visible title change**: a note read through the Python fallback, with no front-matter title and digits later in its name, gets a longer title. Rust, the production path, already shows that title. No cache bump is needed, because only Python changes.
