---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
design: skip
default_model: sonnet
model_tier_rationale: one-line production edit with exact text, plus rewritten test expectations pinned by an rg -c premise
---

# bim: save note dates in the configured zone

Source: follow-up of PRD 00165-bim-naive-timezone-v1 (design doc `docs/dev/project-management/designs/00165-bim-naive-timezone-v1-design.md`, "## Review log", dispatch 1 non-blocker "Saves use the host zone"). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Overview

### Problem Statement

PRD 00165 reads offset-free dates in `id_naive_timezone` (default `Europe/Prague`) and shows query and serve dates in that zone. Saving does not follow it. `_datetime_text` in the formatter (called by `convert_datetimes` for top-level values and by `_convert_nested` for nested ones, since commit a199c9fc) writes a time-of-day value in the host zone:

src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py:65

`result = localize(value).astimezone().replace(microsecond=0)`

On a host that is not in the configured zone, the saved text shows another calendar date than `bim query` and `bim serve` show. Example: configured zone Prague, host UTC, value 2026-12-02 00:30 Prague. The note is saved as `2026-12-01T23:30:00+00:00`, but query shows 2026-12-02. The same note saved from two machines in different zones also gets two different texts for one instant, which makes sync noise. The midnight check of the same function (lines 62-64) already uses the configured zone, so one function mixes two zones today.

Decision: the configured zone is canonical for save. Read, display and save then use one zone, and the saved text does not depend on the host. The instant does not change, so the Rust and Python readers read the same value as before. The LMT rule (an offset with seconds is written in UTC) stays.

### Target Users

A BIM user whose machine zone differs from `id_naive_timezone`, or who edits one vault from machines in several zones.

### Success Metrics

- `uv run pytest tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py` passes, including the new `test_save_writes_calendar_date_of_configured_zone`.
- The new test fails against the code before this PRD (host-zone save).

## Functional Decomposition

### Capability: Note save

#### Feature: Save time-of-day dates in the configured zone
- **Description**: A datetime front-matter value that is not local midnight is written with the offset of `id_naive_timezone` at that instant.
- **Inputs**: A metadata dict with datetime values, aware or naive (naive means the configured zone).
- **Outputs**: ISO 8601 text such as `2026-12-02T00:30:00+01:00`.
- **Behavior**: The value is `to_naive_timezone(v)` with microseconds dropped, for top-level and nested values alike. The host zone (`TZ`) has no effect. An offset that is not a whole number of minutes (LMT) is written in UTC, as today. Which values are written date-only is not changed here (PRD draft `00232-zettel-date-only-origin-v1` owns that rule).

#### Feature: Docs and changelog
- **Description**: The bim docs and the changelog state the save rule.
- **Inputs**: none.
- **Outputs**: One sentence in `docs/source/tools/bim.rst`, one `CHANGELOG.md` line.
- **Behavior**: `CHANGELOG.md` `[Unreleased]` `### Fixed` gains: `- **bim**: save note dates in the configured zone (id_naive_timezone) instead of the host zone, so the saved calendar date matches query and serve output on every machine`.

## Structural Decomposition

### Repository Structure

```
src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py   # Maps to: Save time-of-day dates
tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py         # Maps to: Save time-of-day dates
docs/source/tools/bim.rst                                                                      # Maps to: Docs and changelog
CHANGELOG.md                                                                                   # Maps to: Docs and changelog
```

### Module: formatter helpers
- **Maps to capability**: Note save
- **Location**: `src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py`
- **Responsibility**: Turn metadata datetimes into the text that is saved.
- **Exports**:
  - `convert_datetimes()` - unchanged signature; saves in the configured zone through `_datetime_text`.

### Module: formatter tests
- **Maps to capability**: Note save
- **Location**: `tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py`
- **Responsibility**: Pin the save zone under a UTC host and under a Prague host.
- **Exports**:
  - `test_save_writes_calendar_date_of_configured_zone()` - new test.

New symbols: `test_save_writes_calendar_date_of_configured_zone`

### Module: docs
- **Maps to capability**: Note save
- **Location**: `docs/source/tools/bim.rst`, `CHANGELOG.md`
- **Responsibility**: State the save rule for users.
- **Exports**: none.

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **formatter tests**: new failing test and rewritten expectations.

### Core Layer (Phase 1)
- **formatter helpers**: Depends on [formatter tests]

### Integration Layer (Phase 2)
- **docs**: Depends on [formatter helpers]

## Implementation Phases

### Phase 0: Foundation
**Goal**: Tests state the new save rule.

