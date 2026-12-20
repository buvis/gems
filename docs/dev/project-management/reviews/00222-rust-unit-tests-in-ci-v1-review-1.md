---
head_sha: 8a8edca731c448e24b37d71878dcb2684dca7ac0
reviewers: alice, blake, eve, bob, carl
---

Fast-track lane, one card (00222-rust-unit-tests-in-ci-v1-c1), range 2ef49207..8a8edca7. Full item report: docs/dev/tmp/00222-rust-unit-tests-in-ci-v1-c1-fast-track-review.md.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/5] | 🟡 | --locked cannot catch a stale Cargo.lock at this position: Install dependencies runs the hatch hook, whose maturin call (hatch_build.py:42-55, no --locked) rewrites the lock first | .github/workflows/test.yml | general | DOUBT |
| R2 | [1/5] | 🟡 | Pin test stays green when the step is neutered: step continue-on-error, working-directory, shell override, job-level if/continue-on-error on lint all pass | tests/dev/test_ci_workflow.py | general | DOUBT |
| R3 | [1/5] | ⚪ | cargo fmt ban lives in a test named for another rule, has no failure message, and reads only test.yml | tests/dev/test_ci_workflow.py | general | DOUBT |
| R4 | [1/5] | ⚪ | Cannot statically verify: the cargo test step links and passes on ubuntu-latest | .github/workflows/test.yml | 2 | CODEX |
| R5 | [1/5] | ⚪ | cargo fmt guard scans only test.yml; other workflows unguarded | tests/dev/test_ci_workflow.py | 1 | CODEX |

No CRITICAL or HIGH raised, so no row went to adversarial verification and no rework ran. The Medium and Low rows go to follow-up PRD 00238-ci-rust-step-hardening-v1 in backlog.

## Alice

**00222-rust-unit-tests-in-ci-v1-c1**
[ALICE] ✅ No issues found. R1-R13 pass. (Consensus fanout workflow refused by the Workflow tool: scriptPath outside readable dirs; the alice subagent carried the lane.)

## Blake

**00222-rust-unit-tests-in-ci-v1-c1**
[BLAKE] ✅ No issues found. B1-B19 pass.

## Eve

**00222-rust-unit-tests-in-ci-v1-c1**
FIX (Medium): --locked cannot catch a stale Cargo.lock after the hatch hook's maturin build rewrites it during Install dependencies.
FIX (Medium): the pin test passes under neutering mutations (continue-on-error, working-directory, shell, job-level if).
FIX (Low): cargo fmt ban in a test named for another rule, no message, reads only test.yml.
VERIFY: first CI run on ubuntu, lint job, step Run Rust unit tests prints `test result: ok. 81 passed`.
KNOWN: hatch_build.py maturin has no --locked (pre-existing); no cargo cache (PRD accepts).
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Bob

**00222-rust-unit-tests-in-ci-v1-c1**
[BOB] ⚪ Cannot statically verify the Linux link of the cargo test step.
[BOB] ⚪ cargo fmt guard scans only test.yml.
R1-R13 pass. D1-D5 pass. (codex CLI could not start its sandbox twice, `sandbox_apply: Operation not permitted`; a general-purpose Claude subagent carried the Bob prompt.)

## Carl

**00222-rust-unit-tests-in-ci-v1-c1**
[CARL] ✅ No issues found. R1-R13 pass.

Verdict: converged
Tests: 9625 passed, 0 failed, 16 skipped (fast-track batch suite)
codex_rung_guard: not fired
