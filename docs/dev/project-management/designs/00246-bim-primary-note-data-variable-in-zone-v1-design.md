# Design: 00246 bim primary note `data` expression variable in zone

## Architecture fit

Zettel application layer only, `src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py`. `_zettel_variables` exposes every public property of the primary note, including `data` (a `ZettelData`), as an expression variable. Three call sites pass the dict through `_zoned_variables` (filter `_matches` line 135, expand filter line 223, column expression line 247). `_zoned_variables` maps `_show_in_zone`, which passes a `ZettelData` through unchanged, so `data.metadata['deadline']` reads UTC. PRD 00245 added `_zoned_data` for lookup notes; the primary note reuses it. No domain, infrastructure or Rust change. The stored `Zettel` stays untouched.

## Module placement

Edits: `query_zettels_use_case.py` (`_zoned_variables`), `docs/source/bim-query-examples.md` (wording), `CHANGELOG.md` (one `### Fixed` line). One new file: `tests/tools/bim/test_query_primary_data_zone.py`, class `TestPrimaryDataVariableZone` (supersedes the PRD's `test_query.py` placement because that file is 774 lines, limit 800). Four `_zoned_variables` call sites (lines 135, 223, 247, 363).

## Interfaces & contracts

```python
def _zoned_variables(variables: dict[str, Any]) -> dict[str, Any]:
    return {
        key: _zoned_data(item) if isinstance(item, ZettelData) else _show_in_zone(item)
        for key, item in variables.items()
    }
```

`ZettelData` is needed at runtime for `isinstance`: move its import (`query_zettels_use_case.py:26`) out of `TYPE_CHECKING` to the runtime imports; this is mandatory. A column `expr: data` returns the zoned copy; that change is accepted and pinned by a test. `_zoned_data` and `_show_in_zone` are unchanged. The `field: data` column path (`_show_in_zone(_get_field(...))`) is unchanged and keeps the raw `ZettelData`. A metadata key named `data` is a plain dict or value, not a `ZettelData`, so it takes the `_show_in_zone` branch.

## Data flow

`_zettel_variables(zettel)` builds the dict, `variables["data"]` is the stored `zettel.data`. `_zoned_variables` replaces it with a fresh `ZettelData` whose metadata and reference are zoned; the evaluator reads that copy. The stored note is never written.

## Reuse inventory

- `_zoned_data` (same file, line 293): builds the zoned copy.
- `_show_in_zone` (line 307): other values.
- Searches: `rg "_zoned_data|_zoned_variables|_zettel_variables" src` found only this file; no other `ZettelData` zone helper exists.

## Alternatives considered

1. Smallest diff: handle `ZettelData` inside `_show_in_zone`. Rejected: it also runs on `field: data` columns and expression results, and a `field: data` column (raw per the PRD) is among them.
2. Chosen: one `isinstance` branch in `_zoned_variables`, about 4 lines, scoped to expression variables.
3. Remove `data` from `_zettel_variables`. Rejected: breaks existing expressions that read `data`.

## Risks & edge cases

- Copy cost: doubles the metadata zoning work per evaluation (flattened keys plus `_zoned_data`), built only when the variable is a `ZettelData`. A lazy view is the escape hatch.
- Lookup-pool filters (`_resolve_lookup_pools` via `_matches`) also read the zoned `data`.
- `_compute_lookup_context` also calls `_zoned_variables(_zettel_variables(zettel))`, so lookup match expressions see the zoned `data` too (consistent).
- Mutation of the copy never reaches the stored note.
- Likely next changes: a lazy `ZettelData` view; zoning `sections`. Neither is boxed in.

## Test strategy outline

In `TestQueryConfiguredZone` with `@ZONES` (Prague 2026-12-01 23:30 UTC gives 2026-12-02, Chicago 2026-12-02 03:00 UTC gives 2026-12-01), metadata key `deadline`:

- column `str(data.metadata['deadline'])[:10]` equals the zone day.
- filter `str(data.metadata['deadline'])[:10] == '<zone day>'` keeps the row.
- `field: data` column still holds a `ZettelData` whose `metadata['deadline']` is the UTC instant.
- Fail-first: the expression and filter tests fail on HEAD.
- expand filter and lookup `match` expression reading `data.metadata['deadline']` show the zone day; a column `expr: data` returns a copy with the zone day.
- Assertions use identity, since aware datetimes compare equal by instant: `field: data` column `row['data'] is note.get_data()`; `expr: data` column `row['copy'] is not note.get_data()` plus `str(row['copy'].metadata['deadline'])[:10] == day`; after the run `note.get_data() is original_data` and `metadata['deadline'] is instant`.
- One mutation test: expression `data.metadata.update(x=1)` and `data.sections.append(('s','t'))` leave the stored note unchanged (a behavior change from the old shared reference, intended).
- Helpers: `from tests.tools.bim.test_query import ZONES, _deadline_note, _lookup, _run_with_lookup` (verify names). If the new file fails when run alone under importlib mode, move the builders to a helper module (precedent `tests/tools/bim/create_note_helpers.py`). Run the new file alone and with `tests/tools/bim`.
- Docs: put the primary-note `data` sentence and the `field: data` stays-raw sentence at `docs/source/bim-query-examples.md` lines 556-560 (all expression contexts); keep 667-669 consistent.

## Review log

Dispatch 1 and 2 non-blockers adopted: test placement, identity asserts, mutation test, docs target, import made mandatory. Copy cost measured by dispatch 2: about 4 us per evaluation (+45% variable build), accepted per PRD Risks.

dispatch 1 (claude): cardinal-sin 0, blocker 0, non-blocker 5, question 2
dispatch 2: codex unavailable (codex_probe unhealthy, nested dispatch refused under Seatbelt), Claude fallback (autopilot:eve, separate context)
dispatch 2 (claude-fallback): cardinal-sin 0, blocker 0, non-blocker 5, question 1
Dispatch 3 not run (no blocker found).
