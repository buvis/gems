# Design: 00229 zettel date text parity

## Architecture fit

Two parallel scalar-typing seams, one per runtime, both in the zettel infrastructure layer:

- Rust `_core`: `src/rust/src/types.rs::string_to_yaml_value(s, tz)`, reached through `yaml_value_from`. Front matter enters with `tz = Some(zone)` (`YamlValue::from_front_matter`, called by `parser/front_matter.rs::yaml_to_map`); back matter enters with `tz = None` (`impl From<serde_yml::Value> for YamlValue`, called only by `parser/back_matter.rs:93`). serde_yml has no timestamp type, so every scalar reaches `string_to_yaml_value` as text.
- Python fallback: `.../file_parsers/parsers/markdown/helpers.py`. `_ZettelSafeLoader` types scalars for both `extract_metadata` (front) and `extract_reference` (back); `localize_front_matter` post-processes front matter only.

The change narrows both seams to one anchored regex and makes back matter text-only. No layer, interface, or cache format changes (`CACHE_VERSION` stays 6, PRD Phase 0 task 3). `src/tools/klyreon/spec/parser.py` only cites `_ZettelSafeLoader` in a docstring and has its own loader; untouched.

## Module placement

All edits to existing files; no new files.

- `src/rust/src/types.rs`: add `DATE_TEXT_RE`; rewrite `string_to_yaml_value`; delete `has_shape`; update the `yaml_value_from` doc comment (the `None` = "UTC and trim T" sentence becomes "back matter: strings stay strings"); add `#[cfg(test)] mod date_text_tests`.
- `src/rust/src/parser/mod.rs`: rename/rewrite test `back_matter_naive_dates_stay_utc_while_front_matter_is_localized` -> `back_matter_values_keep_their_text`.
- `src/rust/src/scanner.rs`: no change (premise check only).
- `helpers.py`: loader resolver filter, docstring, `DATE_TEXT_REGEX`, `parse_date_text`, `localize_front_matter` string branch; remove `NAIVE_DATETIME_REGEX`, `NAIVE_DATE_REGEX`.
- Tests: `tests/lib/zettel/infrastructure/test_markdown_parser.py`, `tests/lib/zettel/parity/test_rust_python_parity.py`.
- Docs: `docs/source/tools/bim.rst` ("Dates and ids"), `CHANGELOG.md` `[Unreleased]` `### Fixed`.

## Interfaces & contracts

Shared pattern text (byte-identical in both runtimes, body between the anchors):

```
[0-9]{4}-[0-9]{2}-[0-9]{2}(?:T|[Tt ](?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](?:\.[0-9]+)?(?:[Zz]|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])| (?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](?: ?[+-](?:[01][0-9]|2[0-3]):?[0-5][0-9])?)?
```

Rust (`src/rust/src/types.rs`):

```rust
use regex::Regex;
use std::sync::LazyLock;

/// The shared date-text rule (PRD 00229); Python `DATE_TEXT_REGEX` holds the same body.
static DATE_TEXT_RE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^<pattern>$").unwrap());

fn string_to_yaml_value(s: String, tz: Option<Tz>) -> YamlValue
```

Behavior, in order:
1. `tz` is `None` -> `YamlValue::String(s)` (back matter).
2. `!DATE_TEXT_RE.is_match(&s)` -> `YamlValue::String(s)`.
3. Else the existing chain, first success wins: `DateTime::parse_from_rfc3339(&s)`; `parse_from_str(&s, "%Y-%m-%d %H:%M:%S %z")`; `parse_from_str(&s, "%Y-%m-%d %H:%M:%S%z")`; `NaiveDateTime::parse_from_str(&s, "%Y-%m-%d %H:%M:%S")` -> `localize_naive(_, tz)`; `NaiveDate::parse_from_str(s.strip_suffix('T').unwrap_or(&s), "%Y-%m-%d")` at 00:00:00 -> `localize_naive(_, tz)`. All chain failures -> `YamlValue::String(s)` (a calendar-invalid date like `2026-02-30` matches the regex and fails here).
4. On success: `dt.with_nanosecond(0).unwrap()` (via `chrono::Timelike`), then keep `YamlValue::DateTime(dt)` only if `(1..=9999).contains(&dt.naive_utc().year())` (via `chrono::Datelike`), else `YamlValue::String(s)`.
The `regex` crate is ASCII-safe here because every class is the explicit `[0-9]`, never `\d`.

