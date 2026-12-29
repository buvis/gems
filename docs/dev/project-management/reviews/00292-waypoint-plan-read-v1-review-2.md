---
prd: docs/dev/project-management/prds/wip/00292-waypoint-plan-read-v1.md
review: 2
date: 2026-12-30
head_sha: 17e54f307a7d72c0918075ec74d467675fd39d55
reviewers: alice,blake,bob,eve
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: available
dispatch_rows:
  bob: 710594b2
  carl: 85e11599
---

# Waypoint read-only plan commands, second review

Diff range: `04de80ce77630f73cc3cfbdd2ae72084961b50dd..17e54f307a7d72c0918075ec74d467675fd39d55`

codex_rung_guard: fired (8 codex-implemented task(s)); eve unavailable, doubt lens fell back to claude

Cycle 00292-c2, full lane, eight completed tasks. The coordinator ran native
Codex gpt-6.3-astra high in 01a2c3fe-c7b2-7c21-9da3-38b81c7781a1.
The context pack and all five prompt preflights succeeded. Each dispatch had
its own availability check and isolated context. Kiro configuration events
and Codex turn metadata confirmed the models and effort. Native Claude and
Copilot were out of quota. No real plan content went to reviewers.

## Alice

Consensus, Kiro claude-sonnet-5.6 high, attempt 1, sess_224016ba-504e-46f7-a658-69abf3859946.
The rendered prompt included the PRD, plan, tests, diff, source and reference.
The optional skill loads were denied. The static review used the supplied material.

```text
[ALICE] ⚪ The rework removed one `Fixed` bullet (prior R4) and added another of the same kind. `--folder` rejection is a fix to `show`, `check` and `view`, which are new in this unreleased version, so no released command had the bug. Delete the bullet, and if the behaviour should be noted, add it to the plan commands' `Added` bullet. | File: CHANGELOG.md:51 | Task: 5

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

Prior findings:
- **R1 is resolved.** `locate` now raises `ValueError` for a file or a missing path. The command classes turn it into exit 1 with the message on stderr, and tests cover both cases at the adapter and CLI levels.
- **R2 is resolved.** All three asserts use `ensure_ascii=True`. The `café` step in `test_view_json_has_sum_and_steps` makes that assert depend on the escaping.
- **R3 is resolved.** The single-wait case is now in the parameter table and the separate test is gone.
- **R4 is resolved for the UTF-8 bullet.** The finding above covers the new bullet.
- **R5 to R12** are settled, and I did not raise them again.

The touched tests that pass against the old code only tighten or merge assertions on behaviour that did not change, so I did not count them as tautological.

Review limits: I reviewed only the inlined material and ran no commands. The run rejected loading the `python-patterns` and `python-testing` skills.
```

## Blake

Blind, Kiro claude-sonnet-5.6 high, attempt 1, sess_bb5c6b1b-e97f-49b1-a7da-80250d65091a.
Only the blind helper output was sent, SHA-256
`02a0770fa292b4998b5253569454452f395d80e8fb53e209b1542e7d4bea538f`.
Blake searched a read-only source snapshot with no Git metadata, project steering,
plans, state, designs, test results or reviews. The tool log confirms independent
source, test and Herdr reads. See Verification for B15 and B16.

```text
[BLAKE] 🟡 B15 and B16 are unverified: this session has no shell and the inputs carry no test gate block. The pytest acceptance runs, `uv run waypoint spec`, and the exit-criteria pytest, mypy and ruff runs did not run. The required test names are present in the test files. Both rules fail as "cannot evaluate", not because of an observed defect. | File: N/A | Task: general
[BLAKE] ⚪ If `git rev-parse --show-toplevel` hits the 5-second limit, `_git` swallows the timeout and returns None. `locate` then treats the checkout as non-Git, so it can read `next.md` instead of the branch plan, or report "not inside a project checkout", with no mention of the timeout. A branch-query failure, by contrast, raises an error. Found by reading the code, not reproduced. | File: src/tools/waypoint/adapters/gitrepo.py:122 | Task: 1
[BLAKE] ⚪ The PRD lists `faults` among the new symbols of the read commands module, but no such symbol exists. It appears only as a local variable and as a key of the view JSON. The PRD defines no behaviour or export for it. | File: src/tools/waypoint/commands/plan/read.py:61 | Task: 2
[BLAKE] ⚪ PRD wording gap, no code change needed: it asks `check` to exit 0 "with the reference's sentence", but the reference `plan.mjs check` prints nothing on a sound plan. The implementation is also silent, which matches the reference. | File: src/tools/waypoint/commands/plan/read.py:61 | Task: general

B1: pass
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
B16: fail
B17: pass
B18: pass
B19: pass
```

## Bob

Doubt and de-slop, native Codex gpt-6.3-astra high, attempt 1,
01a2c409-0963-7db2-932b-6849741625da, dispatch 710594b2.
The complete static prompt was 293018 bytes after inlining, SHA-256
`11610a8a80e97189d35e91dc7ea73e9f1f3851ec9e33d39aa74454d8dfde8fff`.

