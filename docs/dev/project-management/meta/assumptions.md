# Assumptions ledger: 00232-zettel-date-only-origin-v1

## 1: Add CalendarDate marker type and calendar_date helper

- Tess: the default zone is reset between tests by a conftest fixture (pattern copied from the existing tests, fixture not read).
- Tess: a midnight that does not exist keeps wall clock 00:00 with fold 0 (offset before the change).
- Tess: passing a `datetime` to `calendar_date` is in contract; its time of day is dropped.
- Tess: 2026 tz facts (Havana changes on Mar 8 and Nov 1) come from the tz rules; the gap test checks its own precondition.

## 2: Rust: YamlValue::CalendarDate from date-only front matter, through id and bridge

- Tess: a `CalendarDate` keeps the zone's offset for that day (+01:00 Prague winter, +02:00 summer, -06:00 Chicago).
- Tess: back-matter `- day:: 2026-12-01` stays `YamlValue::String` with the same text.
- Ivan: pybridge `call1` passes chrono `u32` fields without a `u8` cast; Python receives plain ints either way.

## 3: Python parser returns CalendarDate for date-only front matter

- Tess: an unquoted front-matter date counts as the YAML `date` object case through the parser; `localize_front_matter(date(...))` is pinned directly by a second test.
- Tess: on 2026-11-01 Havana midnight happens twice; -04:00 (fold 0) first, checked with local tzdata.

## 4: Formatter saves by origin; rewrite old-rule tests; docs and changelog

- Tess: a second date-only key (`review`, `deadline`) guards against hard-coded dates.
- Tess: saving the reparsed note in Chicago writes `start`/`at` with `-06:00`.
- Tess (open edge, for review): a CalendarDate read in a zone exactly 24 h from the active one (Honolulu read, Kiritimati save) is local midnight of the NEXT day, so the guard writes a bare date of a different day. Rare (zone change inside one process); left unpinned.
- Ivan: ran only the failing file; the orchestrator ran `tests/lib/zettel/infrastructure` (521 passed) and bim + zettel (2959 passed).
- Orchestrator: book template `last-read: 9999-12-31` loads as a plain `date` (yaml.safe_load), not a datetime, so the formatter leaves it unchanged.

## 5: Parity test: aware midnight keeps its offset through Rust read and Python save

- Ivan: imported the repository's `_rust_dict_to_zettel_data` as `repository_rust_dict_to_zettel_data` (the file has its own local copy).
- Ivan: the Python read uses `ZettelFileParser.from_file`, like the file's other parity tests.
