---
default_model: opus
model_tier_rationale: Rust DST gap resolution and concurrent cache builds require design judgment across both runtimes
---

# BIM interprets naive dates in a configured timezone

Source: `docs/dev/project-management/intake/processed/00165-bim-naive-timezone/discovery.md`

## Overview

### Problem Statement
BIM reads an offset-free front-matter date as UTC in Rust and keeps the wall-clock digits as the default ID in Python. A Prague wall clock such as `2026-11-17 08:37:39` should represent `07:37:39Z`. Reading it an hour late also writes the wrong instant when an unrelated edit saves the note.

### Target Users
BIM users with offset-free dates in existing notes who read, query, or edit them from the CLI, TUI, API, or WebUI.

### Success Metrics

- `test_rust_python_naive_id_parity` proves that the three supported forms and both DST edges produce the same instants and default IDs in both runtimes.
- `test_naive_date_round_trips_with_offset` proves that an unrelated save preserves the interpreted instant. `test_query_renders_configured_calendar_date`, `test_serve_serializes_configured_calendar_date`, and `date_widget_shows_configured_calendar_date` prove that display preserves the intended calendar date.
- `test_cache_not_reused_after_zone_change`, `test_unknown_zone_name_is_refused`, and `test_id_naive_timezone_setting_reaches_core` prove that startup and cached reads honor the setting.

## Functional Decomposition

### Capability: Timezone configuration

#### Feature: Select a process-wide zone
- **Description**: Share one configured timezone between BIM and both zettel runtimes.
- **Inputs**: `BimSettings` field `id_naive_timezone`, default `Europe/Prague`, with env override `BUVIS_BIM_ID_NAIVE_TIMEZONE`.
- **Outputs**: Active IANA zone, or a startup console error that names the supplied value if either active runtime rejects it.
- **Behavior**: Validate the name in settings. The CLI group sets it once through a library setter that forwards to the Rust core when present. Both setters support repeated calls and default to Prague. The Rust setter raises `ValueError` naming an unknown value. A rejected update leaves the previous zone in effect (guess). The refresh child sets the parent's zone before it calls `refresh_cache`. The zettel library has no BIM dependency.

### Capability: Date interpretation and persistence

#### Feature: Parse front matter and derive UTC IDs
- **Description**: Resolve naive dates using the configured IANA zone in both parsers.
- **Inputs**: `YYYY-MM-DD HH:MM:SS`, `YYYY-MM-DD`, or `YYYY-MM-DDT` values in front matter.
- **Outputs**: An aware datetime and, when the note lacks an ID, the UTC digits of its instant as the default ID.
- **Behavior**: Apply the rule to every matching value, including values nested in lists and mappings. Date-only and truncated ISO values start at local midnight. During an overlap choose the first occurrence. During a gap use the offset in effect before the gap. Both cases match Python's `fold=0`. Aware values retain their instants and the PRD 00161 UTC ID rule. Stored IDs and back-matter parsing retain their existing behavior.

#### Feature: Handle naive values in memory and preserve dates on save
- **Description**: Use the same interpretation for naive datetimes that reach the ID fixer or Markdown formatter without passing through a parser.
- **Inputs**: In-memory naive datetimes and notes saved during normal BIM operations.
- **Outputs**: The correct UTC default ID and a saved date with an explicit offset that reloads to the same instant.
- **Behavior**: Apply the configured zone before deriving the ID or serializing a naive datetime. Preserve the instant of aware values. Bulk rewrites, PRD 00162 migration behavior, and loop-log migration are outside scope.

#### Feature: Invalidate cached metadata by zone
- **Description**: Prevent filtered reads and refreshes from using metadata computed under a different timezone.
- **Inputs**: Active zone and the on-disk Rust metadata cache.
- **Outputs**: Cache data computed under the active zone.
- **Behavior**: Bump `CACHE_VERSION` from 5 to 6 and store the zone name in the cache header. Treat a missing or mismatched zone or old format as a cold cache. Use the same zone for parsing and labeling a cache build, including parallel parsing.

### Capability: Date display and regression coverage

