---
design: skip
default_model: sonnet
model_tier_rationale: One alias body and its tests; every check fails loudly.
---
# `dot run` splits a `DOTFILES_ROOT` with a space or a shell character

Source: review of PRD 00160 (fast-track card 00160, lanes Eve and Blake), `docs/dev/project-management/reviews/00160-dotfiles-root-runs-extra-commands-v1-review-1.md`. PRD 00160 fixed the same defect in `DotGitService`; its Risk section named `dot run` as out of scope.

Scope: worktree bugfix/dot-root-shell-quoting

## Problem

`CommandRun.__init__` in `src/tools/dot/commands/run/run.py` registers the `cfg` alias with the body `git --git-dir=${DOTFILES_ROOT}/.buvis/ --work-tree=${DOTFILES_ROOT}`. The shell adapter expands `${DOTFILES_ROOT}` into the text, with no quoting. The shell then splits the result.

- A root with a space breaks every `dot run` call: git gets a path cut at the space.
- A root with a `;` runs the text after the `;` as a command. Probe from the PRD 00160 review: `DOTFILES_ROOT=".../dr4;touch pwned_run" dot run status` created the files `pwned_run` and `status` and exited 0.

The attacker must already control an environment variable, so the security gain is small. The cost is that `dot run` fails for any root path with a space.

## Solution

One change in `CommandRun.__init__`. Build the alias body from the resolved root, quoted once, with no `${...}` in the body:

```
git --git-dir=<Q1> --work-tree=<Q2>
```

`<Q1>` is `shlex.quote(f"{root}/.buvis/")`, `<Q2>` is `shlex.quote(root)`, and `root` is `os.environ["DOTFILES_ROOT"]` after the existing default step.

- Root `/home/user/dotfiles` gives `git --git-dir=/home/user/dotfiles/.buvis/ --work-tree=/home/user/dotfiles`, because the quote function leaves a plain path as it is.
- Root `/home/u s/dots` gives `git --git-dir='/home/u s/dots/.buvis/' --work-tree='/home/u s/dots'`.

`execute` does not change. The user's own arguments after `cfg` stay unquoted: `dot run` passes them to git on purpose.

## Requirements

### Must have
- For root `/home/user/dotfiles` the alias body is exactly `git --git-dir=/home/user/dotfiles/.buvis/ --work-tree=/home/user/dotfiles`.
- For root `/home/u s/dots` the alias body is exactly `git --git-dir='/home/u s/dots/.buvis/' --work-tree='/home/u s/dots'`.
- With a real shell and a real bare repository at `<tmp>/my dots/.buvis`, `CommandRun(...).execute()` with the argument `rev-parse --git-dir` succeeds.
- With a real shell and root `<tmp>/dr4;touch pwned_run` (no repository), `execute()` creates no file in `<tmp>`.
- `CHANGELOG.md` gains a `### Fixed` line under `[Unreleased]`: `- **dot**: \`dot run\` now works in a dotfiles root with a space or a shell character in its path. Before, the root was split by the shell, and text after a \`;\` in \`DOTFILES_ROOT\` ran as a command.`
- The line `dot run is not covered yet` added by the PRD 00160 follow-up is removed from the CHANGELOG entry for PRD 00160, because this PRD covers it.

### Nice to have
- None.

## Implementation

### Module: quoted root in dot run
- **Location**: `src/tools/dot/commands/run/run.py`, `tests/tools/dot/test_run.py`, `tests/tools/dot/test_run_root_quoting.py`, `CHANGELOG.md`
- **Responsibility**: keep the dotfiles root one shell word in the `dot run` alias
- **Exports**: none
- New symbols: `test_run_alias_quotes_a_root_with_a_space`, `test_run_reaches_the_repository_at_a_spaced_root`, `test_run_at_a_metacharacter_root_runs_no_extra_command`
- **Risk**: `tests/tools/dot/test_run.py` pins the literal alias body with `${DOTFILES_ROOT}` (line 22). That assertion pins the defect: change it to the resolved, quoted body for its root, and keep every other assertion. The adapter still expands environment variables in the body, so a root that contains a dollar name is rewritten inside the quotes; that is PRD 00276, not this one.

### Dependencies
- quoted root in dot run: No dependencies (foundation)

## Test Strategy

Real git and the real `ShellAdapter`, as in `tests/tools/dot/test_git_service_root_quoting.py` (same skip rules for Windows and a missing git, same `GIT_CONFIG_GLOBAL` isolation). The two alias-body tests use a `MagicMock` shell and assert the exact string passed to `shell.alias`.

## Tasks

### Phase 0: Fix
- [ ] Add the three new tests; watch them fail - Acceptance: `uv run pytest tests/tools/dot/test_run.py tests/tools/dot/test_run_root_quoting.py -k "alias_quotes_a_root or spaced_root or metacharacter_root"` fails on the unmodified code.
- [ ] Build the alias body from the quoted root in `CommandRun.__init__` and update the pinned alias assertion in `tests/tools/dot/test_run.py` (depends on: previous task) - Acceptance: `uv run pytest tests/tools/dot/test_run.py tests/tools/dot/test_run_root_quoting.py` passes.
- [ ] Add the CHANGELOG line and remove the PRD 00160 caveat (depends on: previous task) - Acceptance: `rg -n "dot run is not covered yet" CHANGELOG.md` prints nothing.

## Success Criteria

- `uv run pytest -m dot` passes; the project's full test gate (`uv run pytest`) passes.
