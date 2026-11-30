---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
---

# bim: primary note `data` expression variable reads dates in the configured zone

Source: follow-up of PRD 00245-bim-lookup-note-data-dates-in-zone-v1 (design doc `docs/dev/project-management/designs/00245-bim-lookup-note-data-dates-in-zone-v1-design.md`, Review log, dispatch 1 finding 1). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Overview

### Problem Statement

`_zettel_variables` in `src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py` exposes the primary note's `data` property as an expression variable. `_zoned_variables` passes the `ZettelData` through unchanged, so `data.metadata['deadline']` reads UTC while the flattened key `deadline` reads the configured zone. After PRD 00245 the lookup note's `.data` is zoned, so the primary note is the only inconsistent read.

### Decision

In expressions, the primary note's `data` variable is a zoned copy, built with `_zoned_data` from PRD 00245. A `field: data` column keeps the raw `ZettelData`.

### Success Metrics

- New tests: `data.metadata['deadline']` in a column expression and in a filter shows the zone day in Prague and Chicago; they fail on HEAD and pass after the fix.
- `uv run pytest tests/lib/zettel tests/tools/bim`, `uv run mypy src/lib/ src/tools/` and `uv run ruff check src tests` pass.

## Requirements

### Must have

- `_zoned_variables` replaces a `ZettelData` value with `_zoned_data(value)`; the stored `ZettelData` stays untouched.
- Documentation in `docs/source/bim-query-examples.md` states that `data` in expressions is zoned.
- CHANGELOG, under `### Fixed` in `[Unreleased]`, one line prefixed `**bim**:`.

### Nice to have

- None.

## Structural Decomposition

```
src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py   # _zoned_variables
tests/tools/bim/test_query.py                                                  # new tests in TestQueryConfiguredZone
docs/source/bim-query-examples.md                                              # wording
CHANGELOG.md                                                                   # one Fixed line
```

## Test Strategy

- Prague instant 2026-12-01 23:30 UTC, Chicago instant 2026-12-02 03:00 UTC; metadata key `deadline`; column `str(data.metadata['deadline'])[:10]`.
- A `field: data` column keeps the raw `ZettelData`.

## Risks

- Copy cost: one copy per expression evaluation per row; build it only when the variable is a `ZettelData`.
