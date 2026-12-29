---
prd: docs/dev/project-management/prds/wip/00292-waypoint-plan-read-v1.md
review: 1
date: 2026-12-29
head_sha: 04de80ce77630f73cc3cfbdd2ae72084961b50dd
reviewers: alice,blake,bob,eve
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: available
dispatch_rows:
  bob: 1a4d8aa2
  carl: e2c4cbea
---

# Waypoint read-only plan commands, first review

Diff range: `0b9d028881971cfc79a5df4d90e8e1089f3845fe..04de80ce77630f73cc3cfbdd2ae72084961b50dd`

codex_rung_guard: fired (4 codex-implemented task(s)); eve unavailable, doubt lens fell back to claude

Cycle 00292-c1 ran after all four tasks. Each review used an isolated context.
Agent availability was checked before each dispatch. Kiro session configuration
confirmed the model and effort. Native Claude and Copilot were out of quota.
The local plan stayed out of prompts and logs.

## Alice

Consensus, Kiro claude-sonnet-5.6 high, attempt 1, sess_1c82e3e1-3378-4971-9f24-78b2a7a4ad63.
The static prompt included the diff, code, PRD, task plan, tests, reference and rubric.

```text
## Agent Output Format (Single Source of Truth)

[ALICE] 🟠 `--folder` is not validated. For a mistyped path or a file inside a checkout, `_git` fails on the bad cwd and `project_root` falls back to an ancestor's project tree. `locate` then picks `next.md` instead of the branch plan, so `check` can exit 0 on the wrong plan or report the wrong path as missing (traced from the code, not run). Raise `ValueError` in `locate` when `folder` is not a directory, and test a missing folder and a file path | File: src/tools/waypoint/adapters/gitrepo.py:52 | Task: 1
[ALICE] 🟡 `ensure_ascii=output.isascii()` and `compact.isascii()` build the expected bytes from the actual output, an either-or hedge that passes with escaped or raw non-ASCII. Pin the current behavior with `ensure_ascii=True` (the `json.dumps` default) in all three asserts (also line 152) | File: tests/tools/waypoint/adapters/test_cli_plan_read.py:127 | Task: 3
[ALICE] 🟡 `test_missing_check_is_a_fault_that_repair_cannot_fix` repeats the third case of `test_view_says_fixable_for_a_fault_that_repair_removes` (missing wait check, `fixable` False). Delete the standalone test | File: tests/tools/waypoint/commands/test_plan_read.py:147 | Task: 2
[ALICE] ⚪ The "Fixed" entry describes an encoding fix to commands that are new in this unreleased version, and it adds a blank line inside the list. Fold the UTF-8 note into the "Added" bullet and remove the "Fixed" bullet and blank line | File: CHANGELOG.md:51 | Task: 3
[ALICE] ⚪ The new handlers import from `waypoint.commands.plan.read`, while the decision and inbox handlers import from the command package. Import from `waypoint.commands.plan`, which already exports all four classes | File: src/tools/waypoint/adapters/cli.py:93 | Task: 3

R1: pass
R2: fail
R3: pass
R4: pass
R6: pass
R7: fail
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

Review limits: I used only the inlined material, because I had no tool to read files or run commands. The run refused loading the `python-patterns` and `python-testing` skills.
```

## Blake

Blind, Kiro claude-sonnet-5.6 high, attempt 2, sess_1d8b37a6-23d2-4d44-a077-84e9ac24965f.
The first session sess_b674bf14-858d-4b34-9956-8f5611aa7447 served medium. Its output was discarded.
A fresh, read-only snapshot excluded Git history, plans, reviews, designs and state.
The only prompt was the raw blind preparation output, SHA-256
`02a0770fa292b4998b5253569454452f395d80e8fb53e209b1542e7d4bea538f`.
The coordinator ran the commands for B15 and B16 separately.

