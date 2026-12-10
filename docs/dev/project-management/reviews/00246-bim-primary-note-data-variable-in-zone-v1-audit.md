# Decision Audit Log: 00246-bim-primary-note-data-variable-in-zone-v1

PRD: `00246-bim-primary-note-data-variable-in-zone-v1.md`
Started: 2026-11-30T18:50:22Z
Completed: 2026-11-30T18:50:22Z
Autonomous: 4  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-11-30T18:50:22Z

**Decision**: R1 (Blake): new tests live in a new file, not TestQueryConfiguredZone in test_query.py

**Choice**: discard (single-voice), ledgered

**Rationale**: Cycle 1: settled by the design doc (line 9); test_query.py is 774 lines against the 800-line limit

### [autonomous] 2026-11-30T18:50:22Z

**Decision**: R2 (Blake): tests also cover expand filter, lookup match and mutation

**Choice**: discard (single-voice), ledgered

**Rationale**: Cycle 1: the design's test strategy (lines 55, 57) asks for these tests; no production behavior was added

### [autonomous] 2026-11-30T18:50:22Z

**Decision**: R3 (Bob): redundant assert at test_query_primary_data_zone.py:41

**Choice**: discard (single-voice), ledgered

**Rationale**: Cycle 1: true but harmless; the assert on line 40 carries the check

### [autonomous] 2026-11-30T18:50:22Z

**Decision**: R4 (Bob): zoned primary data copy shared across lookup candidates (query_zettels_use_case.py:366)

**Choice**: discard (single-voice), ledgered

**Rationale**: Cycle 1: stored ZettelData stays untouched as the PRD requires; other mutable variables were already shared per primary note; mutating match expressions are unsupported
