---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
design: run
default_model: opus
model_tier_rationale: cross-cutting shape change - a new value type crosses the Rust parser, the cache format, the PyO3 bridge, the Python parser and the formatter, and both runtimes must agree on it
---

# Zettel saves a date-only value as a date and every other date with its offset

Source: follow-up of PRD 00165-bim-naive-timezone-v1 (review 1 finding R2, deferred as requirements-ambiguity, `docs/dev/project-management/reviews/00165-bim-naive-timezone-v1-review-1.md`). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

Owns deferred ledger keys (batch 202611290950): 5c067bd0b3d9, 4452cb116249, c0ecde585d5d.

## Overview

### Problem Statement
PRD 00165 says a saved date has "an explicit offset that reloads to the same instant". Commit d61610f4 added a rule to the formatter so that date-only fields such as `due: 2026-12-01` or the book template's `last-read: 9999-12-31` stay date-only after a save. The rule (now in `_datetime_text`) looks only at the value: any datetime whose time in the configured zone is exactly 00:00:00 is written as a bare date. The parser turns date-only text into an aware datetime at local midnight, so by save time the formatter cannot tell where a midnight value came from. The rule therefore also hits:

- an aware value with an explicit offset, such as `start: 2026-12-01T00:00:00+01:00` with zone Prague: it is saved as `start: 2026-12-01`, so a later change of `id_naive_timezone` moves its instant;
- a naive value with a time, such as `2026-12-01 00:00:00`: its text changes form;
- an in-memory naive or aware datetime at local midnight (pinned today by `test_nested_local_midnight_is_written_date_only`).

Production reads go through Rust (`find_by_location` calls `_core.parse_file`), and the bridge hands every datetime to Python in UTC, so an origin mark must cross the bridge.

Owner confirmed this decision on 2026-11-29 over always writing an offset, accepting the current rule, and splitting top-level from nested values. It also covers the nested values that 00165 review 2 (R2) found.

Decision: only a value that was date-only text in the note stays date-only on save. The parser marks it with a new `datetime` subclass, `CalendarDate`, set to local midnight in the active zone. Every other datetime, at midnight or not, is written with an explicit offset. Because `CalendarDate` is a `datetime`, sorting, filters, `set_default_id`, query display and serve output keep working unchanged.

Rejected: keeping date-only values as `datetime.date`. `_make_comparator` compares field values with `<`, and `datetime < date` raises `TypeError`, so `bim query --sort date` would crash on a vault that mixes date-only and datetime values (measured on Python 3.15). Rejected: documenting the rule and changing the PRD wording; it keeps the moving-instant defect for aware values.

### Target Users
BIM users who write aware times at midnight, or who change `id_naive_timezone` later.

### Success Metrics
- `test_only_date_only_text_is_saved_as_a_date` and `test_aware_midnight_keeps_its_offset_through_rust_read_and_save` pass.
- `cargo test --manifest-path src/rust/Cargo.toml calendar_date` passes.
- `test_rust_python_naive_id_parity` still passes, with no xfail.

## Functional Decomposition

### Capability: Date-only origin

#### Feature: Mark date-only text on read
- **Description**: Both parsers return a `CalendarDate` for front-matter text that is date-only.
- **Inputs**: A front-matter value `YYYY-MM-DD` or `YYYY-MM-DDT` (quoted or not, any nesting depth), or a YAML `date` object in the Python parser.
- **Outputs**: A `CalendarDate`: an aware `datetime` at local midnight of that day in the active zone. Rust hands it to Python in UTC, as it does every datetime.
- **Behavior**: Aware text and naive text with a time stay plain `datetime`. Back matter is not touched. The instant is the same as today, so ids and display do not change.

#### Feature: Save by origin
- **Description**: The formatter writes a `CalendarDate` as a bare date and every other datetime with an offset.
- **Inputs**: Metadata values at any nesting depth.
- **Outputs**: `2026-12-01` for a `CalendarDate`; offset text such as `2026-12-01T00:00:00+01:00` for any other datetime.
- **Behavior**: The bare date is the calendar date of the value in the active zone (`to_naive_timezone(value).date()`). The time-of-day rule of d61610f4 is removed.

## Structural Decomposition

### Repository Structure

