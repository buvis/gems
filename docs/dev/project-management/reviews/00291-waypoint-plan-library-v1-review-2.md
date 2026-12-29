---
prd: docs/dev/project-management/prds/wip/00291-waypoint-plan-library-v1.md
review: 2
date: 2026-12-29
head_sha: 9cce869d221548482bdb81639b3e2f018b3eedec
reviewers: alice,blake,bob,eve
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: available
dispatch_rows:
  bob: aedd4210
  carl: 373788eb
---

# Waypoint plan format, second review

Diff range: `fb4592a436c1769d23403f214f6efa694e8a3361..9cce869d221548482bdb81639b3e2f018b3eedec`

codex_rung_guard: fired (6 codex-implemented task(s)); eve unavailable, doubt lens fell back to claude

All 12 tasks were complete. Cycle wp291c2 reviewed changes since cycle 1.
The context pack was available. The static review included the complete code changes,
the changed fixture lines without context, the current modules and Herdr source.
The blind review used a clean source copy with no Git history, plans or review material.

## Alice

Kiro claude-sonnet-5.6 high, attempt 1, sess_e9843bc0-dbd5-45aa-a917-1af10bd86000.

```text
[ALICE] 🟡 The `_Path` prefix tree and `_Group` wrapper add indirection that nothing measured calls for (the reference scans linearly, and its unchanged test file adds no parallel stress case); keep a `list[(step_index, line, lowercased_paths)]` per group, find the first overlapping line with `next(...)` over `covers` in both directions, check adjacency with `earlier[-1]`, and report a singleton with `len(members) == 1` instead of `steps[members.last].line + 1` | File: src/tools/waypoint/domain/plan/parallel.py:83 | Task: 9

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
R12: pass
R13: pass
```

## Blake

Kiro claude-sonnet-5.6 high, attempt 1, sess_3f678893-eb14-4b43-be1d-76daad6455a3.
The attempted reads of Git and project records had no such files in the copy.

```text
[BLAKE] 🟠 The recorded corpus is 96.3 MB by the file reader's measure, just under GitHub's 100 MiB push limit. The driver records the reference's performance test (200,000-character lines, up to 400,000-line plans), and `test_corpus.py:48` loads the whole file at pytest collection. Each new corpus entry, which the PRD requires for every difference found, moves it closer to a rejected push. | File: tests/tools/waypoint/fixtures/reference/plan_corpus.json:1 | Task: Phase 0
[BLAKE] 🟡 The required trap entry for an astral character at position 159 of a `verdict` error is missing. At index 159 the cut leaves a lone surrogate, the filter at line 132 drops the entry, and `test_corpus.py:227` asserts that it is absent. The split-pair result is checked only by a hand-written expectation, not against the reference. | File: tools/lib/waypoint_reference_driver.mjs:66 | Task: Phase 0
[BLAKE] 🟡 `TestLongLines` puts a 3 s wall-clock limit on each case, including `lint` of 400,000 lines in CPython, which parses them twice. The reference set that limit for V8. From the code I expect it to fail or flake on slower CI or under coverage; I did not measure it. | File: tests/tools/waypoint/domain/plan/test_shape_rules.py:336 | Task: Phase 2
[BLAKE] ⚪ The PRD says an export that the test run never calls gets one call with a made-up plan. The driver has no such fallback and throws "Missing reference call" instead, so a new uncalled export stops generation. | File: tools/lib/waypoint_reference_driver.mjs:145 | Task: Phase 0
[BLAKE] ⚪ The traps require `\x1c` to `\x1f` "at the ends of a line", but the driver only appends them at the end. No entry covers them at the start, where JavaScript and Python trimming also differ. | File: tools/lib/waypoint_reference_driver.mjs:53 | Task: Phase 0
[BLAKE] ⚪ `check_compare_waypoint_reference.py` is an extra tool that the PRD does not list. The Phase 2 ruff exit criterion does not name it, and the docs announce "Three developer tools" before describing it as well. | File: tools/lib/check_compare_waypoint_reference.py:1 | Task: Phase 2
[BLAKE] ⚪ The PRD's repository structure lists `domain/plan/__init__.py` under the tests, and the file does not exist. | File: tests/tools/waypoint/domain/plan/__init__.py | Task: Phase 1
[BLAKE] ⚪ The corpus header has an extra `exports` key beyond the three hashes and the Node version that the PRD specifies. | File: tools/lib/waypoint_reference_driver.mjs:146 | Task: Phase 0
[BLAKE] ⚪ `LINE_BREAK` backtracks quadratically on a long run of blanks with no newline, which reaches `retitle`, `add` and `set_wait`. The reference has the same pattern, but CPython will probably be much slower on it, which matters once PRD 00293 passes typed text to these functions. | File: src/tools/waypoint/domain/plan/edit.py:43 | Task: Phase 1
[BLAKE] 🟡 This session had no shell, so pytest, mypy, ruff, the generator's `--check` and the comparison tool did not run. B15 and B16 fail as unverified, not because a failure was seen. The corpus was too large to read, so "no plan of the person" is unchecked. `docs/dev/project-management/plans/next-master.md` is absent here. Reading the port against `plan.js` showed no output difference. | File: N/A | Task: general

B1: fail
B2: fail
B3: pass
B4: pass
B5: pass
B6: fail
B7: pass
B8: pass
B9: pass
B10: pass
B11: pass
B12: pass
B13: pass
B14: pass
B15: fail
B16: fail
B17: pass
B18: pass
B19: pass
```

