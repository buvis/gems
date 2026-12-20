# Decision Audit Log: 00247-bim-date-range-errors-v1

PRD: `00247-bim-date-range-errors-v1.md`
Started: 2026-12-07T23:18:02Z
Completed: 2026-12-07T23:18:02Z
Autonomous: 5  |  Deferred: 2  |  Doubts: 0

### [autonomous] 2026-12-07T23:18:02Z

**Decision**: design approach for 00247 date-range errors

**Choice**: Contextual ValueError in to_naive_timezone; CommandQuery and CommandEditNote map it to a failed CommandResult; serve _run_query and get_zettel raise HTTPException(422). Edit TUI preview, show/format/archive/import, -Q/-q selection and query TUI refresh recorded as residual leaks in the design Risks.

**Rationale**: one message source and existing failure surfaces, no new exception class; design review ran 3 dispatches and fixed 2 blockers; codex sandbox failed so dispatches 2-3 used the Claude fallback

### [autonomous] 2026-12-07T23:18:02Z

**Decision**: R9 single-voice: assumptions ledger commit 024ae9a3 deleted the 00246/00237/00158/00196 sections

**Choice**: swept with the cycle-1 tail despite one voice

**Rationale**: coordinator verified with git show ecce349c; deleting durable records is not reviewer noise; fix is additive only

### [autonomous] 2026-12-07T23:18:02Z

**Decision**: PRD acceptance command no longer reaches the command test. `test_query_date_range_returns_failed_result` moved to the new `tests/tools/bim/test_query_date_range.py` (to keep `test_query.py` under 800 lines, per the assumptions ledger). `rg date_range tests/tools/bim/test_query.py` finds nothing, so `pytest tests/tools/bim/test_query.py tests/tools/bim/test_serve_queries.py tests/tools/bim/test_serve_zettels.py -k date_range` runs no query-command case. It still exits 0 through the other two files. The design also named `test_query.py::TestQueryConfiguredZone`, and that class name now exists in two modules. Fix: record the deviation in the PRD, or add the new file to the acceptance command

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-07T23:18:02Z

**Decision**: Duplicated test helper. `_zettel` in `tests/tools/bim/test_query_date_range.py:21` and `_note` in `tests/tools/bim/test_serve_queries.py:480` are the same builder (`ZettelData`, id/title/date metadata, `Zettel(..., from_rust=True)`). `tests/tools/bim/test_query.py:44` already has a similar `_zettel`. Move one copy into `tests/tools/bim/date_range_cases.py`, which both files already import

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-07T23:18:02Z

**Decision**: The new `ValueError` capture in `CommandQuery.execute` and `_run_query` is broader than date range. Spec and expression `ValueError`s, `UnicodeDecodeError` and pydantic `ValidationError` (both `ValueError` subclasses) now return a failed result or HTTP 422, where they were a traceback or HTTP 500 before. The design records this as intended. The CHANGELOG line does not mention the status change for query-spec errors, which is a public API change in `exec_query` and `exec_adhoc`. Add a few words, or accept this as documented in the design only

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [deferred] 2026-12-07T23:18:02Z

**Decision**: The residual leaks are recorded only in the design doc, not in a backlog PRD. Outside this fix, a boundary date still raises a traceback or HTTP 500 in the edit TUI preview, in show/format/archive/import and their serve /actions/* routes, and in the -Q/-q path selection and query TUI refresh. Create that PRD before the branch ships

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-12-07T23:18:02Z

**Decision**: Other to_naive_timezone callers outside the spec's scope now raise ValueError instead of OverflowError and remain unmapped: create_note.py:111 and create_note.py:134

**Choice**: deferred

**Rationale**: deferred by review-close
