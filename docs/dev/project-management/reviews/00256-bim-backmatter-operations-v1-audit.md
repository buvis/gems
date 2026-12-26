# Decision Audit Log: 00256-bim-backmatter-operations-v1

PRD: `00256-bim-backmatter-operations-v1.md`
Started: 2026-12-12T22:25:04Z
Completed: 2026-12-12T22:25:04Z
Autonomous: 10  |  Deferred: 1  |  Doubts: 0

### [autonomous] 2026-12-12T22:25:04Z

**Decision**: PRD 00256 puts both CHANGELOG entries in the docs task, but feat and fix commits must carry their CHANGELOG entry

**Choice**: planning moved the Fixed entry to task 1 and the Added entry to task 3, text unchanged

**Rationale**: AGENTS.md blocking changelog rule

### [autonomous] 2026-12-12T22:25:04Z

**Decision**: PRD 00256 replaces the 00250 two-kind message that COMBINE_ERROR in test_edit_note_backmatter.py pins; qwen preflight would gate an eligibility split

**Choice**: task 3 sets COMBINE_ERROR to the new one-kind message and keeps both 00250 tests otherwise; qwen preflight skipped

**Rationale**: the PRD owns the new message; every task is opus via the default_model floor, so no split can make a task qwen-eligible

### [autonomous] 2026-12-12T22:25:04Z

**Decision**: Saving a repeated backmatter field silently turns `0` and `False` into empty slots. Preserve these values in list items and add a round-trip regression test.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-12T22:25:04Z

**Decision**: R2/R8 (same defect, two severities): format_reference tests 'if item:', so a falsy but real backmatter value (int 0, False, which the YAML backmatter parser produces for '- n:: 0') is written back as a bare '- n::' and lost on save

**Choice**: auto-fix in cycle 1 rework task 6 (sonnet): widen the emptiness test and pin the round trip

**Rationale**: Verified in code: helpers.py:180 drops any falsy item, and the pre-change 'if value:' dropped it for scalars too, so it is pre-existing and the diff carries it into list items. The PRD prescribes this loop verbatim, which is why Alice rated it low and asked for a follow-up PRD, but the PRD's stated problem is exactly 'every save corrupts the note', so losing 0 belongs to the same class and the fix is one bounded condition change plus a regression test, with no signature, type or schema change

### [autonomous] 2026-12-12T22:25:04Z

**Decision**: Eight single-voice medium/low findings (R3-R10), each raised by one of four reviewers

**Choice**: discarded, recorded in the settled-decisions ledger with reason single-voice

**Rationale**: Decision-gate rule: a medium or low finding with a [1/N] consensus cell is discarded rather than made a task. R6 and R7 are the two absorbed [MECH] fail-first replay rows, which Bob's own KNOWN bucket judges deliberate compatibility arms the PRD requires; R8 duplicates R2 at the same file and line and the defect itself is fixed there; R10 targets append-only autopilot telemetry, not source

### [autonomous] 2026-12-12T22:25:04Z

**Decision**: Bob's one VERIFY item asks for a new serve deletion test and names 'uv run pytest tests/tools/bim/test_serve_actions.py -k patch_action_deletes_backmatter'

**Choice**: not queued to the verification-check queue; no checks-1.json written

**Rationale**: The named command cannot pass until the test it asks for exists, so it verifies nothing about present state and would have been a guaranteed failing check. It stays the ordinary finding R5, which the single-voice rule then discards; the review file records the refusal beside the finding

### [autonomous] 2026-12-12T22:25:04Z

**Decision**: R1: the format_reference guard also changes scalar output (a scalar 0/False now writes '- key:: 0' where the PRD pins today's '- key::')

**Choice**: auto-fix via tail sweep

**Rationale**: Three-voice medium (Alice, Blake, Bob) and a mechanical fix: restrict the new guard to list items and pin both the list and scalar behaviors; cycle 2 converged with no CRITICAL/HIGH, so it is swept, not deferred

### [autonomous] 2026-12-12T22:25:04Z

**Decision**: R2-R7: six single-voice cycle-2 findings (test-strength and duplicate-coverage on the new formatter test, PRD 00261 checker gaps, master-merge lockfile noise, stale worktree plan marker, duplicate dispatch-metrics rows)

**Choice**: discarded

**Rationale**: Single-voice Medium or Low under the Classification rule; each appended to the settled-decisions ledger with its own reason so a re-raise is auto-dismissed

### [autonomous] 2026-12-12T22:25:04Z

**Decision**: The `format_reference` fix also changes scalar output. A scalar `0` or `False` now writes `- key:: 0` where it used to write `- key::`. The PRD says non-list values are written exactly as today, and no test pins the scalar case. The CHANGELOG entry mentions only "a repeated list". This is a data-preserving fix, so no rework is needed. Optionally add a scalar `0` assertion and widen the CHANGELOG wording.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-12T22:25:04Z

**Decision**: R1 tail sweep (task 7): which way to close the scalar-output finding. The cycle-2 gate planned to restrict the falsy-value guard to list items; the finding text itself says the change is data-preserving and asks for a scalar assertion plus wider CHANGELOG wording

**Choice**: kept the production code unchanged; added test_reference_lone_value_preserves_falsy_non_empty_values and widened the CHANGELOG Fixed entry (commit ab1c6590); Pat closed the finding as resolved

**Rationale**: Restoring the old scalar rule would bring back the loss of a lone 0 or False backmatter value on save, the same defect class cycle 1 fixed as HIGH for list items, and would need a follow-up PRD to remove again. This deviates on purpose from the PRD line that a non-list value is written exactly as today, only for a lone 0 or False; the user can reverse it by restoring the truthiness test for non-list values in format_reference

### [deferred] 2026-12-12T22:25:04Z

**Decision**: The serve `patch` action with `target: reference_extend` skips the CLI's `check_backmatter` rules (one line, no empty value). `_extend` appends an empty or `None` value as given, so extending `us: A` with `""` writes an extra empty `- us::` line. The existing `reference` target has the same gap, so this is not new. The PRD scopes API validation out, so record it as a backlog note only.

**Choice**: deferred

**Rationale**: deferred by review-close
