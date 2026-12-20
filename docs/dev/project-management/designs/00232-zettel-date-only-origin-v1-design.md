# Design: 00232 zettel date-only origin

PRD: `docs/dev/project-management/prds/wip/00232-zettel-date-only-origin-v1.md`

## Architecture fit

Library layer only (`src/lib/buvis/pybase/zettel/`) plus the Rust `_core` crate (`src/rust/`). No tool code changes: bim reaches the formatter and parser through `MarkdownZettelRepository` and `MarkdownZettelFormatter`.

The read path in production is Rust: `parse_file` -> `parser::parse_content` -> `YamlValue::from_front_matter` -> `string_to_yaml_value`, then `apply_pipeline`, then `pybridge::yaml_value_to_py`, which hands every datetime to Python in UTC. The Python-only read path is `extract_metadata` -> `localize_front_matter` -> `parse_date_text`. The write path is Python only: `format_metadata` -> `convert_datetimes` / `_convert_nested` -> `_datetime_text`.

Today the origin of a value (date-only text vs anything else) is lost at both parsers. This design keeps one bit of origin as a type: `YamlValue::CalendarDate` in Rust, the `datetime` subclass `CalendarDate` in Python. The bridge maps one to the other. The value (the instant) is unchanged, so ids, sorting, filters and display stay the same.

## Module placement

All edits to existing files; no new files.

- `src/lib/buvis/pybase/zettel/naive_timezone.py`: add `CalendarDate`, `calendar_date`; extend `__all__`.
- `src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py`: `localize_front_matter` (the `date` branch) and `parse_date_text` (the `len(text) in (10, 11)` branch) return `calendar_date(...)`.
- `src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py`: `_datetime_text` drops the time-of-day rule and writes `CalendarDate` as a bare date.
- `src/rust/src/types.rs`: variant `YamlValue::CalendarDate`; date-only branch of `string_to_yaml_value`; test helper `read` in `mod date_text_tests` accepts both variants (or returns the variant tag; see contracts).
- `src/rust/src/consistency/defaults.rs`: `set_default_id` accepts both variants; new test `calendar_date_gets_the_utc_digits_id`.
- `src/rust/src/pybridge.rs`: `CalendarDate` arm.
- `src/rust/src/parser/mod.rs`: test helper `instant` and the two in-test matches at the `YamlValue::DateTime(dt)` arms near lines 238 and 350 accept both variants; new test `front_matter_date_only_text_is_a_calendar_date`.
- Tests: `tests/lib/zettel/test_naive_timezone.py`, `tests/lib/zettel/infrastructure/test_markdown_parser.py`, `tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py`, `tests/lib/zettel/parity/test_rust_python_parity.py`.
- Docs: `docs/source/tools/bim.rst` ("Dates and ids"), `CHANGELOG.md` `[Unreleased]` `### Fixed`.

## Interfaces & contracts

Python, `buvis.pybase.zettel.naive_timezone`:

```python
class CalendarDate(datetime):
    """Local midnight read from date-only text; the formatter writes it back as a date."""


def calendar_date(day: date) -> CalendarDate:
    """Return local midnight of ``day`` in the active zone, marked as date-only."""
    aware = localize(datetime.combine(day, time()))
    return CalendarDate(aware.year, aware.month, aware.day, tzinfo=aware.tzinfo, fold=aware.fold)
```