```
src/rust/src/types.rs                 # CalendarDate variant, date-only branch
src/rust/src/consistency/defaults.rs  # id from a CalendarDate
src/rust/src/pybridge.rs              # emit the Python CalendarDate
src/rust/src/parser/mod.rs            # test helper and Rust tests
src/lib/buvis/pybase/zettel/naive_timezone.py
src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py
src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py
tests/lib/zettel/test_naive_timezone.py
tests/lib/zettel/infrastructure/test_markdown_parser.py
tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py
tests/lib/zettel/parity/test_rust_python_parity.py
tests/lib/zettel/parity/test_cache_zone.py
docs/source/tools/bim.rst
CHANGELOG.md
```

### Module: Rust date-only origin
- **Maps to capability**: Date-only origin
- **Location**: `src/rust/src/types.rs`, `src/rust/src/consistency/defaults.rs`, `src/rust/src/pybridge.rs`, `src/rust/src/parser/mod.rs`
- **Responsibility**: Carry date-only origin from the parser through the cache to Python.
- **Exports**:
  - `YamlValue::CalendarDate(chrono::DateTime<chrono::FixedOffset>)` - local midnight read from date-only front-matter text
- New symbols: `YamlValue::CalendarDate`, `front_matter_date_only_text_is_a_calendar_date`, `calendar_date_gets_the_utc_digits_id`

### Module: Python date-only origin
- **Maps to capability**: Date-only origin
- **Location**: `src/lib/buvis/pybase/zettel/naive_timezone.py`, the two `helpers.py` files above
- **Responsibility**: Define the marker type, build it on read, write it as a date on save.
- **Exports**:
  - `CalendarDate(datetime)` - marker subclass, no new behavior
  - `calendar_date(day: date) -> CalendarDate` - local midnight of `day` in the active zone
- New symbols: `CalendarDate`, `calendar_date`, `test_calendar_date_is_local_midnight_in_active_zone`, `test_date_only_text_reads_as_calendar_date`, `test_only_date_only_text_is_saved_as_a_date`, `test_aware_midnight_keeps_its_offset_through_rust_read_and_save`, `test_nested_values_are_saved_by_origin`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **Python date-only origin** (type and helper only).

### Core Layer (Phase 1)
- **Rust date-only origin**: Depends on [Python date-only origin] (the bridge imports `CalendarDate`).
- **Python date-only origin** (parser and formatter): Depends on the type from Phase 0.

### Integration Layer (Phase 2)
- **Parity tests and docs**: Depends on [Rust date-only origin, Python date-only origin].

## Implementation Phases

### Phase 0: Foundation
**Goal**: The marker type exists.

**Tasks**:
- [ ] In `src/lib/buvis/pybase/zettel/naive_timezone.py` add `class CalendarDate(datetime)` (docstring: local midnight read from date-only text; the formatter writes it back as a date) and `calendar_date(day)`: `aware = localize(datetime.combine(day, time()))`, return `CalendarDate(aware.year, aware.month, aware.day, tzinfo=aware.tzinfo, fold=aware.fold)`. Add both to `__all__`. (no deps) - Acceptance: `test_calendar_date_is_local_midnight_in_active_zone` in `tests/lib/zettel/test_naive_timezone.py` passes: Prague `calendar_date(date(2026, 12, 1))` is a `CalendarDate` equal to `2026-11-30T23:00:00Z`; after `set_naive_timezone("America/Chicago")` it equals `2026-12-01T06:00:00Z`.

**Exit Criteria**: `uv run pytest tests/lib/zettel/test_naive_timezone.py` passes.

### Phase 1: Core
**Goal**: Both parsers mark date-only text and the formatter saves by origin.

