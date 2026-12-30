---
prd: docs/dev/project-management/prds/wip/00293-waypoint-plan-edits-v1.md
review: 2
date: 2026-12-30
head_sha: ae42e797d9e01f12f3e024b5828095317cc48e49
codex_thread_id: 01a2c43c-572f-7e51-a04b-277f6c9dd8fb
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: e084dcd4
---

# Waypoint plan edits, second review

Diff range: `2446d219803f27dad234d451af9c0bb4d407a7cb..ae42e797d9e01f12f3e024b5828095317cc48e49`

codex_rung_guard: not fired

Cycle c20293 is an incremental review of the cycle 1 rework (tasks 9 and 10, commit 558be2c8). Alice ran on the Kiro `review-opus-readonly` lane (Claude Opus 5.5, read-only), with the staged prompt; the settled-decisions list in her prompt was shortened to one sentence per entry with every reason kept. Blake ran on the Kiro `review-opus-blind` lane (Claude Opus 5.5) with only the output of `prepare.py resume --blind`; its read rules deny this repo's `docs/dev/tmp`, reviews, plans, designs and autopilot folders. Bob ran on codex with the inlined prompt and resumed his cycle 1 thread. Native Claude and Copilot are held by `agent-off` (Claude until 2027-01-03, Copilot until 2027-01-01). Carl was not dispatched: his only backend here is Copilot, and no native `gemini` resolves (not latched; not an exit 4). Pack: ok. Fail-first replay: both new tests fail against the base, so they pin the rework. Mechanical checks: one [MECH] line, absorbed as R13.

## Alice

```text
[ALICE] ✅ No issues found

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
[BLAKE] 🟡 I could not evaluate the acceptance tests or the timing limit. The subagent profile refused every `uv run pytest` call, so none of `test_planfile.py`, `test_gitrepo_plan.py`, `test_checks.py`, `test_plan_edit.py`, `test_cli_plan_edit.py`, `test_cli_start_time.py`, `test_rule_table.py` or `test_spec_examples.py` ran here. I confirmed only that the tests exist under every name the PRD requires. B4, B15 and B16 are marked fail for that reason alone. Use this cycle's test gate result to settle them | File: N/A | Task: general
[BLAKE] ⚪ The exit codes differ from the reference for an unknown command or extra words. `waypoint nope`, `waypoint fix x` and `waypoint waits x` exit 2 with Click's usage error. `plan.mjs` prints its USAGE text and exits 1 (or ignores the extra words). The PRD asks for "the reference's arguments, texts and exit codes" | File: src/tools/waypoint/adapters/cli.py:139 | Task: Phase 2 task 1
[BLAKE] ⚪ The six edit commands and `waits` accept a `--folder` option that the PRD does not list. The reference works from the current folder only. It does follow the existing read commands (show, check, view) | File: src/tools/waypoint/adapters/cli.py:22 | Task: Phase 2 task 1
[BLAKE] ⚪ The edit commands pass their words through `ignore_unknown_options`, but Click still parses `--sum=` and `--folder=` anywhere in the words. A check text such as `--check "--sum=abc"` is taken as the `--sum` option and the command fails with USAGE. The reference passes the text as written | File: src/tools/waypoint/adapters/cli.py:24 | Task: Phase 2 task 1
[BLAKE] ⚪ The Risks section asks for the `RUN` constant to carry "its source line in a comment". The comments say "plan.js, const RUN" and "const KEEP" with no line numbers (the reference has them at plan.js:688 and plan.js:694) | File: src/tools/waypoint/adapters/checks.py:24 | Task: Phase 1 task 1
[BLAKE] ⚪ `run_check` ends the child's process group only after a timeout or an interrupt. A check that starts a background process and then exits 0 leaves that process running in its own session | File: src/tools/waypoint/adapters/checks.py:86 | Task: Phase 1 task 1
[BLAKE] ⚪ `write_plan` replaces a symlinked plan with a plain file through `os.replace`. The reference `writeFileSync` writes through the link. This is documented in the docstring but is not reference-equivalent | File: src/tools/waypoint/adapters/planfile.py:36 | Task: Phase 0 task 1
[BLAKE] ⚪ `write_plan` makes the plan folder before it compares the sums. A refused write with a non-null sum can therefore leave a new, empty folder behind | File: src/tools/waypoint/adapters/planfile.py:59 | Task: Phase 0 task 1
[BLAKE] ⚪ The PRD says "the tests give each run its own time limit", but most `run_check` calls in the tests use the 30-second default. A hang would block each such test for 30 seconds | File: tests/tools/waypoint/adapters/test_checks.py:40 | Task: Phase 1 task 1
[BLAKE] ⚪ The new plan-commands line in AGENTS.md sits inside the list of console-output exceptions, between the third (`engram`) and the "fourth exception" (`waypoint decision`). It is not an exception, so the count reads wrong | File: AGENTS.md:173 | Task: Phase 2 task 4

B1: pass
B2: pass
B3: pass
B4: fail
B5: fail
B6: pass
B7: fail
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

```text
FIX:
[BOB] 🟠 The rework blocks `post-index-change`, but `commit_plan` can still invoke the configured `core.fsmonitor` hook during `git status`. Disable fsmonitor for the plan commit's Git calls and extend the no-hook test to cover it. | File: src/tools/waypoint/adapters/gitrepo.py:147 | Task: 10
[BOB] 🟡 The rework cleans up when `child.wait()` is interrupted. `_Said(child.stderr)` still starts a thread before the cleanup handler, so interruption during thread startup or a thread-start failure can leave the child running. Move reader setup inside the cleanup handler and test an interruption there. | File: src/tools/waypoint/adapters/checks.py:87 | Task: 9