#### Feature: Display the configured calendar date
- **Description**: Present datetime values in the configured zone.
- **Inputs**: Parsed or stored datetimes and the active zone.
- **Outputs**: Local query display and serve datetime strings with local dates and offsets.
- **Behavior**: Convert datetimes before query-column formatting and serve serialization, including query rows and note fields. Convert aware dates too. The WebUI date widget uses the existing ISO date prefix, so a Prague midnight shows its Prague calendar date. Document the setting, override, date semantics, and user-visible changes.

#### Feature: Close related PRD 00161 findings
- **Description**: Pin the UTC ID and note creation behavior from the earlier review.
- **Inputs**: The [PRD 00161 review ledger](../../reviews/00161-bim-utc-ids-v1-ledger.json), findings R6–R8.
- **Outputs**: Cross-runtime naive ID tests, numeric filename suffix handling, and prepare/execute regression cases.
- **Behavior**: Compare filename seconds numerically and map 60–99 to 59. Normalize a valid fullwidth seconds suffix to ASCII before parsing (guess). In both prepare and execute, a missing base ID bypasses the ID setter, and an unused suffix symlink outside the vault does not reject a free base.

## Structural Decomposition

### Repository Structure
```text
src/
├── rust/                                                  # Rust zone and cache
│   ├── Cargo.toml
│   ├── Cargo.lock
│   └── src/
│       ├── lib.rs
│       ├── pybridge.rs
│       ├── types.rs
│       ├── parser/front_matter.rs
│       └── scanner.rs
├── lib/buvis/pybase/zettel/                                # Python zone and dates
│   ├── __init__.py
│   ├── _core.pyi
│   ├── naive_timezone.py
│   ├── domain/entities/zettel/fixers/set_default_id.py
│   ├── infrastructure/persistence/file_parsers/parsers/markdown/helpers.py
│   ├── infrastructure/persistence/file_parsers/zettel_file_parser.py
│   ├── infrastructure/formatting/markdown_zettel_formatter/helpers.py
│   └── application/use_cases/query_zettels_use_case.py
└── tools/bim/                                             # Startup and display
    ├── settings.py
    ├── cli.py
    ├── shared/query_presentation.py
    └── commands/serve/
        ├── _routes.py
        └── frontend/src/lib/components/widgets/date-widget.test.mjs
tests/lib/zettel/
├── application/test_create_zettel_id_safeguards.py
├── entities/zettel/fixers/test_set_default_id.py
├── infrastructure/test_markdown_parser.py
├── infrastructure/test_zettel_file_parser.py
├── infrastructure/formatting/markdown/test_markdown_zettel_formatter.py
└── parity/test_rust_python_parity.py
tests/tools/bim/
├── test_settings.py
├── test_query.py
└── test_serve_queries.py
docs/source/tools/bim.rst
CHANGELOG.md
```

### Module: Rust zone
- **Maps to capability**: Timezone configuration.
- **Responsibility**: Store the validated zone with chrono-tz and expose it through PyO3 and the Python stub.
- **Exports**: `_core.set_naive_timezone`.
- New symbols: `_core.set_naive_timezone`, `set_naive_timezone`

### Module: Python zone
- **Maps to capability**: Timezone configuration.
- **Responsibility**: Provide the shared zone, use `ZoneInfo`, and publish the new Python state only after the active core accepts the value.
- **Exports**: Library setter and internal access to the active zone.
- New symbols: `src/lib/buvis/pybase/zettel/naive_timezone.py`, `set_naive_timezone`, `test_naive_timezone_without_core`, `test_naive_timezone_rejected_update_preserves_zone`

### Module: Creation regressions
- **Maps to capability**: Date display and regression coverage.
- **Responsibility**: Apply R7 and cover the R8 safeguards in a separate test file.
- **Exports**: Existing `ZettelFileParser` and `CreateZettelUseCase` behavior.
- New symbols: `tests/lib/zettel/application/test_create_zettel_id_safeguards.py`, `test_filename_seconds_suffix_is_numeric`, `test_missing_base_id_bypasses_id_setter`, `test_free_base_ignores_unused_outside_suffix_symlink`