```text
[BLAKE] 🟠 `--folder` given a file or a nonexistent path inside a checkout reads the wrong plan. Git cannot start there (`cwd` error), so `project_root` falls back to the project tree above and `locate` returns `next.md` with `git=False`, even on `feature/x`. The reference answers "not inside a project checkout" (exit 1). Here `check` can exit 0 against another plan, and `view` returns that plan's `file` and `sum`. Traced in the code, not run. No test covers it. Fix: `locate` returns None when the folder is not a directory. | File: src/tools/waypoint/adapters/gitrepo.py:53 | Task: 1

[BLAKE] 🟡 If `git rev-parse --show-toplevel` hits the 5 s limit or cannot start, `_git` returns None and a checkout with a project tree is treated as outside Git. `show`, `check` and `view` then silently use `next.md` instead of `next-<branch>.md`. A failure of the branch query raises an error instead. | File: src/tools/waypoint/adapters/gitrepo.py:102 | Task: 1

[BLAKE] ⚪ `view.current` points to the enclosing outline row when `>>>` is on a sub-step, while `show` prints the sub-step. A consumer of the JSON cannot identify the current sub-step from `current`. This follows from using `outline` for `steps`, and the rst documents it, so it is a contract gap to settle before PRDs 00294 and 00295. | File: src/tools/waypoint/commands/plan/read.py:76 | Task: 2

[BLAKE] ⚪ The PRD lists `faults` under "New symbols", but no function or class of that name exists in the read module. Only local variables and the JSON key use the name. | File: src/tools/waypoint/commands/plan/read.py | Task: 2

[BLAKE] ⚪ The PRD says a clean `check` exits 0 "with the reference's sentence", but `plan.mjs check` prints nothing. The code is also silent, which matches the reference, so the PRD wording is what is wrong. | File: src/tools/waypoint/commands/plan/read.py:61 | Task: general

[BLAKE] ⚪ Not verified: pytest, mypy, ruff, `uv run waypoint spec` and the wheel contents were not run. This session had no shell and the inputs had no `## Test gate` block. The named tests exist, and B15 and B16 fail only because they could not be evaluated. | File: N/A | Task: general

B1: fail
B2: pass
B3: pass
B4: pass
B5: fail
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

Doubt and de-slop, native Codex gpt-6.3-astra high, attempt 1, /root/bob, dispatch 1a4d8aa2.
The isolated agent used the complete static prompt (261735 bytes), SHA-256
`fd1adfe4df194bd40397b2945b20e910874a6dd47a8d6ea202a7099eb1ecfffb`.

```text
FIX:
- [BOB] 🟡 A file or missing directory passed to `--folder` makes Git fail to start. `project_root` can then find the checkout’s project tree and silently select `next.md` on a named branch. Validate the folder in `locate` before lookup. Test a file and a missing directory in a branched checkout that also contains `next.md`. | File: src/tools/waypoint/adapters/gitrepo.py:52 | Task: 1
- [BOB] 🟡 The separate single-wait test repeats the parameterized fault and repair checks with a weaker assertion. Add `("1. Review (waiting for CI)\n", [CHECK_FAULT], False)` to the parameter table and remove the separate test. | File: tests/tools/waypoint/commands/test_plan_read.py:147 | Task: 2

VERIFY:
- (none)

KNOWN:
- [BOB] ⚪ The two help cases that pass against the base cover unchanged `serve` and `token` options. The modified top-level help case fails against the base. Changing the other cases falls outside this PRD. | File: tests/tools/waypoint/adapters/test_cli_serve.py:609 | Task: 3

R1: fail
R2: pass
R3: pass
R4: pass
R6: pass
R7: fail
R8: pass
R9: pass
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

## Eve

Independent Claude substitute for the Fable lens, Kiro claude-opus-5.5 high,
attempt 1, sess_4ed18d2e-5292-411a-9542-9c709298db43. Kiro did not offer Fable.
The same static prompt as Bob asked for BOB labels. Only the finder label changed
for consolidation. The raw output follows. The workflow source tag fable names the lens.

```text
[BOB] 🟡 The JSON byte checks hedge on encoding. `ensure_ascii=output.isascii()` builds the expected bytes from the output under test, so the assert passes whether `view` escapes non-ASCII characters or emits raw UTF-8. Nothing fixes the byte form that PRDs 00294 and 00295 will consume. | File: tests/tools/waypoint/adapters/test_cli_plan_read.py:127 | Task: 3
[BOB] 🟡 The same either-or hedge appears in the indented and compact checks of `test_view_indents_faults_and_keeps_the_file_unchanged`. | File: tests/tools/waypoint/adapters/test_cli_plan_read.py:151 | Task: 3
[BOB] 🟡 `--folder` accepts a path that does not exist or is a file. `_git` then gets an `OSError` from `cwd` and returns None, and `project_root` falls through to the tree search. Inside a Git checkout that has `docs/dev/project-management` (this repo), a mistyped folder gives `git=False` and `next.md`. `show` and `check` then report "no plan at .../next.md (do not create one unasked)", and they print the wrong plan when a `next.md` exists. `view` reports `exists: false` for the wrong file. | File: src/tools/waypoint/adapters/cli.py:22 | Task: 3
[BOB] ⚪ The CHANGELOG has a `Fixed` bullet for plan commands that were added in the same `[Unreleased]` section, so no user saw that bug. The new blank line after the bullet also makes the `Fixed` list loose. | File: CHANGELOG.md:51 | Task: 3
[BOB] ⚪ In a non-Git project tree, the root comes from `os.path.realpath`. The reference uses the shell's `$PWD`. Under a symlinked path (on macOS, `/tmp` and `/var` are symlinks), the `file:` line and the "no plan at" path can differ from Herdr. smoke.py lists no symlinked case. | File: src/tools/waypoint/adapters/gitrepo.py:39 | Task: 1

