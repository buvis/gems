---
head_sha: 051ceeba760e132f54b2f3e261940596ea6889f7
reviewers: alice, blake, eve, bob, carl
---

## Alice

**00261-bim-serve-patch-validates-backmatter-v1-c1**
[ALICE] ⚪ Non-string `field` on POST /api/actions/patch raises TypeError from `_check_key`, HTTP 500 instead of 422 | File: src/tools/bim/commands/serve/_actions.py | Task: general
[ALICE] ⚪ List value checked item by item is tested only for a None item | File: tests/tools/bim/test_serve_actions.py | Task: general
R1-R13: pass

## Blake

**00261-bim-serve-patch-validates-backmatter-v1-c1**
[BLAKE] ⚪ Non-string `field` gives 500 not 422 on the actions route | File: src/tools/bim/commands/serve/_actions.py | Task: general
[BLAKE] ⚪ Dict or number values are stringified by `check_backmatter`; outside the spec's rules | File: src/tools/bim/shared/edit_helpers.py | Task: general
B1-B19: pass

## Eve

**00261-bim-serve-patch-validates-backmatter-v1-c1**
FIX (all LOW, none confirmed): bad key for `reference`/`reference_extend` has no route test; non-string `field` gives 500; `test_patch_action_extends_backmatter` duplicates half of the accept test.
VERIFY: the full gate (run by the driver: 11017 passed, ruff and mypy clean).
KNOWN: 8 items, all pre-existing or out of scope (see the item report).
D1-D5: pass

## Bob

**00261-bim-serve-patch-validates-backmatter-v1-c1**
Codex sandbox failed to start; a general-purpose subagent stood in.
[BOB] 🟡 Nested else/if in `handle_patch` can be an elif chain | File: src/tools/bim/commands/serve/_actions.py | Task: general
[BOB] ⚪ Non-string `field` gives 500 not 422 | File: src/tools/bim/commands/serve/_actions.py | Task: general
R1-R13: pass

## Carl

**00261-bim-serve-patch-validates-backmatter-v1-c1**
[CARL] ✅ No issues found
R1-R13: pass

Verdict: converged
Tests: 11017 passed, 0 failed, 16 skipped (fast-track batch suite)
codex_rung_guard: not fired
