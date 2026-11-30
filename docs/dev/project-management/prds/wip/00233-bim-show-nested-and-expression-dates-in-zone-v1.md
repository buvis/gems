---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
design: skip
default_model: sonnet
model_tier_rationale: exact function bodies given for two files; additive tests that fail on the old code
---

# bim: show nested and expression dates in the configured zone

Source: follow-up of PRD 00165-bim-naive-timezone-v1 (design doc `docs/dev/project-management/designs/00165-bim-naive-timezone-v1-design.md`, "## Review log", dispatch 1 non-blocker "Display converts only top-level values"). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Overview

### Problem Statement

PRD 00165 shows query and serve dates in `id_naive_timezone`, but only a top-level datetime value is converted. Two cases still show UTC:

1. Expression columns see UTC values. `_project` converts the result of an expression, but the variables the expression reads are not converted. An expression that formats a date, such as `str(date)[:10]` or `date.strftime('%Y-%m-%d')`, returns a string built from the UTC value. For 2026-12-02 00:30 Prague (2026-12-01 23:30 UTC) it shows `2026-12-01`.
2. Nested values are not converted. A list or dict field that holds datetimes passes through `_project` untouched, and serve's `_serialize_row` and `_serialize_dict` hand it to FastAPI, which encodes the datetimes as UTC ISO text.

src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py:236-251

src/tools/bim/commands/serve/_routes.py:78-103

Decision: every datetime that query or serve shows, at any depth of lists, tuples and dicts, and every datetime an expression column reads, is shown in the configured zone through `to_naive_timezone` (a naive value gains the zone, as top-level values do today). Filters (`_matches`) and sorting are not changed: they compare instants, and an instant does not change with the zone it is shown in.

### Target Users

A BIM user whose query files format dates in expressions or whose notes hold lists or maps of dates.

### Success Metrics

- `uv run pytest tests/tools/bim/test_query.py tests/tools/bim/test_serve_queries.py` passes, including `test_query_expr_sees_dates_in_configured_zone`, `test_query_converts_nested_datetimes_to_configured_zone` and `test_serve_converts_nested_datetimes_to_configured_zone`.
- Each of the three new tests fails against the code before this PRD.

## Functional Decomposition

### Capability: Date display

#### Feature: Query rows and expression variables in the configured zone
- **Description**: `_project` converts datetimes at every depth in field values, in expression variables, and in expression results.
- **Inputs**: A zettel, the query columns, the evaluator, optional extra variables.
- **Outputs**: A row dict whose datetimes (also inside lists, tuples and dicts) are in the configured zone.
- **Behavior**: A new private `_show_in_zone(value)`: a datetime returns `to_naive_timezone(value)`; a list returns a new list of converted items; a tuple returns a new tuple of converted items; a dict returns a new dict with converted values; anything else is returned unchanged. A field column applies it to the field value before the `col.format` step. An expression column applies it to every variable value before evaluation and to the result.

#### Feature: Serve JSON in the configured zone at every depth
- **Description**: Serve serializes nested datetimes, dates and `plain` values the same way it serializes top-level ones.
- **Inputs**: A row or a metadata/reference dict.
- **Outputs**: JSON-ready values: datetime as `to_naive_timezone(v).isoformat()`, pure date as `v.isoformat()`, an object with `plain` as `v.plain`, list and tuple as a list, dict as a dict.
- **Behavior**: A new private `_serialize_value(v)` holds those rules and recurses. `_serialize_row` and `_serialize_dict` return `{k: _serialize_value(v) for k, v in ....items()}`.

#### Feature: Changelog
- **Description**: The changelog states the fix.
- **Inputs**: none.
- **Outputs**: `CHANGELOG.md` `[Unreleased]` `### Fixed` line: `- **bim**: query expressions and nested note values (lists and maps of dates) show dates in the configured zone, as top-level dates already do`.
- **Behavior**: One line.

## Structural Decomposition

### Repository Structure

```
src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py   # Maps to: Query rows and expression variables
src/tools/bim/commands/serve/_routes.py                                        # Maps to: Serve JSON at every depth
tests/tools/bim/test_query.py                                                  # Maps to: Query rows and expression variables
tests/tools/bim/test_serve_queries.py                                          # Maps to: Serve JSON at every depth
CHANGELOG.md                                                                   # Maps to: Changelog
```

