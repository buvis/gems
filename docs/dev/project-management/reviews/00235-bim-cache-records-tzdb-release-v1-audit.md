# Decision Audit Log: 00235-bim-cache-records-tzdb-release-v1

PRD: `00235-bim-cache-records-tzdb-release-v1.md`
Started: 2026-11-30T15:41:46Z
Completed: 2026-11-30T15:41:46Z
Autonomous: 2  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-11-30T15:41:46Z

**Decision**: R1 (cycle 1): new test line scanner.rs:750 is 101 columns, over the rustfmt default

**Choice**: discard (single-voice), ledger entry written

**Rationale**: Bob only; verified true, but cargo fmt --check is no gate and scanner.rs already has older rustfmt drift from 00165 (lines 564, 571); style-only test line

### [autonomous] 2026-11-30T15:41:46Z

**Decision**: R2 (cycle 1): Python ZoneInfo and Rust chrono-tz can use different IANA releases, so offsets can differ after a rule change

**Choice**: discard (single-voice, settled), ledger entry written

**Rationale**: Bob only, marked KNOWN; settled by the 00165 design Timezone data compatibility policy (designs/00165-bim-naive-timezone-v1-design.md:224); out of this PRD's Rust-cache scope