### Module: Date handling and cache
- **Maps to capability**: Date interpretation and persistence.
- **Responsibility**: Localize front-matter values, preserve instants on save, and scope cache validity to the interpretation zone.
- **Exports**: Existing `parse_file`, `load_filtered`, and `refresh_cache` signatures. The Rust bridge returns UTC instants.
- New symbols: `test_naive_date_read_in_configured_zone`, `test_naive_date_only_is_midnight_in_zone`, `test_naive_dst_overlap_takes_first_occurrence`, `test_naive_dst_gap_uses_offset_before_gap`, `test_rust_python_naive_id_parity`, `test_nested_naive_front_matter_preserves_reference_parsing`, `test_naive_date_round_trips_with_offset`, `test_cache_not_reused_after_zone_change`

### Module: BIM startup and display
- **Maps to capability**: Timezone configuration and Date display and regression coverage.
- **Responsibility**: Apply the setting and pass it to the child. Render dates for CLI, TUI, API, and WebUI. Document the visible change.
- **Exports**: `BimSettings.id_naive_timezone` and existing query, serve, and widget interfaces.
- New symbols: `BimSettings.id_naive_timezone`, `id_naive_timezone`, `BUVIS_BIM_ID_NAIVE_TIMEZONE`, `src/tools/bim/commands/serve/frontend/src/lib/components/widgets/date-widget.test.mjs`, `test_unknown_zone_name_is_refused`, `test_id_naive_timezone_setting_reaches_core`, `test_core_zone_rejection_reports_startup_error`, `test_query_renders_configured_calendar_date`, `test_serve_serializes_configured_calendar_date`, `date_widget_shows_configured_calendar_date`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies.

- **Rust zone**: No dependencies. Provides the Rust configuration channel.
- **Creation regressions**: No dependencies. Covers completed PRD 00161 behavior.

### Core Layer (Phase 1)
- **Python zone**: Depends on [Rust zone].
- **Date handling and cache**: Depends on [Rust zone, Python zone]. Build the parsers before the zone-aware cache.

### Integration Layer (Phase 2)
- **BIM startup and display**: Depends on [Python zone, Date handling and cache].

## Implementation Phases

### Phase 0: Foundation

**Goal**: Establish the Rust zone API and close the independent review findings. Prerequisite: PRD 00161 is in `done`.
**Tasks**:
- [ ] Add chrono-tz to the Rust manifest and lockfile, then implement and export the Rust setter and its stub (no deps). Acceptance: run `cargo test --manifest-path src/rust/Cargo.toml naive_timezone` to prove the default, repeat setting, and rejected name handling. Build with maturin with CARGO_HOME and CARGO_TARGET_DIR in writable scratch directories. On macOS, ad hoc re-sign the rebuilt extension.
- [ ] Fix R7 (no deps). Premise: `src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/zettel_file_parser.py:53-72` contains the lexical comparison in `_get_date_from_file`. Re-check it at execution. If absent, skip the fix and report. Acceptance: when the premise holds, `test_filename_seconds_suffix_is_numeric` fails before the fix and passes after it with seconds `２２` and `６０`.
- [ ] Cover R8 in the separate test file (no deps). Premise: the two safeguards lack prepare/execute coverage in the existing tests. Re-check coverage at execution. Skip and report any case already covered. Acceptance: `test_missing_base_id_bypasses_id_setter` and `test_free_base_ignores_unused_outside_suffix_symlink` each exercise both prepare and execute. Keep the existing application test file below the 800-line limit.
**Exit Criteria**: The Rust setter can be used through the rebuilt Python extension. R7 and R8 checks pass or record which premise changed.

### Phase 1: Core

**Goal**: Resolve the same note date and ID through both runtimes and maintain valid cache metadata.
**Tasks**:
- [ ] Add the library setter and active-zone access (depends on: Rust zone). Acceptance: `test_naive_timezone_without_core` and `test_naive_timezone_rejected_update_preserves_zone` exercise core absence and rejection. Restore global zone state with fixtures for tests that set it.
- [ ] Interpret naive front matter recursively in both parsers, including quoted and unquoted matching scalars, and preserve the existing back-matter path (depends on: Python zone). Apply the active zone to naive datetimes in the fixer and formatter. Premise: the existing `test_naive_date_keeps_its_digits` still asserts the superseded behavior. Re-check before replacing it. If absent, skip the replacement and report, and supply equivalent new coverage. Acceptance: `test_naive_date_read_in_configured_zone`, `test_naive_date_only_is_midnight_in_zone`, `test_naive_dst_overlap_takes_first_occurrence`, `test_naive_dst_gap_uses_offset_before_gap`, `test_rust_python_naive_id_parity`, `test_nested_naive_front_matter_preserves_reference_parsing`, and `test_naive_date_round_trips_with_offset` pass with the rebuilt Rust extension. Aware and filename-derived UTC regressions still pass.
- [ ] Version and validate the cache header for filtered reads and refreshes (depends on: front-matter parsing). Acceptance: `test_cache_not_reused_after_zone_change` warms and reuses the same path, changes zones, then verifies the new default ID through a nonempty `metadata_eq` filter. The test exercises the cache branch of `load_filtered` at `src/rust/src/pybridge.rs:141-168` and observes a cold rebuild. Cover both the previous format and a cache built by a refresh.
**Exit Criteria**: Direct and cached reads agree with pure Python. The runtime parity and cache tests execute without skips.

