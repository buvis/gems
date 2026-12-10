---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
design: run
default_model: opus
model_tier_rationale: equivalence obligation - two runtimes must give identical values for every date text, and the shared shape rule is a new predicate
---

# Zettel parsers read date text by one strict rule in Rust and Python

Source: follow-up of PRD 00165-bim-naive-timezone-v1 (review 1 finding R1, closed for unpadded naive dates by commit a91ac00e; `docs/dev/project-management/meta/assumptions.md` sections 6 and 7; design doc "Known non-goal divergences"). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Overview

### Problem Statement
Commit a91ac00e made Rust front matter read a naive date only in a fixed, zero-padded shape (19 chars `dddd-dd-dd dd:dd:dd`, or `dddd-dd-dd` plus an optional single `T`), the same three forms PRD 00165 lists. Unpadded `2026-1-5` now stays a string in both runtimes. Other front-matter text still splits the runtimes (measured 2026-11-29 on HEAD a199c9fc, zone Prague, host zone UTC):

- PyYAML's timestamp resolver still types unquoted text in Python. `2026-1-5 08:37:39`, `2026-11-17 8:37:39`, `2026-11-17T08:37:39`, `2026-11-17  08:37:39` (two spaces) and `2026-11-17 08:37:39.750` are dates in Python and strings in Rust.
- Quoting changes the Python result: `"2026-11-17T08:37:39+05:30"` is a string in Python and a date in Rust.
- Rust aware forms are still lenient: chrono's `%z` chain reads `2026-1-5 8:7:9 +05:30` as a date, and reads second `60` as a leap second.
- Bad unquoted text crashes the Python parse: `when: 2026-02-30` and `when: 2026-11-17T24:00:00Z` raise a raw `ValueError` out of PyYAML, so the whole note fails to load. In Rust, `0000-01-01` (quoted or not) raises `ValueError` in the bridge (year 0 has no Python datetime).
- Back matter: `- seen:: 2026-11-17 08:37:39` is a string in Python but a UTC datetime in Rust; `- day:: 2026-11-17` is a `date` in Python and a UTC datetime in Rust. A save of a note read through Rust rewrites `seen::` as `2026-11-17 08:37:39+00:00` (`format_reference` writes `str(value)`), an instant one hour off for a Prague user.

Owner confirmed on 2026-11-29 that Python is narrowed to the Rust rule. The rejected options were widening Rust to PyYAML's grammar, accepting the divergence, and adding the naive `T` form. This also closes 00165 review 2 (R1).

Canonical rule (decided here): the strict shapes from a91ac00e are the shared rule, extended to aware text with the same strictness. Rust production (the read path whenever `_core` imports) is the reference: every padded form it reads today stays a date, so production reads change only for malformed text. serde_yml has no timestamp type, so Rust sees every scalar as text; Python does the same by dropping PyYAML's timestamp resolver, so quoting never changes the result. A naive `T` with a time (`2026-11-17T08:37:39`) stays a string in both: it is not one of the three naive forms PRD 00165 supports, and Rust production has always kept it a string. Back matter is a reference list, not dates: both runtimes keep its values as text, so a save writes them back unchanged.

### Target Users
BIM users whose notes hold hand-written dates or back-matter values, read through Rust or the Python fallback.

### Success Metrics
- `test_rust_python_naive_id_parity` passes with the new cases below and no xfail marker.
- `test_rust_python_date_text_parity` and `test_rust_python_back_matter_keeps_text` pass against the rebuilt extension.
- `cargo test --manifest-path src/rust/Cargo.toml date_text` passes.

## Functional Decomposition

### Capability: Date text rule

#### Feature: Recognize date text in front matter
- **Description**: One shape rule, identical in both runtimes, decides whether a front-matter string is a date.
- **Inputs**: A front-matter scalar string, at any nesting depth, quoted or not.
- **Outputs**: An aware datetime with whole seconds, or the unchanged string.
- **Behavior**: The text must fully match (ASCII digits only) this pattern, where `H` is `(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]` and `O` is `(?:[01][0-9]|2[0-3])`:
  `[0-9]{4}-[0-9]{2}-[0-9]{2}(?:T|[Tt ]H(?:\.[0-9]+)?(?:[Zz]|[+-]O:[0-5][0-9])| H(?: ?[+-]O:?[0-5][0-9])?)?`
  The pattern accepts five shapes: naive `dddd-dd-dd`, `dddd-dd-ddT` and `dddd-dd-dd dd:dd:dd` (resolved in the active naive zone, as today), RFC 3339 `dddd-dd-dd[Tt ]dd:dd:dd[.f](Z|z|+hh:mm)`, and `dddd-dd-dd dd:dd:dd[ ](+hh:mm|+hhmm)`. The date must exist in the calendar and the instant in UTC must fall in years 1 to 9999, else the string stays. A fraction is dropped. Every other text stays a string: unpadded fields, a naive `T` with a time, a fraction without an offset, several spaces, a tab, a zone name, second `60`, offset `+24:00`.