### Module: query use case
- **Maps to capability**: Date display
- **Location**: `src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py`
- **Responsibility**: Project zettels into rows shown in the configured zone.
- **Exports**:
  - `_project()` - unchanged signature.
  - `_show_in_zone()` - new private helper.

New symbols: `_show_in_zone`

### Module: serve routes
- **Maps to capability**: Date display
- **Location**: `src/tools/bim/commands/serve/_routes.py`
- **Responsibility**: Serialize rows and note fields to JSON-ready values.
- **Exports**:
  - `_serialize_value()` - new private helper.
  - `_serialize_row()`, `_serialize_dict()` - unchanged signatures.

New symbols: `_serialize_value`

### Module: tests
- **Maps to capability**: Date display
- **Location**: `tests/tools/bim/test_query.py`, `tests/tools/bim/test_serve_queries.py`
- **Responsibility**: Pin nested and expression conversion in Prague and Chicago.
- **Exports**: none.

New symbols: `test_query_expr_sees_dates_in_configured_zone`, `test_query_converts_nested_datetimes_to_configured_zone`, `test_serve_converts_nested_datetimes_to_configured_zone`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **tests**: new failing tests.

### Core Layer (Phase 1)
- **query use case**: Depends on [tests]
- **serve routes**: Depends on [tests]

### Integration Layer (Phase 2)
- **CHANGELOG.md**: Depends on [query use case, serve routes]

## Implementation Phases

### Phase 0: Foundation
**Goal**: Tests state the rule and fail today.

**Tasks**:
- [ ] In class `TestQueryConfiguredZone` of `tests/tools/bim/test_query.py`, add `test_query_expr_sees_dates_in_configured_zone`: zettels `[_zettel("a-date-only", DATE_ONLY_UTC), _zettel("b-late-evening", LATE_EVENING_UTC)]`, columns `[QueryColumn(field="title"), QueryColumn(expr="str(date)[:10]", label="day"), QueryColumn(expr="date.strftime('%Y-%m-%d')", label="fmt")]`; assert `[row["day"] for row in rows] == ["2026-12-01", "2026-12-02"]` and the same for `"fmt"`; then `set_naive_timezone("America/Chicago")` and assert both columns give `["2026-11-30", "2026-12-01"]`. (no deps) - Acceptance: `uv run pytest tests/tools/bim/test_query.py -k test_query_expr_sees_dates_in_configured_zone` fails before Phase 1.
- [ ] In the same class, add `test_query_converts_nested_datetimes_to_configured_zone`: build a `ZettelData` whose metadata is `{"id": "nested", "title": "nested", "reviews": [LATE_EVENING_UTC, SUMMER_UTC], "log": {"seen": LATE_EVENING_UTC}, "pair": (LATE_EVENING_UTC, "x")}`, `file_path = "/notes/nested.md"`, wrapped in `Zettel(data, from_rust=True)`. Columns `[QueryColumn(field="title"), QueryColumn(field="reviews"), QueryColumn(field="log"), QueryColumn(field="pair"), QueryColumn(expr="reviews[0].date().isoformat()", label="first_day")]`. Assert: `[v.tzinfo for v in row["reviews"]] == [prague, prague]` with `prague = get_naive_timezone()`; `row["reviews"] == [LATE_EVENING_UTC, SUMMER_UTC]` (same instants); `row["reviews"][0].date().isoformat() == "2026-12-02"`; `row["log"]["seen"].tzinfo == prague`; `isinstance(row["pair"], tuple)` and `row["pair"][1] == "x"` and `row["pair"][0].tzinfo == prague`; `row["first_day"] == "2026-12-02"`. (no deps) - Acceptance: `uv run pytest tests/tools/bim/test_query.py -k test_query_converts_nested_datetimes_to_configured_zone` fails before Phase 1.
- [ ] In class `TestServeConfiguredZone` of `tests/tools/bim/test_serve_queries.py`, add `test_serve_converts_nested_datetimes_to_configured_zone(self, client, query_spec, tmp_path)`: rows `[{"title": "n", "reviews": [LATE_EVENING_UTC, date(2026, 12, 1)], "log": {"seen": SUMMER_UTC}, "pair": (LATE_EVENING_UTC, "x")}]`; assert `_exec_rows(client, query_spec, rows) == [{"title": "n", "reviews": ["2026-12-02T00:30:00+01:00", "2026-12-01"], "log": {"seen": "2026-07-02T00:30:00+02:00"}, "pair": ["2026-12-02T00:30:00+01:00", "x"]}]`; assert `_zettel_metadata(client, tmp_path, {"reviews": [LATE_EVENING_UTC]}) == {"reviews": ["2026-12-02T00:30:00+01:00"]}`; then `set_naive_timezone("America/Chicago")` and assert the same metadata call returns `{"reviews": ["2026-12-01T17:30:00-06:00"]}`. (no deps) - Acceptance: `uv run pytest tests/tools/bim/test_serve_queries.py -k test_serve_converts_nested_datetimes_to_configured_zone` fails before Phase 1.

