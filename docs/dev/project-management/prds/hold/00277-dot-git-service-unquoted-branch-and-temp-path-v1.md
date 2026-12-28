---
design: skip
default_model: sonnet
model_tier_rationale: Two quoted values in one file with exact command text; every check fails loudly.
---
# `DotGitService` pastes a branch name and a temp path into shell commands unquoted

Source: review of PRD 00160 (fast-track card 00160, lane Eve), `docs/dev/project-management/reviews/00160-dotfiles-root-runs-extra-commands-v1-review-1.md`. Both lines predate PRD 00160, which left string-built commands elsewhere in `dot` alone.

Scope: repo

## Problem

Two commands in `src/tools/dot/git/service.py` put a value into a shell string with no quoting:

- `branch_info` runs `cfg rev-list --count --left-right origin/{name}...HEAD` when `@{u}` fails. `name` is the current branch name. Git allows `;`, `$`, a backtick and a single quote in a branch name, so a branch named `a;touch pwned` runs the text after the `;`.
- `_run_patch` runs `cfg apply {flags} {tmpfile}`. `tmpfile` comes from `tempfile.mkstemp`, so it sits under `TMPDIR`. A `TMPDIR` with a space splits the path and `git apply` fails.

The first one needs a hostile branch name in a repository the user pulled; the second needs an unusual `TMPDIR`. The cost is a rare failure and a rare command run, in two commands.

## Solution

Quote both values with `shlex.quote`, the pattern the file already uses for every path argument:

- `f"cfg rev-list --count --left-right {shlex.quote(f'origin/{name}...HEAD')}"`: the revision range is one quoted word.
- `f"cfg apply {flags} {shlex.quote(tmpfile)}"`. `flags` is a fixed string chosen by the three callers; it stays unquoted.

A plain branch name such as `master` and a plain temp path give the same text as today, because the quote function leaves them as they are.

## Requirements

### Must have
- With a mock shell and branch name `master`, the fallback command is exactly `cfg rev-list --count --left-right origin/master...HEAD`.
- With a mock shell and branch name `a;b`, the fallback command is exactly `cfg rev-list --count --left-right 'origin/a;b...HEAD'`.
- With a mock shell and a temp path containing a space, the apply command is `cfg apply <flags> '<path>'`.
- With real git and a branch named `a;touch pwned_branch` that has no upstream, calling `branch_info` creates no file in the work tree.
- `CHANGELOG.md` gains a `### Fixed` line under `[Unreleased]`: `- **dot**: a branch name or a temp directory path with a shell character no longer runs extra commands or breaks \`dot\` git calls.`

### Nice to have
- None.

## Implementation

### Module: quoted branch and temp path
- **Location**: `src/tools/dot/git/service.py`, `tests/tools/dot/test_git_service.py`, `tests/tools/dot/test_git_service_branch_quoting.py`, `CHANGELOG.md`
- **Responsibility**: keep a branch name and a temp path one shell word
- **Exports**: none
- New symbols: `test_branch_fallback_quotes_the_branch_name`, `test_patch_apply_quotes_the_temp_path`, `test_branch_with_shell_characters_runs_no_extra_command`
- **Risk**: existing mock-shell tests may pin the unquoted text of these two commands; update only the expected string, never an assertion's meaning. The branch name also reaches `cfg branch --set-upstream-to` in `src/tools/dot/commands/setup/setup.py`, which already quotes it (`tests/tools/dot/test_setup.py`, `test_quotes_branch_name_with_shell_metacharacters`). Do not touch that file.

### Dependencies
- quoted branch and temp path: No dependencies (foundation)

## Test Strategy

Two mock-shell unit tests for the exact command text. One real-git test, skipped on Windows and without git, with `GIT_CONFIG_GLOBAL` set to the null device, like `tests/tools/dot/test_git_service_root_quoting.py`.

## Tasks

### Phase 0: Fix
- [ ] Add the three new tests; watch them fail - Acceptance: `uv run pytest tests/tools/dot/test_git_service.py tests/tools/dot/test_git_service_branch_quoting.py -k "branch_fallback_quotes or patch_apply_quotes or branch_with_shell_characters"` fails on the unmodified code.
- [ ] Quote both values in `branch_info` and `_run_patch` (depends on: previous task) - Acceptance: the same command passes.
- [ ] Add the CHANGELOG line (depends on: previous task) - Acceptance: `rg -n "branch name or a temp directory path" CHANGELOG.md` prints one line.

## Success Criteria

- `uv run pytest -m dot` passes; the project's full test gate (`uv run pytest`) passes.
