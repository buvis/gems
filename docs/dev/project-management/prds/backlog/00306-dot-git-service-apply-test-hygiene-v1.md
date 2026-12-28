---
catchup: skip
design: skip
eligibility: test -f tests/tools/dot/test_git_service_branch_quoting.py
default_model: sonnet
model_tier_rationale: transcription only - exact replacement lines given, test-only, edits existing tests
---

# Dot git service apply test hygiene

Source: review of PRD 00277, `docs/dev/project-management/reviews/00277-dot-git-service-unquoted-branch-and-temp-path-v1-review-1.md`. Scope: repo.

## Problem

PRD 00277 made `DotGitService._run_patch` quote the temp path with `shlex.quote`. Nine apply tests in `tests/tools/dot/test_git_service.py` still cut that path out of the command with `str.split`. When `TMPDIR` holds a space, the path keeps its quote marks: three tests fail and six pass without testing anything. The real-git test `tests/tools/dot/test_git_service_branch_quoting.py` also has a redundant root glob and a cwd glob that an unrelated file can fail. (unverified library claim)

## Solution

Parse the temp path with `shlex.split`, and run the real-git test from an empty cwd. No production code changes.

## Requirements

### Must have
- Each of the nine apply tests takes the temp path with `shlex.split(...)[-1]`, still asserts what it asserts today, and passes when `TMPDIR` holds a space. (unverified library claim)
- The real-git test drops the redundant root glob.
- The real-git test runs `branch_info()` with an empty cwd and keeps the cwd glob.

### Nice to have
- None.

## Implementation

### Module: apply tests
- **Location**: `tests/tools/dot/test_git_service.py`
- **Responsibility**: tests of `apply_patch`, `apply_patch_reverse` and `apply_reverse_to_worktree`
- **Exports**: none

Add `import shlex`. In the six cleanup tests, replace the lines `parts = cmd.split(P)`, `assert len(parts) == 2` and `tmpfile = parts[1].strip()` with `assert cmd.count(P) == 1` and `tmpfile = shlex.split(cmd)[-1]`, where `P` is the same literal as before. In the three `fake_exe` helpers, replace the `command.split(...)` line with `tmpfile = shlex.split(command)[-1]`.

Premise: exactly nine lines in this file match `(cmd|command)\.split\("cfg apply`. Re-check before editing; on another count, skip and report.

### Module: real-git branch test
- **Location**: `tests/tools/dot/test_git_service_branch_quoting.py`
- **Responsibility**: proves a branch name with shell characters runs no extra command
- **Exports**: none

In `test_branch_with_shell_characters_runs_no_extra_command`, add `monkeypatch.chdir(tmp_path)` before `info = service.branch_info()`. Delete `assert list(root.glob("pwned_branch*")) == []`. Keep the `root.iterdir()` assert and the `Path.cwd().glob` assert.

### Dependencies
- apply tests: No dependencies (foundation)
- real-git branch test: No dependencies (foundation)

## Tasks

### Phase 0: Foundation
- [ ] Parse the temp path with `shlex.split` in `tests/tools/dot/test_git_service.py` - `uv run pytest tests/tools/dot/test_git_service.py` passes, also with `TMPDIR` set to an existing directory under `docs/dev/tmp/` whose name holds a space; `rg -c 'shlex\.split\((cmd|command)\)\[-1\]' tests/tools/dot/test_git_service.py` prints 9 (unverified library claim)
- [ ] Tighten the asserts in `tests/tools/dot/test_git_service_branch_quoting.py` - `uv run pytest tests/tools/dot/test_git_service_branch_quoting.py` passes; `rg -c 'root\.glob' tests/tools/dot/test_git_service_branch_quoting.py` finds no match

## Success Criteria

- `uv run pytest tests/tools/dot/test_git_service.py tests/tools/dot/test_git_service_branch_quoting.py` passes, with and without a space in `TMPDIR`. (unverified library claim)
- `uv run pytest -m dot` passes.