**Tasks**:
- [ ] Rust. In `src/rust/src/types.rs` add the variant `CalendarDate(chrono::DateTime<chrono::FixedOffset>)` to `YamlValue`. In `string_to_yaml_value`, the branch that builds local midnight from date-only text (a bare date or a single trailing `T`) returns `YamlValue::CalendarDate` when `tz` is `Some`; back matter (`None`) and every other branch are unchanged. Give every exhaustive `match` on `YamlValue` that has a `DateTime` arm the same arm for `CalendarDate` (the compiler lists them). In `src/rust/src/consistency/defaults.rs` `set_default_id` matches `Some(YamlValue::DateTime(dt) | YamlValue::CalendarDate(dt))`. In `src/rust/src/pybridge.rs` the `CalendarDate` arm builds the same UTC fields as the `DateTime` arm but calls the class `CalendarDate` from the Python module `buvis.pybase.zettel.naive_timezone` instead of `PyDateTime::new`. In `src/rust/src/parser/mod.rs` the test helper `instant` accepts both variants. Leave `CACHE_VERSION` unchanged. Premise: `git show origin/master:src/rust/src/scanner.rs` declares a lower `CACHE_VERSION` than `src/rust/src/scanner.rs` (format 6 is unreleased, so no user holds a cache this branch wrote); if not, stop and report. (depends on: Phase 0) - Acceptance: `cargo test --manifest-path src/rust/Cargo.toml calendar_date` passes `front_matter_date_only_text_is_a_calendar_date` (Prague: `date: 2026-12-01`, `date: "2026-12-01"` and `date: 2026-12-01T` give `CalendarDate` at `2026-11-30T23:00:00Z`; `date: 2026-12-01T00:00:00+01:00` and `date: 2026-12-01 00:00:00` give `DateTime`; a back-matter `- day:: 2026-12-01` is not a `CalendarDate`) and `calendar_date_gets_the_utc_digits_id` (id `20261130230000`); `uv run pytest tests/lib/zettel/parity/test_cache_zone.py` still passes against the rebuilt extension.
- [ ] Python parser. In `src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py`, every path of `localize_front_matter` (or of the parse_date_text helper, if the date-text parity PRD has landed) that builds local midnight from a YAML `date` object or from date-only text returns `calendar_date(day)` instead. Naive text with a time and aware values keep their result. (depends on: Phase 0) - Acceptance: `test_date_only_text_reads_as_calendar_date` in `tests/lib/zettel/infrastructure/test_markdown_parser.py` passes: `due: 2026-12-01`, `due: "2026-12-01"`, `due: 2026-12-01T` and a nested `days: [2026-12-01]` are `CalendarDate`; `start: 2026-12-01T00:00:00+01:00` and `start: "2026-12-01 00:00:00"` are not.
- [ ] Formatter. Premise: `_datetime_text` exists in `src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py` (PRD 00165 task 13, commit a199c9fc) and holds the midnight check `(local.hour, local.minute, local.second, local.microsecond) == (0, 0, 0, 0)`; if not, stop and report. Replace the line `local = to_naive_timezone(value)` and the midnight `if` block under it with `if isinstance(value, CalendarDate): return to_naive_timezone(value).date().isoformat()` and leave the rest of the function as it is (if a later line still reads `local`, write `to_naive_timezone(value)` there instead). Import `CalendarDate`. (depends on: Phase 0) - Acceptance: `test_only_date_only_text_is_saved_as_a_date` in `tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py`, fixture `vault_timezone`, passes: the note `due: 2026-12-01` / `start: 2026-12-01T00:00:00+01:00` / `at: 2026-12-01 00:00:00` is saved with lines `due: 2026-12-01`, `start: 2026-12-01T00:00:00+01:00`, `at: 2026-12-01T00:00:00+01:00`; after `set_naive_timezone("America/Chicago")` the saved text reparses with `start` still at `2026-11-30T23:00:00Z`.
- [ ] Rewrite the tests that pin the old rule, in the same formatter test file. Premise: `rg -c "== \"date: 2026-12-01\"" tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py` prints 2 and `test_nested_local_midnight_is_written_date_only` exists; if not, stop and report. In `test_date_only_value_stays_date_only_on_save`, `_format_date(datetime(2026, 12, 1, tzinfo=prague))` now expects `"date: 2026-12-01T00:00:00+01:00"`, and the Chicago line becomes `assert _format_date(calendar_date(date(2026, 12, 1))) == "date: 2026-12-01"`. Rename `test_nested_local_midnight_is_written_date_only` to `test_nested_values_are_saved_by_origin`: the two plain midnight datetimes in `days` are written as `2026-12-01T00:00:00+01:00` and `2026-12-02T00:00:00+01:00`, and an added `calendar_date(date(2026, 12, 4))` item is written as `- 2026-12-04`. (depends on: previous task) - Acceptance: `uv run pytest tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py` passes.

