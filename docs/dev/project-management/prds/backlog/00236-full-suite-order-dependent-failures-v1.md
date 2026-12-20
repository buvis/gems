---
design: skip
default_model: opus
model_tier_rationale: diagnosis work; the polluting tests are unknown, and the bisection and the leaked-state finding need judgment
---
# Diagnose the full-suite test-order failures (dot two-host errors, engram harvest failures)

Source: autopilot build of PRD 00158 on branch `bugfix/empty-path-setting`, 2026-11-29 (step-7 full-suite runs at 24cf33fc; the branch changes neither dot nor engram).

## Problem

The full suite (`pytest -q`, serial; pytest-xdist is not installed) is not green, and the failure moves between runs:

- Run 1: 5 failures in engram. Four are in `tests/tools/engram/test_cli.py` (`test_harvest_dispatches_through_main_and_calls_harvest_entry_point_with_paths`, `test_harvest_prints_tab_separated_line_per_result`, `test_harvest_appends_error_suffix_when_result_has_error`, `test_harvest_exit_code_reflects_report_any_failed[upserted-0]`) and one is `tests/tools/engram/test_harvest.py::test_harvest_via_cli_then_source_deleted_finding_still_queryable_via_cli_query`. In the first one `assert len(calls) == 1` saw `[]`: the `fake_harvest` the test patched in with `monkeypatch.setattr("engram.cli.harvest", ...)` was never called, so `main` ran against a different `engram.cli` module object than the one the dotted-path patch reached. Some earlier test replaced or removed `engram.*` entries in `sys.modules` and left them that way.
- Runs 2 and 3: 10 errors in `tests/tools/dot/test_pull_divergence_two_hosts.py`, every one in the `two_host_setup` fixture (`tests/tools/dot/conftest.py:91`) at `git commit -m "Initial commit"`, `CalledProcessError` exit 128. The fixture sets `GIT_AUTHOR_*`/`GIT_COMMITTER_*` with monkeypatch and `user.name`/`user.email` in the clone, so a missing identity is not the obvious cause. `_run` (`tests/tools/dot/conftest.py:27-36`) captures stderr but drops it, so the log does not say why git refused. The same 10 errors were already recorded as pre-existing on 2026-11-13.

Both files pass when run alone: `pytest tests/tools/engram/` gave 1402 passed, and `pytest tests/tools/dot/test_pull_divergence_two_hosts.py` gave 10 passed. A run of `tests/lib tests/tools/backup tests/tools/bim tests/tools/braid tests/tools/dot` followed by the two engram files also passed for engram. So the pollution is order- or state-dependent and does not reproduce on every run. A red full suite hides real regressions: every autopilot step-7 gate and review must argue the failures away by hand. The polluting tests are not known yet, so a fix cannot name the files it must change.

## Solution

Find each polluting test by bisecting the full-suite order, and write what the bisection shows to one report, `docs/dev/project-management/audit-results/00236-order-dependent-failures.md` (link-ok: this PRD creates the report). The report is the only output: no file under `src/` or `tests/` changes.

Out of scope: the fix, including the change that makes `_run` in `tests/tools/dot/conftest.py` report git's stderr. A later PRD, created with /create-prd from the report, fixes each leak at its source.

Rules for the investigation, so it runs unattended:

- Run the suite with the sandbox environment from the project memory: `CARGO_HOME=<scratch>/cargo-home BUVIS_SKIP_FRONTEND=1 BUVIS_DEV_MODE=1`, with `GIT_AUTHOR_*`/`GIT_COMMITTER_*` unset, `XDG_STATE_HOME` set to a scratch directory, and `BUVIS_CONFIG_DIR` set to a scratch directory holding `buvis-postup.yaml` with `roots: []`.
- Give every pytest command `-p no:cacheprovider --tb=long -l`. When `_run` fails, the `-l` locals of the `subprocess.run` frame show `stderr = ...`, so git's stderr is readable without a code change (checked 2026-12-10 with pytest 9.2.0 on a fixture that runs a failing git command).
- Bisect by running a prefix of the collected test files, in collection order, followed by the target file. Halve the prefix until one earlier test file, followed by the target file, reproduces the failure. That two-file command is the bisection command.
- Candidate polluters for engram are the test files that edit `sys.modules` or call `importlib.reload` (`rg -ln "sys.modules|importlib.reload" tests`), for example `tests/lib/pybase/configuration/test_click_import_side_effects.py`. Name a candidate only after bisection confirms it.

