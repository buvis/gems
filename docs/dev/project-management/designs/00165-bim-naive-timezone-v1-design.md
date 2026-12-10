# Design: BIM interprets naive dates in a configured timezone (00165)

PRD: `docs/dev/project-management/prds/wip/00165-bim-naive-timezone-v1.md`

## Architecture fit

- **Rust core** (`src/rust/src/`, PyO3 module `buvis.pybase.zettel._core`): owns bulk parsing, the metadata cache, and the bridge that hands dates to Python as UTC-aware `datetime`s (`pybridge.rs::yaml_value_to_py`). Naive front-matter strings are converted in `types.rs` (`impl From<serde_yml::Value> for YamlValue`), today as UTC. The production read path (`MarkdownZettelRepository`) uses Rust whenever `_core` imports.
- **Python zettel library** (`src/lib/buvis/pybase/zettel/`): the fallback parser (`MarkdownZettelFileParser` via `extract_metadata`), the ID fixer (`set_default_id`), the Markdown writer (`convert_datetimes`), and the query use case (`_project`). Layering stays `domain -> application -> infrastructure`; the new zone module sits at the zettel package root so every layer can import it without a cycle and without BIM.
- **BIM tool** (`src/tools/bim/`): settings (`BimSettings`), the Click group (`cli.py::cli`), the background cache-refresh child (`shared/query_presentation.py::_start_cache_refresh`), and serve serialization (`commands/serve/_routes.py`). The library stays interface-agnostic: BIM pushes the zone into the library once; the library never reads BIM settings.
- All-interface rule: CLI, TUI, API and WebUI all read notes through the same repository and `QueryZettelsUseCase`, so localizing in the library and in `_project` covers every interface; serve additionally converts note fields it serializes itself.

## Module placement

New files:
- `src/lib/buvis/pybase/zettel/naive_timezone.py` - process-wide zone state, setter, localize/convert helpers.
- `tests/lib/zettel/test_naive_timezone.py` - library setter tests.
- `tests/lib/zettel/application/test_create_zettel_id_safeguards.py` - R8 tests (the existing `test_create_zettel_use_case.py` is at 796 lines; do not grow it).
- `src/tools/bim/commands/serve/frontend/src/lib/components/widgets/date-widget.test.mjs` - headless widget render test.

Edited files:
- Rust: `src/rust/Cargo.toml`, `src/rust/Cargo.lock` (add `chrono-tz`), `src/rust/src/types.rs` (zone state + localized conversion), `src/rust/src/parser/front_matter.rs`, `src/rust/src/parser/mod.rs` (thread the zone), `src/rust/src/scanner.rs` (zone snapshot + cache v6), `src/rust/src/pybridge.rs` (setter pyfunction + pass zone), `src/rust/src/lib.rs` (register setter).
- Python stub: `src/lib/buvis/pybase/zettel/_core.pyi`.
- Python library: `src/lib/buvis/pybase/zettel/__init__.py` (export setter), `domain/entities/zettel/fixers/set_default_id.py`, `infrastructure/persistence/file_parsers/parsers/markdown/helpers.py`, `infrastructure/persistence/file_parsers/zettel_file_parser.py` (R7), `infrastructure/formatting/markdown_zettel_formatter/helpers.py`, `application/use_cases/query_zettels_use_case.py`.
- BIM: `src/tools/bim/settings.py`, `src/tools/bim/cli.py`, `src/tools/bim/shared/query_presentation.py`, `src/tools/bim/commands/serve/_routes.py`.
- Packaging: `pyproject.toml` + `uv.lock` (add `tzdata; sys_platform == 'win32'` to core dependencies, see Risks).
- Tests: `tests/conftest.py` (restore fixture), `tests/lib/zettel/entities/zettel/fixers/test_set_default_id.py`, `tests/lib/zettel/infrastructure/test_markdown_parser.py`, `tests/lib/zettel/infrastructure/test_zettel_file_parser.py`, `tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py`, `tests/lib/zettel/parity/test_rust_python_parity.py`, `tests/tools/bim/test_settings.py`, `tests/tools/bim/test_query.py`, `tests/tools/bim/test_serve_queries.py` (create any listed test file that does not exist yet).
- Docs: `docs/source/tools/bim.rst`, `CHANGELOG.md`.

