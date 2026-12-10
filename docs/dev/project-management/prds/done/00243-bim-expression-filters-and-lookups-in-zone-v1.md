---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
---

# bim: expression filters and lookup notes read dates in the configured zone

Source: follow-up of PRD 00233-bim-show-nested-and-expression-dates-in-zone-v1, review `docs/dev/project-management/reviews/00233-bim-show-nested-and-expression-dates-in-zone-v1-review-1.md` (rows R2 from Bob, R3 from Alice and R4 from Bob, verified 2026-11-30 with `docs/dev/tmp/check_00233_expr_paths.py`). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Overview

### Problem Statement

PRD 00233 makes expression columns read note dates in `id_naive_timezone` (default `Europe/Prague`). Three other places still give expressions the UTC value:

1. Expression filters. The `expr` filter, the `expand.filter` and the lookup `match` expression get the raw variables.

src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py:129-133

src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py:219-222

src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py:314-318

2. Lookup notes. A lookup gives expressions a `list[Zettel]`. `_show_in_zone` goes into lists, tuples and dicts only, so a date read through a lookup note (`kanban[0].date`) stays UTC.

Measured 2026-11-30 on HEAD 93bc5de9, zone Prague, a note dated 2026-12-01 23:30 UTC (2026-12-02 00:30 in Prague):

- The column `str(date)[:10]` shows `2026-12-02`.
- The filter `expr: "str(date)[:10] == '2026-12-02'"` keeps 0 rows. The same filter with `'2026-12-01'` keeps the row.
- The `expand.filter` `str(r)[:10] == '2026-12-02'` on a list of that date keeps 0 rows.
- The column `str(other[0].date)[:10]` over a lookup of the same note shows `2026-12-01`.

So a user who filters on the day a column shows gets the wrong rows near midnight.

3. A docs example fails. `docs/source/bim-query-examples.md` shows `(datetime.datetime.now() - date).days`. Note dates reach expressions as aware values, so this raises `TypeError: can't subtract offset-naive and offset-aware datetimes`. `datetime.datetime.now(datetime.timezone.utc) - date` works.

### Decision

Every expression that bim evaluates on a note reads its datetimes in the configured zone: column, `expr` filter, `expand.filter`, lookup `match`, and a date read through a lookup note. This finishes the PRD 00233 decision ("every datetime an expression column reads"). Operator filters (`eq`, `gt` and so on) and sorting do not change: they compare instants, and aware datetimes compare by instant in any zone.

### Target Users

A BIM user whose query filters or lookups use note dates.

### Success Metrics

- New tests for the three filter paths and for a lookup-note date fail on the current code and pass after the fix, in Prague and in Chicago.
- The docs example runs on an aware note date.
- `uv run pytest tests/lib/zettel tests/tools/bim`, `uv run mypy src/lib/ src/tools/` and `uv run ruff check src tests` pass.

## Requirements

### Must have

- The `expr` filter, the `expand.filter` and the lookup `match` evaluate on variables converted by `_show_in_zone`, the same as expression columns.
- A datetime read through a lookup note inside an expression (column, filter, expand filter or match) is in the configured zone. The lookup stays usable as documented: `len(kanban)`, `kanban[0].title`, iteration and `match` on any property keep working.
- Operator filters and sorting keep their current results.
- The `datetime` example in `docs/source/bim-query-examples.md` uses `datetime.datetime.now(datetime.timezone.utc)`.
- CHANGELOG, under `### Fixed` in `[Unreleased]`: `- **bim**: query filters, expand filters and lookups read note dates in the configured zone, as columns do`.

### Nice to have

- None.

## Structural Decomposition

```
src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py   # filter paths and lookup notes
tests/tools/bim/test_query.py                                                  # new tests in TestQueryConfiguredZone
docs/source/bim-query-examples.md                                              # datetime example
CHANGELOG.md                                                                   # one Fixed line
```

The design step decides how a lookup note exposes its dates in the zone. It must keep `get_data()` callers, serve and the documented lookup expressions working.

## Test Strategy

- Filter: the measured case above in Prague. In Chicago, use 2026-12-02 03:00 UTC, which is 2026-12-01 21:00 there, so the shown day differs from the UTC day.
- Expand filter: a list field of that date, filtered on the shown day.
- Lookup `match` on a date: `match: "other.date.date() == date.date()"` keeps the pair in both zones.
- Lookup-note column: `str(other[0].date)[:10]` shows `2026-12-02` in Prague.
- Operator filter `date: {gt: <instant>}` keeps the same rows before and after.

## Risks

- **Naive back-matter datetimes in filters**: the Python fallback parser leaves back-matter values naive, and they now gain the configured zone before a filter runs. PRD 00233 accepted the same change for columns; the Rust reader already gives aware values.
- **Cost**: filter variables are copied once per filter evaluation, the same cost PRD 00233 accepted for columns.