#### Feature: Keep back-matter text
- **Description**: Back-matter values are never turned into dates.
- **Inputs**: Back-matter list items after the existing dataview-key and quoting preprocessors.
- **Outputs**: Strings, ints, floats, bools and nulls as YAML types them without timestamps.
- **Behavior**: Rust keeps every back-matter string (the `None` zone branch). Python loads back matter with the same timestamp-free loader, so `- day:: 2026-11-17` stays `"2026-11-17"`.

## Structural Decomposition

### Repository Structure

```
src/rust/src/types.rs                  # date text rule, front/back conversion
src/rust/src/parser/mod.rs             # back-matter test rewrite
src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py
tests/lib/zettel/infrastructure/test_markdown_parser.py
tests/lib/zettel/parity/test_rust_python_parity.py
tests/lib/zettel/parity/test_cache_zone.py
docs/source/tools/bim.rst
CHANGELOG.md
```

### Module: Rust date text
- **Maps to capability**: Date text rule
- **Location**: `src/rust/src/types.rs`, `src/rust/src/parser/mod.rs`
- **Responsibility**: Gate the chrono chain in `string_to_yaml_value` with one anchored regex; the `None` zone (back matter) keeps strings.
- **Exports**:
  - `DATE_TEXT_RE` - the pattern above as a `LazyLock<Regex>` anchored with `^...$`
- New symbols: `DATE_TEXT_RE`, `date_text_tests`, `date_text_keeps_padded_forms`, `date_text_rejects_malformed_text`, `date_text_drops_fraction`, `back_matter_values_keep_their_text`

### Module: Python date text
- **Maps to capability**: Date text rule
- **Location**: `src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py`
- **Responsibility**: Timestamp-free loader for front and back matter; the same rule in `localize_front_matter`.
- **Exports**:
  - `parse_date_text(text: str) -> datetime | None` - the rule above
  - `DATE_TEXT_REGEX` - the pattern compiled for `fullmatch`
- New symbols: `parse_date_text`, `DATE_TEXT_REGEX`, `test_date_text_forms_match_rust`, `test_back_matter_values_keep_their_text`, `test_rust_python_date_text_parity`, `test_rust_python_back_matter_keeps_text`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **Rust date text**: regex gate, back-matter text, cache-version premise.

### Core Layer (Phase 1)
- **Python date text**: Depends on [Rust date text] only for the shared pattern text; it can be built in parallel.

### Integration Layer (Phase 2)
- **Parity tests and docs**: Depends on [Rust date text, Python date text].

## Implementation Phases

### Phase 0: Foundation
**Goal**: Rust reads front-matter date text by the strict rule and keeps back matter as text.

