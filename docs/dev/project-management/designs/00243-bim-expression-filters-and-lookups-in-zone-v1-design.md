# Design: 00243 expression filters and lookups read dates in the configured zone

## Architecture fit

All code lands in the zettel application layer, `src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py` (321 lines). PRD 00233 put `_show_in_zone` there and applied it to expression columns in `_project`. Three evaluator call sites skip it: `_matches` (`f.expr`), `_expand` (`expand.filter`) and `_compute_lookup_context` (`lookup.match`). A fourth gap: `_show_in_zone` walks list, tuple and dict, so a `Zettel` inside a lookup list reaches the expression untouched and `kanban[0].date` stays UTC. The domain entity import is a legal inward dependency (application depends on domain). Serve routes (`_serialize_value`) only serialize result rows, which are already converted, so they do not change.

## Module placement

Edit only existing files:

- `src/lib/buvis/pybase/zettel/application/use_cases/query_zettels_use_case.py`: add `_ZonedZettel` and `_zoned_variables`, extend `_show_in_zone`, call `_zoned_variables` at the three filter sites and in `_project`.
- `tests/tools/bim/test_query.py`: new tests in `TestQueryConfiguredZone`.
- `docs/source/bim-query-examples.md` line 542: `datetime.datetime.now(datetime.timezone.utc)`.
- `CHANGELOG.md`: one line under `### Fixed` in `[Unreleased]`.

## Interfaces & contracts

```python
class _ZonedZettel:
    """Read-only view of a Zettel whose attribute reads return values in the configured zone."""
    def __init__(self, zettel: Zettel) -> None: ...   # stores it in self._zettel via object.__setattr__
    def __getattr__(self, name: str) -> Any: ...      # return _show_in_zone(getattr(self._zettel, name))
    def __repr__(self) -> str: ...                    # f"_ZonedZettel({self._zettel!r})"
    # __slots__ = ("_zettel",); __setattr__ raises AttributeError (read-only);
    # __getattr__ raises AttributeError for "_zettel" and dunder names (no recursion on copy).
    # Scope: Zettel properties only. `.data`/`get_data()` stay raw, as the primary note's data does under 00233.

def _zoned_variables(variables: dict[str, Any]) -> dict[str, Any]:
    return {key: _show_in_zone(item) for key, item in variables.items()}

def _show_in_zone(value: Any) -> Any: ...
    # new first branch after the datetime branch: isinstance(value, Zettel) -> _ZonedZettel(value)
```

`Zettel` is imported at runtime (`from buvis.pybase.zettel.domain.entities.zettel.zettel import Zettel`), moved out of the `TYPE_CHECKING` block. Call sites:

- `_matches`: `evaluator(f.expr, _zoned_variables(variables))`.
- `_expand`: `evaluator(expand.filter, _zoned_variables(variables))`.
- `_compute_lookup_context`: compute `zoned_primary = _zoned_variables(primary_vars)` once before the candidate loop; evaluate `lookup.match` on `{**zoned_primary, lookup.name: _show_in_zone(candidate)}`.
- `_project`: replace the inline dict comprehension with `_zoned_variables(variables)`.

`ctx[lookup.name]` keeps storing raw `list[Zettel]`; the proxy exists only while an expression runs. `_get_field`, `_apply_operator` and the sort helpers are unchanged, so operator filters and sorting compare instants as before. A `_ZonedZettel` does not define `__len__`/`__iter__`: the lookup is the `list` (converted to a list of proxies), so `len(kanban)`, `kanban[0].title` and iteration work. `__getattr__` runs only for names not set on the proxy, and `_zettel` is the only name set.

## Data flow

Raw variables from `_zettel_variables(zettel)` plus the lookup context -> `_zoned_variables` (datetimes to the configured zone via `to_naive_timezone`, Zettel to `_ZonedZettel`, containers rebuilt) -> `evaluator(expr, variables)`. The evaluator result for columns still goes through `_show_in_zone`; filters coerce it with `bool`.

## Reuse inventory

