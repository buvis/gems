# Decision Audit Log: 00248-bim-date-range-remaining-surfaces-v1

PRD: `00248-bim-date-range-remaining-surfaces-v1.md`
Started: 2026-12-10T18:57:24Z
Completed: 2026-12-10T18:57:24Z
Autonomous: 5  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-10T18:57:24Z

**Decision**: design approach for 00248

**Choice**: per-site try/except ValueError guards (C1-C10) following CommandEditNote; no shared helper

**Rationale**: smallest diff; each site reports through a different channel; 12 non-blockers and 4 questions recorded in the design Review log

### [autonomous] 2026-12-10T18:57:24Z

**Decision**: `test_cancel_exits` has no assertion that the create app exits. It only proves the code does not raise.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-10T18:57:24Z

**Decision**: `test_cancel_exits` has no assertion that the edit app exits. It only proves the code does not raise.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-10T18:57:24Z

**Decision**: R1 (HIGH, Bob): Jira adapter construction contacts Jira before the date pre-flight

**Choice**: discarded with a verified reason; docs and CHANGELOG wording tightened to 'before it creates or updates a Jira issue'

**Rationale**: contract obeyed: PRD feature text and tests define the pre-flight as no issue create or update; design Review log accepted the read-only handshake; backlog PRD 00211 specifies adapter construction at the start of execute

### [autonomous] 2026-12-10T18:57:24Z

**Decision**: R10 (LOW, Bob): a missing -Q query file raises FileNotFoundError in resolve_query_paths

**Choice**: fixed directly by the coordinator with a fail-first regression test (console.panic, as the bim query handler does)

**Rationale**: single-voice row that the tail sweep refuses, but verified real and user-visible (traceback); a fix now is smaller than a follow-up PRD
