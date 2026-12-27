---
design: skip
eligibility: "test -f tests/tools/dot/test_run_root_quoting.py"
default_model: sonnet
model_tier_rationale: One opt-out flag on one adapter method and one caller; every check fails loudly.
---
# `ShellAdapter` expands environment variables inside the quotes of an alias body

Source: review of PRD 00160 (fast-track card 00160, lanes Eve and Blake), `docs/dev/project-management/reviews/00160-dotfiles-root-runs-extra-commands-v1-review-1.md`. PRD 00160 quoted the dotfiles root in the `cfg` alias; its Risk section named this adapter behaviour as out of scope.

Scope: repo

## Problem

`ShellAdapter._expand_alias` (`src/lib/buvis/pybase/adapters/shell/shell.py`) passes every alias body through `os.path.expandvars`. A caller that quotes a value with `shlex.quote` before it builds the body does not get what it expects: the expansion runs on the quoted text, so a literal `$NAME` or `${NAME}` inside the quotes is replaced by the environment value.

Measured in the PRD 00160 review: root `x$EVIL` with `EVIL="a';touch pwned_env;'"` created `pwned_env` while `DotGitService` was built, because the value closes the quote and runs. A later `cfg` call expands the same way, without the repository guard.

The attacker must control two environment values, so the gain is small. The defect is that a caller cannot make an alias body final text: `DotGitService` builds a body that is already complete and quoted, and has no way to say so.

## Solution

Add a keyword-only argument `expand_env: bool = True` to `ShellAdapter.alias`. The adapter stores it with the body. `_expand_alias` runs `_expand_environment_variables` on the body only when it is true.

- The default keeps today's behaviour for every existing caller and every existing test.
- `DotGitService.__init__` passes `expand_env=False`, because its body is final text.
- `CommandRun.__init__` (`src/tools/dot/commands/run/run.py`) passes `expand_env=False` too. PRD 00275 is done and quotes the root there, but the adapter still expands `$NAME` inside those quotes (measured in the PRD 00275 review: root `x$EVIL` with `EVIL="a';touch pwned_env;'"` created `pwned_env` through `dot run`).

The argument is not a hidden default change: a body with `${VAR}` and `expand_env=False` runs with the text `${VAR}` unchanged, and the shell expands it, which is the plain shell rule.

## Requirements

### Must have
- `ShellAdapter.alias("cfg", body, expand_env=False)` followed by `exe("cfg x")` sends the body to the shell with a `$NAME` inside single quotes unchanged.
- `ShellAdapter.alias("cfg", body)` still expands `${VAR}` in the body, as the existing tests in `tests/lib/pybase/adapters/test_shell_adapter.py` pin.
- With a real shell and a real bare repository at a root named `x$EVIL` (`EVIL` set to `a';touch pwned_env;'`), building `DotGitService` creates no file in the root's parent directory.
- With the same root and a real shell, `dot run` (`CommandRun`) creates no file in the root's parent directory.
- `CHANGELOG.md` gains a `### Fixed` line under `[Unreleased]`: `- **dot**: a dollar sign in the dotfiles root path is no longer expanded inside the quoted git alias, which let an environment value run as a command.`

### Nice to have
- Tighten `tests/tools/dot/test_run_root_quoting.py` (LOW findings of the PRD 00275 review, `docs/dev/project-management/reviews/00275-dot-run-root-unquoted-v1-review-1.md`): drop the two redundant asserts, assert `not result.success` in the metacharacter test, and use the PRD 00275 literal roots in the alias tests.

## Implementation

### Module: alias expansion opt-out
- **Location**: `src/lib/buvis/pybase/adapters/shell/shell.py`, `src/tools/dot/git/service.py`, `src/tools/dot/commands/run/run.py`, `tests/lib/pybase/adapters/test_shell_adapter.py`, `tests/tools/dot/test_git_service_root_quoting.py`, `tests/tools/dot/test_run_root_quoting.py`, `CHANGELOG.md`
- **Responsibility**: let a caller register an alias body that is final text
- **Exports**: none
- New symbols: `expand_env`, `test_alias_without_expansion_keeps_dollar_names_inside_quotes`, `test_root_with_a_dollar_name_runs_no_extra_command`, `test_run_at_a_dollar_name_root_runs_no_extra_command`
- **Risk**: `ShellAdapter` keeps aliases in a dict of name to body. Store a small record, or a second dict of names that opt out, whichever changes fewer lines; tests read `aliases` directly in places (`tests/lib/pybase/adapters/test_shell_adapter.py` lines 44-84), so keep `aliases` a name-to-body dict and add the opt-out as a separate set. The library stays interface-agnostic: no new import.

### Dependencies
- alias expansion opt-out: No dependencies (foundation)

## Test Strategy

Unit test in the adapter test file for the opt-out and the default. One real-shell test in `tests/tools/dot/test_git_service_root_quoting.py` for the `x$EVIL` root, and one in `tests/tools/dot/test_run_root_quoting.py` for `dot run`, each with the same isolation and skips as the other tests in its file.

## Tasks

### Phase 0: Fix
- [ ] Add the two new tests; watch them fail - Acceptance: `uv run pytest tests/lib/pybase/adapters/test_shell_adapter.py tests/tools/dot/test_git_service_root_quoting.py -k "without_expansion or dollar_name"` fails on the unmodified code.
- [ ] Add `expand_env` to `ShellAdapter.alias` and `_expand_alias`, and pass `expand_env=False` in `DotGitService.__init__` and `CommandRun.__init__` (depends on: previous task) - Acceptance: the same command passes.
- [ ] Add the CHANGELOG line (depends on: previous task) - Acceptance: `rg -n "dollar sign in the dotfiles root path" CHANGELOG.md` prints one line.

## Success Criteria

- `uv run pytest -m lib` and `uv run pytest -m dot` pass; the project's full test gate (`uv run pytest`) passes.
