# Decision Audit Log: 00271-bim-import-force-keeps-skipped-input-v1

PRD: `00271-bim-import-force-keeps-skipped-input-v1.md`
Started: 2026-12-27T12:34:28Z
Completed: 2026-12-27T12:34:28Z
Autonomous: 3  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-27T12:34:28Z

**Decision**: R1, R2: with --force, a listed readable destination is protected and an uncheckable listed input refuses the write

**Choice**: discarded

**Rationale**: single-voice; both are the shipped design of 0dab13fa and are pinned by tests in test_import_note_identity.py

### [autonomous] 2026-12-27T12:34:28Z

**Decision**: R3, R4: without --force, a symlink loop or a transient read failure can change which warning is shown

**Choice**: discarded

**Rationale**: single-voice; only the wording differs, the destination is never overwritten without --force

### [autonomous] 2026-12-27T12:34:28Z

**Decision**: R5: the two force tests pass against the base revision

**Choice**: discarded

**Rationale**: single-voice; they pin behavior that 0dab13fa already shipped; the no-force test fails on the base as intended
