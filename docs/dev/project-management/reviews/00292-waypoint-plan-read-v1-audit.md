# Decision Audit Log: 00292-waypoint-plan-read-v1

PRD: `00292-waypoint-plan-read-v1.md`
Started: 2026-12-29T23:12:16Z
Completed: 2026-12-29T23:12:16Z
Autonomous: 21  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: PRD review by isolated native Codex gpt-6.3-astra high /root/requirements, attempt 1

**Choice**: Follow observed silent clean check. Index current into the outline. Include manifest and exact inventory test.

**Rationale**: Herdr stdout captured in temporary checkout, outline folds details, CLI inventory is explicitly tested. See design 00292.

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: Plan reader design

**Choice**: Use a single byte read, injected commands and console streams. Keep project_root and use branch --show-current. See design review log for advisory notes.

**Rationale**: Preserve reference streams, file digest and nested outline index. The probe wheel already contains the spec.

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: Task 3 CLI and wheel verification at 8c64ad41

**Choice**: Keep existing wheel packaging. Send UTF-8 bytes through the console streams. Pat confirmed the ASCII fix on retry. Drop style and test overlap suggestions.

**Rationale**: An isolated wheel under PYTHONIOENCODING=ascii matched 20190 spec bytes, 120 Herdr stream and status comparisons, 24 view digests and 4 missing views. Branches, linked worktree, detached HEAD and non-Git tree covered. The first detached test had a decoy next.md left by setup. It was moved before the missing file check.

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: Task 4 and final verification at 7270017a

**Choice**: Documented the four commands. Kept the existing changelog entry and package. Repeated the full suite by itself after a 3.039 s result exceeded the existing 3 s limit in TestLongLines. No change to code or tests.

**Rationale**: The isolated case passed. The full rerun recorded 15947 passed, 16 skipped and 1 xfailed with the helper cache_dir warning. Waypoint alone passed 3876 tests (12088 deselected). Sphinx, mypy and Ruff passed. All 46 Waypoint source and resource comparisons matched the wheel. The installed wheel passed 120 stream and exit comparisons, 24 byte digests, four missing views and an exact 20190-byte spec check. Local checkout parity passed.

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: `--folder` is not validated. For a mistyped path or a file inside a checkout, `_git` fails on the bad cwd and `project_root` falls back to an ancestor's project tree. `locate` then picks `next.md` instead of the branch plan, so `check` can exit 0 on the wrong plan or report the wrong path as missing (traced from the code, not run). Raise `ValueError` in `locate` when `folder` is not a directory, and test a missing folder and a file path

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: `ensure_ascii=output.isascii()` and `compact.isascii()` build the expected bytes from the actual output, an either-or hedge that passes with escaped or raw non-ASCII. Pin the current behavior with `ensure_ascii=True` (the `json.dumps` default) in all three asserts (also line 152)

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: The separate single-wait test repeats the parameterized fault and repair checks with a weaker assertion. Add `("1. Review (waiting for CI)\n", [CHECK_FAULT], False)` to the parameter table and remove the separate test.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: The "Fixed" entry describes an encoding fix to commands that are new in this unreleased version, and it adds a blank line inside the list. Fold the UTF-8 note into the "Added" bullet and remove the "Fixed" bullet and blank line

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: R5 2 touched test(s) pass against the pre-change code: test_help_lists_the_commands_and_options

**Choice**: Cycle 1 discarded

**Rationale**: single-voice. Replay only passed for unchanged serve and token help cases. The new root help case failed at base.

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: R6 If `git rev-parse --show-toplevel` hits the 5 s limit or cannot start, `_git` returns None and a checkout with a project tree is treated as outside Git. `show`, `check` and `view` then silently use `next.md` instead of `next-<branch>.md`. A failure of the branch query raises an error instead.

**Choice**: Cycle 1 discarded

**Rationale**: single-voice. The existing Git failure fallback is required by C1 and the approved design.

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: R7 The new handlers import from `waypoint.commands.plan.read`, while the decision and inbox handlers import from the command package. Import from `waypoint.commands.plan`, which already exports all four classes

**Choice**: Cycle 1 discarded