Rust tests in `mod date_text_tests` (Prague zone, passed explicitly as `Some(chrono_tz::Europe::Prague)`, no global zone mutation): `date_text_keeps_padded_forms`, `date_text_drops_fraction`, `date_text_rejects_malformed_text`, with the exact inputs/outputs listed in PRD Phase 0 task 1. Add accept case `2026-11-17 08:37:39Z` -> `08:37:39Z` (space + `Z` RFC 3339 form, proves chrono's rfc3339 parser takes the space separator).

Python (`helpers.py`):

```python
DATE_TEXT_REGEX = re.compile(r"<pattern>")  # used with fullmatch only

def parse_date_text(text: str) -> datetime | None:
```

- `DATE_TEXT_REGEX.fullmatch(text)` is `None` -> `None`.
- `year, month, day = int(text[0:4]), int(text[5:7]), int(text[8:10])`.
- `len(text) in (10, 11)` -> naive midnight.
- Else `hour, minute, second` from `text[11:13]`, `text[14:16]`, `text[17:19]`; `rest = text[19:]`; strip one leading `re.match(r"\.[0-9]+", rest)` span; then strip one leading space.
- `rest == ""` -> naive; `rest in ("Z", "z")` -> `timezone.utc`; else `sign = 1 if rest[0] == "+" else -1`, `timezone(sign * timedelta(hours=int(rest[1:3]), minutes=int(rest[-2:])))`.
- Naive -> `localize(dt)`; aware -> as built (offset kept, not converted).
- `datetime(...)` raising `ValueError` -> `None`; `result.astimezone(timezone.utc)` raising `OverflowError` -> `None` (checked for naive-localized and aware results alike). Return `result`, never the UTC copy.

Loader:

```python
_ZettelSafeLoader.yaml_implicit_resolvers = {
    k: [
        (tag, _INT_NO_SEXA if tag == "tag:yaml.org,2002:int" else regexp)
        for tag, regexp in v
        if tag != "tag:yaml.org,2002:timestamp"
    ]
    for k, v in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
```

Docstring adds: timestamps are not resolved implicitly, so date text stays a string like Rust serde_yml; `localize_front_matter` applies the shared rule. Keys whose list becomes empty stay as empty lists (harmless to PyYAML).

`localize_front_matter(value)`: dict/list recursion unchanged; `date` (not `datetime`) -> `localize(datetime.combine(value, time()))`; `datetime` -> `localize(value)`; `str` -> `parsed if (parsed := parse_date_text(value)) is not None else value`; anything else unchanged.

Python tests: `test_date_text_forms_match_rust` (parametrized, each input quoted and unquoted under key `when`), `test_back_matter_values_keep_their_text`; parity tests `test_rust_python_date_text_parity`, `test_rust_python_back_matter_keeps_text`; new `NAIVE_ID_CASES` entries `quoted-aware`, `space-offset-no-colon`, `unquoted-unpadded-datetime`, `iso-t-naive`, `fraction-naive` exactly as PRD Phase 2 task 1. The accept/reject input lists are defined once per test module as module-level constants (`DATE_TEXT_ACCEPTS`, `DATE_TEXT_REJECTS`) mirroring the Rust lists.

Docs/CHANGELOG text: exactly the strings in PRD Phase 2 task 3.

## Data flow

Rust: file -> `extract_metadata` -> serde_yml `Value::String` -> `yaml_value_from(v, Some(zone))` -> `string_to_yaml_value` -> regex gate -> chrono chain -> nanos 0 -> UTC-year gate -> `YamlValue::DateTime` -> `pybridge` (converts to UTC) -> Python. Back matter: `Value::String` -> `yaml_value_from(v, None)` -> `YamlValue::String`.

Python: file -> `extract_metadata` -> `_ZettelSafeLoader` (no timestamp resolver, so `str`) -> `localize_front_matter` -> `parse_date_text` -> aware `datetime` or `str`. Back matter: `extract_reference` -> same loader -> `str` values -> `format_reference` writes `str(value)`, i.e. the original text.

## Reuse inventory

- `buvis.pybase.zettel.naive_timezone.localize(value: datetime) -> datetime` - resolve a naive datetime in the active zone; use for naive results.
- `types.rs::localize_naive(naive, tz)` - Rust equivalent; already in the chain.
- `LazyLock<Regex>` statics pattern: `src/rust/src/parser/front_matter.rs:10`, `migration/project.rs:7`; copy the form.
- `regex = "1"` already a dependency (`src/rust/Cargo.toml:18`); `rust-version = "1.80"` permits `std::sync::LazyLock`.
- Parity helpers in `tests/lib/zettel/parity/test_rust_python_parity.py`: `_normalize_datetime` (line 87), `NAIVE_ID_CASES` (line 61), `HAS_RUST` skip mark; reuse, do not duplicate.
- Rust test helpers in `parser/mod.rs` tests: `instant`, `utc`, `parse_content`.
- greps tried for an existing shared date-shape predicate: `rg "has_shape|NAIVE_DATE_REGEX|NAIVE_DATETIME_REGEX|DATE_TEXT"` - only the two pieces this PRD replaces.

## Alternatives considered

1. **Smallest diff: extend `has_shape` with more fixed patterns, and in Python keep PyYAML timestamps but post-filter.** Rejected: PyYAML already crashes on `2026-02-30` inside the loader (raw `ValueError` before any post-filter runs), and quoting would still change the Python result. Does not meet the PRD.
2. **Chosen: one regex text in both runtimes + timestamp-free loader.** Small diff (one static, one function each side), regex is the single readable spec, and both runtimes see text the same way.
3. **Hand-written parser in both runtimes, no chrono chain.** Full control (no reliance on chrono's rfc3339 leniency) but doubles the code and duplicates chrono. The regex gate already removes the leniency, so the extra size buys nothing.

## Risks & edge cases

- chrono's rfc3339 parser must accept the space separator and lowercase `t`/`z` the regex admits; pinned by `2026-11-17 08:37:39Z` and `2026-11-17t08:37:39z` test cases. If a case fails, the `%z` fallbacks do not cover `Z`; fix by normalizing the separator before parsing, not by widening the regex.
- Year bounds: `0001-01-01` naive in Prague resolves to LMT (+00:57:44) and UTC year 0 -> string in both (Rust year gate, Python `OverflowError`). `9999-12-31T23:00:00-05:00` -> UTC year 10000 -> string in both.
- Explicit `!!timestamp` tags: Python still builds `date`/`datetime` (kept branches); Rust reads the tagged inner text through the rule. Pre-existing, out of scope.
- `str(value)` in Python `format_reference` now writes the original text for back matter; Rust-read saves already go through the same Python formatter.
- Next changes: 00230 (string `date` leaves id unset) relies on `date` staying a string, which this enables; 00232 (date-only origin) edits the date-only branch in both functions - keep the date-only branch a separate, obvious arm so 00232 can change it locally; 00235 (cache tzdb release) touches the cache body only.

## Test strategy outline

- Fail-first: run new Rust `date_text_rejects_malformed_text` and Python `test_date_text_forms_match_rust` / `test_back_matter_values_keep_their_text` against the old code and record the failures before implementing.
- Rust: `cargo test --manifest-path src/rust/Cargo.toml date_text` and `back_matter_values_keep_their_text`, then full `cargo test`.
- Python: `tests/lib/zettel/infrastructure` suite.
- Rebuild and `codesign` `_core` before parity tests; a parity skip is a failure.
- Parity: `-k "naive_id_parity or date_text_parity or back_matter_keeps_text"`; `test_cache_zone.py`.
- Full gate: pytest (env per AGENTS/session rules), mypy, ruff, cargo test.

## Review log

dispatch 1 (claude): cardinal-sin 0, blocker 0, non-blocker 3, question 1
- non-blocker: year-bound cases (`0001-01-01` Prague, `9999-12-31T23:00:00-05:00`) have no test; the `0000-01-01` case fails at calendar parse, so the Rust year gate and Python `OverflowError` path are untested. Add to both reject lists; add accept `9999-12-31`.
- non-blocker: Python tests list omits the PRD Phase 1 task 2 extension of `test_non_matching_front_matter_values_stay_unchanged` (`iso-t`, `bad-day`).
- non-blocker: chrono 0.4.45 `parse_rfc3339` documents space separator and mixed case; the Risks note can say "verified, tests pin it".
- question: `!!timestamp 2026-02-30` still raises raw `ValueError` in Python (only `yaml.YAMLError` caught); Rust returns a string. Out of scope; record as known divergence.

dispatch 2: codex unavailable, Claude fallback (codex-run.sh exit 3: "refusing nested dispatch (already inside a CLI agent)")
dispatch 2 (claude-fallback): cardinal-sin 0, blocker 0, non-blocker 5, question 2
- non-blocker: accept shapes not pinned: `2026-11-17 08:37:39.5+01:00`, `2026-11-17 08:37:39+0530`, `2026-11-17 08:37:39 +05:30`, a negative offset, `-00:00`. Add to both accept lists.
- non-blocker: year-bound cases (same as dispatch 1) plus `0001-01-01T00:00:00+05:00` reject, `0001-01-01T00:00:00Z` and `9999-12-31T23:59:59Z` accept; `0001-01-01` Prague LMT depends on two tz databases agreeing.
- non-blocker: fraction longer than 9 digits unverified in chrono; add accept `2026-11-17T08:37:39.1234567890123+01:00`, cap at `{1,9}` in both patterns only if chrono rejects.
- non-blocker: values that become strings get quoted on the next Python save (`yaml.Dumper` keeps the timestamp resolver); matches Rust path, accepted.
- non-blocker: `types.rs:98` first doc-comment sentence also goes stale and the `None` arm of the `resolve` closure is orphaned; rewrite both lines, inline `localize_naive`.
- question: chrono space/lowercase acceptance - run those Rust cases first in the fail-first step.
- question: tagged `!!timestamp` crash (same as dispatch 1); not covered by this PRD.