- Imports become `from datetime import date, datetime, time, timezone`.
- `__all__` gains `"CalendarDate"` and `"calendar_date"`, in RUF022 order: `"DEFAULT_NAIVE_TIMEZONE", "CalendarDate", "calendar_date", "get_naive_timezone", "localize", "set_naive_timezone", "to_naive_timezone"` (if ruff disagrees, `ruff check --fix` decides).
- `CalendarDate` has no methods or attributes of its own. Note: on Python 3.8+ `datetime` arithmetic, `replace` and `astimezone` return the subclass, so `CalendarDate + timedelta(days=1)` is still a `CalendarDate` (measured on this host; this corrects the PRD's "Arithmetic drops the mark" risk line).

Python parser, `.../parsers/markdown/helpers.py`:

- `localize_front_matter`: the branch `isinstance(value, date) and not isinstance(value, datetime)` returns `calendar_date(value)`.
- `parse_date_text`: the branch `if len(text) in (10, 11):` sets `result: datetime = calendar_date(date(year, month, day))` (the annotation is required: without it mypy narrows `result` to `CalendarDate` and rejects the later `datetime` assignments). The following `result.astimezone(timezone.utc)` range check stays. `datetime(year, month, day)` validation must still raise `ValueError` for a bad day: `date(year, month, day)` raises the same `ValueError`, caught by the existing `except`.
- Import `calendar_date` from `buvis.pybase.zettel.naive_timezone` beside `localize`.
- Every other branch (aware text, naive text with a time, an aware/naive `datetime` object from YAML) is unchanged and returns a plain `datetime`.

Formatter, `.../markdown_zettel_formatter/helpers.py`, `_datetime_text(value: datetime) -> str`:

```python
def _datetime_text(value: datetime) -> str:
    local = to_naive_timezone(value)
    # Only a value read from date-only text goes back as a date (PRD 00232).
    if isinstance(value, CalendarDate) and local.time() == time():
        return local.date().isoformat()
    result = local.replace(microsecond=0)
    # PyYAML and the Rust core read no offset with seconds (LMT), so write those in UTC.
    offset = result.utcoffset()
    if offset and offset % timedelta(minutes=1):
        result = result.astimezone(timezone.utc)
    return result.isoformat()
```

- `local.time() == time()` is the naive time 00:00:00.000000 (`datetime.time()` of an aware value drops tzinfo). It guards a `CalendarDate` that is no longer local midnight in the active zone (a `replace(hour=...)` result, which stays a subclass, or a zone change between read and save) so such a value keeps its instant instead of being cut to a date.
- `result` is built from `local` (removes the 00231 double call). Because `local` may itself be a `CalendarDate` (subclass propagates), `result.isoformat()` is unaffected: `isoformat` is the inherited method.
- Imports: `from datetime import datetime, time, timedelta, timezone`; `from buvis.pybase.zettel.naive_timezone import CalendarDate, to_naive_timezone`.

Rust, `src/rust/src/types.rs`:

```rust
pub enum YamlValue {
    Null,
    Bool(bool),
    Int(i64),
    Float(f64),
    String(String),
    List(Vec<YamlValue>),
    Dict(IndexMap<String, YamlValue>),
    DateTime(chrono::DateTime<chrono::FixedOffset>),
    /// Local midnight read from date-only front-matter text (PRD 00232).
    CalendarDate(chrono::DateTime<chrono::FixedOffset>),
}
```

- New variant is appended last so the serde/bincode variant indices of existing variants are unchanged. `CACHE_VERSION` stays `6` (premise: `git show origin/master:src/rust/src/scanner.rs` declares a lower value).
- `string_to_yaml_value`: the date-only parse (the `NaiveDate::parse_from_str(s.strip_suffix('T')...)` closure) must produce `YamlValue::CalendarDate`. Implementation shape: compute `parsed: Option<(DateTime<FixedOffset>, bool)>` where the bool is `true` only from the date-only closure, then
  `Some((dt, date_only)) if (1..=9999).contains(&dt.naive_utc().year()) => if date_only { YamlValue::CalendarDate(dt) } else { YamlValue::DateTime(dt) }`. The `with_nanosecond(0)` step and the year range check apply to both: the aware chain gets `.map(|dt| (dt, false))` after `.ok()`, the naive-with-time closure maps to `(.., false)`, the date-only closure to `(.., true)`, and the match becomes `match parsed.map(|(dt, date_only)| (dt.with_nanosecond(0).unwrap(), date_only))`. `tz == None` (back matter) still returns `YamlValue::String` before any parse.
- `mod date_text_tests::read` maps both `YamlValue::DateTime(dt)` and `YamlValue::CalendarDate(dt)` to `Ok(dt)`.

Rust, `src/rust/src/consistency/defaults.rs`:

- `set_default_id`: `if let Some(YamlValue::DateTime(dt) | YamlValue::CalendarDate(dt)) = data.metadata.get("date")`.
- Test `calendar_date_gets_the_utc_digits_id`: `date` = `YamlValue::CalendarDate(Prague-midnight 2026-12-01 as FixedOffset +01:00)` -> `id` = `Some(20261130230000)`.

Rust, `src/rust/src/pybridge.rs`, arm `YamlValue::CalendarDate(dt)`:

- Same UTC fields as the `DateTime` arm (`dt.with_timezone(&chrono::Utc)`, `timezone.utc` tzinfo, microsecond 0), but built by calling `py.import("buvis.pybase.zettel.naive_timezone")?.getattr("CalendarDate")?.call1((year, month, day, hour, minute, second, 0, utc_tz))`. Factor the shared UTC-field extraction into a small local closure or helper only if both arms use it; no other refactor.
- The returned object is a `CalendarDate` holding the UTC instant (tzinfo `timezone.utc`), not local midnight wall clock. That is correct: the formatter's `to_naive_timezone` converts it back to local midnight.

Rust, `src/rust/src/parser/mod.rs` (tests only):

- `instant` accepts `Some(YamlValue::DateTime(dt) | YamlValue::CalendarDate(dt))`.
- The two in-test matches near lines 238 and 350 that `panic!` unless `YamlValue::DateTime` get the same or-pattern (they read date-only text in several cases).
- New test `front_matter_date_only_text_is_a_calendar_date` (name contains `calendar_date` so the PRD filter `cargo test calendar_date` selects it), zone Prague: `date: 2026-12-01`, `date: "2026-12-01"`, `date: 2026-12-01T` -> `CalendarDate` at `2026-11-30T23:00:00Z`; `date: 2026-12-01T00:00:00+01:00` and `date: 2026-12-01 00:00:00` -> `DateTime`; a back-matter `- day:: 2026-12-01` in `reference` is not a `CalendarDate`.

Dates from a file name (`parser/mod.rs` `parse_file`, `enrichment::date_from_filename`) or from the filesystem (`parse_file_with_fallback`) and the default `set_default_date` value stay `YamlValue::DateTime` on purpose: they never were date-only note text.

Any other exhaustive `match` on `YamlValue` the compiler reports gets a `CalendarDate` arm identical to its `DateTime` arm.

## Data flow

Rust path: note text `due: 2026-12-01` -> serde_yml `String("2026-12-01")` -> `string_to_yaml_value(.., Some(Prague))` -> `YamlValue::CalendarDate(2026-12-01T00:00:00+01:00)` -> cache (bincode, new variant index 8) -> `apply_pipeline` (`set_default_id` reads it as a date) -> `yaml_value_to_py` -> Python `CalendarDate(2026-11-30 23:00:00+00:00)` -> `ZettelData.metadata["due"]` -> formatter `_datetime_text` -> `to_naive_timezone` gives local midnight `2026-12-01T00:00:00+01:00` (a `CalendarDate`) -> `"2026-12-01"`.

`start: 2026-12-01T00:00:00+01:00` -> `YamlValue::DateTime` -> plain `datetime` UTC -> formatter writes `2026-12-01T00:00:00+01:00`.

Python path: same, with `localize_front_matter` / `parse_date_text` producing the `CalendarDate` directly (local wall clock, Prague tzinfo).

## Reuse inventory

- `buvis.pybase.zettel.naive_timezone.localize` (`naive_timezone.py:78`): attaches the active zone at fold 0; `calendar_date` builds on it.
- `buvis.pybase.zettel.naive_timezone.to_naive_timezone` (`naive_timezone.py:85`): shows a value in the active zone; the formatter already calls it.
- Rust `localize_naive` (`types.rs:188`): already used by the date-only branch; unchanged.
- PyO3 `py.import(..).getattr(..).call1(..)`: the bridge already uses `py.import("datetime")?.getattr("timezone")` in the `DateTime` arm; the same pattern builds `CalendarDate`.
- `_rust_dict_to_zettel_data` (`markdown_zettel_repository.py:27`) copies metadata with `dict(...)`, so the subclass passes through untouched.
- Greps tried for an existing date-origin marker: `rg -n "CalendarDate|date_only|DateOnly|is_date_only" src` -> nothing found. Control `rg -n "localize" src/lib/buvis/pybase/zettel` returns hits, proving the search works.

## Alternatives considered

1. **Chosen: `datetime` subclass + Rust variant.** Value stays a `datetime` everywhere, so `_make_comparator`, filters, `set_default_id`, query/serve display need no change. Cost: one variant through the bridge and the cache.
2. **Keep date-only values as `datetime.date` (Python) / `YamlValue::Date` (Rust).** Smallest conceptual model, but `datetime < date` raises `TypeError` in `_make_comparator` (`bim query --sort date` crash on mixed vaults), and every consumer that expects a datetime (`set_default_id`, display) would need a branch. Rejected (PRD).
3. **Smallest diff: drop the midnight rule, always write an offset.** One-line formatter change, no Rust. But `due: 2026-12-01` and the book template's `last-read: 9999-12-31` would turn into `2026-12-01T00:00:00+01:00` on every save, which the owner rejected on 2026-11-29. The chosen design's extra size buys keeping date-only text clean while fixing the moving-instant defect.

## Risks & edge cases

- **Subclass propagation (correction to the PRD).** On Python 3.8+ `CalendarDate + timedelta`, `.replace(...)`, `.astimezone(...)` return `CalendarDate`. A computed value at local midnight therefore still saves as a date (calendar arithmetic on a date stays a date: acceptable). A computed value not at local midnight saves with an offset because of the `local.time() == time()` guard, so no instant is lost.
- **Zone change between read and save** in one process: the guard writes an offset instead of the wrong calendar day.
- **Cache compatibility**: the variant is appended, existing indices unchanged; a format-6 cache written by an earlier dev build of this branch still decodes (it just holds `DateTime` for date-only values until the file changes, which affects only formatting of those notes until rescan). `CACHE_VERSION` stays 6 per the PRD; 00235 changes the file body later.
- **Pickling / deepcopy**: `datetime.__reduce_ex__` uses `type(self)`, so `copy.deepcopy` keeps `CalendarDate`. Pydantic/JSON in serve uses `isoformat()`, inherited.
- **Python-only path in tests** builds `CalendarDate` with a `ZoneInfo` tzinfo; the Rust path builds it with `timezone.utc`. Equality and the formatter treat both the same (instant-based).
- **Next likely changes**: 00235 (cache records tzdb release) changes the cache body, independent of the variant; 00241 (`!!timestamp` tag) goes through `string_to_yaml_value`/`parse_date_text`, which keep the date-only branch in one place; 00242 (template dates in configured zone) may create values that should be `CalendarDate` via `calendar_date`, which this design exports.

## Test strategy outline

- Python unit: `test_calendar_date_is_local_midnight_in_active_zone` (Prague -> `2026-11-30T23:00:00Z`; Chicago -> `2026-12-01T06:00:00Z`; type is `CalendarDate`), restoring the default zone after.
- Python parser: `test_date_only_text_reads_as_calendar_date` with the PRD's positive and negative cases, including the nested list.
- Formatter: `test_only_date_only_text_is_saved_as_a_date` (fixture `vault_timezone`); rewrite `test_date_only_value_stays_date_only_on_save` and rename `test_nested_local_midnight_is_written_date_only` to `test_nested_values_are_saved_by_origin`, as the PRD specifies. Add one assert that a `calendar_date(...)` replaced to 10:00 is written with an offset (pins the guard).
- Rust: `front_matter_date_only_text_is_a_calendar_date`, `calendar_date_gets_the_utc_digits_id`; full `cargo test` stays green.
- Parity: `test_aware_midnight_keeps_its_offset_through_rust_read_and_save` against the rebuilt and codesigned `_core`; `test_rust_python_naive_id_parity` and `tests/lib/zettel/parity/test_cache_zone.py` still pass with no skip.
- Fail-first: each new test is run once against the pre-change code and must fail (formatter and parser tests fail on type/text; the Rust tests fail to compile, which counts).

## Review log

- non-blocker (d1): a format-6 cache from an earlier dev build of this branch holds `DateTime` for date-only text, so a save before the note changes writes an offset. Accepted per PRD (format 6 unreleased; 00235 changes the file body).
- non-blocker (d1): date-only text on a day whose local midnight is in a DST gap (e.g. America/Santiago) reads as 01:00 and the guard writes it with an offset in both runtimes. Instant is kept; recorded, not fixed.
- non-blocker (d1): filename/filesystem dates stay `DateTime`; now stated under Interfaces & contracts.
- non-blocker (d1): the pybridge arm imports `naive_timezone` per value; same pattern as the `DateTime` arm's `datetime.timezone` lookup. Accepted.
- question (d1): `calendar_date_gets_the_utc_digits_id` pins the or-pattern; id behavior is unchanged by design, compile failure is not intent proof.
dispatch 1 (claude): cardinal-sin 0, blocker 0, non-blocker 4, question 1
dispatch 2: codex unavailable, Claude fallback (codex-run.sh exit 3: "refusing nested dispatch (already inside a CLI agent)")
- fixed blocker (d2): `parse_date_text` needs `result: datetime` or mypy rejects later assignments; contract updated.
- non-blocker (d2): `__all__` order per RUF022; contract updated.
- non-blocker (d2): Rust tuple chain shape for `string_to_yaml_value`; contract spelled out.
- non-blocker (d2): `date_text_tests::read` mapping both variants to `Ok` hides a backwards flag; only the parser-level test pins the variant. Recorded.
- non-blocker (d2): no other test outside the two named formatter tests pins the old midnight rule (searched tests/tools/bim, parity, writer).
- question (d2): parity tests assert `type(py) is type(rust)`, so `test_rust_python_date_text_parity` fails (not skips) on a stale `_core`; expected, rebuild first.
dispatch 2 (claude-fallback): cardinal-sin 0, blocker 1, non-blocker 4, question 1
dispatch 3: codex unavailable, Claude fallback (same nested-dispatch refusal as dispatch 2)
- verified (d3): the d2 blocker fix is correct and complete.
- non-blocker (d3): `defaults.rs:190` test `let-else` on `DateTime` stays as is (default date is never date-only text).
- non-blocker (d3): DST-gap date-only values differ in wall clock between runtimes (Python keeps the nonexistent 00:00, Rust moves to 01:00); parity tests must compare instants.
- question (d3): `localize_front_matter` `date` branch has no UTC range check (unchanged behavior, out of scope).
dispatch 3 (claude-fallback): cardinal-sin 0, blocker 0, non-blocker 2, question 1