## Interfaces & contracts

### Rust (`src/rust/Cargo.toml`)
- Add dependency `chrono-tz = "0.10"` (default features; it bundles the IANA database). Update `Cargo.lock` with it.

### Rust zone state (`src/rust/src/types.rs`)
```rust
use chrono_tz::Tz;
pub const DEFAULT_NAIVE_TZ: Tz = chrono_tz::Europe::Prague;
static NAIVE_TZ: std::sync::RwLock<Tz> = std::sync::RwLock::new(DEFAULT_NAIVE_TZ);

/// Validate `name` as an IANA zone and make it the active naive zone.
/// On error the active zone is unchanged. Err text: "unknown timezone: {name}".
pub fn set_naive_timezone(name: &str) -> Result<(), String>;
/// The active naive zone (Tz is Copy). A poisoned lock yields the inner value.
pub fn naive_timezone() -> Tz;
/// Resolve a naive wall-clock time in `tz` with Python fold=0 semantics:
/// Single -> it; Ambiguous(earliest, _) -> earliest (first occurrence);
/// None (gap) -> naive minus the UTC offset in effect before the gap, where that
/// offset is `tz.offset_from_utc_datetime(&(naive - TimeDelta::days(1))).fix()`.
pub fn localize_naive(naive: chrono::NaiveDateTime, tz: Tz) -> chrono::DateTime<chrono::FixedOffset>;
impl YamlValue {
    /// Same as `From<serde_yml::Value>` except the three naive string forms
    /// ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", and "%Y-%m-%d" after trimming trailing 'T')
    /// are resolved with `localize_naive(.., tz)`, recursively through Sequence,
    /// Mapping and Tagged. Aware forms (rfc3339, "%Y-%m-%d %H:%M:%S %z",
    /// "%Y-%m-%d %H:%M:%S%z") keep their offset unchanged.
    pub fn from_front_matter(v: serde_yml::Value, tz: Tz) -> YamlValue;
}
```
- `impl From<serde_yml::Value> for YamlValue` keeps its current behavior (naive -> UTC). It stays the conversion for back matter (`back_matter.rs`), which is out of scope. Implement both through one private helper `fn convert(v, naive: &dyn Fn(NaiveDateTime) -> DateTime<FixedOffset>)` or an `Option<Tz>` parameter (`None` = UTC); either is acceptable, the public contract above is what binds.
- Rust unit tests in `types.rs` named with the substring `naive_timezone` (so `cargo test --manifest-path src/rust/Cargo.toml naive_timezone` selects them): `naive_timezone_defaults_to_prague`, `naive_timezone_set_twice_keeps_last`, `naive_timezone_rejects_unknown_name_and_keeps_previous` (uses `Mars/Base`), `naive_timezone_overlap_takes_first_occurrence` (`2026-10-25 02:30:00` Prague -> `2026-10-25T00:30:00Z`), `naive_timezone_gap_uses_offset_before_gap` (`2026-03-29 02:30:00` Prague -> `2026-03-29T01:30:00Z`). Tests that change the global restore `Europe/Prague`; tests touching the global serialize on one `static TEST_LOCK: Mutex<()>`.

### Rust parser threading (`src/rust/src/parser/`)
```rust
// front_matter.rs
pub fn extract_metadata(content: &str, tz: Tz) -> (Option<IndexMap<String, YamlValue>>, String);
// yaml_to_map(val, tz) uses YamlValue::from_front_matter(v, tz)
// mod.rs
pub fn parse_content(content: &str, tz: Tz) -> ZettelData;
pub fn parse_file(path: &Path, tz: Tz) -> Result<ZettelData, String>;
pub fn parse_file_with_fallback(path: &Path, tz: Tz) -> Result<ZettelData, String>;
```
Every caller passes a zone; existing Rust tests pass `crate::types::naive_timezone()` or `DEFAULT_NAIVE_TZ`. Filename and filesystem date enrichment are unchanged (filename digits stay UTC per PRD 00161).