## Bob

Native OpenAI gpt-6.3-astra high, attempt 1, /root/bob, dispatch aedd4210.
The CLI guard excludes nested Codex launches.

```text
[BOB] 🟡 FIX: Parallel lint has no regression test for the PRD command in a step title, an empty check, or an unfit check. The existing PRD case changes the run declaration, so removing the title check still passes. Add these cases with run: session and assert the exact fault. | File: tests/tools/waypoint/domain/plan/test_parallel.py:102 | Task: 9

R1: fail
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

FIX:
- Parallel lint leaves independent rejection conditions untested — tests/tools/waypoint/domain/plan/test_parallel.py:102 — Add cases for `/autopilot:run-autopilot` in the title and empty, non-ASCII and 301-character checks with a valid session declaration.
VERIFY:
- (none)
KNOWN:
- (none)

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass
```

## Eve

Kiro claude-opus-5.5 high, substitute attempt 1, sess_22574a62-9210-4eda-a4bc-f732a78c4bc7.
Kiro had no Fable model. Claude Code and Copilot had exhausted their quotas.
The substitute received Bob's exact prompt. Only the name changed for consolidation.
The changelog search was an inspection. It was not queued as a project check.
I ran the search and read the two entries under Fixed.

```text
Prior findings: R1, R2 and R4 to R10 are fixed in the scoped diff. R3 and R11 to R25 are settled, and I did not raise them again. I found no regression in the parallel, verdict, number-label, emoji-box or comparison logic when I checked it against the reference `plan.js`.

[BOB] 🟡 In `test_failed_recording_reports_the_hook_and_error`, every case puts a `not ok 2` line in the TAP output. The new `not ok` check therefore stops each run before the generator reads the output data. The `data` cases ("missing input", "truncated output", "extra record") never reach the data checks. The new stderr echo on unexpected driver output (`tools/lib/gen_waypoint_plan_fixtures.py:46`) has no test. An extra record after the corpus is accepted without an error, but the case names say the test covers it. | File: tests/dev/check_gen_waypoint_plan_fixtures.py:21 | Task: 12
[BOB] 🟡 `_Path` is a 20-line prefix tree, and its result depends on a "minimum of `first` and the ancestors' `exact`" rule that is easy to get wrong. The singleton check `members.first == steps[members.last].line + 1` is also indirect. The reference keeps a list of members per group, takes the first member whose paths overlap, and checks `rows.length === 1`. No parallel stress case exists, so a direct port (a member list of `(line, lowered paths)`, `next(...)` with `covers` in both directions, and `len(members) == 1`) gives the same output, is shorter, and mirrors the reference that it must match. | File: src/tools/waypoint/domain/plan/parallel.py:83 | Task: 9
[BOB] ⚪ `parallel` and `runner_lines` are imported inside the `parallel` branch of the test body. The other library names are imported at the top of the module. | File: tests/tools/waypoint/test_spec_examples.py:50 | Task: 9
[BOB] ⚪ The two new CHANGELOG lines list changes to the internal plan library under "Fixed". No command calls `verdict` or `lint` yet (PRDs 00292 and 00293), and parallel lint is new behavior, not a fix. | File: CHANGELOG.md:50 | Task: 10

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
R12: pass
R13: pass

FIX:
- The parametrized `data` in the generator recorder test is never examined, and the stderr echo for unexpected output is untested. Location: tests/dev/check_gen_waypoint_plan_fixtures.py:21. Fix: remove `data` from the `not ok` cases. Add cases with clean TAP and bad stdout (empty, no header, extra record), and assert a non-zero exit with the driver's stderr echoed. For the extra record, either reject it in `record()` or remove the case name that claims it is covered.
- The `_Path` prefix tree and the singleton check through `first == steps[last].line + 1` are more complex than the reference needs. Location: src/tools/waypoint/domain/plan/parallel.py:83. Fix: replace them with a member list per group, as the reference keeps one. Find the first overlap with `next(m.line for m in members if any(covers(p, q) or covers(q, p) for p in m.paths))`. Report a singleton with `len(members) == 1`.
- `parallel` and `runner_lines` are imported inside the test body. Location: tests/tools/waypoint/test_spec_examples.py:50. Fix: add both names to the top-level `from waypoint.domain.plan import ...` line.
VERIFY:
- The CHANGELOG lines for the internal library may be in the wrong category, or not needed at all. Check: run `rg -n "waypoint" CHANGELOG.md` and look at the `[Unreleased]` section. If the plan library is already listed under Added, remove the two "Fixed" lines because they fix unreleased code. If it is not listed, move the parallel line to Added.
KNOWN:
- (none)

```
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass
```
```