**Tasks**:
- [ ] In `src/rust/src/types.rs` add `DATE_TEXT_RE` and rewrite `string_to_yaml_value`: `tz` is `None` -> `YamlValue::String(s)`; text that does not match `DATE_TEXT_RE` -> `YamlValue::String(s)`; else run the existing chain (rfc3339, the two `%z` forms, naive datetime, date, single trailing `T`) set its nanoseconds to 0, and keep the result only when its UTC year is 1 to 9999, else `YamlValue::String(s)`. Remove `has_shape` and the back-matter `trim_end_matches('T')` branch (both orphaned). (no deps) - Acceptance: Rust tests in module `date_text_tests` pass: `date_text_keeps_padded_forms` (Prague: `2026-12-01` -> `2026-11-30T23:00:00Z`, `2026-12-01T` the same, `2026-11-17 08:37:39` -> `07:37:39Z`, `2026-11-17T08:37:39+05:30`, `2026-11-17t08:37:39z`, `2026-11-17 08:37:39+05:30`, `2026-11-17 08:37:39 +0530` keep their offsets), `date_text_drops_fraction` (`2026-11-17T08:37:39.750+01:00` gives `07:37:39Z` with nanosecond 0), `date_text_rejects_malformed_text` (`2026-1-5`, `2026-1-5 08:37:39`, `2026-11-17 8:37:39`, `2026-1-5 8:7:9 +05:30`, `2026-11-17T08:37:39`, `2026-11-17 08:37:39.750`, `2026-11-17  08:37:39`, `2026-12-01TT`, `2026-02-30`, `0000-01-01`, `2026-11-17T08:37:60Z`, `2026-11-17T24:00:00Z`, `2026-11-17T08:37:39+24:00`, `2026-11-17T08:37:39+0530`, `2026-11-17 08:37:39 CET`, `x2026-12-01` all stay `YamlValue::String`).
- [ ] Rewrite the back-matter test in `src/rust/src/parser/mod.rs`. Premise: `back_matter_naive_dates_stay_utc_while_front_matter_is_localized` exists there; if absent, skip and report. Rename it `back_matter_values_keep_their_text`; keep the front-matter assertions; assert `reference["seen"]` is `YamlValue::String("2026-11-17 08:37:39")` and an added `- day:: 2026-11-17` is `YamlValue::String("2026-11-17")`. (depends on: task 1) - Acceptance: `cargo test --manifest-path src/rust/Cargo.toml back_matter_values_keep_their_text` passes.
- [ ] Leave `CACHE_VERSION` in `src/rust/src/scanner.rs` unchanged. Premise: `git show origin/master:src/rust/src/scanner.rs` declares a lower `CACHE_VERSION` than this branch (format 6 is unreleased, so no user holds a cache this branch wrote); if not, stop and report. (no deps) - Acceptance: `uv run pytest tests/lib/zettel/parity/test_cache_zone.py` still passes against the rebuilt extension.

**Exit Criteria**: `cargo test --manifest-path src/rust/Cargo.toml` passes.

### Phase 1: Core
**Goal**: Python reads the same rule and keeps back-matter text.

**Tasks**:
- [ ] In `helpers.py` drop `tag:yaml.org,2002:timestamp` from the `_ZettelSafeLoader.yaml_implicit_resolvers` comprehension (add `if tag != "tag:yaml.org,2002:timestamp"`) and update the class docstring. Add `DATE_TEXT_REGEX` (the pattern above) and `parse_date_text`: no `fullmatch` -> `None`; take year, month, day from `text[0:10]`; a text of length 10 or 11 is naive midnight; else hour, minute, second from `text[11:19]`, then strip one `\.[0-9]+` and one space from the rest; an empty rest is naive, `Z`/`z` is UTC, else the sign, `rest[1:3]` hours and `rest[-2:]` minutes give a fixed offset. Naive values go through `localize`. Return `None` when the `datetime` constructor raises `ValueError` or `astimezone(timezone.utc)` raises OverflowError. Replace `NAIVE_DATETIME_REGEX` and `NAIVE_DATE_REGEX` (now orphaned); the string branch of `localize_front_matter` returns `parse_date_text(value)` when it is not `None`, else the string. Keep the `datetime` and `date` branches (explicit `!!timestamp` tags still produce them). (depends on: Phase 0 task 1 for the pattern text) - Acceptance: new `test_date_text_forms_match_rust` in `tests/lib/zettel/infrastructure/test_markdown_parser.py`, parametrized over the same accept and reject inputs as the Rust tests, each both quoted and unquoted, passes; new `test_back_matter_values_keep_their_text` (`- seen:: 2026-11-17 08:37:39` and `- day:: 2026-11-17` both stay strings, and `format_reference` writes both lines back unchanged) passes.
- [ ] Extend `test_non_matching_front_matter_values_stay_unchanged`. Premise: its input already holds `unpadded: 2026-1-5` and `iso-string: '2026-11-17T08:37:39'` (check with `rg -c`); if either is absent, skip and report. Add `iso-t: 2026-11-17T08:37:39` and `bad-day: 2026-02-30` (unquoted) with expected strings. (depends on: previous task) - Acceptance: `uv run pytest tests/lib/zettel/infrastructure/test_markdown_parser.py` passes.

**Exit Criteria**: `uv run pytest tests/lib/zettel/infrastructure` passes.

### Phase 2: Integration
**Goal**: Parity is pinned end to end and documented.