**Exit Criteria**: `uv run pytest tests/lib/zettel/infrastructure` passes.

### Phase 2: Integration
**Goal**: The production path (Rust read, Python save) is pinned, and users can read the rule.

**Tasks**:
- [ ] In `tests/lib/zettel/parity/test_rust_python_parity.py` add `test_aware_midnight_keeps_its_offset_through_rust_read_and_save` (zone Prague, host `utc_host_zone`): a note with `due: 2026-12-01` and `start: 2026-12-01T00:00:00+01:00` read by `parse_file`, turned into `ZettelData` with `_rust_dict_to_zettel_data`, and formatted by `MarkdownZettelFormatter.format` has the line `due: 2026-12-01` and a `start:` line whose reparsed instant is `2026-11-30T23:00:00Z`; both runtimes give `CalendarDate` for `due` and a plain `datetime` for `start`. (depends on: Phase 1) - Acceptance: `uv run pytest tests/lib/zettel/parity/test_rust_python_parity.py -k "aware_midnight or naive_id_parity"` passes with no skip.
- [ ] Docs and changelog. In `docs/source/tools/bim.rst`, section "Dates and ids", replace the sentence that starts `A date-only value (local midnight) stays date-only.` (it wraps over two lines) with `A value written as a date only (2026-12-01) is saved as a date only; every other date keeps an explicit offset, also at midnight.` Leave the sentence before it as it is. Add to `CHANGELOG.md` `[Unreleased]` `### Fixed`: `- **bim**: keep the explicit offset of a saved date at midnight; only values written as a date stay date-only`. (no deps) - Acceptance: `rg -n "also at midnight" docs/source/tools/bim.rst` and `rg -n "keep the explicit offset of a saved date at midnight" CHANGELOG.md` each find one line.

**Exit Criteria**: full gate: `uv run pytest`, `uv run mypy src/lib/ src/tools/`, ruff, and `cargo test --manifest-path src/rust/Cargo.toml` pass, with skips reported.

## Test Strategy

### Critical Scenarios
- **Happy path**: `due: 2026-12-01` read through Rust and saved -> `due: 2026-12-01`.
- **Edge case**: `start: 2026-12-01T00:00:00+01:00` -> saved with `+01:00`; after a zone change it reloads to the same instant.
- **Error case**: an in-memory naive `datetime(2026, 12, 1)` -> saved with the configured zone's offset, not as a bare date.

Rebuild `_core` (maturin, then ad hoc `codesign`) before the parity and cache tests; they skip without the extension, so a skip is a failure to report.

## Risks

- **Ordering with PRD 00165 task 13** (R3, `convert_datetimes` and `_convert_nested`): this PRD edits `_datetime_text`, which task 13 created in commit a199c9fc. The formatter task re-checks that premise.
- **Ordering with `00231-bim-save-dates-in-configured-zone-v1`**: that PRD changes the `result =` line of the same `_datetime_text`; this PRD changes only the midnight check above it. The tests here run with host zone and configured zone both Prague (`vault_timezone`), so they hold in either order. Run that PRD first: it is smaller.
- **Ordering with `00229-zettel-date-text-parity-v1`**: both edit the date-only branch of Rust `string_to_yaml_value` and Python `localize_front_matter`. Run the parity PRD first; the tasks here name the date-only branch by behavior, so they apply in either order.
- **Cache**: no follow-up of PRD 00165 bumps `CACHE_VERSION`: format 6 has not shipped and the branch ships only after every follow-up. The new variant only adds to the encoding; a dev-build cache is dropped when `00235-bim-cache-records-tzdb-release-v1` changes the file body.
- **Arithmetic retains the mark**: `CalendarDate + timedelta`, `replace`, and `astimezone` retain the subclass, as recorded in the [approved design](../../designs/00232-zettel-date-only-origin-v1-design.md). Calendar arithmetic that still represents local midnight saves as a date. A value that no longer represents local midnight after arithmetic or a zone change keeps its instant and saves with an offset.
- **Notes saved since d61610f4**: a value already saved as a bare date reads back as a `CalendarDate`, so it stays a date. No migration is needed.
