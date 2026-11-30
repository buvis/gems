---
design: skip
default_model: opus
model_tier_rationale: the polluting tests are unknown; finding them is diagnosis work, and the fix must remove a leak, not hide a symptom
---
# Full test suite fails on test order (dot two-host errors, engram harvest failures)

Source: autopilot build of PRD 00158 on branch `bugfix/empty-path-setting`, 2026-11-29 (step-7 full-suite runs at 24cf33fc; the branch changes neither dot nor engram).

## Problem

The full suite (`pytest -q`, serial; pytest-xdist is not installed) is not green, and the failure moves between runs:

- Run 1: 5 failures in engram. Four are in `tests/tools/engram/test_cli.py` (`test_harvest_dispatches_through_main_and_calls_harvest_entry_point_with_paths`, `test_harvest_prints_tab_separated_line_per_result`, `test_harvest_appends_error_suffix_when_result_has_error`, `test_harvest_exit_code_reflects_report_any_failed[upserted-0]`) and one is `tests/tools/engram/test_harvest.py::test_harvest_via_cli_then_source_deleted_finding_still_queryable_via_cli_query`. In the first one `assert len(calls) == 1` saw `[]`: the `fake_harvest` the test patched in with `monkeypatch.setattr("engram.cli.harvest", ...)` was never called, so `main` ran against a different `engram.cli` module object than the one the dotted-path patch reached. Some earlier test replaced or removed `engram.*` entries in `sys.modules` and left them that way.
- Runs 2 and 3: 10 errors in `tests/tools/dot/test_pull_divergence_two_hosts.py`, every one in the `two_host_setup` fixture (`tests/tools/dot/conftest.py:91`) at `git commit -m "Initial commit"`, `CalledProcessError` exit 128. The fixture sets `GIT_AUTHOR_*`/`GIT_COMMITTER_*` with monkeypatch and `user.name`/`user.email` in the clone, so a missing identity is not the obvious cause. `_run` (`tests/tools/dot/conftest.py:27-36`) captures stderr but drops it, so the log does not say why git refused. The same 10 errors were already recorded as pre-existing on 2026-11-13.

Both files pass when run alone: `pytest tests/tools/engram/` gave 1402 passed, and `pytest tests/tools/dot/test_pull_divergence_two_hosts.py` gave 10 passed. A run of `tests/lib tests/tools/backup tests/tools/bim tests/tools/braid tests/tools/dot` followed by the two engram files also passed for engram. So the pollution is order- or state-dependent and does not reproduce on every run. A red full suite hides real regressions: every autopilot step-7 gate and review must argue the failures away by hand.

## Solution

First make the dot failure explain itself: `_run` puts git's stderr in the raised error. Then find each polluting test by bisecting the full-suite order, and fix the leak where it starts (a test that edits `sys.modules`, the environment, the cwd, or git config without restoring it). The two target files then pass inside the full suite on every run. No `xfail`, `skip`, rerun plugin, or retry loop is allowed, and the target tests must not be weakened to tolerate the leaked state.

Rules for the investigation, so it runs unattended:

- Run the suite with the sandbox environment from the project memory: `CARGO_HOME=<scratch>/cargo-home BUVIS_SKIP_FRONTEND=1 BUVIS_DEV_MODE=1`, with `GIT_AUTHOR_*`/`GIT_COMMITTER_*` unset, `XDG_STATE_HOME` set to a scratch directory, and `BUVIS_CONFIG_DIR` set to a scratch directory holding `buvis-postup.yaml` with `roots: []`.
- Bisect by running a prefix of the collected test list followed by the target file (`pytest <earlier files> <target file> -p no:cacheprovider`). Halve the prefix until one earlier file reproduces the failure. If a target does not fail in three full-suite runs, record that in the commit message and fix only the candidates that the evidence below supports.
- Candidate polluters for engram are the test files that edit `sys.modules` or call `importlib.reload` (`rg -ln "sys.modules|importlib.reload" tests`), for example `tests/lib/pybase/configuration/test_click_import_side_effects.py`. Confirm a candidate by bisection before changing it.

## Requirements

### Must have
- `_run` in `tests/tools/dot/conftest.py` raises an error whose message holds the argv, the exit code and git's stderr when `check=True` and the command fails.
- The test that leaves `engram.cli` (or another `engram.*` module) replaced in `sys.modules` is found and fixed so it restores the module table it changed.
- The cause of exit 128 in `two_host_setup` is found from the stderr that the first requirement exposes, and fixed at the test that leaks the state git reacts to.
- Three consecutive full-suite runs show no failure and no error in `tests/tools/engram/test_cli.py`, `tests/tools/engram/test_harvest.py` and `tests/tools/dot/test_pull_divergence_two_hosts.py`.
- No `xfail`, `skip`, rerun plugin, retry loop, or weakened assertion is added to any of the three target files.

### Nice to have
- None.

## Implementation

### Module: dot test helpers
- **Location**: `tests/tools/dot/conftest.py`, `tests/tools/dot/test_conftest_run.py`
- **Responsibility**: Run git for the dot tests and report git's stderr when it fails.
- **Exports**: `_run` (unchanged signature)
- New symbols: `test_conftest_run.py`, `test_run_failure_reports_git_stderr`

### Module: polluting tests
- **Location**: the test files that bisection names; one of them is expected among the files `rg -ln "sys.modules|importlib.reload" tests` lists, such as `tests/lib/pybase/configuration/test_click_import_side_effects.py`
- **Responsibility**: Restore every piece of process-wide state a test changes (`sys.modules`, environment, cwd, git config) when the test ends.
- **Exports**: none

### Dependencies
- dot test helpers: No dependencies (foundation)
- polluting tests: Depends on [dot test helpers] (its stderr names the dot cause)

## Tasks

### Phase 0: Make the dot failure readable
- [ ] Change `_run` in `tests/tools/dot/conftest.py` so a failing command with `check=True` raises `AssertionError` whose message holds the argv, the exit code and `result.stderr`; add `test_run_failure_reports_git_stderr` in `tests/tools/dot/test_conftest_run.py` that runs `git` with an unknown subcommand and asserts the message holds the exit code and git's stderr text - Acceptance: `pytest tests/tools/dot/test_conftest_run.py tests/tools/dot/test_pull_divergence_two_hosts.py` passes.

### Phase 1: Remove the leaks
- [ ] Find the engram polluter by bisection (Solution rules) and fix it so it restores `sys.modules` (for example with `monkeypatch.setitem` on `sys.modules`, or a snapshot-and-restore fixture) (depends on: Phase 0) - Acceptance: `pytest <polluter file> tests/tools/engram/test_cli.py tests/tools/engram/test_harvest.py -p no:cacheprovider` passes, and the commit message names the polluter and the leaked state.
- [ ] Find the dot polluter by bisection, read the exit-128 stderr that Phase 0 now prints, and fix the leak at its source (depends on: Phase 0) - Acceptance: `pytest <polluter file> tests/tools/dot/test_pull_divergence_two_hosts.py -p no:cacheprovider` passes, and the commit message names the polluter, the git stderr and the leaked state.

## Success Criteria

- Three consecutive full-suite runs (`pytest -q -p no:cacheprovider` in the sandbox environment above) show no failure and no error in `tests/tools/engram/test_cli.py`, `tests/tools/engram/test_harvest.py` and `tests/tools/dot/test_pull_divergence_two_hosts.py`.
- `rg -n "xfail|pytest.mark.skip|flaky|reruns" tests/tools/engram/test_cli.py tests/tools/engram/test_harvest.py tests/tools/dot/test_pull_divergence_two_hosts.py` prints nothing new compared with master.