**Tasks**:
- [ ] In `tests/lib/zettel/parity/test_rust_python_parity.py` add to `NAIVE_ID_CASES`: `quoted-aware` (`date: "2026-11-17T08:37:39+05:30"`, Prague, `20261117030739`), `space-offset-no-colon` (`date: 2026-11-17 08:37:39 +0530`, Prague, `20261117030739`), and string cases with a stored id (expected `None`, compared by type and value like `unpadded-string`): `unquoted-unpadded-datetime` (`date: 2026-1-5 08:37:39`), `iso-t-naive` (`date: 2026-11-17T08:37:39`), `fraction-naive` (`date: 2026-11-17 08:37:39.750`). Premise: the case `unpadded-string` exists without an xfail mark (a91ac00e); if not, skip and report. (depends on: Phase 0, Phase 1) - Acceptance: `uv run pytest tests/lib/zettel/parity/test_rust_python_parity.py -k naive_id_parity` passes with zero xfail.
- [ ] Add `test_rust_python_date_text_parity` (front-matter key `when`, every accept and reject input of the Rust tests: Python `ZettelFileParser.from_file` and Rust `parse_file` give equal values after `_normalize_datetime`, and the same type) and `test_rust_python_back_matter_keeps_text` (the two back-matter lines plus `- count:: 7`: Python and Rust `reference` dicts are equal). (depends on: Phase 0, Phase 1) - Acceptance: `uv run pytest tests/lib/zettel/parity/test_rust_python_parity.py -k "date_text_parity or back_matter_keeps_text"` passes.
- [ ] Docs: in `docs/source/tools/bim.rst` section "Dates and ids", add one paragraph: a date is written zero-padded as `YYYY-MM-DD`, `YYYY-MM-DDT`, `YYYY-MM-DD HH:MM:SS`, or with `T` or a space and a `Z` or `+HH:MM` offset; other text stays text, quoted or not; back-matter values are never read as dates and are saved as written. Add to `CHANGELOG.md` `[Unreleased]` `### Fixed`: `- **bim**: read note dates by the same strict rule in the Rust and Python parsers, and save back-matter values such as `seen::` exactly as written`. (no deps) - Acceptance: `rg -n "back-matter values" docs/source/tools/bim.rst` and `rg -n "same strict rule in the Rust and Python" CHANGELOG.md` each find one line.

**Exit Criteria**: full gate: `uv run pytest`, `uv run mypy src/lib/ src/tools/`, ruff, and `cargo test --manifest-path src/rust/Cargo.toml` pass, with skips reported.

## Test Strategy

### Critical Scenarios
- **Happy path**: `date: "2026-11-17T08:37:39+05:30"` -> both runtimes give `03:07:39Z` and id `20261117030739`.
- **Edge case**: `date: 2026-11-17T08:37:39.750+01:00` -> fraction dropped in both; `date: 2026-11-17 08:37:39 +0530` -> a date in both.
- **Error case**: `when: 2026-02-30` unquoted -> a string in both and the note loads in Python; `when: 0000-01-01` -> a string in both and the note loads in Rust; back matter `- seen:: 2026-11-17 08:37:39` -> the same string in both and written back unchanged.

Rebuild `_core` (maturin, then ad hoc `codesign`) before running the parity tests; they skip without the extension, so a skip is a failure to report, not a pass.

## Risks

- **Python fallback narrowing**: unquoted naive `T` datetimes, unpadded datetimes, fractions without an offset and odd spacing stop being dates in Python. Rust production already keeps them as strings, so production reads do not change.
- **Production narrowing**: Rust stops reading unpadded aware text, second `60`, and year 0 as dates. None of these is written by bim (the formatter writes zero-padded `isoformat()` text).
- **Back-matter queries**: a `bim query` filter on a back-matter value now compares text, not a datetime. Zero-padded ISO text sorts in time order, so ordering holds.
- **String `date` with no id**: a front-matter `date` that stays a string still makes the Python `set_default_id` raise `Invalid date format`, while Rust leaves the id unset. PRD draft `00230-zettel-string-date-leaves-id-unset-v1` fixes it and runs after this PRD; the string cases here keep a stored id.
- **Cache staleness**: no follow-up of PRD 00165 bumps `CACHE_VERSION`: format 6 has not shipped and the branch ships only after every follow-up, so every user rebuilds cold once. A cache file built by a dev build of this branch is dropped when `00235-bim-cache-records-tzdb-release-v1` changes the file body.
- **Ordering**: run before `00232-zettel-date-only-origin-v1` (both edit the date-only branch of `string_to_yaml_value` and `localize_front_matter`).
