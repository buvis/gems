---
prd: docs/dev/project-management/prds/wip/00278-alias-expansion-docs-and-root-quoting-tests-v1.md
review: 1
date: 2026-12-25
head_sha: 8e90dd774b4ab90f239bc744d8aa1b24d3d512bc
codex_thread_id: 01a2ad18-d1c0-7fb0-840b-f2d4b87a0e6f
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: disabled
dispatch_rows:
  bob: 2c812796
---

# Review: 00278-alias-expansion-docs-and-root-quoting-tests-v1

Diff range: `07df4729e44c487dd1de16490ab0daa8e09eb5aa..HEAD`

codex_rung_guard: not fired

Carl: unavailable. Copilot credits are exhausted (worktree plan, 2026-12-24), so that route was not retried, and no native gemini CLI is installed.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟡 | `test_expand_env_var_nonexistent` hedges with `or`, so either outcome satisfies it (pre-existing, not changed by this diff); assert `result == "echo $NONEXISTENT_VAR"` | tests/lib/pybase/adapters/test_shell_adapter.py:113 | general | ALICE, BOB, mech-check |
| R2 | [2/3] | ⚪ | The new `expand_env` text says the shell "still expands unquoted variables", but the shell also expands variables inside double quotes; "unquoted and double-quoted variables" would be complete (the current text is the PRD's own wording) | src/lib/buvis/pybase/adapters/shell/shell.py:35 | 1 | ALICE, BLAKE |
| R3 | [1/3] | 🟡 | The test docstring repeats the expansion rule and makes an unnecessary claim about its only legitimate use. Replace it with `The adapter expands variables in the alias body only.` | tests/lib/pybase/adapters/test_shell_adapter.py:274 | 1 | BOB |
| R4 | [1/3] | 🟡 | All nine replayed test cases pass against the base revision, triggering the literal R2 criterion. PRD 00278 explicitly requires unchanged production behavior. | N/A | general | BOB |
| R5 | [1/3] | ⚪ | Outside the listed requirements: the end-to-end alias expansion test still registers a `cfg` alias with `${DOTFILES_ROOT}`, which reads as if dot's `cfg` alias relies on expansion. That is false, because dot registers it with `expand_env=False` | tests/lib/pybase/adapters/test_shell_adapter.py:583 | general | BLAKE |
| R6 | [1/3] | 🟡 | 3 touched test(s) pass against the pre-change code: test_exe_expands_env_vars_in_alias_body, test_alias_without_expansion_keeps_dollar_names_literal, test_alias_registered_again_without_the_flag_expands_again | tests/lib/pybase/adapters/test_shell_adapter.py | general | mech-check |
| R7 | [1/3] | 🟡 | 2 touched test(s) pass against the pre-change code: test_root_holding_a_dollar_name_is_used_literally | tests/tools/dot/test_git_service_root_quoting.py | general | mech-check |
| R8 | [1/3] | 🟡 | 1 touched test(s) pass against the pre-change code: test_run_alias_quotes_a_root_with_a_space | tests/tools/dot/test_run.py | general | mech-check |
| R9 | [1/3] | 🟡 | 3 touched test(s) pass against the pre-change code: test_run_at_a_root_holding_a_dollar_name_uses_it_literally, test_run_at_a_metacharacter_root_runs_no_extra_command | tests/tools/dot/test_run_root_quoting.py | general | mech-check |

## Alice

- `test_expand_env_var_nonexistent` hedges with `or` (R1).
- The `expand_env` docstring omits double-quoted variables (R2).

R1: pass
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

## Blake

- The `expand_env` docstring can make a double-quoted body look literal (R2).
- The end-to-end `cfg` alias test reads as if dot relies on expansion (R5).

B1: pass
B2: pass
B3: pass
B4: pass
B5: pass
B6: pass
B7: pass
B8: pass
B9: pass
B10: pass
B11: pass
B12: pass
B13: pass
B14: pass
B15: pass
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

- R1, R3 and R4 above.
- FIX: redundant expansion docstring (R3).
- VERIFY: none.
- KNOWN: the either-or assert predates this diff (R1). The replayed cases pass at base because the PRD changes no production behaviour (R4).

R1: pass
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 9 findings
Tests: 10586 passed, 0 failed, 17 skipped (reused from last-verification.json at 913bdf6)
