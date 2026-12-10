# Decision Audit Log: 00245-bim-lookup-note-data-dates-in-zone-v1

PRD: `00245-bim-lookup-note-data-dates-in-zone-v1.md`
Started: 2026-11-30T18:26:49Z
Completed: 2026-11-30T18:26:49Z
Autonomous: 4  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-11-30T18:26:49Z

**Decision**: R1: test asserts the ZONES fixture constant instant.tzinfo is timezone.utc (tests/tools/bim/test_query.py:592)

**Choice**: discard (cycle 1), ledgered

**Rationale**: single-voice (Alice); harmless, identity asserts carry the test

### [autonomous] 2026-11-30T18:26:49Z

**Decision**: R2: mutation test could also assert the copy's metadata and sections are new objects (tests/tools/bim/test_query.py:614)

**Choice**: discard (cycle 1), ledgered

**Rationale**: single-voice (Alice); optional, test fails at base per replay

### [autonomous] 2026-11-30T18:26:49Z

**Decision**: R3: stored-list check uses == on aware datetimes, so an in-place zone rewrite would pass (tests/tools/bim/test_query.py:612)

**Choice**: discard (cycle 1), ledgered

**Rationale**: single-voice (Bob, Claude fallback); true, but _show_in_zone always builds new containers and identity asserts pin the stored note

### [autonomous] 2026-11-30T18:26:49Z

**Decision**: R4: design doc lines 11 and 69 describe __getattr__ and a lambda/branch pair, not the built property/method

**Choice**: discard (cycle 1), ledgered

**Rationale**: single-voice (Bob, Claude fallback); the doc's contract section and review log record the built shape