**Rationale**: single-voice. The private import path does not change the exposed commands.

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: R8 `view.current` points to the enclosing outline row when `>>>` is on a sub-step, while `show` prints the sub-step. A consumer of the JSON cannot identify the current sub-step from `current`. This follows from using `outline` for `steps`, and the rst documents it, so it is a contract gap to settle before PRDs 00294 and 00295.

**Choice**: Cycle 1 discarded

**Rationale**: single-voice. The outline row is the documented JSON contract.

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: R9 The PRD lists `faults` under "New symbols", but no function or class of that name exists in the read module. Only local variables and the JSON key use the name.

**Choice**: Cycle 1 discarded

**Rationale**: single-voice. The PRD requires lint output, supplied by the library, with no additional exported function contract.

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: R10 The PRD says a clean `check` exits 0 "with the reference's sentence", but `plan.mjs check` prints nothing. The code is also silent, which matches the reference, so the PRD wording is what is wrong.

**Choice**: Cycle 1 discarded

**Rationale**: single-voice. Clean check is silent in both tools.

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: R11 Not verified: pytest, mypy, ruff, `uv run waypoint spec` and the wheel contents were not run. This session had no shell and the inputs had no `## Test gate` block. The named tests exist, and B15 and B16 fail only because they could not be evaluated.

**Choice**: Cycle 1 discarded

**Rationale**: single-voice. The independent suite, type check, lint and installed wheel runs supplied this evidence.

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: R12 In a non-Git project tree, the root comes from `os.path.realpath`. The reference uses the shell's `$PWD`. Under a symlinked path (on macOS, `/tmp` and `/var` are symlinks), the `file:` line and the "no plan at" path can differ from Herdr. smoke.py lists no symlinked case.

**Choice**: Cycle 1 discarded

**Rationale**: single-voice. Confirmed logical alias versus canonical root for non-Git display. The project root rule remains canonical.

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: R1 The rework removed one `Fixed` bullet (prior R4) and added another of the same kind. `--folder` rejection is a fix to `show`, `check` and `view`, which are new in this unreleased version, so no released command had the bug. Delete the bullet, and if the behaviour should be noted, add it to the plan commands' `Added` bullet.

**Choice**: tail sweep

**Rationale**: Two reviewers found a second Fixed entry for unreleased commands. Keep folder validation in Added.

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: R2 The indented JSON test uses only ASCII plan text and checkout names. On an ASCII temporary path, disabling escaping for `view` alone still passes. The supplied negative control added a Unicode temporary root. Put a non-ASCII character in the checkout fixture or the indented test’s plan so the check works on every runner.

**Choice**: discarded (single-voice)

**Rationale**: Only Bob raised the ASCII-only fixture. The compact test still pins escaping. The indented case depends on the temporary path.

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: R3 The fail-first replay lists `test_view_json_has_sum_and_steps` and `test_view_indents_faults_and_keeps_the_file_unchanged` as passing against the pre-change code. Both are test-only rework for prior R2. They pin behavior that already shipped with `ensure_ascii=True`, so they pass by design. The recorded negative control shows they fail when JSON escaping is off.

**Choice**: discarded (single-voice)

**Rationale**: Replay passed because the JSON behavior was unchanged. Disabling escaping under a Unicode root failed both tests.

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: R4 The fail-first replay lists the 4 rows of `test_view_says_fixable_for_a_fault_that_repair_removes` as passing against the pre-change code. This is the prior R3 change: a case moved into the parameter table. It keeps existing behavior, so the rows pass by design. The recorded negative control with wrong lint messages made all four rows fail.

**Choice**: discarded (single-voice)

**Rationale**: Replay passed because the wait behavior was unchanged. Replacing messages failed all four cases.

### [autonomous] 2026-12-29T23:12:16Z

**Decision**: The rework removed one `Fixed` bullet (prior R4) and added another of the same kind. `--folder` rejection is a fix to `show`, `check` and `view`, which are new in this unreleased version, so no released command had the bug. Delete the bullet, and if the behaviour should be noted, add it to the plan commands' `Added` bullet.

**Choice**: auto-fixed

**Rationale**: fixed by review-close