R1: pass
R2: fail
R3: pass
R4: pass
R6: pass
R7: fail
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

FIX:
- The view JSON byte asserts hedge on `ensure_ascii` — tests/tools/waypoint/adapters/test_cli_plan_read.py:127 — replace `ensure_ascii=output.isascii()` with the fixed value the implementation uses (`True`, the `json.dumps` default in `_print_plan`). Assert that the compact output of the `café` plan is ASCII, so the test fails if the encoding changes.
- The same hedge in the indented and compact asserts — tests/tools/waypoint/adapters/test_cli_plan_read.py:151 — make the same change at lines 151 and 152.
- A missing folder or a file passed as `--folder` falls back to the tree plan `next.md` — src/tools/waypoint/adapters/cli.py:22 — use `click.Path(exists=True, file_okay=False, path_type=Path)` for `_plan_folder`. Add a CLI test: in a Git checkout, `show --folder <checkout>/nope` exits 2 with Click's usage error, and no `next.md` path is printed.
- A `Fixed` entry for an unreleased feature, and a stray blank line — CHANGELOG.md:51 — remove the bullet and the blank line after it. Optionally add "and keep UTF-8 text on an ASCII terminal" to the `Added` bullet of the plan commands.

VERIFY:
- Non-Git root under a symlinked path — make a temp tree with `docs/dev/project-management/plans/next.md`, run `ln -s "$tree" /tmp/link`, then run `cd /tmp/link && node ~/.config/herdr-app/bin/plan.mjs show` and `waypoint show`, and diff the `file:` lines and exit codes.