- `_show_in_zone` (same file, line 250): extended, not duplicated.
- `to_naive_timezone` (`zettel/naive_timezone.py`): the one zone conversion.
- Inline conversion in `_project` line 245: replaced by `_zoned_variables`.
- Greps tried: `_show_in_zone`, `_serialize_value`, `to_naive_timezone`, `zone|timezone` in `application/` and `tools/bim/commands/serve`; no other lookup-note wrapper exists.

## Alternatives considered

1. Smallest diff: wrap only the three filter sites with the existing dict comprehension. Leaves `kanban[0].date` UTC, so it fails a Must have.
2. Chosen: `_ZonedZettel` proxy created inside `_show_in_zone`. About 12 added lines, no change to `Zettel`, `get_data()` or the stored lookup context.
3. Add a zone-aware `date` property on `Zettel` itself. Changes the domain entity for every caller (serve, TUI, writers) and breaks callers that need the instant. Rejected.

The extra size over option 1 is the proxy; it buys the lookup-note requirement.

## Risks & edge cases

- Proxy hides `Zettel` type: `isinstance(kanban[0], Zettel)` is false inside an expression. Acceptable; expressions read attributes.
- Methods read through the proxy return raw results, for example `kanban[0].get_data()` returns UTC data. The PRD scopes attribute reads; list as non-blocking.
- Naive back-matter datetimes gain the configured zone before a filter runs (accepted by the PRD).
- Next changes: serve-side lookups would reuse `_show_in_zone`; a `get_data` proxy would extend `_ZonedZettel`. Nothing here blocks either.
- A property that raises still raises through `__getattr__`; `AttributeError` for a missing name is preserved.

## Test strategy outline

In `TestQueryConfiguredZone` (Prague and Chicago, parametrized): `expr` filter on the shown day; `expand.filter` on a list of that date; lookup `match: "other.date.date() == date.date()"` with a candidate whose day matches only in the zone (Prague primary 2026-12-01 23:30 UTC, candidate 2026-12-02 10:00 UTC; Chicago primary 2026-12-02 03:00 UTC, candidate 2026-12-01 18:00 UTC), plus a same-instant pair; lookup-note column `str(other[0].date)[:10]`; operator filter `date: {gt: <instant>}` unchanged. The four behavior tests (expr, expand.filter, match, lookup-note column) must fail on the pre-change code (fail-first); the operator-filter test is a regression guard. Docs: one line in `bim-query-examples.md` saying lookup notes are read-only views whose properties show dates in the configured zone. Docs example: a test or check that `datetime.datetime.now(datetime.timezone.utc) - date` evaluates on an aware note date.

Plan additions from review (non-blocking, adopted): name the Chicago instant per behavior test (2026-12-02 03:00 UTC); add a negative `match` pair (same UTC day, different zone day, excluded); the lookup source `filter.expr` also changes via `_resolve_lookup_pools` -> `_matches`, add one test; add a named test running the exact docs expression `(datetime.datetime.now(datetime.timezone.utc) - date).days if date else None` as a column; update `bim-query-examples.md` lines 555 and 661 to say lookup notes are views whose properties show dates in the configured zone and `.data`/`get_data()` stay raw. Alternative 4 (rejected): namespace built from zoned `_zettel_variables(candidate)` runs every property getter for N x M pairs and drops methods. "Read-only" means attribute assignment is blocked; the shared `ZettelData` stays mutable as before.

## Review log

dispatch 1 (claude): cardinal-sin 0, blocker 0, non-blocker 5, question 1
dispatch 2: codex unavailable (codex-run.sh exit 3: refusing nested dispatch), Claude fallback with a separate subagent
dispatch 2 (claude-fallback): cardinal-sin 0, blocker 0, non-blocker 7, question 1
Deferred scope note: lookup-note `.data`/`get_data()` dates stay in UTC (PRD Must have names "a datetime read through a lookup note"); recorded as a follow-up backlog PRD at the end of build if the review lens asks for it.
dispatch 3 not run (dispatch 2 found no blockers).
