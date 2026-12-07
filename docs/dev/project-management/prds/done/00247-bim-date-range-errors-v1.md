---
design: run
default_model: opus
model_tier_rationale: define one range-error contract across library, command, HTTP, and save paths without changing accepted instants
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
---

# BIM reports dates outside the configured zone's calendar range

Source: `docs/dev/project-management/reviews/pr-334-review-2026-12-06.md`, closure audit R3. This is a separate error-reporting capability that gates full closure of PR 334.

## Overview

### Problem Statement
The parser accepts an instant in UTC years 1-9999, but converting it to the configured zone can exceed Python's local calendar range. With Prague, 9999-12-31T23:59:59Z would enter year 10000; with Chicago, 0001-01-01T00:00:00Z would enter year 0. The shared converter raises an unhandled overflow through query commands, HTTP serialization, and save formatting.

### Target Users
BIM users with boundary dates in existing notes, including users who change the configured zone after a note was written.

### Success Metrics
The named boundary regressions return contextual failures through commands and HTTP reads. Failed saves leave existing note bytes unchanged. Normal date conversion, calendar-date origin, instant comparisons, and UTC boundary values remain unchanged.

## Functional Decomposition

### Capability: Date-range failure reporting
Report a failed zone conversion without changing the instant or returning a silent UTC fallback.

#### Feature: Report conversion bounds
- **Description**: The shared conversion helper reports the offending date and active IANA zone.
- **Inputs**: A datetime and the active zone, including both boundary cases above.
- **Outputs**: The existing datetime result on success, or a contextual ValueError on a calendar-range overflow.
- **Behavior**: Convert through UTC exactly as today. Catch only OverflowError from that conversion and raise ValueError naming the input's ISO text and active zone, with the original cause retained. Do not clamp dates, change the active zone, rewrite parsed values, or discard calendar-date origin.

#### Feature: Map the error at interface boundaries
- **Description**: Commands and HTTP reads use their existing failure surfaces.
- **Inputs**: A conversion error raised during query evaluation, nested serialization, or save formatting.
- **Outputs**: A failed CommandResult for commands and an HTTP 422 response for HTTP reads, raised as `HTTPException(status_code=422, detail=<the ValueError message>)` so the detail names the date and zone. This reuses the read routes' existing `HTTPException` error shape (`src/tools/bim/commands/serve/_routes.py:43-47`) and the 422 status that `_envelope_response` already gives failed results (`src/tools/bim/commands/serve/_routes.py:33-34`).
- **Behavior**: Preserve successful response shapes. Handle the expected ValueError at the command and HTTP boundaries rather than returning a traceback, HTTP 500, partial success, or mixed-zone result. A failed save must not replace the note.

#### Feature: Explain the supported range
- **Description**: Document that a valid UTC instant can fall outside the selected zone's representable calendar.
- **Inputs**: The boundary examples and failure contract.
- **Outputs**: A short BIM date/ID documentation paragraph and one BIM Fixed changelog entry.
- **Behavior**: Explain the error and the two remedies: correct the value or select a zone that can represent it. Do not require migration or bulk rewriting.

## Structural Decomposition

### Repository Structure

```text
src/lib/buvis/pybase/zettel/naive_timezone.py
src/tools/bim/commands/query/query.py
src/tools/bim/commands/serve/_routes.py
tests/lib/zettel/test_naive_timezone.py
tests/lib/zettel/infrastructure/persistence/test_markdown_zettel_repository_writer.py
tests/tools/bim/test_query.py
tests/tools/bim/test_serve_queries.py
tests/tools/bim/test_serve_zettels.py
docs/source/tools/bim.rst
CHANGELOG.md
```

### Module: Shared conversion
- **Maps to capability**: Date-range failure reporting
- **Location**: `src/lib/buvis/pybase/zettel/naive_timezone.py`, `tests/lib/zettel/test_naive_timezone.py`
- **Responsibility**: Add contextual range errors without changing successful conversions.
- **Exports**: Existing `to_naive_timezone`.
- New symbols: `test_zoned_date_outside_calendar_range_reports_value_and_zone`, `test_utc_date_boundaries_still_convert`