VERIFY:
- (none)

KNOWN:
- (none)

R1: fail
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: fail
R10: fail
R11: pass
R12: pass
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass
```

## Carl

Not dispatched: Copilot (his preferred backend) is held by `agent-off` until 2027-01-01, and no native `gemini` CLI resolves. No review text.

## Verification

Checked by hand before the decision gate:
- R1 confirmed with git 2.56.1: a `core.fsmonitor` program ran on `GIT_OPTIONAL_LOCKS=0 git status --porcelain -- plan.md` and again on `git -c core.hooksPath=/dev/null add -- plan.md`. `commit_plan` passes no `core.fsmonitor` override on any of its four Git calls. The same `git status` runs in `freshness` (the `view --json` path). The reference `COMMIT` in `mods/tab-notes/main.js` has the same exposure and does not even set `core.hooksPath`.
- R2 contradicted by the test gate: the full suite ran this cycle with 16062 passed, 0 failed.
- R1 of cycle 1 (hooks on `git add`) resolved: `gitrepo.py:156` now sets `core.hooksPath=/dev/null` on `add`, and `test_commit_runs_no_hook` covers `post-index-change`; the replay shows it fails against the base.
- R2 of cycle 1 (interrupt leaves the check running) resolved: `checks.py:93` ends the process group on `BaseException` and re-raises; `test_check_is_ended_when_the_caller_is_interrupted` fails against the base.
- Not queued: no VERIFY items.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | 🟠 | The rework blocks `post-index-change`, but `commit_plan` can still invoke the configured `core.fsmonitor` hook during `git status`. Disable fsmonitor for the plan commit's Git calls and extend the no-hook test to cover it. | src/tools/waypoint/adapters/gitrepo.py:147 | 10 | BOB |
| R2 | [1/3] | 🟡 | I could not evaluate the acceptance tests or the timing limit. The subagent profile refused every `uv run pytest` call, so none of `test_planfile.py`, `test_gitrepo_plan.py`, `test_checks.py`, `test_plan_edit.py`, `test_cli_plan_edit.py`, `test_cli_start_time.py`, `test_rule_table.py` or `test_spec_examples.py` ran here. I confirmed only that the tests exist under every name the PRD requires. B4, B15 and B16 are marked fail for that reason alone. Use this cycle's test gate result to settle them | N/A | general | BLAKE |
| R3 | [1/3] | 🟡 | The rework cleans up when `child.wait()` is interrupted. `_Said(child.stderr)` still starts a thread before the cleanup handler, so interruption during thread startup or a thread-start failure can leave the child running. Move reader setup inside the cleanup handler and test an interruption there. | src/tools/waypoint/adapters/checks.py:87 | 9 | BOB |
| R4 | [1/3] | ⚪ | The exit codes differ from the reference for an unknown command or extra words. `waypoint nope`, `waypoint fix x` and `waypoint waits x` exit 2 with Click's usage error. `plan.mjs` prints its USAGE text and exits 1 (or ignores the extra words). The PRD asks for "the reference's arguments, texts and exit codes" | src/tools/waypoint/adapters/cli.py:139 | Phase 2 task 1 | BLAKE |
| R5 | [1/3] | ⚪ | The six edit commands and `waits` accept a `--folder` option that the PRD does not list. The reference works from the current folder only. It does follow the existing read commands (show, check, view) | src/tools/waypoint/adapters/cli.py:22 | Phase 2 task 1 | BLAKE |
| R6 | [1/3] | ⚪ | The edit commands pass their words through `ignore_unknown_options`, but Click still parses `--sum=` and `--folder=` anywhere in the words. A check text such as `--check "--sum=abc"` is taken as the `--sum` option and the command fails with USAGE. The reference passes the text as written | src/tools/waypoint/adapters/cli.py:24 | Phase 2 task 1 | BLAKE |
| R7 | [1/3] | ⚪ | The Risks section asks for the `RUN` constant to carry "its source line in a comment". The comments say "plan.js, const RUN" and "const KEEP" with no line numbers (the reference has them at plan.js:688 and plan.js:694) | src/tools/waypoint/adapters/checks.py:24 | Phase 1 task 1 | BLAKE |
| R8 | [1/3] | ⚪ | `run_check` ends the child's process group only after a timeout or an interrupt. A check that starts a background process and then exits 0 leaves that process running in its own session | src/tools/waypoint/adapters/checks.py:86 | Phase 1 task 1 | BLAKE |
| R9 | [1/3] | ⚪ | `write_plan` replaces a symlinked plan with a plain file through `os.replace`. The reference `writeFileSync` writes through the link. This is documented in the docstring but is not reference-equivalent | src/tools/waypoint/adapters/planfile.py:36 | Phase 0 task 1 | BLAKE |
| R10 | [1/3] | ⚪ | `write_plan` makes the plan folder before it compares the sums. A refused write with a non-null sum can therefore leave a new, empty folder behind | src/tools/waypoint/adapters/planfile.py:59 | Phase 0 task 1 | BLAKE |
| R11 | [1/3] | ⚪ | The PRD says "the tests give each run its own time limit", but most `run_check` calls in the tests use the 30-second default. A hang would block each such test for 30 seconds | tests/tools/waypoint/adapters/test_checks.py:40 | Phase 1 task 1 | BLAKE |
| R12 | [1/3] | ⚪ | The new plan-commands line in AGENTS.md sits inside the list of console-output exceptions, between the third (`engram`) and the "fourth exception" (`waypoint decision`). It is not an exception, so the count reads wrong | AGENTS.md:173 | Phase 2 task 4 | BLAKE |
| R13 | [1/3] | 🟡 | test_refuses_to_say_when_git_cannot_count hedges with `or`: either outcome satisfies it | tests/tools/waypoint/adapters/test_gitrepo_plan.py:105 | general | mech-check |

Verdict: 13 findings
Tests: 16062 passed, 0 failed, 17 skipped (suite run this cycle)
