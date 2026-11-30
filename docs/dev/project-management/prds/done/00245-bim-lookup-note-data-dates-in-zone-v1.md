---
eligibility: test -f src/lib/buvis/pybase/zettel/naive_timezone.py
---

# bim: lookup note `.data` and `get_data()` dates read in the configured zone

Source: follow-up of PRD 00243-bim-expression-filters-and-lookups-in-zone-v1 (design doc `docs/dev/project-management/designs/00243-bim-expression-filters-and-lookups-in-zone-v1-design.md`, Review log "Deferred scope note"; reviewer finding 3 and 4). Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done.

## Overview

### Problem Statement

PRD 00243 gives expressions a lookup note as a read-only view (`_ZonedZettel` in `src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py`). Its property reads show dates in `id_naive_timezone`. `Zettel.data` returns a `ZettelData` dataclass, and `_show_in_zone` passes dataclasses through, so `other[0].data.metadata["deadline"]` and `other[0].get_data()` still give UTC. A lookup note's custom front-matter keys can only be read that way. The primary note's metadata keys are already zoned, because `_zettel_variables` puts them in the expression variables. So the same key reads in two zones depending on which note it comes from.

### Decision

A datetime read through a lookup note's `.data` or `get_data()` inside an expression is in the configured zone, with the same rule as the primary note. Callers outside expressions keep the raw `ZettelData`.

### Success Metrics

- New tests: a lookup note's metadata date read as `other[0].data.metadata['deadline']` and through `other[0].get_data().metadata['deadline']` shows the zone day in Prague and Chicago; they fail on HEAD and pass after the fix.
- `uv run pytest tests/lib/zettel tests/tools/bim`, `uv run mypy src/lib/ src/tools/` and `uv run ruff check src tests` pass.

## Requirements

### Must have

- `_ZonedZettel` returns a zoned copy of the data for `data` and `get_data()`; the stored `Zettel` and its `ZettelData` stay untouched.
- Documentation in `docs/source/bim-query-examples.md` drops the "`.data` and `get_data()` stay raw" sentence.
- CHANGELOG, under `### Fixed` in `[Unreleased]`, one line prefixed `**bim**:`.

### Nice to have

- None.

## Structural Decomposition

```
src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py   # _ZonedZettel data views
tests/tools/bim/test_query.py                                                  # new tests in TestQueryConfiguredZone
docs/source/bim-query-examples.md                                              # wording
CHANGELOG.md                                                                   # one Fixed line
```

## Test Strategy

- Prague instant 2026-12-01 23:30 UTC, Chicago instant 2026-12-02 03:00 UTC; metadata key `deadline` on the lookup note; column `str(other[0].data.metadata['deadline'])[:10]`.
- The stored note's `get_data()` outside expressions keeps returning UTC.

## Risks

- **Copy cost**: a data copy per attribute read; read it lazily.