### Module: Interface error mapping
- **Maps to capability**: Date-range failure reporting
- **Location**: `src/tools/bim/commands/query/query.py`, `src/tools/bim/commands/serve/_routes.py`, `tests/tools/bim/test_query.py`, `tests/tools/bim/test_serve_queries.py`, `tests/tools/bim/test_serve_zettels.py`, `tests/lib/zettel/infrastructure/persistence/test_markdown_zettel_repository_writer.py`
- **Responsibility**: Map expected conversion failures and prove that failed saves preserve notes.
- **Deviation (build)**: the command regression lives in `tests/tools/bim/test_query_date_range.py`, not `tests/tools/bim/test_query.py`, which would pass the 800-line limit. The shared cases live in `tests/tools/bim/date_range_cases.py`.
- **Exports**: Existing `CommandQuery.execute`, `_run_query`, `_serialize_value`.
- New symbols: `test_query_date_range_returns_failed_result`, `test_serve_query_date_range_returns_422`, `test_serve_note_date_range_returns_422`, `test_out_of_range_date_save_preserves_note`

### Module: Date documentation
- **Maps to capability**: Date-range failure reporting
- **Location**: `docs/source/tools/bim.rst`, `CHANGELOG.md`
- **Responsibility**: Explain the failure and record the user-visible fix.
- **Exports**: User documentation.

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **Shared conversion**: Defines the contextual library failure.

### Core Layer (Phase 1)
- **Interface error mapping**: Depends on [Shared conversion].

### Integration Layer (Phase 2)
- **Date documentation**: Depends on [Shared conversion, Interface error mapping].

## Implementation Phases

### Phase 0: Foundation
**Goal**: A failed conversion identifies the date and zone.

**Tasks**:
- [ ] Re-check that `to_naive_timezone` still raises an unhandled OverflowError for the two boundary cases before editing it; if the premise no longer holds, skip and report. Add the named shared-conversion regressions, watch them fail, then add contextual ValueError handling. Keep UTC conversion and successful return values unchanged (no deps) - Acceptance: `uv run pytest tests/lib/zettel/test_naive_timezone.py -k "outside_calendar_range or utc_date_boundaries"` passes; UTC handles both bounds, and ordinary CalendarDate conversion still retains its type.

**Exit Criteria**: Both overflowing zones produce contextual errors rather than raw overflow.

### Phase 1: Core
**Goal**: User interfaces report the failure and failed saves preserve notes.

**Tasks**:
- [ ] Re-check that `CommandQuery.execute` only handles RuntimeError and that the HTTP query/serialization paths lack date-range handling; skip and report any premise already fixed. Add the named command and HTTP regressions, watch them fail, then map the expected ValueError without changing successful payloads (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/bim/test_query_date_range.py tests/tools/bim/test_serve_queries.py tests/tools/bim/test_serve_zettels.py -k date_range` passes for Prague upper-bound and Chicago lower-bound values, including a nested note field.
- [ ] Add the named failed-save regression using the existing writer fixtures and real formatting path; do not modify persistence to tolerate the invalid conversion (depends on: Phase 0) - Acceptance: `uv run pytest tests/lib/zettel/infrastructure/persistence/test_markdown_zettel_repository_writer.py -k out_of_range_date_save` proves the error names the date and zone and the original note bytes remain identical.

**Exit Criteria**: Commands return failed results, HTTP reads return 422, and failed saves preserve note bytes.

### Phase 2: Integration
**Goal**: Document the contract and preserve the existing timezone behavior.

**Tasks**:
- [ ] Add the date-range paragraph to `docs/source/tools/bim.rst` and a BIM Fixed entry to `CHANGELOG.md` (depends on: Phase 1) - Acceptance: both files name the configured-zone range error; the docs include both boundary examples and both remedies.

**Exit Criteria**: Run the full repository gate once after all tasks, including Python tests, mypy, repository pre-commit hooks, locked Rust unit tests, and the BIM frontend test/build gate. Report skipped, xfailed, and filtered coverage. The existing DST query, date-text parity, date-only save, and cache-zone regressions pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: Ordinary aware values and CalendarDate values retain their configured-zone result and type.
- **Edge case**: UTC accepts both calendar bounds; Prague upper-bound and Chicago lower-bound conversions report the selected value and zone.
- **Error case**: A query or nested note field at either bound returns a clear command/API error; an attempted unrelated save leaves note bytes unchanged.

## Risks

- **Error contract**: The library remains interface-agnostic. Reuse existing ValueError, CommandResult, and HTTP error surfaces; add no control-flow exception class.
- **Data loss**: Never clamp, discard, silently switch zones, or persist a partly formatted note.
- **Scope**: Do not change accepted date text, UTC ID rules, cache format, timezone-data policy, or unrelated test-order and Rust-formatting work.
