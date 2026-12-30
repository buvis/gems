---
prd: docs/dev/project-management/prds/wip/00293-waypoint-plan-edits-v1.md
review: 1
date: 2026-12-30
head_sha: 2446d219803f27dad234d451af9c0bb4d407a7cb
codex_thread_id: 01a2c43c-572f-7e51-a04b-277f6c9dd8fb
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 986b8696
  carl: c688c592
---

# Waypoint plan edits, first review

Diff range: `ceaced170ee9076e591d071b4e93ee271a744bb9..2446d219803f27dad234d451af9c0bb4d407a7cb`

codex_rung_guard: not fired

Cycle c10050 ran after all eight tasks. Alice and Blake ran as isolated subagents in the Kiro host (served model not exposed to the session, unverified). Blake got only the output of `prepare.py resume --blind`. Bob ran on codex with the inlined prompt. Carl failed twice: copilot backend, model gemini-3.8-flash "is not available" (exit 1, one-off runtime failure, not latched). Pack: ok. Mechanical checks: no [MECH] lines.

## Alice

```text
[ALICE] 🟡 `commit_plan` reads the status before the branch. It returns False with no error when the plan file has no change, even if the checkout is on another branch. The PRD says the branch error applies "when the branch is not the plan's", so move the branch check first or note the order in the docstring. | File: src/tools/waypoint/adapters/gitrepo.py:141 | Task: 2
[ALICE] ⚪ `commit_plan` calls `plan.file.relative_to(plan.root)` outside the `RuntimeError` contract. A plan file that does not sit under its root raises a bare `ValueError`, which the docstring does not list. PRD 00295's server would have to catch it separately. | File: src/tools/waypoint/adapters/gitrepo.py:134 | Task: 2
[ALICE] ⚪ `write_plan` with `base_sum=None` uses `os.link`. A filesystem without hard links (FAT, some network mounts) fails with a plain `OSError`, so the new-plan path has no fallback. The failure is reported, not hidden, so this only matters for PRD 00295's new-plan use. | File: src/tools/waypoint/adapters/planfile.py:77 | Task: 1
[ALICE] 🟡 Simplification: `_edit_plan` finds the command class with `getattr(edit, f"Command{command.capitalize()}")`, built from a string. Passing the class from each handler is simpler and lets mypy and grep see the link. | File: src/tools/waypoint/adapters/cli.py:127 | Task: 5
[ALICE] 🟡 Simplification: `CommandFix._edit` ends with `del rows`, and the abstract `_edit(text, rows)` signature makes the other subclasses return `(text, None)` tuples too. This is small, and the `fixes_labels` flag plus the `added` tuple element repeat the same pattern. I would not change it unless a later PRD touches this file. | File: src/tools/waypoint/commands/plan/edit.py:135 | Task: 4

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

```text
[BLAKE] 🟡 `waypoint fix`, `done`, `point`, `add` and `wait` refuse to write when `owning_group` reports a runner-owned parallel group ("the runner owns parallel group ..."). The PRD does not list this guard. | File: src/tools/waypoint/commands/plan/edit.py:136 | Task: general
[BLAKE] 🟡 `write_plan` has a check-then-replace window. `_check_base` compares the file's sum, then `os.replace` runs, so an agent that writes in between is overwritten. The PRD accepts this and rejects a lock file. A new file is protected with `os.link`. | File: src/tools/waypoint/adapters/planfile.py:68 | Task: 1
[BLAKE] ⚪ `run_check` refuses an unfit check on every route. The PRD's wording for that refusal could be read as limited to "no launcher or outside the sandbox", so this reads as stricter than the text. I judge it safe and consistent with `waits`. | File: src/tools/waypoint/adapters/checks.py:93 | Task: 3
[BLAKE] ⚪ I did not run any tests (read-only constraint). I did not compare the output text against the reference `plan.mjs`. I did not check `RUN` and `KEEP` against `plan.js`, because that file is outside the allowed reads. | File: N/A | Task: general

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
B15: pass
B16: pass
B17: pass
B18: pass
B19: pass
```

## Bob

```text
FIX:
[BOB] 🟠 `commit_plan` disables hooks only for `git commit`. The preceding `git add` can run `post-index-change`, so a plan save can execute a hook. Disable hooks for every Git call in `commit_plan` and extend the no-hook test to cover `post-index-change`. | File: src/tools/waypoint/adapters/gitrepo.py:135 | Task: 2
[BOB] 🟠 `KeyboardInterrupt` during `child.wait()` leaves the check running in its separate session. It can keep changing the checkout after the caller cancels. Kill and reap the process group on interruption, then re-raise. | File: src/tools/waypoint/adapters/checks.py:89 | Task: 3
[BOB] 🟡 When a descendant keeps stderr open, `_Said.finish()` stops waiting after two seconds, but the daemon thread retains the pipe until EOF. Repeated checks can accumulate threads and file descriptors. Stop the drain at a deadline and close the read end before returning. | File: src/tools/waypoint/adapters/checks.py:116 | Task: 3
[BOB] 🟡 `write_plan` calls `chmod` after the final digest comparison. An agent write during that call can be overwritten. Set the temporary file mode before the final comparison and add a test that writes the target during `chmod`. | File: src/tools/waypoint/adapters/planfile.py:36 | Task: 1
[BOB] 🟡 A failed `git status` is treated as a clean plan. With a positive commit count, the JSON view can mark a plan stale without knowing whether it has uncommitted changes. Return `null` when status fails and test that failure independently. | File: src/tools/waypoint/adapters/gitrepo.py:109 | Task: 2
[BOB] 🟡 `waypoint done` uses only an explicit pointer. A plain checklist without `>>>` has a current step under the reference rules, but `done` reports `no open step`. Reuse the library's current-step selection and test an unmarked checklist. | File: src/tools/waypoint/commands/plan/edit.py:186 | Task: 4
[BOB] 🟡 `done` and `point` ignore extra operands. `done 2 3` changes step 2 even though the command accepts at most one step. Validate arity before editing and test that invalid calls leave the file unchanged. | File: src/tools/waypoint/commands/plan/edit.py:186 | Task: 4
[BOB] 🟡 The ambiguous-label error prints step titles verbatim, allowing control characters from the plan to reach the terminal. Use `unhidden` on those titles, as `waits` does, and cover the error path. | File: src/tools/waypoint/commands/plan/edit.py:99 | Task: 4
[BOB] 🟡 The freshness failure test stubs every Git call and accepts either `None` or a missing HEAD. It never reaches the `rev-list` failure branch. Fail only `rev-list` and assert that freshness is `None`. | File: tests/tools/waypoint/adapters/test_gitrepo_plan.py:105 | Task: 2
[BOB] 🟡 The rule table credits a test with proving that simultaneous ticks are serialized and committed. The test makes two sequential writes and no commits. Treat the panel's sequencing and commit behavior as out of scope and describe what the adapter test covers. | File: tests/tools/waypoint/adapters/test_planfile.py:98 | Task: 6
[BOB] 🟡 The lazy-import test discards the CLI result, so it can pass when `view` fails before loading the code under test. Assert a successful view of an existing plan before checking the imports. | File: tests/tools/waypoint/adapters/test_cli_start_time.py:41 | Task: 7
[BOB] 🟡 `_edit_plan` constructs command class names from strings and resolves them with `getattr`. Pass the class from each handler using a lazy import so type checking can catch a rename. | File: src/tools/waypoint/adapters/cli.py:127 | Task: 5