```text
FIX:
- [BOB] 🟡 The indented JSON test uses only ASCII plan text and checkout names. On an ASCII temporary path, disabling escaping for `view` alone still passes. The supplied negative control added a Unicode temporary root. Put a non-ASCII character in the checkout fixture or the indented test’s plan so the check works on every runner. | File: tests/tools/waypoint/adapters/test_cli_plan_read.py:155 | Task: 6

VERIFY:
- (none)

KNOWN:
- (none)

R1: pass
R2: fail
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
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass
```

## Eve

Kiro listed no Fable model. The guard used the independent Claude substitute,
Kiro claude-opus-5.5 high, attempt 1, sess_8c409dc9-6222-47e0-8edc-b3661d38611a.
The substitute received Bob's exact prompt. Only the finder label changed for
consolidation. The raw output follows. The workflow tag fable names the lens.

```text
[BOB] ⚪ The rework removed the UTF-8 "Fixed" bullet because these commands are new in this unreleased version. It then added the same kind of entry: a new "Fixed" bullet for `show`, `check` and `view` rejecting a bad `--folder`. No released version had these commands, so no user saw the bug. This is the problem from prior R4 again. | File: CHANGELOG.md:51 | Task: 5
[BOB] ⚪ The fail-first replay lists `test_view_json_has_sum_and_steps` and `test_view_indents_faults_and_keeps_the_file_unchanged` as passing against the pre-change code. Both are test-only rework for prior R2. They pin behavior that already shipped with `ensure_ascii=True`, so they pass by design. The recorded negative control shows they fail when JSON escaping is off. | File: tests/tools/waypoint/adapters/test_cli_plan_read.py:139 | Task: 6
[BOB] ⚪ The fail-first replay lists the 4 rows of `test_view_says_fixable_for_a_fault_that_repair_removes` as passing against the pre-change code. This is the prior R3 change: a case moved into the parameter table. It keeps existing behavior, so the rows pass by design. The recorded negative control with wrong lint messages made all four rows fail. | File: tests/tools/waypoint/commands/test_plan_read.py:133 | Task: 7

Prior findings: the code now resolves R1, R2, R3 and R4. R1 is fixed by the `os.path.isdir` check in `locate`, with tests at both the adapter level and the CLI level. Each test runs with the folder given as a file and as a missing path, on a named branch, with both `next.md` and the branch plan present. R2 now uses `ensure_ascii=True` in all three asserts. For R3, the row is in the table and the separate test is gone. For R4, the UTF-8 note is in the "Added" bullet and the blank line is gone. R5 to R12 are settled decisions. I found no reason to raise them again. The rework causes no regression in other callers, because `project_root` did not change and `describe` and `decision ask` still use it directly.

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
- A "Fixed" entry for commands that no release contains: same problem as prior R4. CHANGELOG.md:51. Remove the bullet "`show`, `check` and `view` reject a missing path or file passed to `--folder` before reading a plan". Add the rule to the plan-commands bullet under "Added", for example "`--folder` must name an existing directory".

VERIFY:
- (none)

KNOWN:
- Replay passes for the two JSON byte tests (tests/tools/waypoint/adapters/test_cli_plan_read.py:139). These are test-only changes for prior R2 that pin behavior already in the code. The base already behaves this way, and the negative control showed the tests can fail.
- Replay passes for the 4 rows of `test_view_says_fixable_for_a_fault_that_repair_removes` (tests/tools/waypoint/commands/test_plan_read.py:133). The prior R3 change moved a case into the table without changing behavior. The negative control with wrong lint messages showed the rows can fail.

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass
```

## Carl

Optional UI reviewer unavailable. The native Gemini wrapper refused nested dispatch
on attempt 1 (exit 3, 85e11599). No backend ran. Native Gemini was absent and
Copilot was excluded. No UI vote counted.

## Verification

- Both full runs gave 15955 passes, 16 skips and one expected failure. The helper
  combines the last two counts. Staging waited for the verification lock and ran
  the suite again. Disabling the pytest cache provider produced a cache_dir warning.
- The coordinator checked Blake's two unevaluated rules separately. All 84 cases
  in the four PRD test files passed. Waypoint gave 3884 passes and 12088 deselections.
  Mypy checked 44 files and noted unused config sections. Ruff checks and formatting
  passed on 81 files. Nine guide lines mention the commands.
- The local branch matched Herdr for stdout, stderr and exit status. The file hash
  matched view. The isolated wheel matched 120 stream and exit comparisons, 24
  digests and four missing views. Cases included branches, a linked checkout,
  detached HEAD, non-Git trees, unborn branches and folders outside projects.
  All 135 packaged Waypoint files matched. The installed spec returned the exact
  20190 bytes on an ASCII stream. Invalid folders failed in all six CLI cases.
- Under a non-Git symlink, show printed the canonical path where Herdr printed
  shell PWD. Both read the same file. Check matched. Keep the cycle 1 ledger
  entry and the shared project_root rule.
