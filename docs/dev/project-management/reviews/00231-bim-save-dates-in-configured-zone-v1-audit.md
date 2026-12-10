# Decision Audit Log: 00231-bim-save-dates-in-configured-zone-v1

PRD: `00231-bim-save-dates-in-configured-zone-v1.md`
Started: 2026-11-30T13:24:04Z
Completed: 2026-11-30T13:24:04Z
Autonomous: 2  |  Deferred: 2  |  Doubts: 0

### [autonomous] 2026-11-30T13:24:04Z

**Decision**: R2 docs sentence omits the LMT rule (bim.rst:59)

**Choice**: discard

**Rationale**: single-voice (Bob only); verified true but narrow: only LMT dates before 1891 are saved in UTC, and the sentence is the PRD's verbatim text; ledgered

### [autonomous] 2026-11-30T13:24:04Z

**Decision**: Cycle 1 converged; tail sweep skipped

**Choice**: converge

**Rationale**: no unresolved CRITICAL/HIGH and gate --assert-constraint-met exit 0; R1 and R3 are settled deferrals with owner PRDs 00232 and 00242, R2 is single-voice, so the sweep selects zero rows

### [deferred] 2026-11-30T13:24:04Z

**Decision**: `_datetime_text` calls `to_naive_timezone(value)` twice. `local` is already computed on line 63, so line 66 can read `result = local.replace(microsecond=0)`. This keeps behavior and avoids a second zone conversion. The PRD gave the line text verbatim, so this is a simplification and not a defect.

**Choice**: deferred

**Rationale**: owned by ordered PRD 00232-zettel-date-only-origin-v1: it deletes local and rewrites this line to one to_naive_timezone call per path; PRD 00231 dictates line 66 word for word, so a fix now would be undone

### [deferred] 2026-11-30T13:24:04Z

**Decision**: The same host-zone rendering still exists in the note templates. `project.py` and `meeting_minutes.py` take `datetime.now().astimezone()` and write `now:%Y-%m-%d` into the title or task text. The saved `date` now follows `id_naive_timezone`, so on a host in another zone the text date can differ from the saved date

**Choice**: deferred

**Rationale**: out of 00231 scope (front-matter save only); owned by follow-up backlog PRD 00242-bim-template-dates-in-configured-zone-v1, which gates the branch ship