### Phase 2: Integration

**Goal**: Apply the setting and show the correct calendar date at the existing entry points.
**Tasks**:
- [ ] Validate `BimSettings.id_naive_timezone`. Apply it in the CLI group and propagate it to the refresh child (depends on: Python zone). Acceptance: `test_unknown_zone_name_is_refused` names `Mars/Base` and yields a nonzero exit for the invalid env override. `test_id_naive_timezone_setting_reaches_core` proves the configured value reaches the core before note operations and reaches the refresh child before refresh. `test_core_zone_rejection_reports_startup_error` proves that a Rust rejection of a Python-valid name produces a nonzero exit and console error naming the zone.
- [ ] Localize query and serve output. Use the existing widget behavior with the local ISO date prefix (depends on: Date handling and cache). Acceptance: `test_query_renders_configured_calendar_date` and `test_serve_serializes_configured_calendar_date` check both a date-only field and an aware datetime whose date differs across UTC and Prague. Run `node --test src/tools/bim/commands/serve/frontend/src/lib/components/widgets/date-widget.test.mjs` with the frontend dependencies installed. Assert that rendering the serve-formatted value produces an input value of `2026-12-01`.
- [ ] Update the configuration table, env list, and date/ID documentation. Add a BIM Fixed entry to the changelog (depends on: date handling, query and serve output). Acceptance: file assertions find the setting, default, env override, and UTC ID semantics in the docs. The changelog mentions configurable Prague interpretation, changes to generated IDs, offset-bearing saves that preserve the instant, and local query display.
**Exit Criteria**: Run the repository's full test gate once at the end. Include Rust and the frontend build. Run the named tests with their runtime dependencies available. Report any skipped, xfailed, or filtered coverage.

## Test Strategy

### Critical Scenarios
- **Happy path**: Under host UTC and default Prague, winter `2026-11-17 08:37:39` produces `20261117073739` and summer `2026-07-01 08:00:00` produces `20260701060000`. Date-only and truncated ISO midnight on `2026-12-01` produce `20261130230000`. Save an unrelated edit under host UTC, reload, and assert an explicit offset and the original interpreted instant.
- **Edge case**: Prague overlap `2026-10-25 02:30:00` produces `20261025003000`. Prague gap `2026-03-29 02:30:00` produces `20260329013000`. Compare actual UTC instants and generated IDs across runtimes. Exercise a nondefault zone, nested values, stored IDs, and back-matter references.
- **Error case**: Validate both an unknown Python zone and a simulated Rust rejection of a Python-valid zone. Both CLI errors name the rejected value. Verify a rejected setter call preserves prior state.
- **Integration path**: Use the actual rebuilt extension and same cache path across runs. Assert that configured-zone rendering reaches CLI query output and API responses. Render the widget headlessly with the local ISO wire value. Preserve the existing aware-date and filename-date tests.

## Risks
- **Timezone data skew**: Require equivalent offset rules between Python and chrono-tz in supported builds. Run parity with the actual extension and timezone data used by the build. Surface runtime zone rejections at startup.
- **User-visible IDs and dates**: Generated IDs for offset-free dates can change. Query and API output show configured local time, including for aware values. Document both changes.
- **Global state and child defaults**: Restore the zone after tests. Verify that a refresh child uses the parent zone and that stale cache metadata is rejected.
- **Scope**: PRD 00162 and loop-log migration stay separate. Other tools that use the library inherit its Prague default without a setting.
