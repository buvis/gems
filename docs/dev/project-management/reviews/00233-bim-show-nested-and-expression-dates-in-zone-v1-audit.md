# Decision Audit Log: 00233-bim-show-nested-and-expression-dates-in-zone-v1

PRD: `00233-bim-show-nested-and-expression-dates-in-zone-v1.md`
Started: 2026-11-30T15:05:14Z
Completed: 2026-11-30T15:05:14Z
Autonomous: 3  |  Deferred: 3  |  Doubts: 0

### [autonomous] 2026-11-30T15:05:14Z

**Decision**: R1 (Alice, medium): expression columns copy lookup pool lists once per row

**Choice**: discard (ledger: single-voice)

**Rationale**: Cycle 1 decision gate: true, but PRD Risks accepts the per-column variable copy; the shallow list rebuild is smaller than the existing per-row match evaluation

### [autonomous] 2026-11-30T15:05:14Z

**Decision**: R5 (Bob, low): no test for a nested plain value in _serialize_value

**Choice**: discard (ledger: single-voice)

**Rationale**: Cycle 1 decision gate: PRD sets no contract for nested plain values and no note value type has a plain attribute

### [autonomous] 2026-11-30T15:05:14Z

**Decision**: R2, R3, R4: expression filters, expand filters, lookup match and lookup-note dates still read UTC; docs datetime example raises TypeError on aware dates

**Choice**: defer to follow-up backlog PRD 00243-bim-expression-filters-and-lookups-in-zone-v1, added to the capsule ship gate

**Rationale**: Cycle 1 decision gate: verified true with docs/dev/tmp/check_00233_expr_paths.py; out of 00233 scope (PRD forbids touching _matches and _expand, limits _show_in_zone to lists, tuples and dicts)

### [deferred] 2026-11-30T15:05:14Z

**Decision**: Expression filters still run on UTC values. This covers the `_matches` expr filter (query_zettels_use_case.py:133), the `expand.filter` (query_zettels_use_case.py:221) and the lookup `match` (query_zettels_use_case.py:317). A filter that formats a date, such as `str(date)[:10] == '2026-12-02'`, now picks a different day than the same expression shows as a column. The PRD reason "filters compare instants" holds for operator filters only, not for expression filters that build text.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-30T15:05:14Z

**Decision**: Datetimes read through a lookup zettel (for example `match[0].date`) still reach expressions in UTC. Only values held in dicts, lists and tuples are converted. `_show_in_zone` does not look into `Zettel` objects, and no test pins this limit. The PRD scope names lists, tuples and dicts, so this is not a defect. A one-line note in the PRD or the docs would stop it surprising users.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-30T15:05:14Z

**Decision**: `_show_in_zone` goes only into lists, tuples and dicts. A Zettel object inside the expression variables (a lookup pool list, query_zettels_use_case.py:245) keeps its attributes as they are. So an expression such as `proj[0].date.strftime(...)` still shows UTC, although the PRD says every datetime an expression reads is shown in the zone.

**Choice**: deferred

**Rationale**: deferred by review-close

## Finalize notes (done gate)

- Review converged in cycle 1. The query and serve fixes share one CHANGELOG entry in 9a69108a (history corrected locally before this gate, per commit policy).
- The entire reviewed tree at 87ba8007 is verified unchanged.
- Full suite: 9875 passed, 16 skipped, 1 xfailed.
- The review-generated follow-up is already queued as backlog PRD 00243-bim-expression-filters-and-lookups-in-zone-v1.