- The test shape check covered 36 functions. Eight invalid-folder cases failed
  at the previous head. Six cases for existing behavior passed there. R3 and R4
  include both mechanical reports. They add no reviewer vote. With a Unicode
  temporary root, disabling JSON escaping caused both byte checks to fail.
  Replacing fault messages caused all four fault checks to fail. For R2, disabling
  escaping only on indented output under an ASCII path left both tests green.
- Both doubt reviewers returned D1 through D5. Neither requested a verification
  command. There was no prior check queue.

## Decision and final checks

The guard passed at cycle 2 of 2. R1 was the only actionable consensus finding.
R2 stayed in the ledger as a single-reviewer test gap. R3 and R4 were expected
replay results for unchanged behavior. No check or high-severity issue remains.

Task 9 grouped the folder rule with the other new commands in 0e0e4682.
Ivan used native Codex gpt-6.3-astra medium, attempt 1, dispatch ad789aaa,
session 01a2c40c-9a6a-7c21-914f-aedb5c8afc1c. The classifier selected Sonnet.
This documentation-only task needed no new tests, adversarial pass or patch
reviewer. Reflow and diff checks passed. The coordinator verified one Added
entry for all four commands, UTF-8 output and folder validation. No new assumptions.

9: style_gate: clean, split_hygiene: skipped:no-tests

At 0e0e4682, the full suite gave 15955 passes, 16 skips, one expected failure
and the same cache warning. Waypoint gave 3884 passes and 12088 deselections.
Mypy checked 644 source files. Ruff, Waypoint formatting and Sphinx passed.
Live and installed-wheel comparisons repeated with the same results.

Autopilot 0.10.0 recorded a second end event for Bob and Carl when review-close
processed the two dispatch IDs already closed at reviewer completion. Count each
dispatch once. The close command also omitted the source tags on the ten doubt
verdicts. The coordinator restored them through statectl from the raw outputs.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/4] | ⚪ | The rework removed one `Fixed` bullet (prior R4) and added another of the same kind. `--folder` rejection is a fix to `show`, `check` and `view`, which are new in this unreleased version, so no released command had the bug. Delete the bullet, and if the behaviour should be noted, add it to the plan commands' `Added` bullet. | CHANGELOG.md:51 | 5 | ALICE, EVE |
| R2 | [1/4] | 🟡 | The indented JSON test uses only ASCII plan text and checkout names. On an ASCII temporary path, disabling escaping for `view` alone still passes. The supplied negative control added a Unicode temporary root. Put a non-ASCII character in the checkout fixture or the indented test’s plan so the check works on every runner. | tests/tools/waypoint/adapters/test_cli_plan_read.py:155 | 6 | BOB |
| R3 | [1/4] | ⚪ | The fail-first replay lists `test_view_json_has_sum_and_steps` and `test_view_indents_faults_and_keeps_the_file_unchanged` as passing against the pre-change code. Both are test-only rework for prior R2. They pin behavior that already shipped with `ensure_ascii=True`, so they pass by design. The recorded negative control shows they fail when JSON escaping is off. | tests/tools/waypoint/adapters/test_cli_plan_read.py:139 | 6 | EVE, mech-check |
| R4 | [1/4] | ⚪ | The fail-first replay lists the 4 rows of `test_view_says_fixable_for_a_fault_that_repair_removes` as passing against the pre-change code. This is the prior R3 change: a case moved into the parameter table. It keeps existing behavior, so the rows pass by design. The recorded negative control with wrong lint messages made all four rows fail. | tests/tools/waypoint/commands/test_plan_read.py:133 | 7 | EVE, mech-check |

### Auto-dismissed (ledger)

- [BLAKE] 🟡 B15 and B16 are unverified: this session has no shell and the inputs carry no test gate block. The pytest acceptance runs, `uv run waypoint spec`, and the exit-criteria pytest, mypy and ruff runs did not run. The required test names are present in the test files. Both rules fail as "cannot evaluate", not because of an observed defect. | File: N/A — single-voice
- [BLAKE] ⚪ If `git rev-parse --show-toplevel` hits the 5-second limit, `_git` swallows the timeout and returns None. `locate` then treats the checkout as non-Git, so it can read `next.md` instead of the branch plan, or report "not inside a project checkout", with no mention of the timeout. A branch-query failure, by contrast, raises an error. Found by reading the code, not reproduced. | File: src/tools/waypoint/adapters/gitrepo.py:122 — single-voice
- [BLAKE] ⚪ The PRD lists `faults` among the new symbols of the read commands module, but no such symbol exists. It appears only as a local variable and as a key of the view JSON. The PRD defines no behaviour or export for it. | File: src/tools/waypoint/commands/plan/read.py:61 — single-voice
- [BLAKE] ⚪ PRD wording gap, no code change needed: it asks `check` to exit 0 "with the reference's sentence", but the reference `plan.mjs check` prints nothing on a sound plan. The implementation is also silent, which matches the reference. | File: src/tools/waypoint/commands/plan/read.py:61 — single-voice

Verdict: 4 findings
Tests: 15955 passed, 0 failed, 17 skipped (suite run this cycle)
