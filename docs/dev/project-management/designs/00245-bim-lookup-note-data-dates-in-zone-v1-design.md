# Design: 00245 bim lookup note `.data` and `get_data()` dates in zone

## Architecture fit

Lands in the zettel application layer only: `_ZonedZettel`, the read-only view the query use case wraps around lookup notes (`src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py`). `__getattr__` runs every attribute read through `_show_in_zone`; `_show_in_zone` recurses lists, tuples and dicts but passes a `ZettelData` dataclass through unchanged. `Zettel.data` (property) and `Zettel.get_data()` (method, returns the same `ZettelData`) therefore leak UTC. No domain, infrastructure or Rust change. The stored `Zettel` and `ZettelData` stay untouched (the view builds copies).

## Module placement

Edits only:

- `src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py`: `_ZonedZettel.__getattr__` plus one module-level helper `_zoned_data`.
- `tests/tools/bim/test_query.py`: new tests in `TestQueryConfiguredZone`.
- `docs/source/bim-query-examples.md`: lines 558-559 and 666-667 drop the "stay raw (UTC)" wording.
- `CHANGELOG.md`: one `### Fixed` line under `[Unreleased]`.

No new files.

## Interfaces & contracts

```python
def _zoned_data(data: ZettelData) -> ZettelData:
    """Return a copy of data whose metadata and reference show every datetime in the configured zone."""
    return dataclasses.replace(
        data,
        metadata=_show_in_zone(data.metadata),
        reference=_show_in_zone(data.reference),
        sections=list(data.sections),
    )
```

`_ZonedZettel` gains a property and a method (class attributes win over `__getattr__`, which stays unchanged); `ZettelData` is imported under `TYPE_CHECKING`, `import dataclasses` at module level:

```python
@property
def data(self) -> ZettelData:
    return _zoned_data(self._zettel.data)

def get_data(self) -> ZettelData:
    return _zoned_data(self._zettel.get_data())
```

`sections` is a shallow list copy (tuples of str, no datetimes) so appending to it cannot reach the stored note; `file_path` is an immutable str. `_unwrap_zoned` is unchanged: a column expression returning `other[0].data` yields the zoned copy (a derived value, same as any other zoned date a column returns); returning the note itself still yields the stored `Zettel`.

Nothing is cached: each read builds a fresh copy (lazy, per attribute read).

## Data flow

Lookup resolves candidates; `_show_in_zone(candidate)` wraps each as `_ZonedZettel`. Expression `other[0].data.metadata['deadline']` -> `_ZonedZettel.data` -> `_zoned_data(stored.data)` -> new `ZettelData` with `metadata` rebuilt by `_show_in_zone` (datetimes through `to_naive_timezone`) -> subscripted. `other[0].get_data()` -> `_ZonedZettel.get_data` -> same copy. The view's `.data` and `.get_data()` never write the stored note.

## Reuse inventory

- `_show_in_zone` (same file, line ~288): recursive zone conversion; reuse for metadata and reference.
- `to_naive_timezone` via `_show_in_zone`: the single zone rule.
- `dataclasses.replace`: stdlib shallow copy of a dataclass with field overrides.
- Searches run: `rg "_ZonedZettel|_show_in_zone|def get_data|def data"` found the above; a review search over `src/lib/buvis/pybase/zettel` and `src/tools/bim` found no `ZettelData` copy helper and no subclass (only `copy.deepcopy` in `src/tools/bim/tui/edit_note.py`, tool layer, not usable from lib).

## Alternatives considered

1. Smallest diff: handle `ZettelData` in `_show_in_zone` itself (one `isinstance` branch, no `__getattr__` change). Rejected: `_show_in_zone` also converts column values and expression results, so any column holding a `ZettelData` would silently change zone; and `get_data` (a bound method) still passes through, needing the `__getattr__` branch anyway.
2. Chosen: explicit `data`/`get_data` branches in `_ZonedZettel` plus `_zoned_data`. About 12 lines, scoped to the lookup view, matches the PRD wording.
3. Eager zoned copy of the whole note at wrap time. Rejected: copy cost per candidate even when `.data` is never read (PRD Risks: read lazily).

## Risks & edge cases

- Cost: `other.data` is now a fresh copy per read (measured by review: about 4 microseconds per read on 22 keys, 5.5x on a 200x500 match loop of `other.data.metadata[...]`); `other[0].data is other[0].data` becomes False. Accepted; the next change (a lazy `ZettelData` view) removes it.
- Datetime in `reference` or nested lists/dicts of metadata: `_show_in_zone` recurses them.
- Naive datetimes: handled by `to_naive_timezone` exactly as for the primary note.
- Mutation through the copy: `other[0].data.metadata[...] = x` changes the copy only; the stored note stays untouched (a behavior change from the old shared reference, intended by "read-only").
- Next likely changes: a `ZettelData` view class instead of copies; zoning `sections`. The lambda/branch pair does not box either in.

## Test strategy outline

In `TestQueryConfiguredZone`, `@ZONES` (Prague 2026-12-01 23:30 UTC -> day 2026-12-02; Chicago 2026-12-02 03:00 UTC -> day 2026-12-01), lookup note with metadata key `deadline`:

- column `str(other[0].data.metadata['deadline'])[:10]` equals the zone day.
- column `str(other[0].get_data().metadata['deadline'])[:10]` equals the zone day.
- the stored lookup note's `get_data().metadata['deadline']` after the run is still the UTC instant (identity and value untouched), and `get_data()` outside expressions stays UTC.
- both new column tests fail on HEAD (fail-first).
- stored-note check holds the original `ZettelData` and instant before the run and asserts `note.get_data() is original_data` and `note.get_data().metadata['deadline'] is original_instant` after.
- one test for a `reference` datetime and a list-nested metadata datetime read through `.data`; one test that expressions `other[0].data.metadata.update(x=1)` and `other[0].data.sections.append(('s', 't'))` (expressions, not statements) leave the stored note unchanged.
- Keep the added tests compact (one `@ZONES` test with the `.data` and `get_data()` columns plus the stored-note identity asserts; one test for reference, nesting and mutation) so `test_query.py` (708 lines) stays under 800.
- Docs replacement sentence for `docs/source/bim-query-examples.md`: `.data` and `get_data()` return a copy with dates in the configured zone (a note's custom keys read the same zone as the primary note's keys).

## Review log

Out of scope, recorded for a backlog PRD: the PRIMARY note's `data` variable (a property exposed by `_zettel_variables`) and a `field: data` column stay raw UTC; only the flattened metadata keys are zoned. Copy cost per read judged acceptable (PRD Risks). `other[0]._zettel` reaches the stored note: pre-existing slot access, not changed here.

dispatch 1 (claude): cardinal-sin 0, blocker 0, non-blocker 5, question 2
dispatch 2: codex unavailable (codex-run.sh exit 3 under Seatbelt), Claude fallback (autopilot:eve, separate context)
dispatch 2 (claude-fallback): cardinal-sin 0, blocker 0, non-blocker 7, question 1
Dispatch 2 adopted: property + method instead of lambda, mutation test as expressions, imports stated, compact tests, docs replacement sentence. Not fixed (non-blockers): other[0].migrate() style bound-method calls still mutate the stored note (pre-existing). Alternative 1 stands: PRD line 17 keeps field columns raw. Dispatch 3 not run (no blocker found).