**Exit Criteria**: Three new tests exist and fail.

### Phase 1: Core
**Goal**: Convert at every depth.

**Tasks**:
- [ ] In `src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py`, add `_show_in_zone(value: Any) -> Any` with the behavior of the "Query rows" feature (docstring: `"""Return value with every datetime, at any depth of lists, tuples and dicts, in the configured zone."""`). In `_project`, the field branch becomes `val = _show_in_zone(_get_field(zettel, col.field))` followed by the existing `col.format` step; the expression branch becomes `val = evaluator(col.expr, {key: _show_in_zone(item) for key, item in variables.items()})` and `row[label] = _show_in_zone(val)`. Remove the two `if isinstance(val, datetime): val = to_naive_timezone(val)` blocks they replace. Do not touch `_matches`, `_expand` or sorting. (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/bim/test_query.py` passes.
- [ ] In `src/tools/bim/commands/serve/_routes.py`, add `_serialize_value(v: Any) -> Any` with the rules of the "Serve JSON" feature, checked in this order: datetime, date, has `plain`, list or tuple, dict, else unchanged. Make `_serialize_row` and `_serialize_dict` return `{k: _serialize_value(v) for k, v in row.items()}` and `{k: _serialize_value(v) for k, v in d.items()}`. (depends on: Phase 0) - Acceptance: `uv run pytest tests/tools/bim/test_serve_queries.py` passes.

**Exit Criteria**: Nested and expression dates show in the configured zone in CLI rows and serve JSON.

### Phase 2: Integration
**Goal**: Record the fix.

**Tasks**:
- [ ] Add the CHANGELOG line from the "Changelog" feature under `[Unreleased]` `### Fixed`. (depends on: Phase 1) - Acceptance: `rg -n "query expressions and nested note values" CHANGELOG.md` prints one line.

**Exit Criteria**: `uv run pytest tests/lib/zettel tests/tools/bim`, `uv run mypy src/lib/ src/tools/` and `uv run ruff check src tests` pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: expression `str(date)[:10]` on 2026-12-01 23:30 UTC with Prague → Expected: `2026-12-02`.
- **Edge case**: tuple field → Expected: stays a tuple in rows, becomes a JSON list in serve; non-datetime items pass through.
- **Error case**: zone changed to Chicago between runs → Expected: nested values follow the new zone; a pure `date` inside a list keeps its calendar text.

## Risks

- **Expressions that compare a naive back-matter datetime with a naive literal**: the Python fallback parser leaves back-matter values naive, and they now gain the configured zone before evaluation. The Rust reader already hands every value over as aware UTC, so such an expression already fails on the production path; this aligns the fallback with it. Once PRD draft `00229-zettel-date-text-parity-v1` lands, back-matter values are text in both runtimes and the case goes away; the two PRDs touch different files, so either order works.
- **CalendarDate values** (PRD draft `00232-zettel-date-only-origin-v1`): `to_naive_timezone` keeps the `datetime` subclass, so this PRD needs no change for them in either order.
- **Cost**: variables are copied once per expression column per row. Rows are bounded by the query result, and the copy is shallow except for lists and dicts of values.