### Rust scanner (`src/rust/src/scanner.rs`)
- `const CACHE_VERSION: u8 = 6;`
- File layout: byte 0 = `CACHE_VERSION`, then `rmp_serde` encoding of `CacheFile`:
```rust
#[derive(Serialize, Deserialize)]
struct CacheFile { zone: String, entries: Cache }
fn load_cache(path: &Path, zone: Tz) -> Cache;   // empty when unreadable, empty, version != 6, decode fails, or file.zone != zone.name()
fn save_cache(path: &Path, cache: &Cache, zone: Tz);
```
- `load_all`, `load_filtered`, `load_cached`, `load_cached_cold`, `refresh_cache`, `search` each take `let tz = naive_timezone();` exactly once at entry and pass that same `tz` to every `parser::parse_file(path, tz)` in their `par_iter` and to `load_cache`/`save_cache`. Public signatures of the scanner functions are unchanged.
- `refresh_cache` with a zone-mismatched or v5 cache treats the old cache as empty (all files count as new) and rewrites a v6 file labelled with `tz`.

### Rust bridge (`src/rust/src/pybridge.rs`, `src/rust/src/lib.rs`)
```rust
#[pyfunction]
pub fn set_naive_timezone(name: &str) -> PyResult<()>; // Err -> PyValueError("unknown timezone: {name}")
```
- `parse_file` pyfunction calls `parser::parse_file_with_fallback(path, naive_timezone())`.
- `lib.rs` registers `pybridge::set_naive_timezone`.
- `_core.pyi`: add `def set_naive_timezone(name: str) -> None: ...`.

### Python zone module (`src/lib/buvis/pybase/zettel/naive_timezone.py`)
```python
DEFAULT_NAIVE_TIMEZONE = "Europe/Prague"

def set_naive_timezone(name: str) -> None:
    """Validate with ZoneInfo, forward to _core.set_naive_timezone when _core imports,
    then publish. ZoneInfoNotFoundError / ValueError from ZoneInfo, and ValueError from
    the core, all surface as ValueError whose message contains repr-free `name`
    (e.g. "unknown timezone: Mars/Base"). On any error the previous zone stays active."""

def get_naive_timezone() -> ZoneInfo:
    """Active zone. Resolved lazily: ZoneInfo(DEFAULT_NAIVE_TIMEZONE) on first use, never at import."""

def localize(value: datetime) -> datetime:
    """Aware -> returned unchanged. Naive -> value.replace(tzinfo=get_naive_timezone(), fold=0)."""

def to_naive_timezone(value: datetime) -> datetime:
    """localize(value).astimezone(get_naive_timezone()) - display form."""
```
- Module state: one private `_zone_name: str` and a cached `ZoneInfo`; `set_naive_timezone` builds the new `ZoneInfo` first, calls the core second, assigns state last.
- `_core` import inside the function (`try: from buvis.pybase.zettel._core import set_naive_timezone as _core_set except ImportError: _core_set = None`), so the module imports without the extension. Tests monkeypatch the core setter through this lookup (the planner may expose it as a module-level `_load_core_setter()` helper to patch).
- `buvis/pybase/zettel/__init__.py` exports `set_naive_timezone` in `__all__`.
- Tests: `test_naive_timezone_without_core` (core import fails -> Python state still changes), `test_naive_timezone_rejected_update_preserves_zone` (unknown name, and a core that raises `ValueError` for a Python-valid name, both leave `get_naive_timezone()` at the prior zone).

### Python front-matter interpretation (`.../parsers/markdown/helpers.py`)
```python
def localize_front_matter(value: Any) -> Any:
    """Recursive over dict values and list items; returns new containers.
    datetime naive -> localize(value); datetime aware -> unchanged;
    date (not datetime) -> localize(datetime.combine(value, time()));
    str fully matching r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}" -> localize(strptime "%Y-%m-%d %H:%M:%S"),
    str fully matching r"\d{4}-\d{2}-\d{2}T?" -> localize(midnight of strptime "%Y-%m-%d");
    a matching str that strptime rejects stays a str; anything else unchanged."""
```
- `extract_metadata` returns `localize_front_matter(metadata)` (front matter only). `extract_reference` is untouched.
- Use `re.fullmatch` with ASCII digit classes (`[0-9]`), not `\d`, so the Python forms equal the Rust chrono forms.

