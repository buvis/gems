# Assumptions ledger (PRD 00165-bim-naive-timezone-v1)

## 1: Rust zone state, fold=0 localizer and PyO3 setter

- Tess: in the gap case the returned value's offset was unspecified at first; Devon's round pinned it to the pre-gap offset (+01:00 for Prague), matching Python fold=0.
- Tess: zone names match exactly; letter case (`europe/prague`) is not tested because the spec is silent.
- Tess: the default-zone test relies on every other test restoring Prague (in-crate tests share one process).
- Tess: 2026 US/EU DST change dates (US 03-08 and 11-01, EU 03-29) and Sydney AEDT in January match chrono-tz 0.10 data.
- Ivan: the gap result is built with `from_naive_utc_and_offset(naive - offset, offset)` instead of `offset.from_local_datetime(..).unwrap()` (same value, no unwrap).

## 2: R7: numeric filename seconds suffix with Unicode digits

- Tess: an invalid non-ASCII date falls back to the earlier of creation and first-commit date, like the ASCII fallback.
- Tess: a 12-digit all-fullwidth id reads as second 0; mixed-script digits count as a valid id.
- Note: Rust `date_from_filename` still ignores non-ASCII digit stems (design Risks: accepted divergence). Resolved later by PRD 00228: Rust now parses them.

## 3: R8: prepare/execute safeguard regression tests

- Ivan: copied an `IdTemplate` double and the `mock_zettel_writer` fixture instead of importing from the sibling test module (the module imports nothing from other test modules).
- Ivan: patched `ZettelFactory` in the None-id test so the id stays None (the real factory could fill a default id).
- Ivan finding: the `base is None` term in `_candidate_paths` is redundant today, because `len(str(None)) != 14` already returns early; the test still pins the observable behavior (no suffix computed, FileExistsError). Devon was not run: test-only task, no Tess tests to attack.

## 4: Python naive_timezone module, export and restore fixture

- Design change found by Devon: the restore fixture is autouse and resets the zone at SETUP, not at teardown, because the autouse `_no_real_auto_update` holds `monkeypatch`, which is undone only after a teardown reset would run against a patched core. The design doc named an opt-in teardown fixture.
- Ivan: `_load_core_setter` catches `ImportError` (not only `ModuleNotFoundError`); Pat LOW: a broken `.so` that raises plain ImportError reads as "no core".
- Ivan: `get_naive_timezone` does not take the lock (non-reentrant; the core setter may call it while the lock is held).
- Pat LOW: a ValueError from the real core is passed through with the core's own message (it already contains the name).

## 5: Rust front-matter localization and zone threading through the parser

- Ivan found a pre-existing serde_yml 0.0.13 defect: a front matter block whose LAST line is a bare `key:` (null) fails to parse (the front matter regex drops the final newline), so the note's metadata is lost in Rust while PyYAML parses it. Not fixed here (an appended newline changed block-scalar parity; Pat MEDIUM, reverted); the test now keeps `empty:` off the last line. Follow-up candidate.
- Ivan: `From<serde_yml::Value>` (back matter) and `from_front_matter` share one helper with `Option<Tz>`; `None` keeps the legacy UTC and `trim_end_matches('T')` behavior.

## 6: Python front-matter localization, ID fixer and formatter

- Tess measured: a back-matter value `- seen:: 2026-11-17 08:37:39` is a STRING in Python today (the back-matter preprocessor quotes it), while Rust's back matter turns the same quoted string into a UTC datetime. Pre-existing Python/Rust divergence in back matter; unchanged here.
- Tess: `convert_datetimes` localizes datetime values under any top-level key; nested datetimes in the formatter are not covered.
- Ivan: the fixer's old `if date.tzinfo is not None` branch is replaced by `localize(date).astimezone(timezone.utc)`; `YYYY-MM-DDT` strips the T with `rstrip("T")` after the regex allows at most one.
- Style gate flags the pre-existing 52-line `extract_reference` (untouched); recorded as failed, no fix dispatched.

## 7: R6: cross-runtime naive id parity test

