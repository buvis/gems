# Decision Audit Log: 00232-zettel-date-only-origin-v1

PRD: `00232-zettel-date-only-origin-v1.md`
Started: 2026-11-30T14:40:38Z
Completed: 2026-11-30T14:40:38Z
Autonomous: 7  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-11-30T14:40:38Z

**Decision**: design approach for date-only origin

**Choice**: CalendarDate datetime subclass + appended YamlValue::CalendarDate variant; formatter writes a bare date only for a CalendarDate still at local midnight (guard beyond PRD: Python 3.8+ arithmetic keeps the subclass)

**Rationale**: keeps sort/filter/id unchanged; guard prevents cutting a computed time to a date. codex dispatches 2-3 refused nested dispatch (exit 3), Claude opus fallback recorded in design Review log

### [autonomous] 2026-11-30T14:40:38Z

**Decision**: Review cycle 1 R1 [2/3] medium: yaml_value_to_py is 61 lines (pybridge.rs:15-75), CalendarDate arm repeats the DateTime arm's UTC setup

**Choice**: tail sweep fix: one shared helper for the UTC conversion and timezone.utc lookup, each arm keeps its constructor; rebuild and codesign _core

**Rationale**: cycle 1 converged (no CRITICAL/HIGH); medium raised by two reviewers with a clear mechanical fix; coordinator counted 61 lines against the 50-line limit

### [autonomous] 2026-11-30T14:40:38Z

**Decision**: Review cycle 1 R2 [2/3] medium: formatter guard local.time() == time() saves a date-only value on a DST-gap day (Havana 2026-03-08) as 2026-03-08T01:00:00-04:00

**Choice**: tail sweep fix: guard becomes isinstance(value, CalendarDate) and value == calendar_date(local.date()); keep the design guard for a zone change after read and for replace(hour=...); add a Havana parser-to-formatter test

**Rationale**: reproduced in docs/dev/tmp/check_00232_dst_gap.py; the PRD wants a bare date for every CalendarDate, while the PRD literal would write another day (moving the instant) after a zone change, so the recorded cycle-0 design guard stays and only the gap case changes

### [autonomous] 2026-11-30T14:40:38Z

**Decision**: Review cycle 1 R3 [1/3] low: assumptions.md rewrite drops the 00165, 00228 and 00229 entries

**Choice**: discard, ledger entry (single-voice)

**Rationale**: single-voice low; also false: work/references/attempt-logging.md:119 makes the ledger per-plan and the first task replaces it; earlier entries stay in git at c482b31e

### [autonomous] 2026-11-30T14:40:38Z

**Decision**: `yaml_value_to_py` grows from 38 to 61 lines, over the 50-line limit. The new `CalendarDate` arm repeats the `DateTime` arm's UTC conversion and `datetime.timezone.utc` lookup. The design allows a shared helper when both arms use the extraction, so move the UTC-field and tzinfo extraction into one helper and keep each arm to the constructor call

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-30T14:40:38Z

**Decision**: The formatter keeps a time-of-day check that the spec removes. The spec says `_datetime_text` returns `to_naive_timezone(value).date().isoformat()` for any `CalendarDate`. The code instead writes a bare date only when `isinstance(value, CalendarDate) and local.time() == time()`. A `CalendarDate` that does not show as 00:00 in the active zone is therefore saved with an offset. That happens when the zone changed after the read, and on a day whose local midnight does not exist, such as Havana on 2026-03-08. `test_calendar_date_keeps_midnight_that_does_not_exist` shows `calendar_date()` builds exactly this value. A date-only note on such a day loses its bare-date form on save. The instant survives. The extra tests `test_calendar_date_off_local_midnight_is_saved_with_offset` and `test_calendar_date_read_in_another_zone_keeps_its_instant` pin the deviation. I found no note of an owner decision for it. The guard may be safer than the spec's literal text, but it departs from the "Save by origin" behavior.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-11-30T14:40:38Z

**Decision**: Tail-sweep task bodies for review cycle 1 R1 and R2

**Choice**: task-set-body on tasks 6 and 7: decided fix direction, regression test, build and commit notes added above the verbatim findings block

**Rationale**: spec-transmission guard: R2's finding text alone reads as removing the guard, which would break the zone-change and replace() instant guarantees the gate kept; the verbatim findings block is unchanged

### [autonomous] 2026-11-30

**Decision**: Record controller verification before finalize

**Choice**: Official review converged; rework tasks 6 and 7 passed. Last full suite log at the reviewed source: 9872 passed, 16 skipped, 1 xfailed, exit 0. Final fix commit 090d8ed1 (year-one safety change folded into the unpushed DST-gap fix with its CHANGELOG entry, same commit). The complete pre-correction tree of aa93dace is identical after the local history-only change.

**Rationale**: user instruction for this finalize; verified by the root controller, not re-run in this done-gate session.