### Python ID fixer (`set_default_id.py`)
- After the `isinstance(date, datetime)` check: `date = localize(date).astimezone(timezone.utc)`; the rest unchanged.
- Replace `test_naive_date_keeps_its_digits` (premise: it still asserts digits are kept) with `test_naive_date_read_in_configured_zone`: naive `2026-11-17 08:37:39` -> id `20261117073739`.

### Python formatter (`markdown_zettel_formatter/helpers.py::convert_datetimes`)
- `full_metadata[key] = localize(full_metadata[key]).astimezone().replace(microsecond=0).isoformat()` - naive values get the configured zone before the existing host-local conversion; aware values keep their instant. Output always carries an explicit offset. If the converted value's `utcoffset()` is not a whole number of minutes (an LMT offset such as Prague's `+00:57:44` before 1891), serialize `value.astimezone(timezone.utc)` instead. Neither PyYAML nor the Rust rfc3339 parser reads an offset that has seconds, so such a value would reload as a string. Test: a naive `1880-01-01 12:00:00` saved under Prague reloads as an aware datetime with the same instant.

### R7 (`zettel_file_parser.py::_get_date_from_file`)
```python
digits = "".join(str(int(c)) for c in m.group())   # any Unicode decimal digit -> ASCII
...
if len(digits) == 14 and int(digits[12:]) >= 60:
    digits = digits[:12] + "59"
```
Test `test_filename_seconds_suffix_is_numeric`: stem `202401151430２２` -> seconds 22; stem `202401151430６０` -> seconds 59; both UTC.

### R8 (`tests/lib/zettel/application/test_create_zettel_id_safeguards.py`)
- `test_missing_base_id_bypasses_id_setter`: a template that retries on collision, a zettel whose id is `None`, base path occupied -> `prepare` and `execute` each raise `FileExistsError` and never assign `zettel.id` (spy the setter).
- `test_free_base_ignores_unused_outside_suffix_symlink`: the base path is free; the `...60.md` path is a symlink pointing outside the vault -> `prepare` and `execute` both return the base path without `ValueError`.
- Both are parametrized or written over `("prepare", "execute")`.

### Query display (`query_zettels_use_case.py::_project`)
- For a field column: `if isinstance(val, datetime): val = to_naive_timezone(val)` before the existing `col.format` branch. For an expr column: same conversion on the evaluated result.

### Serve (`commands/serve/_routes.py`)
- `_serialize_row` and `_serialize_dict`: a `datetime` serializes as `to_naive_timezone(v).isoformat()`; a pure `date` keeps `v.isoformat()`.
- `DateWidget.svelte` is unchanged: it takes the first 10 characters of the ISO string, which is now the local date.

### BIM settings and startup
```python
# settings.py
id_naive_timezone: str = "Europe/Prague"

@field_validator("id_naive_timezone")
@classmethod
def _check_zone(cls, value: str) -> str:   # ZoneInfo(value); on failure raise ValueError(f"unknown timezone: {value}")
```
- Env override is `BUVIS_BIM_ID_NAIVE_TIMEZONE` (existing `env_prefix`). An invalid value fails through the existing `ConfigurationError` path in `buvis_options` (stderr failure line, exit 1); the message names the value.
- `cli.py::cli` body: `settings = get_settings(ctx, BimSettings)`; `try: set_naive_timezone(settings.id_naive_timezone) except ValueError as exc: console.panic(str(exc))`. Imports of `get_settings`, `console` and the setter go inside the function body (lazy-import rule).
- `query_presentation.py::_start_cache_refresh`: the child script becomes
  `from buvis.pybase.zettel._core import refresh_cache, set_naive_timezone;set_naive_timezone({zone!r});print(refresh_cache({directory!r}, {cache_path!r}))`
  with `zone = get_naive_timezone().key`.

### Test restore fixture (`tests/conftest.py`)
```python
@pytest.fixture
def restore_naive_timezone():
    yield
    set_naive_timezone(DEFAULT_NAIVE_TIMEZONE)
```
Every test that calls the setter or runs the BIM CLI with a non-default zone requests it.