## Carl

Dispatch 373788eb stopped at the nested CLI guard with exit 3. No Gemini output was used.

## Verification and decisions

The nine findings selected for rework in cycle 1 are resolved. No check carried over.
Node 26.15.1 ran 75 reference tests with no failures or skips. Regeneration matched.
The 1,072 recorded inputs cover all 31 pure exports. The three source hashes and
the packaged guide match. All five readers agreed on each of four local plans.
All 896 additional synthetic cases matched. No local plan text went into the fixtures.

The first replay lacked pytest. Repeating it with the checkout interpreter ran
55 cases on the old code. Of these, 42 failed and 13 passed. R16 to R20 account
for the passes. The assertion scan found no issues in 92 test functions.
The standalone comparison printed `ok`. All nine generator checks passed.
A real missing-export hook failed with Node exit 0. The generator returned 1
with the correct error. Ruff passed on 78 files. Mypy passed on 40 files
and noted unused configuration for other modules. The suite count combines
16 skips and one expected failure. Disabling the cache plugin produced one
warning about the cache_dir option.

The consolidator merged the overlap suggestions. No automatic ledger match
removed a row. The only high finding repeats cycle 1 R3. I verified the file
on origin and the successful collection. No high or critical issue remains.
The following decisions cover the full table.

R1. The scan makes overlap detection quadratic. For 3,000 disjoint paths the index took 0.00107 s and the scan took 0.322 s. Keep the index and existing singleton check. No reported output difference.

