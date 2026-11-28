---
design: skip
default_model: sonnet
model_tier_rationale: Triage stub; one small error-path fix once the cause is confirmed.
---
# LLM command timeout can raise a raw PermissionError

Source: found 2026-11-28 on branch `feature/merge-klyreon-to-bim`, during a full-suite run for the 00151 cycle-1 deferral fix (commit 1d96e300).

## Problem

One full run (`BUVIS_DEV_MODE=1 uv run --no-sync pytest`, macOS, Seatbelt session) failed
`tests/tools/bim/test_llm_command.py::TestCommandRunCli::test_command_run_cli_timeout_kills_the_whole_process_group`:

```
src/tools/bim/shared/llm/base.py:269: in _run
    _kill_group(proc.pid)
src/tools/bim/shared/llm/base.py:184: in _kill_group
    os.killpg(pid, signal.SIGKILL)
E   PermissionError: [Errno 1] Operation not permitted
```

The test passed alone (5 of 5 timeout tests) and the next full run passed (8977 passed). `_kill_group` (added in e8cb193a, 00151 task 3) catches only `ProcessLookupError`. So when `killpg` fails with EPERM, a raw `PermissionError` escapes from `run_cli`, which should raise only `BackendError`.

Cause not confirmed. Candidates: macOS returns EPERM from `killpg` when the group holds only zombies or exiting processes. Another candidate is the Seatbelt profile (the same session showed `child setpgid ... Operation not permitted` from bash).

## Solution (to confirm in triage)

Reproduce under load, then pick one:
1. Treat EPERM from `killpg` like `ProcessLookupError` when `proc.poll()` shows the leader is gone.
2. Otherwise, fall back to `proc.kill()`, and turn the remaining `OSError` into `BackendError(BackendReason.TIMEOUT, ...)`.

## Requirements

### Must have
- A timeout in `run_cli` never lets a raw `OSError` reach the caller.
- A regression test that patches `os.killpg` to raise `PermissionError`, and that fails on the current code.

### Nice to have
- None.

## Tasks

### Phase 0: Triage
- [ ] Reproduce or confirm the EPERM cause, then promote this stub to the backlog with an exact fix - Acceptance: the cause is written into this PRD.