### Widget test (`date-widget.test.mjs`)
- Uses only `node:test`, `node:assert`, `svelte/compiler` (`compile(source, { generate: 'server', filename })`) and `svelte/server` (`render`). Writes the compiled module to a directory made with `fs.mkdtempSync` under the frontend's `node_modules/.cache/` (never `os.tmpdir()`: the compiled code imports the bare specifier `svelte/internal/server`, which Node resolves only from a folder that can see the frontend's `node_modules`), removes that directory in an `after` hook, imports the module, renders with `{ value: '2026-12-01T00:00:00+01:00', onchange() {} }`, and asserts the body contains `value="2026-12-01"`. Test name: `date_widget_shows_configured_calendar_date`. No new npm dependency.

### Docs and changelog
- `bim.rst` configuration table gains `id_naive_timezone` (default `Europe/Prague`); env list gains `BUVIS_BIM_ID_NAIVE_TIMEZONE`; a date/ID paragraph states: offset-free dates are read in this zone, date-only means local midnight, ids are the UTC digits of the date, saves write an explicit offset, query and serve show dates in this zone.
- `CHANGELOG.md` `[Unreleased]` -> `### Fixed`: `- **bim**: read offset-free note dates in a configurable zone (default Europe/Prague), so generated ids, saved dates and query output keep the intended instant and local calendar date` (one line; it must mention Prague interpretation, changed generated ids, offset-bearing saves, local query display).

## Data flow

1. `bim <cmd>` -> `buvis_options` resolves `BimSettings` (validator rejects an unknown zone) -> `cli()` calls `set_naive_timezone(name)` -> Python `ZoneInfo` check -> `_core.set_naive_timezone` (Rust `RwLock<Tz>`) -> Python state published.
2. Read via Rust: scanner snapshots `tz` -> `parse_file(path, tz)` -> `extract_metadata(content, tz)` -> `YamlValue::from_front_matter` localizes naive strings -> consistency fixers derive ids from the UTC instant -> cache entries saved under header `{zone: tz.name()}` -> bridge converts every `DateTime` to UTC-aware Python `datetime`.
3. Read via Python fallback: `extract_metadata` -> PyYAML -> `localize_front_matter` -> `set_default_id` uses `localize(..).astimezone(utc)`.
4. Save: `convert_datetimes` -> `localize(..).astimezone()` -> ISO with offset -> next read sees an aware value with the same instant.
5. Display: `_project` converts row datetimes to the configured zone; serve converts again (idempotent) when serializing rows and note fields; the widget slices the local ISO date.
6. Query refresh child: parent zone name -> child script sets it -> `refresh_cache` uses it for parse and header.

## Reuse inventory

- `chrono` (already a dependency) supplies `NaiveDateTime`, `TimeZone::from_local_datetime`, `LocalResult`; `chrono-tz` is the standard IANA companion (new, required by the PRD).
- `zoneinfo.ZoneInfo` (stdlib) for Python zones; `datetime.replace(tzinfo=..., fold=0)` already implements the overlap/gap rule the PRD asks Rust to match.
- `buvis_options` + `ConfigResolver` already turn a pydantic `ValueError` into a one-line config failure with exit 1 (`click_integration.py:436-447`); no new error path for the Python-side zone check.
- `get_settings(ctx, BimSettings)` (`configuration/click_integration.py:41`) to read settings in the group.
- `console.panic` for the core-rejection startup error.
- Existing `chicago_local_zone` fixture pattern (`tests/lib/zettel/parity/test_rust_python_parity.py:34`) for host-zone control with `TZ` + `time.tzset()`.
- `_rust_dict_to_zettel_data` / `_normalize_datetime` in the parity test for runtime comparison.
- Greps tried for an existing zone helper: `rg "ZoneInfo|zoneinfo|pytz|chrono_tz|naive"` over `src/lib/buvis/pybase/zettel` and `src/rust/src` - nothing; only `astimezone()` calls and the UTC-labelling in `types.rs`. Control search `rg "astimezone" src/lib` returned hits, proving the pattern works.

## Alternatives considered

1. **Smallest diff: change only the Rust naive default to `Local` and Python `astimezone()`** (host zone, no setting). Tiny, but the PRD requires a configured zone independent of the host (tests run under host UTC and still expect Prague), a cache keyed by zone, and an env override. Rejected.
2. **Read the zone inside Rust from an env var (`BUVIS_BIM_ID_NAIVE_TIMEZONE`) at first use** instead of a setter. No PyO3 setter, but the library would read a BIM env var (breaks "zettel library has no BIM dependency"), repeated calls are impossible, and tests cannot switch zones in-process. Rejected.
3. **Chosen: explicit setter in both runtimes, zone threaded as a parameter through the Rust parser, snapshotted once per scan.** Larger than (1) because every parser signature gains `tz`, but it is what makes "same zone for parsing and labelling a cache build, including parallel parsing" true by construction instead of by assuming nobody calls the setter mid-scan, and it lets back matter keep its UTC behavior without a second global.