R2. Cycle 1 R3 still holds. The remote already contains this exact 100,973,301-byte file. Collection and replay passed. Dropping portable stress calls would violate the PRD.

R3. The direct test preserves the split surrogate that jq cannot read. A direct Node comparison matched the exact value.

R4. The time limit stays. The full suite passed this cycle. Prior timing failures remain documented in cycle 1.

R5. The blind copy excludes plans and the shell. The coordinator ran these checks in the checkout.

R6. All four cases matched the reference in direct comparisons. No observed divergence.

R7. The test requires hook errors to survive any payload. A separate direct check confirmed missing output also preserves stderr. Extra clean-TAP records were not the reported hook failure.

R8. Synthetic calls cover all 31 current pure exports. Unknown future signatures must be checked before recording.

R9. The end-of-line inputs exist. All 20 extra comparisons with leading controls matched.

R10. The standalone check is test support and passed Ruff and its direct run.

R11. The directory collects without a package marker.

R12. The list of exports lets replay detect missing functions.

R13. The pattern matches the reference. This PRD has no live input route to the edits.

R14. Import placement has no effect on the example check.

R15. Both entries document fixes to existing code per the commit policy.

R16. These cases preserve previous behavior. Missing and null stderr have separate regression assertions.

R17. The previous spec and its own stored digest agree by design. The current digest matches Herdr.

R18. Valid inputs should remain valid. Invalid inputs and direct group checks fail on base.

R19. The refactored assertion preserves the previous contract.