VERIFY:
- (none)

KNOWN:
[BOB] 🟡 An external writer can still replace an existing plan between the final comparison and `os.replace`. The PRD accepts this residual race because independent editors do not share a lock. | File: src/tools/waypoint/adapters/planfile.py:36 | Task: 1

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: fail
R8: pass
R9: fail
R10: fail
R11: pass
R12: fail
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass
```

## Carl

Unavailable: copilot backend, model `gemini-3.8-flash` reported "is not available" (exit 1 on dispatch and on the retry). No review text.

## Verification

Verified by hand against the code and the reference before classification:
- R1 confirmed: a `post-index-change` hook ran on `git add` with git 2.56.1, and did not run with `-c core.hooksPath=/dev/null`.
- R2 confirmed by reading `src/tools/waypoint/adapters/checks.py:89`: no handler for `BaseException` around `child.wait`; the child lives in its own session.
- R11 refuted: `waypoint done` and `plan.mjs done` give the same output on a checklist without `>>>`.
- R12 refuted: `waypoint done 1 2` and `plan.mjs done 1 2` behave the same (extra operands ignored).
- Not queued: no VERIFY items.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | 🟠 | `commit_plan` disables hooks only for `git commit`. The preceding `git add` can run `post-index-change`, so a plan save can execute a hook. Disable hooks for every Git call in `commit_plan` and extend the no-hook test to cover `post-index-change`. | src/tools/waypoint/adapters/gitrepo.py:135 | 2 | BOB |
| R2 | [1/3] | 🟠 | `KeyboardInterrupt` during `child.wait()` leaves the check running in its separate session. It can keep changing the checkout after the caller cancels. Kill and reap the process group on interruption, then re-raise. | src/tools/waypoint/adapters/checks.py:89 | 3 | BOB |
| R3 | [1/3] | 🟡 | `commit_plan` reads the status before the branch. It returns False with no error when the plan file has no change, even if the checkout is on another branch. The PRD says the branch error applies "when the branch is not the plan's", so move the branch check first or note the order in the docstring. | src/tools/waypoint/adapters/gitrepo.py:141 | 2 | ALICE |
| R4 | [1/3] | 🟡 | Simplification: `_edit_plan` finds the command class with `getattr(edit, f"Command{command.capitalize()}")`, built from a string. Passing the class from each handler is simpler and lets mypy and grep see the link. | src/tools/waypoint/adapters/cli.py:127 | 5 | ALICE |
| R5 | [1/3] | 🟡 | Simplification: `CommandFix._edit` ends with `del rows`, and the abstract `_edit(text, rows)` signature makes the other subclasses return `(text, None)` tuples too. This is small, and the `fixes_labels` flag plus the `added` tuple element repeat the same pattern. I would not change it unless a later PRD touches this file. | src/tools/waypoint/commands/plan/edit.py:135 | 4 | ALICE |
| R6 | [1/3] | 🟡 | `waypoint fix`, `done`, `point`, `add` and `wait` refuse to write when `owning_group` reports a runner-owned parallel group ("the runner owns parallel group ..."). The PRD does not list this guard. | src/tools/waypoint/commands/plan/edit.py:136 | general | BLAKE |
| R7 | [1/3] | 🟡 | `write_plan` has a check-then-replace window. `_check_base` compares the file's sum, then `os.replace` runs, so an agent that writes in between is overwritten. The PRD accepts this and rejects a lock file. A new file is protected with `os.link`. | src/tools/waypoint/adapters/planfile.py:68 | 1 | BLAKE |
| R8 | [1/3] | 🟡 | When a descendant keeps stderr open, `_Said.finish()` stops waiting after two seconds, but the daemon thread retains the pipe until EOF. Repeated checks can accumulate threads and file descriptors. Stop the drain at a deadline and close the read end before returning. | src/tools/waypoint/adapters/checks.py:116 | 3 | BOB |
| R9 | [1/3] | 🟡 | `write_plan` calls `chmod` after the final digest comparison. An agent write during that call can be overwritten. Set the temporary file mode before the final comparison and add a test that writes the target during `chmod`. | src/tools/waypoint/adapters/planfile.py:36 | 1 | BOB |
| R10 | [1/3] | 🟡 | A failed `git status` is treated as a clean plan. With a positive commit count, the JSON view can mark a plan stale without knowing whether it has uncommitted changes. Return `null` when status fails and test that failure independently. | src/tools/waypoint/adapters/gitrepo.py:109 | 2 | BOB |
| R11 | [1/3] | 🟡 | `waypoint done` uses only an explicit pointer. A plain checklist without `>>>` has a current step under the reference rules, but `done` reports `no open step`. Reuse the library's current-step selection and test an unmarked checklist. | src/tools/waypoint/commands/plan/edit.py:186 | 4 | BOB |
| R12 | [1/3] | 🟡 | `done` and `point` ignore extra operands. `done 2 3` changes step 2 even though the command accepts at most one step. Validate arity before editing and test that invalid calls leave the file unchanged. | src/tools/waypoint/commands/plan/edit.py:186 | 4 | BOB |
| R13 | [1/3] | 🟡 | The ambiguous-label error prints step titles verbatim, allowing control characters from the plan to reach the terminal. Use `unhidden` on those titles, as `waits` does, and cover the error path. | src/tools/waypoint/commands/plan/edit.py:99 | 4 | BOB |
| R14 | [1/3] | 🟡 | The freshness failure test stubs every Git call and accepts either `None` or a missing HEAD. It never reaches the `rev-list` failure branch. Fail only `rev-list` and assert that freshness is `None`. | tests/tools/waypoint/adapters/test_gitrepo_plan.py:105 | 2 | BOB |
| R15 | [1/3] | 🟡 | The rule table credits a test with proving that simultaneous ticks are serialized and committed. The test makes two sequential writes and no commits. Treat the panel's sequencing and commit behavior as out of scope and describe what the adapter test covers. | tests/tools/waypoint/adapters/test_planfile.py:98 | 6 | BOB |
| R16 | [1/3] | 🟡 | The lazy-import test discards the CLI result, so it can pass when `view` fails before loading the code under test. Assert a successful view of an existing plan before checking the imports. | tests/tools/waypoint/adapters/test_cli_start_time.py:41 | 7 | BOB |
| R17 | [1/3] | 🟡 | `_edit_plan` constructs command class names from strings and resolves them with `getattr`. Pass the class from each handler using a lazy import so type checking can catch a rename. | src/tools/waypoint/adapters/cli.py:127 | 5 | BOB |
| R18 | [1/3] | 🟡 | An external writer can still replace an existing plan between the final comparison and `os.replace`. The PRD accepts this residual race because independent editors do not share a lock. | src/tools/waypoint/adapters/planfile.py:36 | 1 | BOB |
| R19 | [1/3] | ⚪ | `commit_plan` calls `plan.file.relative_to(plan.root)` outside the `RuntimeError` contract. A plan file that does not sit under its root raises a bare `ValueError`, which the docstring does not list. PRD 00295's server would have to catch it separately. | src/tools/waypoint/adapters/gitrepo.py:134 | 2 | ALICE |
| R20 | [1/3] | ⚪ | `write_plan` with `base_sum=None` uses `os.link`. A filesystem without hard links (FAT, some network mounts) fails with a plain `OSError`, so the new-plan path has no fallback. The failure is reported, not hidden, so this only matters for PRD 00295's new-plan use. | src/tools/waypoint/adapters/planfile.py:77 | 1 | ALICE |
| R21 | [1/3] | ⚪ | `run_check` refuses an unfit check on every route. The PRD's wording for that refusal could be read as limited to "no launcher or outside the sandbox", so this reads as stricter than the text. I judge it safe and consistent with `waits`. | src/tools/waypoint/adapters/checks.py:93 | 3 | BLAKE |
| R22 | [1/3] | ⚪ | I did not run any tests (read-only constraint). I did not compare the output text against the reference `plan.mjs`. I did not check `RUN` and `KEEP` against `plan.js`, because that file is outside the allowed reads. | N/A | general | BLAKE |

Verdict: 22 findings
Tests: 16061 passed, 0 failed, 17 skipped (suite run this cycle)
