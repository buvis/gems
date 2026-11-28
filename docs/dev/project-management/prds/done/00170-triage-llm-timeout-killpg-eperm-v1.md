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

## Resolution (2026-11-28, commit d58a3701)

Cause confirmed. `_run` kills the group, waits for the leader, and then kills the group again in `finally`. By then only the dying grandchild is left. macOS answers EPERM, not ESRCH, for such a group. A scratch repro (kill, reap the leader, kill again) got 30 of 30 ESRCH on an idle machine. Under CPU load it got 18 EPERM out of 200.

Fix: `_kill_group` ignores `PermissionError` as well as `ProcessLookupError`, the same as `src/tools/sysup/runner.py` already does. Regression test: `test_command_run_cli_treats_eperm_from_a_dying_group_as_gone`, which failed on the old code. Full suite: 8978 passed.

## Requirements

### Must have
- A timeout in `run_cli` never lets a raw `OSError` reach the caller.
- A regression test that patches `os.killpg` to raise `PermissionError`, and that fails on the current code.

### Nice to have
- None.

## Tasks

### Phase 0: Triage
- [x] Reproduce or confirm the EPERM cause, then fix it - Acceptance: the cause is written into this PRD.
