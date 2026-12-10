---
prd: docs/dev/project-management/prds/wip/00232-zettel-date-only-origin-v1.md
review: 1
date: 2026-11-30
head_sha: 0c589a446e153a78fd40465a0513eb7fa2969009
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: 9ee1a7a2
  carl: 38c58333
---

# Review: 00232-zettel-date-only-origin-v1

Diff range: `00d53f5654217171b357f774109c6392885b1ae8..0c589a446e153a78fd40465a0513eb7fa2969009`

codex_rung_guard: not fired

## Review Summary

Reviewed: 5 completed tasks
PRDs checked: 00232-zettel-date-only-origin-v1.md
Scope: full review (cycle 1), `review-stage --since work_start_sha` (cycle id `00232-c1-20261130`). Pack: ok. Stage errors: none. Consensus engine: legacy. Tautology check: 99 test functions in 4 files, no `[MECH]` hit. Fail-first replay: 0 touched tests ran at base `00d53f56`; all 4 touched test files fail to collect at base (they import `CalendarDate`, which does not exist there), so every touched test fails against the pre-change code and no replay `[MECH]` line exists. No carry-forward (cycle 1, no earlier checks file).

Mechanical facts: `_datetime_text` 11 lines; `localize_front_matter` 13 lines; `parse_date_text` 32 lines; `calendar_date` 4 lines. The mechanical block covers Python only. Coordinator count for Rust: `yaml_value_to_py` spans `src/rust/src/pybridge.rs:15-75`, 61 lines.

Coordinator checks of the three rows (same HEAD):
- R1: true. `yaml_value_to_py` is 61 lines (`pybridge.rs:15` to `pybridge.rs:75`), over the 50-line limit in the global coding style. The `CalendarDate` arm (`pybridge.rs:54`) repeats the UTC conversion and the `timezone.utc` lookup of the `DateTime` arm (`pybridge.rs:36`). The design contract allowed a shared helper when both arms use the extraction.
- R2: true. A scratch run (`docs/dev/tmp/check_00232_dst_gap.py`, zone `America/Havana`) gives `calendar_date(date(2026, 3, 8))` = `2026-03-08T00:00:00-05:00`, and `_datetime_text` saves it as `2026-03-08T01:00:00-04:00`. Local midnight does not exist that day, so `to_naive_timezone` shows 01:00 and the guard `local.time() == time()` (`helpers.py:64`) fails. A date-only note on such a day changes form on save. The guard itself is a recorded design decision (cycle 0 `autonomous_decisions`): it keeps the instant of a `CalendarDate` read before a zone change or moved with `replace(hour=...)`. The PRD literal (`to_naive_timezone(value).date()`) would write another calendar day in those cases and move the instant. The fix keeps that guard and closes the gap case.
- R3: false. `work/references/attempt-logging.md:119` (Autopilot 0.10.0) says the assumptions ledger is per-plan: the first completed task of a full-plan pass replaces the file. The 00232 build did that. The 00165, 00228 and 00229 entries stay in git history (`git show c482b31e:docs/dev/project-management/meta/assumptions.md`).

Verification-check queue: none written. No Eve lane ran, and the Bob fallback's VERIFY bucket is empty.

### Agent Status
- Alice: ✅ Available (legacy consensus engine, `autopilot:alice`, high effort)
- Blake: ✅ Available (`autopilot:blake`, high effort)
- Bob: ✅ Available through the Claude fallback. `codex-run.sh` exited 3 with `refusing nested dispatch (already inside a CLI agent)`: this session runs under a CLI controller (`CODEX_SESSION_ID` is set), so the wrapper's nested-dispatch guard refuses. Per SKILL.md step 5 (exit 3) and the operator's instruction, a separate Claude subagent (`autopilot:worker-opus`, model opus, high effort) ran Bob's exact inlined prompt. The only edits replaced the sandbox and cat/sed reading instructions with the Read tool (`docs/dev/tmp/bob-fallback-prompt-00232-c1-20261130.md`, built by `docs/dev/tmp/build_bob_prompt_00232.py`). No codex thread id this cycle.
- Carl: ⚠️ Unavailable: `gemini-run.sh` exited 3 with the same nested-dispatch guard refusal. The backend would have been copilot (`mise which copilot` resolves); no backend or model was selected. Exit 3 is a dispatch-guard refusal, not exit 4, so Carl is not latched as permanently unavailable for the batch. A retry would hit the same guard, so none was sent. The `ui` lens is recorded as failed.
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented.