Report format:

- A `## Full-suite runs` section with one line per full-suite run: the run number, the command, the pytest summary line, and the node ids of the target tests that failed or errored.
- A `## engram` section and a `## dot` section. Each holds one line that starts with each of these labels, in this order:
  - `Victim:` the node ids of the target tests that fail or error.
  - `Polluter:` the repo-relative path of the earlier test file that makes them fail, or `none found`.
  - `Bisection command:` the exact command that reproduces the failure: the polluter followed by the target file.
  - `Bisection output:` followed by a fenced block with the failure or error lines and the final pytest summary line of that command.
  - `Leaked state:` the process-wide state that the polluter leaves changed (`sys.modules` entries, environment, cwd, git config), with the evidence, or `not determined`.
- If more than one test file pollutes a target, repeat the five lines for each polluter.
- Write `Polluter: none found` when the target did not fail in the three full-suite runs, or when no single earlier file reproduces it. Then `Bisection command:` and `Bisection output:` hold the last command that ran and its output, and the section says why no single file reproduces the failure.

## Requirements

### Must have
- The report exists at the path in Module: order-dependence report.
- Its `## Full-suite runs` section records three full-suite runs, each with the command and the pytest summary line.
- Its `## engram` and `## dot` sections each hold the five labelled lines: `Victim:`, `Polluter:`, `Bisection command:`, `Bisection output:` and `Leaked state:`.
- Each `Polluter:` value is `none found` or the repo-relative path of an existing test file. A named polluter is confirmed: its bisection command, run again, fails or errors at a victim that the same section names.
- The `## dot` section quotes git's stderr for the exit 128, read from the `stderr = ` local that `-l` prints.
- No file under `src/` or `tests/` changes.

### Nice to have
- None.

## Implementation

### Module: order-dependence report
- **Location**: `docs/dev/project-management/audit-results/00236-order-dependent-failures.md` (link-ok: this PRD creates the report)
- **Responsibility**: Record each victim test, its polluting test file, the bisection command and its output, and the leaked state, as the input for the fix PRD.
- **Exports**: none

### Dependencies
- order-dependence report: No dependencies (foundation)

## Tasks

### Phase 0: Foundation
- [ ] Run the full suite three times (`pytest -q -p no:cacheprovider --tb=long -l` in the sandbox environment above) and write the report with its `## Full-suite runs` section - Acceptance: the report exists at the Module Location path, and its `## Full-suite runs` section holds three lines, each with the command, a pytest summary line, and the failing or erroring target node ids (or `no target failed`).

### Phase 1: Core
- [ ] Bisect the engram failures (Solution rules) and write the `## engram` section (depends on: Phase 0) - Acceptance: the `## engram` section holds one line that starts with each of `Victim:`, `Polluter:`, `Bisection command:`, `Bisection output:` and `Leaked state:`. The `Polluter:` value is `none found`, or a path for which `test -f` succeeds. When a polluter is named, its recorded bisection command, run again, fails or errors at a victim that the section names.
- [ ] Bisect the dot errors (Solution rules) and write the `## dot` section (depends on: Phase 0) - Acceptance: the `## dot` section holds one line that starts with each of `Victim:`, `Polluter:`, `Bisection command:`, `Bisection output:` and `Leaked state:`, and quotes git's stderr for the exit 128. The `Polluter:` value is `none found`, or a path for which `test -f` succeeds. When a polluter is named, its recorded bisection command, run again, errors at a victim that the section names.

## Success Criteria

- The report at the Module Location path has a `## Full-suite runs`, a `## engram` and a `## dot` section, and both target sections hold the five labelled lines.
- Every named polluter reproduces: its recorded bisection command, run again, fails or errors at a victim that its section names.
- `git diff --name-only origin/master...HEAD -- src tests` prints nothing.
