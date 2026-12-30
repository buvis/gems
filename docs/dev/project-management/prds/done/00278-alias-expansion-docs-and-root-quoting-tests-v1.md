---
design: skip
eligibility: "rg -q expand_env src/lib/buvis/pybase/adapters/shell/shell.py"
default_model: sonnet
model_tier_rationale: Docstrings and test edits with exact targets; every check fails loudly.
---
# Alias expansion docstrings and root quoting tests are stale or loose

Source: review of PRD 00276, `docs/dev/project-management/reviews/00276-shell-adapter-expands-env-inside-alias-quotes-v1-review-1.md` (lanes Eve and Bob, six LOW or MEDIUM rows that did not block).

## Problem

Two docstrings say things that are false after PRD 00276. One says expansion cannot reach `$VAR` inside quoting a caller added. One names dot's `cfg` alias as a user of expansion. The tests for the root quoting are looser than they look, and one test pins three rules under one name.

## Solution

Correct the docstrings and tighten the tests. No production behaviour changes.

## Requirements

### Must have
- The docstring in `ShellAdapter` near line 144 says that expansion ignores quoting, so a body that holds quoted values needs `expand_env=False`.
- The docstring of the `expand_env` argument says that `False` turns off the adapter expansion only; the shell still expands unquoted variables.
- The test docstring near line 276 of the adapter tests names no dot example.
- The `alias("final", body)` then re-register rule has its own test, named `test_alias_registered_again_without_the_flag_expands_again`.
- Both dollar name tests assert `list(root.iterdir()) == [root / ".buvis"]`.
- The metacharacter test asserts `not result.success`, asserts that `result.error` names the root, and drops the `pwned_run` and `status` asserts.
- The alias tests in `tests/tools/dot/test_run.py` that expect a quoted body use the literal root `/home/u s/dots` of PRD 00275.

## Implementation

### Module: docstrings and tests
- **Location**: `src/lib/buvis/pybase/adapters/shell/shell.py`, `tests/lib/pybase/adapters/test_shell_adapter.py`, `tests/tools/dot/test_git_service_root_quoting.py`, `tests/tools/dot/test_run_root_quoting.py`, `tests/tools/dot/test_run.py`
- **Responsibility**: make the text and the tests state the rule that the code has
- **Exports**: none
- New symbols: `test_alias_registered_again_without_the_flag_expands_again`

### Dependencies
- docstrings and tests: No dependencies (foundation)

## Tasks

### Phase 0: Tidy
- [ ] Correct the three docstrings - Acceptance: `uv run pytest tests/lib/pybase/adapters/test_shell_adapter.py` passes.
- [ ] Split and tighten the tests - Acceptance: `uv run pytest tests/lib/pybase/adapters/test_shell_adapter.py tests/tools/dot/test_git_service_root_quoting.py tests/tools/dot/test_run_root_quoting.py tests/tools/dot/test_run.py` passes.

## Success Criteria

- `uv run pytest` passes.