## Risks & edge cases

- **Python `ZoneInfo` on Windows** has no system database; the wheel ships for `windows-latest`. Resolve the default lazily (never at import) and add `tzdata; sys_platform == 'win32'` to the core dependencies so `Europe/Prague` resolves there. CI does not run Windows tests; this is a packaging guard only.
- **Timezone data skew** between `chrono-tz`'s bundled data and the host/`tzdata` database: parity tests use the built extension; dates far from rule changes are unaffected.
- **Existing parity/fixture expectations**: `_normalize_datetime` in the parity test labels naive Python values as UTC; after this change Python values are aware, so that branch becomes dead for front matter - update its docstring and any fixture whose expected id assumed UTC digits for a naive date. Rust unit tests in `consistency/defaults.rs` and `enrichment.rs` use aware dates and stay valid.
- **Known non-goal divergences** (pre-existing, kept): Rust leaves an unquoted naive `2026-11-17T08:37:39` (with `T` and time) as a string while PyYAML makes it a datetime; quoted aware strings are datetimes in Rust and strings in Python; Rust ignores filenames with non-ASCII digits while Python (after R7) normalizes them (resolved later by PRD 00228: Rust now parses them too). None is in the PRD's three forms.
- **Rollback**: the change is code plus a derived cache. No bulk rewrite runs. A note changes only when the user saves it through BIM, and saves already wrote an explicit offset before this PRD (`convert_datetimes` called `astimezone()`). A saved value is aware, so old and new code read the same instant from it. To roll back: install the previous release, remove `id_naive_timezone` from `buvis-bim.yaml` if set (`extra="forbid"`), and let the cache rebuild cold (old readers reject the v6 byte). Notes saved under a wrong zone keep an explicit offset, so the old code and this code read the same instant from them. The owner's vault backup (git/sync, outside BIM) covers content recovery, as for every other BIM write.
- **Timezone data compatibility policy**: Python reads IANA rules from the host or `tzdata`, and Rust from the copy bundled in `chrono-tz`. Supported dates are those whose offsets agree across the IANA releases in use. For the default Prague zone this means every date since 1981, because the EU summer-time rules have not changed since then. A note that falls in a historic rule change between releases can get different instants in the two runtimes. This is accepted, because the production read path is Rust (`MarkdownZettelRepository` uses `_core` whenever it imports) and the Python parser is only a fallback. `test_rust_python_naive_id_parity` pins the PRD's dates in Prague and one non-default zone against the built extension. The release that ships this records the `chrono-tz` version.
- **Gap rule**: `naive - 1 day` lookup assumes no two transitions within 24 h, true for every IANA zone in use.
- **Concurrency**: the setter takes a write lock; a scan holds only its snapshot, so a concurrent set cannot mix zones within one scan. The PyO3 functions keep the GIL, so in practice no concurrent set happens.
- **Cache**: v5 caches are cold-rebuilt once after upgrade; a refresh child started before the parent's zone change would label its build with its own (old) zone, and the next filtered read rejects it as a mismatch.
- **Likely next changes**: (a) the PRD 00162 migration script adopting the same zone rule - the Python `localize` helper is reusable by import or restatement; (b) a per-vault zone instead of a process-wide one - the setter/snapshot design maps onto a parameter later without changing cache format (zone already in the header); (c) other tools using the zettel library inheriting Prague without a setting - documented, not configurable here.

## Test strategy outline

