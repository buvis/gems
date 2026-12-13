---
eligibility: rg -q GIT_CONFIG_KEY_0 tests/tools/dot/conftest.py
design: skip
default_model: sonnet
model_tier_rationale: one autouse fixture with exact text and one regression test; a wrong fixture breaks named git tests loudly
---

# Tests never read the host git config

Source: follow-up of PRD 00153 cycle 1 verification (commit `5aabdfd2`, `test(dot): never sign two-host fixture commits with the host signing agent`).

## Problem

Tests that run real `git commit` read the developer's own `~/.gitconfig`. On a host that signs commits (`commit.gpgsign = true` with an SSH signing agent), a test commit asks that agent to sign, and the agent can refuse. On 2026-12-09 this made 10 tests in `tests/tools/dot/test_pull_divergence_two_hosts.py` error with git exit 128. Commit `5aabdfd2` fixed only the `two_host_setup` fixture in `tests/tools/dot/conftest.py`. About a dozen other test files create commits, and only some of them set `GIT_CONFIG_GLOBAL` or `GIT_CONFIG_COUNT` themselves. The suite result therefore depends on the host's git config, and CI cannot show the problem because CI runners do not sign.

## Solution

Add one autouse fixture to `tests/conftest.py` that points every test at a fresh global git config under `tmp_path`, and sets `GIT_CONFIG_NOSYSTEM=1`. The config sets a test identity and turns off commit and tag signing. A test or fixture that sets its own `GIT_CONFIG_GLOBAL` or `GIT_CONFIG_COUNT` still wins, because its `monkeypatch.setenv` runs after the autouse fixture.

## Requirements

### Must have
- Every test runs with `GIT_CONFIG_GLOBAL` set to a file under that test's `tmp_path` and `GIT_CONFIG_NOSYSTEM` set to `1`.
- That file holds exactly:
  ```
  [user]
  	name = Test User
  	email = test@example.invalid
  [commit]
  	gpgsign = false
  [tag]
  	gpgsign = false
  [init]
  	defaultBranch = master
  ```
- A regression test proves that `git config --global --list --show-origin`, run inside a test, names only the file under `tmp_path`.

### Nice to have
- None. The per-fixture override in `tests/tools/dot/conftest.py` from `5aabdfd2` stays; it is harmless and keeps that fixture explicit.

## Implementation

### Module: root test configuration
- **Location**: `tests/conftest.py`
- **Responsibility**: add `@pytest.fixture(autouse=True) def _isolated_git_config(tmp_path_factory, monkeypatch)`. It writes the config text above to `tmp_path_factory.mktemp("gitconfig") / "config"` and calls `monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(path))` and `monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")`. It uses `tmp_path_factory`, not `tmp_path`, so it does not create a `tmp_path` for tests that do not ask for one.
- **Exports**: none (pytest fixture).
- New symbols: `_isolated_git_config`

### Module: regression test
- **Location**: `tests/lib/test_git_config_isolation.py`
- **Responsibility**: `test_git_never_reads_the_host_global_config` runs `git config --global --list --show-origin` and asserts every `file:` origin is the `GIT_CONFIG_GLOBAL` path and that `commit.gpgsign=false` is listed.
- **Exports**: none.
- New symbols: `tests/lib/test_git_config_isolation.py`, `test_git_never_reads_the_host_global_config`

### Dependencies
- root test configuration: No dependencies (foundation)
- regression test: Depends on [root test configuration]

## Tasks

### Phase 0: Foundation
- [ ] Add `test_git_never_reads_the_host_global_config` in `tests/lib/test_git_config_isolation.py` - on a host with a `~/.gitconfig`, it fails before the fixture exists (the origin names the home file).

### Phase 1: Core
- [ ] Add `_isolated_git_config` to `tests/conftest.py` (depends on: Phase 0) - `pytest tests/lib/test_git_config_isolation.py tests/tools/dot/test_pull_divergence_two_hosts.py tests/tools/bim/test_git_commit.py` passes.

## Success Criteria

- `pytest tests/lib/test_git_config_isolation.py` passes.
- The project's full test gate passes once, after the last task.
- No `CHANGELOG.md` entry: this is a `test` change with no user-visible effect.
