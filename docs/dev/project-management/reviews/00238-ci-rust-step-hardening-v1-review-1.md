---
prd: docs/dev/project-management/prds/wip/00238-ci-rust-step-hardening-v1.md
review: 1
date: 2026-11-30
head_sha: d76abbd18bf5f04d9597b1a86bf0591f6ed96145
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: 9171c295
  carl: 46abb192
---

# Review: 00238-ci-rust-step-hardening-v1

Diff range: `80fc19bfa3851fea5df157bdc6df3bf9ec132f95..d76abbd18bf5f04d9597b1a86bf0591f6ed96145`

codex_rung_guard: not fired

## Review Summary

Reviewed: 2 completed tasks
PRDs checked: 00238-ci-rust-step-hardening-v1.md
Scope: full review (cycle 1), `review-stage --since work_start_sha` (cycle id `00238-c1-20261130`). Pack: ok. Stage errors: none. Consensus engine: legacy. Tautology check: 9 test functions in 1 file, no `[MECH]` hit. Fail-first replay: 2 touched tests ran at base `80fc19bf`, 1 failed (`test_lint_job_runs_cargo_test_after_toolchain_and_python_before_install`), 1 passed (`test_no_workflow_runs_cargo_fmt_while_the_crate_has_fmt_drift`); its `[MECH]` line merges into R1 below (finder `mech-check`). No carry-forward (cycle 1, no earlier checks file). Consolidation: `consolidate_findings.py` (script, not model-side). The script merged four findings about the fmt test into R1 by file (Blake's substring and steps-only lines, Bob's `[MECH]` line and Bob's substring line); R1's 🟡 cell comes from Bob's `[MECH]` line.

Mechanical facts: `test_lint_job_runs_cargo_test_after_toolchain_and_python_before_install` 13 lines; `test_no_workflow_runs_cargo_fmt_while_the_crate_has_fmt_drift` 9 lines. The workflow file is not Python.

Coordinator checks (same HEAD, scratch copies only, script `docs/dev/tmp/review_replay_00238.py`). Each case copies all four real workflows, `src/rust/Cargo.lock` and the test file into a temp dir, applies one edit, and runs `pytest tests/dev/test_ci_workflow.py -k TestRustUnitTests`. The tracked `test.yml` sha256 was `b56fa6f6beb4d1d3...` before and after both runs.

Problem item 2 mutations, HEAD test file (all five fail the pin test `test_lint_job_runs_cargo_test_after_toolchain_and_python_before_install`, exit 1, 1 failed and 1 passed):
- M1 step `continue-on-error: true`: `assert {'name': 'Run...-error': True} == {'name': 'Run...t/Cargo.toml'}`
- M2 step `working-directory: docs`: `assert {'name': 'Run...tory': 'docs'} == {'name': 'Run...t/Cargo.toml'}`
- M3 step `shell: echo {0}`: `assert {'name': 'Run...': 'echo {0}'} == {'name': 'Run...t/Cargo.toml'}`
- M4 job `lint` `if: false`: `assert not ({'continue-on-error', 'if'} & dict_keys(['if', 'runs-on', 'steps']))`
- M5 job `lint` `continue-on-error: true`: `assert not ({'continue-on-error', 'if'} & dict_keys(['continue-on-error', 'runs-on', 'steps']))`

Ordering, HEAD test file (all fail the same pin test):
- O1 step directly after `Install dependencies`: `assert 5 < 4`
- O2 step at the old end-of-lint position: `assert 9 < 4`
- O3 step before `actions/setup-python`: `assert 3 > 4`
- O4 step before `dtolnay/rust-toolchain`: `assert 1 > 4`

fmt coverage, HEAD test file (all fail `test_no_workflow_runs_cargo_fmt_while_the_crate_has_fmt_drift` with `assert not True` and the drift message):
- F1 `cargo fmt --check` step in the `test.yml` lint job
- F2 `cargo fmt --all -- --check` inside a multi-line `run` in `test.yml`
- F3 `cargo fmt --check` in a new job of the real `publish.yml`
- F4 `cargo fmt --check` in a new `extra.yaml`
- C0 unmutated control: exit 0, 2 passed.

Same 14 cases with the base test file (`80fc19bf`): M1-M5, O1, O2, F3 and F4 all pass (exit 0); only O3, O4, F1 and F2 fail. So the new asserts, not the old ones, catch the five mutations, the post-install order and the fmt runs outside `test.yml`.

Rust suite at HEAD: `cargo test --locked --manifest-path src/rust/Cargo.toml` (scratch `CARGO_HOME` and `CARGO_TARGET_DIR` under `docs/dev/tmp/ordered-autopilot/`) gave `test result: ok. 104 passed; 0 failed` (macOS). The PRD's post-push expectation of `81 passed` is stale; the post-push Linux check must expect 104 (R3).

Row checks:
- R1: the `[MECH]` part is a computed fact, not a defect. A ban on a tree that already complies passes at base by design, and the base-file replay above shows the widened scan is pinned (F3 and F4 pass the old test, fail the new one). The substring part is true but out of spec: the PRD must-have names `cargo fmt` literally, a missed variant such as `cargo +nightly fmt --check` still turns CI red on the crate's existing drift, and a bare `rustfmt` match would false-positive on `rustup component add rustfmt`. Bob files it under KNOWN; Blake calls it within spec.
- R2: true. The `lint` job and the workflow have no `defaults`, `env` or `container` today, and nothing pins that. A job-level or workflow-level `defaults.run.shell: echo {0}` neuters the step silently, the same mutation as M3 by another route.
- R3: true, verified above (104, not 81).
- R4: true; the Linux CI run is the outer controller's post-push item.
- R5: true; the PRD requires this placement, and the Linux link risk is in the PRD Risks.

Verification-check queue: 1 entry written to `00238-ci-rust-step-hardening-v1-checks-1.json` (source `bob`, from the Bob fallback's VERIFY bucket): the local Rust suite command, with the scratch `CARGO_HOME` this environment needs. The CI half of that VERIFY item cannot run locally and stays a post-push item.

### Agent Status
- Alice: ✅ Available (legacy consensus engine, `autopilot:alice`, high effort)
- Blake: ✅ Available (`autopilot:blake`, high effort)
- Bob: ✅ Available through the Claude fallback. `codex-run.sh` exited 3 with `refusing nested dispatch (already inside a CLI agent)`: this session runs under a CLI controller (`CODEX_SESSION_ID` is set), so the wrapper's nested-dispatch guard refuses. Per SKILL.md step 5 (exit 3) and the operator's instruction, a separate Claude subagent (`autopilot:worker-opus`, model opus, high effort) ran Bob's exact inlined prompt. The only edits replaced the sandbox and cat/sed reading instructions with the Read tool (`docs/dev/tmp/bob-fallback-prompt-00238-c1-20261130.md`, built by `docs/dev/tmp/build_bob_prompt_00238.py`). No codex thread id this cycle.
- Carl: ⚠️ Unavailable: `gemini-run.sh` exited 3 with the same nested-dispatch guard refusal. The backend would have been copilot (`mise which copilot` resolves); no backend or model was selected. Exit 3 is a dispatch-guard refusal, not exit 4, so Carl is not latched as permanently unavailable for the batch. A retry would hit the same guard, so none was sent. The `ui` lens is recorded as failed.
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented.

Dispatch rows: both CLI rows (`9171c295` bob, `46abb192` carl) were ended by hand with `--outcome error --detail "exit 3"`.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟡 | The `cargo fmt` ban matches only the literal substring "cargo fmt". It would miss `cargo +nightly fmt`, `cargo  fmt` and `cargo-fmt`. The spec does not ask for more, so this is a robustness gap only. | tests/dev/test_ci_workflow.py:172 | general | BLAKE, BOB, mech-check |
| R2 | [2/3] | ⚪ | The pin test blocks job-level `if` and `continue-on-error` on `lint`, but not `defaults.run.shell` or `defaults.run.working-directory`, `env`, or `container`. Any of these can neuter the step without touching the step dict. This goes beyond the listed Problem item 2 mutations and the PRD's Must-have, so it is optional. | tests/dev/test_ci_workflow.py:159 | 1 | ALICE, BOB |
| R3 | [1/3] | 🟡 | The PRD success criterion and the build replay record expect `test result: ok. 81 passed`, but that number is stale. The crate now has 104 `#[test]` functions, and every module is in the `lib.rs` tree, with no `#[ignore]` and no feature gate. A literal check of the first CI run will report a mismatch even when every test passes. | docs/dev/project-management/prds/wip/00238-ci-rust-step-hardening-v1.md | general | BOB |
| R4 | [1/3] | ⚪ | I did not run the Linux CI success criterion ("test result: ok. 81 passed" on ubuntu-latest). It can only be confirmed after the first push. | .github/workflows/test.yml:106 | general | BLAKE |
| R5 | [1/3] | ⚪ | The PRD requires the step to run first, so a Rust compile, link or test failure now stops the `lint` job before the audit, ruff, mypy and `tests/dev` steps run. A Linux link failure is still an open risk, because pyo3 0.30 uses `features = ["extension-module"]`. Before this change, the cargo step ran last, so those results stayed visible. | .github/workflows/test.yml | 2 | BOB |

## Alice

One low finding (R2). All rubric rules pass.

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

Three low findings: two merged into R1, one is R4. Blake located the step at `.github/workflows/test.yml:105`, after the toolchain (line 95) and setup-python (line 101) steps and before `Install dependencies` (line 108); he confirmed the exact step shape, the job-key assert, both order asserts, the separate fmt test over every `*.yml` and `*.yaml` file with the drift message, and that `hatch_build.py` and `CHANGELOG.md` are untouched. All blind-rubric rules pass.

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

Claude fallback (see Agent Status). Five findings (R1, R2, R3, R5). FIX: R2 (add `defaults` to the job-key set and ban a workflow-level `defaults`). VERIFY: R3 (run the Rust suite, record N, check CI prints the same N). KNOWN: the `[MECH]` pass at base (a ban on a compliant tree), the first-position step hiding later lint results (PRD-required), and the substring variants (speculative).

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

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

Not run: `gemini-run.sh` exit 3 (nested-dispatch guard, `CODEX_SESSION_ID` set). No backend or model was selected.

Verdict: 5 findings
Tests: 9880 passed, 0 failed, 17 skipped (suite run this cycle)