- Rust: `cargo test --manifest-path src/rust/Cargo.toml naive_timezone` (setter + overlap/gap) and the full crate tests, run with scratch `CARGO_HOME`/`CARGO_TARGET_DIR`; rebuild the `.so` with maturin and ad hoc sign it before Python parity tests.
- Python library: `test_naive_timezone_without_core`, `test_naive_timezone_rejected_update_preserves_zone`; parser tests `test_naive_date_read_in_configured_zone`, `test_naive_date_only_is_midnight_in_zone` (`2026-12-01` and `2026-12-01T` -> `20261130230000`), `test_naive_dst_overlap_takes_first_occurrence`, `test_naive_dst_gap_uses_offset_before_gap`, `test_nested_naive_front_matter_preserves_reference_parsing` (nested list/dict values localized; back-matter naive values unchanged); `test_naive_date_round_trips_with_offset` under host `TZ=UTC` (save -> text has explicit offset -> reload -> same instant).
- Parity: `test_rust_python_naive_id_parity` runs the three forms, both DST edges, and a non-default zone (e.g. `America/Chicago`) through Python and the real extension, comparing UTC instants and ids.
- Cache: `test_cache_not_reused_after_zone_change` - warm a cache file via `load_filtered(..., metadata_eq={"type": "note"}, cache_path=p)`, change zone, reload through the same path with a nonempty `metadata_eq`, assert the new default id; repeat with a hand-written v5 header file and with a cache produced by `refresh_cache`.
- BIM: `test_unknown_zone_name_is_refused` (env `Mars/Base` -> nonzero exit, output names it), `test_id_naive_timezone_setting_reaches_core` (spy on `_core.set_naive_timezone` before a note command; assert the refresh child script contains the zone before `refresh_cache`), `test_core_zone_rejection_reports_startup_error` (core setter patched to raise for a Python-valid zone -> nonzero exit, message names the zone), `test_query_renders_configured_calendar_date`, `test_serve_serializes_configured_calendar_date` (date-only `2026-12-01` and an aware datetime whose UTC and Prague dates differ).
- Frontend: `node --test src/tools/bim/commands/serve/frontend/src/lib/components/widgets/date-widget.test.mjs` with `npm ci` done.
- Final gate: full `uv run pytest` (with the env workarounds in project memory), `uv run mypy src/lib/ src/tools/`, ruff, Rust tests, frontend build; report skips.

## Review log

Dispatch 1 (claude) blocker fixed: the widget test wrote the server-compiled module to `os.tmpdir()`, where the bare `svelte/internal/server` import cannot resolve; it now writes under the frontend's `node_modules/.cache/`.

Dispatch 1 non-blockers (recorded, not fixed):
- The widget test never runs in CI: `.github/workflows/test.yml:231-234` runs `npm test` only for postup, and the BIM `package.json` has no `test` script.
- A stale `_core` without `set_naive_timezone` raises `ImportError` and reads as "no core": the zones split silently and the refresh child fails into DEVNULL. Only a missing `_core` module should count as absent.
- The Python and Rust forms are not equal: chrono `%Y-%m-%d` accepts unpadded fields (`2026-1-5`), and `trim_end_matches('T')` accepts `TT`. Use one strict regex in both runtimes, or list it as a divergence; add an unpadded parity case.
- Display converts only top-level values: nested datetimes in lists or dicts, and expression columns that format dates, still show UTC (`_project`, `_serialize_row`, `_serialize_dict`).
- Saves use the host zone (`astimezone()`), but display uses the configured zone. On a non-Prague host the file text shows a different calendar date. Consider `astimezone(get_naive_timezone())`.
- The zone validator and the setter must also catch `OSError` (`ZoneInfo("Europe")` and `ZoneInfo("")` can raise `IsADirectoryError` on 3.11). Pydantic wraps only `ValueError`. Add `""` and `"Europe"` cases.
- `load_cached` calls `load_cached_cold`. Both take a snapshot, so one scan reads the zone twice. Pass `tz` into `load_cached_cold`.
- Rust tests that read the global zone without `TEST_LOCK` can race with the `naive_timezone_*` tests. Use `DEFAULT_NAIVE_TZ` outside those tests.
- The cache header has no tzdb version, so a `chrono-tz` data update leaves cached instants stale until mtimes change. Consider adding `chrono_tz::IANA_TZDB_VERSION`.
- The hand-written v5 cache test cannot fail for the right reason, because a v5 payload also fails v6 decoding. Add a v6 file labelled `America/Chicago` to cover the zone-mismatch branch.
- The `tzdata` dependency is redundant: `tzlocal` (core dependency, `pyproject.toml:20`) already pulls `tzdata` on win32 (`uv.lock:3410`).