**Tasks**:
- [ ] Add `test_save_writes_calendar_date_of_configured_zone` to class `TestNaiveDateOffset` in `tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py`, marked `@pytest.mark.usefixtures("utc_host")`. Body: `late = datetime(2026, 12, 1, 23, 30, tzinfo=timezone.utc)`; assert `_format_date(late) == "date: 2026-12-02T00:30:00+01:00"`; assert `_format_date(datetime(2026, 7, 1, 22, 30, tzinfo=timezone.utc)) == "date: 2026-07-02T00:30:00+02:00"`; then `set_naive_timezone("America/Chicago")` and assert `_format_date(late) == "date: 2026-12-01T17:30:00-06:00"`. (no deps) - Acceptance: `uv run pytest tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py -k test_save_writes_calendar_date_of_configured_zone` fails before Phase 1 with `2026-12-01T23:30:00+00:00` in the diff.
- [ ] Rewrite the host-zone expectations in the same file. Premise: `rg -c "\+00:00\"" tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py` prints 10 (eight host-zone lines plus the two LMT lines); if it does not, stop and report, do not force. Replace exactly these expected strings and keep every other line: in `test_naive_date_round_trips_with_offset`, `"date: 2026-11-17T07:37:39+00:00"` (two lines) becomes `"date: 2026-11-17T08:37:39+01:00"`; `reparsed.metadata["date"].utcoffset() == timedelta(0)` becomes `== timedelta(hours=1)`; both `"date: 2026-07-01T06:00:00+00:00"` become `"date: 2026-07-01T08:00:00+02:00"`; `"modified: 2026-11-17T07:37:39+00:00"` becomes `"modified: 2026-11-17T08:37:39+01:00"`; `"date: 2026-11-17T03:07:39+00:00"` becomes `"date: 2026-11-17T04:07:39+01:00"`. In `test_naive_date_uses_configured_zone_when_formatting`, `"date: 2026-11-17T14:37:39+00:00"` becomes `"date: 2026-11-17T08:37:39-06:00"` and `"date: 2026-07-01T13:00:00+00:00"` becomes `"date: 2026-07-01T08:00:00-05:00"`. In `test_lmt_offset_with_seconds_is_written_as_utc`, after `set_naive_timezone("America/Chicago")`, `"date: 2026-11-17T15:37:39+01:00"` becomes `"date: 2026-11-17T08:37:39-06:00"` and `"date: 2026-07-01T15:00:00+02:00"` becomes `"date: 2026-07-01T08:00:00-05:00"`. In `test_nested_naive_datetime_is_read_in_the_configured_zone` (added by a199c9fc), `"2026-11-17T15:37:39+01:00"` becomes `"2026-11-17T08:37:39-06:00"`. The two `1880-01-01T11:02:16+00:00` LMT lines stay. Replace the `vault_timezone` docstring with `"""Run with the host zone set to Europe/Prague, so host and configured zone agree."""`. (no deps) - Acceptance: `rg -c "\+00:00\"" tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py` prints 2.

**Exit Criteria**: The new test and the rewritten tests fail against the current formatter.

### Phase 1: Core
**Goal**: Save in the configured zone.

**Tasks**:
- [ ] In `src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py`, function `_datetime_text`, replace `result = localize(value).astimezone().replace(microsecond=0)` with `result = to_naive_timezone(value).replace(microsecond=0)`. Premise: `rg -c "result = localize\(value\)\.astimezone\(\)\.replace\(microsecond=0\)"` on that file prints 1; if not, stop and report. Then, if `rg -nw "localize" ` on that file finds only the import line, change the import line to `from buvis.pybase.zettel.naive_timezone import to_naive_timezone`. (depends on: Phase 0) - Acceptance: `uv run pytest tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py` passes, and `rg -n "astimezone\(\)" src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py` prints nothing.

**Exit Criteria**: Saved datetimes carry the configured zone's offset on any host.

### Phase 2: Integration
**Goal**: Users can read the rule.

**Tasks**:
- [ ] In `docs/source/tools/bim.rst`, replace the sentence `When bim saves a note, it writes a datetime with an explicit offset.` with `When bim saves a note, it writes a datetime in this zone, with the zone's offset, on any machine.` Add the CHANGELOG line from the "Docs and changelog" feature under `[Unreleased]` `### Fixed`. (depends on: Phase 1) - Acceptance: `rg -n "in this zone, with the zone's offset" docs/source/tools/bim.rst` and `rg -n "save note dates in the configured zone" CHANGELOG.md` each print one line.

**Exit Criteria**: `uv run pytest tests/lib/zettel tests/tools/bim`, `uv run mypy src/lib/ src/tools/` and `uv run ruff check src tests` pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: UTC host, Prague zone, value 2026-12-01 23:30 UTC → Expected: `2026-12-02T00:30:00+01:00`.
- **Edge case**: summer instant → Expected: `+02:00` offset; LMT 1880 value → Expected: UTC text, as today.
- **Error case**: host zone differs from configured zone in both directions (UTC host, Prague host with Chicago zone) → Expected: output follows the configured zone only.

## Risks

- **Notes saved before this change keep host-zone offsets**: they hold the same instant, so every reader gets the same value; no rewrite is needed. A note gets the new form on its next save.
- **Daily log still uses the host zone** (`src/tools/bim/commands/create_note/create_note.py` calls `astimezone()` for the daily-log entry). Out of scope here: that is the daily-note file name and log line, not a front-matter save; PRD draft `00234-bim-daily-log-in-configured-zone-v1` owns it.
- **Ordering**: `00232-zettel-date-only-origin-v1` edits the midnight check of the same `_datetime_text`; this PRD edits only the `result =` line. Run this PRD first; its tests then hold whatever that PRD does to date-only values.
