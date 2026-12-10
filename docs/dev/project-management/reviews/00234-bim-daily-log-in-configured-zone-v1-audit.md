# Decision Audit Log: 00234-bim-daily-log-in-configured-zone-v1

PRD: `00234-bim-daily-log-in-configured-zone-v1.md`
Started: 2026-11-30T15:27:16Z
Completed: 2026-11-30T15:27:16Z
Autonomous: 4  |  Deferred: 2  |  Doubts: 0

### [autonomous] 2026-11-30T15:27:16Z

**Decision**: R1: the 3 rewritten host-zone tests pass at base on a Prague host (Alice, Bob, mech-check replay)

**Choice**: discarded (cycle 1): by design, ledgered

**Rationale**: PRD Must have 3 rewrites them only for UTC-runner greenness; TestDailyLogZone pins the fix (4 failed at base); a real-clock test under utc_host would not pin it either

### [autonomous] 2026-11-30T15:27:16Z

**Decision**: R4: utc_host is a 6th copy of the TZ-pinning fixture (Bob only)

**Choice**: discarded (cycle 1): single-voice, ledgered

**Rationale**: PRD dictates the fixture text verbatim; sharing the six fixtures touches test trees outside this PRD

### [autonomous] 2026-11-30T15:27:16Z

**Decision**: R5: meeting_minutes.py:35 and project.py:28 still use the host clock zone (Bob only)

**Choice**: discarded (cycle 1): single-voice, out of scope, ledgered

**Rationale**: already owned by backlog PRD 00242-bim-template-dates-in-configured-zone-v1, which gates the branch ship

### [autonomous] 2026-11-30T15:27:16Z

**Decision**: R2+R3: bim.rst daily-log sentence marks the wrong date; archive folder zone undocumented (Bob only, verified true)

**Choice**: deferred (cycle 1) to follow-up backlog PRD 00244-bim-docs-create-zone-wording-v1, added to the capsule ship gate

**Rationale**: verified true docs defects; single-voice Low cannot become a rework task under the gate; batch precedent (00233 -> 00243) routes verified single-voice defects to a ship-gating follow-up PRD

### [deferred] 2026-11-30T15:27:16Z

**Decision**: The new docs sentence puts backticks on the wrong "date". It reads "The daily-note ``date`` and the log time are the note's date". The front-matter key `date` is the note's date, not the daily note's. The line is also 103 characters long, while the paragraph around it wraps near 78.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-11-30T15:27:16Z

**Decision**: The docs do not say that the article archive month folder (`<YYYY>/<YYYYMM>00`) is now picked in the configured zone. The PRD title and its first Must-have requirement include the archive folder, but only the daily-log rule appears in bim.rst.

**Choice**: deferred

**Rationale**: deferred by review-close