- Measured divergence (strict xfail in the parity test): unpadded `date: "2026-1-5"` stays a string in Python, so `set_default_id` raises "Invalid date format" for a note without an id, while Rust reads it as 2026-01-04T23:00Z (chrono's `%m`/`%d` accept unpadded fields). Pre-existing; noted in the design review log as a non-blocker. Follow-up: one strict regex in both runtimes.
- Devon not run: test-only task.

## 8: Rust cache v6 with zone header

- Tess found: the warm `load_filtered` path matches `metadata_eq` against CACHED metadata, then re-parses only the matches, so a stale cache is visible only through a filter on a zone-dependent field. The PRD test therefore also filters on `{"id": ...}` in each zone.
- Tess: a cold rebuild after a zone mismatch rewrites the cache file with the new zone label; the `refresh_cache` summary text is not pinned (non-empty vs empty only).
- Devon could not reach the Python cache tests (they need a rebuilt extension); his round covered the Rust `cache_zone_tests` only.

## 9: BIM id_naive_timezone setting, CLI startup and refresh child

- Design refinement (Devon): the CLI catches `ValueError` AND `RuntimeError` (stale core) from the setter and reports via `console.panic`, never a traceback.
- Tess: the refresh-child test runs the real `python -c` child with a fake `_core` injected through `sitecustomize.py` (the loupe hook blocked `exec`/`runpy`).
- Ivan found 2 bim-suite regressions caused by task 6 (date-only values become datetimes): the zettel-writer round trip and the book template round trip. Handled as a separate fix after task 9 (see below).

## 12: [D1] review cycle 1 R1: Rust reads only zero-padded naive front-matter dates

- Orchestrator (micro lane): back matter (`tz = None`) keeps its lenient chrono parsing; only front matter gets the fixed-shape gate. The parity case gains a stored id so the Python id fixer does not raise on the string date before the comparison.

## 13: [D1] review cycle 1 R3: nested naive datetimes written with an offset

- Tess: a nested date-only value reloads as a datetime at local midnight in the configured zone, not as a `date`.
- Tess: nested text uses the same `T` isoformat as top-level values.
- Ivan: only `list` and `dict` are searched for nested datetimes; tuples and sets are left as they were.
- Ivan: nested datetimes take the same rules as top-level ones, including date-only output for local midnight.

## 00228 task 1: Rust date_from_filename reads Unicode decimal digits like Python int(c)

- Tess: superscript two (U+00B2, category No) is not a decimal digit, so `202401151430` + two superscript twos reads as the 12-digit date `20240115143000`.
- Tess: one stem may mix digit scripts (for example a Thai year followed by fullwidth digits), as Python `int(c)` per character allows.
- Tess: a 12-digit stem with an invalid hour or minute gives None, the same rule as 14-digit stems.
- Tess: U+06F0 (Extended Arabic-Indic) and U+1D7CE (math bold) are Nd runs of ten in order.
- Ivan: the CHANGELOG line goes at the end of the existing `### Fixed` list.
- Orchestrator: the acceptance check `rg -n "non-ASCII digits" CHANGELOG.md` finds two lines, because the 00165 entry already uses the phrase; the PRD mandates the new line verbatim, so it stays (recorded in `autonomous_decisions`).

## 00228 task 2: Pin Unicode-digit file-name dates in the Rust/Python parity test

- Ivan: each new case expects a full UTC `datetime(2024, 1, 15, 14, 30, 22)`, so the derived id 20240115143022 is checked too.

## 00229 task 1: Rust: gate string_to_yaml_value with DATE_TEXT_RE, keep back matter as text

- Tess: naive Prague dates are checked for offset +01:00 in winter (+02:00 in July), Chicago for -06:00 (-05:00 in July).
- Tess: `""` added as an extra reject.
- Tess: chrono-tz gives America/Chicago local mean time -5:50:36 for year 1 (confirmed: test passes).
- Ivan: `chrono::{Datelike, Timelike}` imported inside `string_to_yaml_value`, not at file top.

## 00229 task 2: Rust: rewrite back-matter parser test as back_matter_values_keep_their_text

- Ivan: the test loops over both zones and checks values with the file's existing `match ... YamlValue::String` style.

## 00229 task 4: Python: timestamp-free loader, DATE_TEXT_REGEX and parse_date_text

- Tess: naive accepts carry the Prague offset in effect at that date; `-00:00` and `z` give offset 0.
- Tess: `format_reference` output is checked for the written lines and their order, not as a whole string.
- Tess: back-matter keys `stamp` and `due` chosen for the extra values; the conftest autouse fixture resets the zone per test.
- Tess: extra accepts/rejects beyond the Rust list follow the shared regex; Rust parity for them is inferred, then pinned by task 7's parity test.
- Ivan: `DATE_TEXT_REGEX` source is split into three adjacent raw strings for ruff E501; the compiled `.pattern` is byte-identical to the Rust body.
- Ivan: `parse_date_text` sits after `localize_front_matter`.

## 00229 task 5: Python test: extend test_non_matching_front_matter_values_stay_unchanged

- Ivan: the two new lines go right after `iso-string` in input and expectations.

## 00229 task 7: Parity: add test_rust_python_date_text_parity and test_rust_python_back_matter_keeps_text

- Ivan: both tests sit in a new class `TestDateTextParity`; the back-matter note has `title: x` front matter; both use `utc_host_zone` and Prague.

## 00229 task 8: Docs and CHANGELOG for the strict date-text rule

- Ivan: the paragraph sits after the date-reading paragraph, before "When bim saves", with examples `2026-11-17T08:37:39+01:00` and `seen::`.