Dispatch 1 questions:
- Rollback: `extra="forbid"` makes an older bim refuse a config that contains `id_naive_timezone`. Document "remove the key before you downgrade". The v6 cache downgrades safely.
- The restore fixture is opt-in, and its teardown order relative to `monkeypatch` is not stated. Consider autouse, restoring through `_core` directly.

dispatch 1 (claude): cardinal-sin 0, blocker 1, non-blocker 11, question 2

Dispatch 2: codex's read-only sandbox could not start under the host Seatbelt profile (`sandbox_apply: Operation not permitted`), twice. The third run got the design and the PRD inlined and used no tools, so it judged the doc text only.

Dispatch 2 adjudication:
- Cardinal sin "no rollback for notes rewritten by saves": fixed. A Rollback bullet in Risks covers code, config key, cache, and why saved notes read the same under old and new code.
- Blocker "the fallback parser loses the datetime on save": rejected. `metadata_to_yaml` (`markdown_zettel_formatter/helpers.py:89-91`) strips the quotes from every converted datetime key. The saved value is therefore an unquoted ISO timestamp, and PyYAML reads it back as an aware datetime.
- Blocker "saving drops fractional seconds": rejected as pre-existing and out of scope. `convert_datetimes` already truncates microseconds. Every parsed form here is whole-second, and the Rust bridge passes microsecond 0 (`pybridge.rs::yaml_value_to_py`). Only an in-memory aware value with microseconds would change, and this PRD does not touch that path.
- Blocker "matching zone names can give different UTC ids (tzdb skew)": fixed by documenting a Timezone data compatibility policy in Risks (supported range, accepted divergence, parity pin).

Dispatch 2 non-blockers:
- Gap times display differently across runtimes. `to_naive_timezone` on a Python-localized gap value can return the nonexistent `02:30+01:00`, because `astimezone` with the same tzinfo is a no-op. The Rust path shows `03:30+02:00`. Project through UTC first: `localize(v).astimezone(timezone.utc).astimezone(zone)`.
- Concurrent setter calls can leave Rust and Python on different zones, and `to_naive_timezone` reads the zone twice. Serialize the setter with a lock and snapshot the zone once per call.

dispatch 2 (codex): cardinal-sin 1, blocker 3, non-blocker 2, question 0

Dispatch 3 (codex, inlined doc, no tools) confirmed two things: the release, config and cache rollback is closed, and the quoting rejection is sound for minute offsets. It raised 1 cardinal sin and 3 blockers. The author adjudicated them after the 3-dispatch ceiling, as for the 00162 design. No reviewer verified these adjudications:
- Blocker "offsets with seconds do not reload": fixed after the ceiling. `Python formatter` now writes UTC when the offset is not a whole number of minutes, and has a test for 1880 Prague LMT. The fix is a one-line rule, verified only against the PyYAML timestamp regex and chrono `parse_from_rfc3339`.
- Cardinal sin "saved notes lack a verified rollback path": rejected. This PRD adds no write trigger. A note changes only on a user-initiated save, as before, and that save already wrote an explicit host-zone offset. The instant it writes is the PRD's intended interpretation, not a lossy one. A misconfigured zone is reversible: fix the setting and re-save the date. Vault backup and revision recovery belong to the owner, outside BIM. The 00162 design adjudication rejected the same backup-in-code cardinal sin.
- Blocker "timezone compatibility undefined": rejected. The PRD itself sets the rule ("Require equivalent offset rules between Python and chrono-tz in supported builds. Run parity with the actual extension"). The design implements it with the parity test against the built extension and the documented supported range. A shared IANA release across both runtimes would mean shipping or vendoring one database for Python, which this PRD does not ask for. Recorded as a follow-up option.
- Blocker "saves discard fractional seconds": rejected as pre-existing and unreachable here. `convert_datetimes` truncated microseconds before this PRD. Every datetime BIM creates is whole-second (`set_default_date`, the `project` and `meeting_minutes` templates all call `.replace(microsecond=0)`). The Rust bridge passes microsecond 0. The only gap left is a hand-written fractional front-matter value through the Python fallback. Recorded as a follow-up, not in this PRD's scope.

dispatch 3 (codex): cardinal-sin 1, blocker 3, non-blocker 0, question 0