R20. The unchanged examples remain valid. The new parallel example and its required mark have separate checks.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Found By |
|-----|-----------|----------|-------|------|----------|
| R1 | [2/4] | 🟡 | The `_Path` prefix tree and `_Group` wrapper add indirection that nothing measured calls for (the reference scans linearly, and its unchanged test file adds no parallel stress case); keep a `list[(step_index, line, lowercased_paths)]` per group, find the first overlapping line with `next(...)` over `covers` in both directions, check adjacency with `earlier[-1]`, and report a singleton with `len(members) == 1` instead of `steps[members.last].line + 1` | src/tools/waypoint/domain/plan/parallel.py:83 | Alice, Eve |
| R2 | [1/4] | 🟠 | The recorded corpus is 96.3 MB by the file reader's measure, just under GitHub's 100 MiB push limit. The driver records the reference's performance test (200,000-character lines, up to 400,000-line plans), and `test_corpus.py:48` loads the whole file at pytest collection. Each new corpus entry, which the PRD requires for every difference found, moves it closer to a rejected push. | tests/tools/waypoint/fixtures/reference/plan_corpus.json:1 | Blake |
| R3 | [1/4] | 🟡 | The required trap entry for an astral character at position 159 of a `verdict` error is missing. At index 159 the cut leaves a lone surrogate, the filter at line 132 drops the entry, and `test_corpus.py:227` asserts that it is absent. The split-pair result is checked only by a hand-written expectation, not against the reference. | tools/lib/waypoint_reference_driver.mjs:66 | Blake |
| R4 | [1/4] | 🟡 | `TestLongLines` puts a 3 s wall-clock limit on each case, including `lint` of 400,000 lines in CPython, which parses them twice. The reference set that limit for V8. From the code I expect it to fail or flake on slower CI or under coverage; I did not measure it. | tests/tools/waypoint/domain/plan/test_shape_rules.py:336 | Blake |
| R5 | [1/4] | 🟡 | This session had no shell, so pytest, mypy, ruff, the generator's `--check` and the comparison tool did not run. B15 and B16 fail as unverified, not because a failure was seen. The corpus was too large to read, so "no plan of the person" is unchecked. `docs/dev/project-management/plans/next-master.md` is absent here. Reading the port against `plan.js` showed no output difference. | N/A | Blake |
| R6 | [1/4] | 🟡 | FIX: Parallel lint has no regression test for the PRD command in a step title, an empty check, or an unfit check. The existing PRD case changes the run declaration, so removing the title check still passes. Add these cases with run: session and assert the exact fault. | tests/tools/waypoint/domain/plan/test_parallel.py:102 | Bob |
| R7 | [1/4] | 🟡 | In `test_failed_recording_reports_the_hook_and_error`, every case puts a `not ok 2` line in the TAP output. The new `not ok` check therefore stops each run before the generator reads the output data. The `data` cases ("missing input", "truncated output", "extra record") never reach the data checks. The new stderr echo on unexpected driver output (`tools/lib/gen_waypoint_plan_fixtures.py:46`) has no test. An extra record after the corpus is accepted without an error, but the case names say the test covers it. | tests/dev/check_gen_waypoint_plan_fixtures.py:21 | Eve |
| R8 | [1/4] | ⚪ | The PRD says an export that the test run never calls gets one call with a made-up plan. The driver has no such fallback and throws "Missing reference call" instead, so a new uncalled export stops generation. | tools/lib/waypoint_reference_driver.mjs:145 | Blake |
| R9 | [1/4] | ⚪ | The traps require `\x1c` to `\x1f` "at the ends of a line", but the driver only appends them at the end. No entry covers them at the start, where JavaScript and Python trimming also differ. | tools/lib/waypoint_reference_driver.mjs:53 | Blake |
| R10 | [1/4] | ⚪ | `check_compare_waypoint_reference.py` is an extra tool that the PRD does not list. The Phase 2 ruff exit criterion does not name it, and the docs announce "Three developer tools" before describing it as well. | tools/lib/check_compare_waypoint_reference.py:1 | Blake |
| R11 | [1/4] | ⚪ | The PRD's repository structure lists `domain/plan/__init__.py` under the tests, and the file does not exist. | tests/tools/waypoint/domain/plan/__init__.py | Blake |
| R12 | [1/4] | ⚪ | The corpus header has an extra `exports` key beyond the three hashes and the Node version that the PRD specifies. | tools/lib/waypoint_reference_driver.mjs:146 | Blake |
| R13 | [1/4] | ⚪ | `LINE_BREAK` backtracks quadratically on a long run of blanks with no newline, which reaches `retitle`, `add` and `set_wait`. The reference has the same pattern, but CPython will probably be much slower on it, which matters once PRD 00293 passes typed text to these functions. | src/tools/waypoint/domain/plan/edit.py:43 | Blake |
| R14 | [1/4] | ⚪ | `parallel` and `runner_lines` are imported inside the `parallel` branch of the test body. The other library names are imported at the top of the module. | tests/tools/waypoint/test_spec_examples.py:50 | Eve |
| R15 | [1/4] | ⚪ | The two new CHANGELOG lines list changes to the internal plan library under "Fixed". No command calls `verdict` or `lint` yet (PRDs 00292 and 00293), and parallel lint is new behavior, not a fix. | CHANGELOG.md:50 | Eve |
| R16 | [1/4] | 🟡 | Four verdict cases already pass on base. They cover exit zero, boolean results, absent results and false, zero or literal error text. | tests/tools/waypoint/domain/plan/test_check_rules.py | mech-check |
| R17 | [1/4] | 🟡 | The packaged document matches the recorded digest on base. | tests/tools/waypoint/domain/plan/test_corpus.py | mech-check |
| R18 | [1/4] | 🟡 | Two examples with valid parallel group names pass on base. | tests/tools/waypoint/domain/plan/test_parallel.py | mech-check |
| R19 | [1/4] | 🟡 | The check for a test name or later task in each row passes on base. | tests/tools/waypoint/domain/plan/test_rule_table.py | mech-check |
| R20 | [1/4] | 🟡 | The five older example blocks still pass on base. | tests/tools/waypoint/test_spec_examples.py | mech-check |

Verdict: 20 findings
Tests: 15871 passed, 0 failed, 17 skipped (suite run this cycle)
