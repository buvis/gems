# Decision Audit Log: 00243-bim-expression-filters-and-lookups-in-zone-v1

PRD: `00243-bim-expression-filters-and-lookups-in-zone-v1.md`
Started: 2026-11-30T17:51:51Z
Completed: 2026-11-30T17:51:51Z
Autonomous: 6  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-11-30T17:51:51Z

**Decision**: R1: test_query_documented_age_expression_returns_days copies the docs expression instead of reading it, so a docs revert would not fail it

**Choice**: tail sweep (fix)

**Rationale**: cycle 1 converged (no critical/high); two voices (Alice, Bob) plus the replay mech-check; actionable and in scope (PRD success metric: the docs example runs on an aware note date)

### [autonomous] 2026-11-30T17:51:51Z

**Decision**: R2: a column that returns a lookup note puts the private _ZonedZettel view in the result row instead of the Zettel

**Choice**: tail sweep (fix)

**Rationale**: cycle 1 converged (no critical/high); two voices (Blake, Bob); verified with docs/dev/tmp/check_00243_view_copy.py; actionable: unwrap the view on the way out of _project

### [autonomous] 2026-11-30T17:51:51Z

**Decision**: R3, R4: the read-only guard of _ZonedZettel has no test, and its __setattr__ override makes copy.copy of a view raise

**Choice**: discard (ledger)

**Rationale**: each row single-voice (Alice; Bob); slots already refuse assignment to other names, nothing on the query path copies a view, and backlog PRD 00245 changes and must pin the .data/get_data() behavior

### [autonomous] 2026-11-30T17:51:51Z

**Decision**: R5, R6: method calls on a lookup note return raw UTC values; the docs say list[Zettel] and read-only views, which overstates read-only

**Choice**: discard (ledger)

**Rationale**: each row single-voice (Blake; Bob); the design scopes the view to properties, the docs state the limit, and backlog PRD 00245 owns get_data() dates and rewrites the same docs lines

### [autonomous] 2026-11-30T17:51:51Z

**Decision**: `test_query_documented_age_expression_returns_days` passes on the pre-change code and does not read the docs line it protects. Reverting the docs example to naive `datetime.datetime.now()` would not fail it. The PRD asks for this named test, so this is only a note. Optionally, load the expression from `docs/source/bim-query-examples.md`.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-30T17:51:51Z

**Decision**: A column expression that returns a lookup note itself (for example `expr: "other[0]"`) now puts a `_ZonedZettel` wrapper in the row, where it used to put the `Zettel`. The wrapper fails `isinstance(x, Zettel)` and has its own `repr`. `_show_in_zone` does not unwrap its own wrapper on the way out, and no test covers this. Dates read through the wrapper are correct, and `.data` and `get_data()` stay raw as documented.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

## Close-out record (done gate)

- Official review converged; two rework tasks passed.
- Full rooted gate at the reviewed source: 9977 passed, 16 skipped, 1 xfailed, exit 0.
- Local history-only correction: the lookup-result unwrapping fix is folded into its primary fix and CHANGELOG entry at 03938127 (same-commit rule). The final tree is identical to reviewed 6781fe1e.
- Review-generated PRD 00245 stays in the ship gate, after 00244.