Dispatch rows: both CLI rows (`9ee1a7a2` bob, `38c58333` carl) were ended by hand with `--outcome error --detail "exit 3"`.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟡 | `yaml_value_to_py` grows from 38 to 61 lines, over the 50-line limit. The new `CalendarDate` arm repeats the `DateTime` arm's UTC conversion and `datetime.timezone.utc` lookup. The design allows a shared helper when both arms use the extraction, so move the UTC-field and tzinfo extraction into one helper and keep each arm to the constructor call | src/rust/src/pybridge.rs:54 | 2 | ALICE, BOB |
| R2 | [2/3] | 🟡 | The formatter keeps a time-of-day check that the spec removes. The spec says `_datetime_text` returns `to_naive_timezone(value).date().isoformat()` for any `CalendarDate`. The code instead writes a bare date only when `isinstance(value, CalendarDate) and local.time() == time()`. A `CalendarDate` that does not show as 00:00 in the active zone is therefore saved with an offset. That happens when the zone changed after the read, and on a day whose local midnight does not exist, such as Havana on 2026-03-08. `test_calendar_date_keeps_midnight_that_does_not_exist` shows `calendar_date()` builds exactly this value. A date-only note on such a day loses its bare-date form on save. The instant survives. The extra tests `test_calendar_date_off_local_midnight_is_saved_with_offset` and `test_calendar_date_read_in_another_zone_keeps_its_instant` pin the deviation. I found no note of an owner decision for it. The guard may be safer than the spec's literal text, but it departs from the "Save by origin" behavior. | src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py:64 | 3 | BLAKE, BOB |
| R3 | [1/3] | ⚪ | The rewrite of `docs/dev/project-management/meta/assumptions.md` deletes the 00165, 00228 and 00229 entries (about 113 lines) in a PRD 00232 diff. Confirm these were archived elsewhere. If not, restore them and append the 00232 sections | docs/dev/project-management/meta/assumptions.md:1 | general | ALICE |

## Alice

One medium finding (R1, function size) and one low finding (R3, assumptions ledger rewrite). Rule R12 fails on the 61-line `yaml_value_to_py`.

R1: pass
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: fail
R13: pass

## Blake

One medium finding (R2, the formatter guard departs from "Save by origin" for a `CalendarDate` that is not 00:00 in the active zone). Blake found no other deviation. He confirmed that `CACHE_VERSION` is 6 on the branch and 5 on `origin/master`, and that a narrow parity run (`-k "aware_midnight or naive_id_parity"`) passed 18 with no skip.

B1: fail
B2: pass
B3: pass
B4: pass
B5: pass
B6: pass
B7: pass
B8: pass
B9: pass
B10: pass
B11: pass
B12: pass
B13: pass
B14: pass
B15: fail
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

Claude fallback (see Agent Status). One medium finding (R2: a date-only value on a DST-gap day, such as Havana 2026-03-08, is saved as `2026-03-08T01:00:00-04:00`) and one low finding (R1: the pybridge arms repeat the UTC setup). FIX: R2 (change the guard to `isinstance(value, CalendarDate) and value == calendar_date(local.date())`, and add a Havana formatter test), R1 (one shared helper for the UTC setup). VERIFY: none. KNOWN: none.

R1: pass
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: fail
R10: pass
R11: pass
R12: pass
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

Not run: `gemini-run.sh` exit 3 (nested-dispatch guard, `CODEX_SESSION_ID` set). No backend or model was selected.

Verdict: 3 findings
Tests: 9867 passed, 0 failed, 17 skipped (reused from last-verification.json at 07a33b2)