KNOWN:
- The fail-first replay reports two touched tests that pass on the old code — they are the `serve` and `token` parametrize rows of `test_help_lists_the_commands_and_options`, which this diff did not change. The new `[]` row fails at base as it should.
- In `_write_plan`, the branch for a stream without `.buffer` has no test — Rich reaches it when the console file is a `StringIO` (output capture), so it is not dead. It is a two-line fallback with no reported failure.
- When Git cannot answer (a timeout or no `git`), `project_root` falls back to the tree or folder rule — design dispatch 3 kept this rule because requirement C1 requires the existing `project_root`. Changing it is a direction change outside this PRD.

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass
```

## Carl

Optional UI reviewer unavailable. The Gemini wrapper refused nested dispatch
on attempt 1 (exit 3, e2c4cbea). No model ran and no UI verdict was counted.

## Verification

- The fresh suite gave 15947 passed, 16 skipped, one expected failure and no failures.
  Pytest warned about cache_dir with the cache provider disabled.
- The four PRD test files gave 76 passes. The Waypoint marker gave 3876 passes and
  12088 deselections. Mypy checked 44 files. Ruff and formatting checked 81 files.
- All 120 synthetic Herdr comparisons matched both streams and status. These included
  subfolders, an unborn branch, linked worktree, detached HEAD, missing plans,
  non-Git trees and folders outside projects. All 24 byte digests and four missing
  views matched. Local show, check and the file digest matched without exporting content.
- A clean wheel installation returned the exact 20190 rule bytes on an ASCII stream.
  All 46 packaged files matched source.
- The replay ran 24 cases. The 22 changed cases failed against the base.
  Two unchanged help cases passed. Three files needed modules absent at the base.
  The shape check found no defects in 73 tests.
- A second probe reproduced a false success for both a file and an absent folder.
  On a named branch, each command selected the fallback plan. The fix adds folder
  validation to locate. PRD C1 specifies a folder and the existing locate(folder)
  interface. Keep project_root unchanged for other commands.
- In a non-Git tree entered through a symlink, Herdr displayed the shell alias while
  Waypoint displayed the canonical root. The same file was read and clean check matched.
  Eve's multi-command setup was checked locally and does not qualify as one queued command.

The script grouped a Git timeout with invalid input. The table separates those causes
and combines duplicate reports about folder validation, the JSON assertions and the
single-wait test. The replay corroborates Bob's note and has no separate reviewer vote.

## Task 5 closure

The cycle coordinator ran native Codex gpt-6.3-astra xhigh. The classifier selected
Sonnet for rework. Each role below ran once in its own context after an availability check.

- Tess, native Codex gpt-6.3-astra medium, /root/tess5, dispatch 33bf27e6.
  At 1b613aec, all eight invalid-folder cases failed. Shape and style passed.
- Ivan, native Codex gpt-6.3-astra medium, /root/ivan5, dispatch 5657551e.
  Ivan's initial selector matched no tests. The coordinator ran the two parameterized
  nodes in test_cli_plan_read.py and test_locate.py at both commits. At 6cf27291,
  all eight passed. The two-file fix added three lines. Style and split checks passed.
- Pat, Kiro claude-sonnet-5.6 high, sess_ae64f5c4-bb29-43ec-b648-49d94fea8898,
  dispatch 0de5ee69. The parser returned one resolved closure and one low suggestion
  to use an escaped regex for the path. The literal substring assertion checks the path
  without adding a regex dependency.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [4/4] | 🟠 | `--folder` is not validated. For a mistyped path or a file inside a checkout, `_git` fails on the bad cwd and `project_root` falls back to an ancestor's project tree. `locate` then picks `next.md` instead of the branch plan, so `check` can exit 0 on the wrong plan or report the wrong path as missing (traced from the code, not run). Raise `ValueError` in `locate` when `folder` is not a directory, and test a missing folder and a file path | src/tools/waypoint/adapters/gitrepo.py:52 | 1 | ALICE, BLAKE, BOB, EVE |
| R2 | [2/4] | 🟡 | `ensure_ascii=output.isascii()` and `compact.isascii()` build the expected bytes from the actual output, an either-or hedge that passes with escaped or raw non-ASCII. Pin the current behavior with `ensure_ascii=True` (the `json.dumps` default) in all three asserts (also line 152) | tests/tools/waypoint/adapters/test_cli_plan_read.py:127 | 3 | ALICE, EVE |
| R3 | [2/4] | 🟡 | The separate single-wait test repeats the parameterized fault and repair checks with a weaker assertion. Add `("1. Review (waiting for CI)\n", [CHECK_FAULT], False)` to the parameter table and remove the separate test. | tests/tools/waypoint/commands/test_plan_read.py:147 | 2 | ALICE, BOB |
| R4 | [2/4] | ⚪ | The "Fixed" entry describes an encoding fix to commands that are new in this unreleased version, and it adds a blank line inside the list. Fold the UTF-8 note into the "Added" bullet and remove the "Fixed" bullet and blank line | CHANGELOG.md:51 | 3 | ALICE, EVE |
| R5 | [1/4] | 🟡 | 2 touched test(s) pass against the pre-change code: test_help_lists_the_commands_and_options | tests/tools/waypoint/adapters/test_cli_serve.py:609 | 3 | BOB, mech-check |
| R6 | [1/4] | 🟡 | If `git rev-parse --show-toplevel` hits the 5 s limit or cannot start, `_git` returns None and a checkout with a project tree is treated as outside Git. `show`, `check` and `view` then silently use `next.md` instead of `next-<branch>.md`. A failure of the branch query raises an error instead. | src/tools/waypoint/adapters/gitrepo.py:102 | 1 | BLAKE |
| R7 | [1/4] | ⚪ | The new handlers import from `waypoint.commands.plan.read`, while the decision and inbox handlers import from the command package. Import from `waypoint.commands.plan`, which already exports all four classes | src/tools/waypoint/adapters/cli.py:93 | 3 | ALICE |
| R8 | [1/4] | ⚪ | `view.current` points to the enclosing outline row when `>>>` is on a sub-step, while `show` prints the sub-step. A consumer of the JSON cannot identify the current sub-step from `current`. This follows from using `outline` for `steps`, and the rst documents it, so it is a contract gap to settle before PRDs 00294 and 00295. | src/tools/waypoint/commands/plan/read.py:76 | 2 | BLAKE |
| R9 | [1/4] | ⚪ | The PRD lists `faults` under "New symbols", but no function or class of that name exists in the read module. Only local variables and the JSON key use the name. | src/tools/waypoint/commands/plan/read.py | 2 | BLAKE |
| R10 | [1/4] | ⚪ | The PRD says a clean `check` exits 0 "with the reference's sentence", but `plan.mjs check` prints nothing. The code is also silent, which matches the reference, so the PRD wording is what is wrong. | src/tools/waypoint/commands/plan/read.py:61 | general | BLAKE |
| R11 | [1/4] | ⚪ | Not verified: pytest, mypy, ruff, `uv run waypoint spec` and the wheel contents were not run. This session had no shell and the inputs had no `## Test gate` block. The named tests exist, and B15 and B16 fail only because they could not be evaluated. | N/A | general | BLAKE |
| R12 | [1/4] | ⚪ | In a non-Git project tree, the root comes from `os.path.realpath`. The reference uses the shell's `$PWD`. Under a symlinked path (on macOS, `/tmp` and `/var` are symlinks), the `file:` line and the "no plan at" path can differ from Herdr. smoke.py lists no symlinked case. | src/tools/waypoint/adapters/gitrepo.py:39 | 1 | EVE |

Verdict: 12 findings
Tests: 15947 passed, 0 failed, 17 skipped (reused from last-verification.json at 7270017)
