---
prd: docs/dev/project-management/prds/wip/00239-bim-frontend-test-pin-hardening-v1.md
review: 1
date: 2026-11-30
head_sha: b69a88ea0b0ad6532285175904a89bfeaa618b2e
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: 4e4273bd
  carl: 1b75e0ec
---

# Review: 00239-bim-frontend-test-pin-hardening-v1

Diff range: `cb00c8ca328cb39097f3b2784b9d398ee1da4d38..b69a88ea0b0ad6532285175904a89bfeaa618b2e`

codex_rung_guard: not fired

## Review Summary

Reviewed: 1 completed task
PRDs checked: 00239-bim-frontend-test-pin-hardening-v1.md
Scope: full review (cycle 1), `review-stage --since work_start_sha` (cycle id `00239-c1-20261130`). Pack: ok. Stage errors: none. Consensus engine: legacy. Tautology check: 10 test functions in 1 file, no `[MECH]` hit. Fail-first replay: 1 touched test ran at base `cb00c8ca`, 0 failed, 1 passed (`test_bim_test_script_selects_widget_tests`); its `[MECH]` 🟡 line is absorbed into R1 (finder `mech-check`, R1's 🟡 cell comes from it). No carry-forward (cycle 1, no earlier checks file). Consolidation: `consolidate_findings.py` (script, not model-side); the `[MECH]` absorption was done by hand per step 6.

Mechanical facts: `TestFrontendJob.test_bim_test_script_selects_widget_tests` 5 lines (line 188), at the end of `TestFrontendJob`. The commit `2c419f12` changes only `tests/dev/test_ci_workflow.py` (+6 lines).

Coordinator checks (same HEAD, scratch copies only, script `docs/dev/tmp/review_replay_00239.py`). Each case copies `test.yml`, the BIM frontend `package.json` and `src/` tree, postup's frontend `package.json` and the test file into a temp dir, applies one edit, and runs pytest on the test file. The tracked BIM `package.json` (sha256 `6f7759659d2d...`) and `date-widget.test.mjs` (`95d620249e63...`) were unchanged after both runs.

The two independent scratch mutations the PRD task asks for, HEAD test file (`-k test_bim_test_script_selects_widget_tests`):
- S1 script value changed, `scripts.test` set to `true`: exit 1, 1 failed, `assert 'true' == "node --test ...*/*.test.mjs'"`.
- F1 widget test renamed `date-widget.test.mjs` to `date-widget.test.js` (no file left for the glob): exit 1, 1 failed, `AssertionError: BIM npm test would run zero tests`.

Two more cases, same HEAD test file:
- S2 glob suffix in the script changed to `node --test 'src/**/*.test.js'`: exit 1, 1 failed, `assert "node --test ...**/*.test.js'" == "node --test ...*/*.test.mjs'"`.
- F2 widget test moved out of `src/` to `frontend/tests/`: exit 1, 1 failed, `AssertionError: BIM npm test would run zero tests`.
- C0 unmutated control: exit 0, 1 passed.

The same 5 cases with the base test file (`cb00c8ca`, `-k TestFrontendJob`, which holds only the old `test_every_frontend_package_runs_npm_test` pin): all 5 pass (exit 0). So the new test, not the old pin, catches both PRD gaps: a no-op or changed script value (Problem item 2) and a glob that selects no file (Problem item 1).

Success-criteria commands at HEAD: `uv run pytest tests/dev/test_ci_workflow.py` gave `31 passed`; `uv run ruff check src tests` gave `All checks passed!` (both with the scratch `CARGO_HOME` and `BUVIS_SKIP_FRONTEND=1`). The full suite (which includes `tests/dev`) is the reused gate run below. Blake counted 2 tests in `date-widget.test.mjs`, which agrees with the post-push `tests 2` expectation.

Row checks:
- R1: true as a computed fact, not a defect. The test pins state that already holds, so it passes at base by design; the base-file replay above shows the mutations pass the old pin and fail the new test. The unrecorded-mutations part no longer holds: both mutations are recorded above.
- R2: same gap as R1's second half; now recorded above.
- R3: true; the BIM CI log check (`tests 2`, `pass 2`, `fail 0` in step "Test frontend" of `frontend (bim)`) is the outer controller's post-push item by design.

Verification-check queue: nothing queued this cycle, so no checks file. Bob's first VERIFY item (`bash docs/dev/tmp/mutate_00239.sh`) is not queued: command shape (a scratch script that runs `rm -rf` and `sed -i`, not a project verification command); the coordinator ran the equivalent read-only replay above instead. Bob's second VERIFY item (the CI log) names no local command and stays a post-push item.

### Agent Status
- Alice: ✅ Available (legacy consensus engine, `autopilot:alice`, high effort)
- Blake: ✅ Available (`autopilot:blake`, high effort)
- Bob: ✅ Available through the Claude fallback. `codex-run.sh` exited 3 with `refusing nested dispatch (already inside a CLI agent)`: this session runs under a CLI controller (`CODEX_SESSION_ID` is set), so the wrapper's nested-dispatch guard refuses. Per SKILL.md step 5 (exit 3) and the operator's instruction, a separate Claude subagent (`autopilot:worker-opus`, model opus, high effort) ran Bob's exact inlined prompt. The only edits replaced the sandbox and cat/sed reading instructions with the Read tool (`docs/dev/tmp/bob-fallback-prompt-00239-c1-20261130.md`, built by `docs/dev/tmp/build_bob_prompt_00239.py`). No codex thread id this cycle.
- Carl: ⚠️ Unavailable: `gemini-run.sh` exited 3 with the same nested-dispatch guard refusal. The backend would have been copilot (`mise which copilot` resolves); no backend or model was selected. Exit 3 is a dispatch-guard refusal, not exit 4, so Carl is not latched as permanently unavailable for the batch. A retry would hit the same guard, so none was sent. The `ui` lens is recorded as failed.
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented.

Dispatch rows: both CLI rows (`4e4273bd` bob, `1b75e0ec` carl) were ended with `--outcome error --detail "exit 3"`.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟡 | The new test passes against the pre-change code, so the replay's [MECH] flag fires. This is by design: it pins state that already holds (script value and the one `date-widget.test.mjs`), and it fails if either one changes. The diff and review artifacts do not record the two scratch mutations the PRD task asked for (script value changed, glob suffix changed), so the fail-first claim is unverified from the diff alone. | tests/dev/test_ci_workflow.py:188 | 1 | ALICE, BOB, mech-check |
| R2 | [1/3] | ⚪ | Task 1 says to record two scratch mutations. The script `docs/dev/tmp/mutate_00239.sh` exists, but its output appears in neither the commit message nor the review context. Static reading shows mutation 1 (`scripts.test` set to `true`) breaks line 191 and mutation 2 (`.test.mjs` renamed to `.test.js`) empties the `rglob` on line 192. The runs themselves are not on record. | tests/dev/test_ci_workflow.py:191 | 1 | BOB |
| R3 | [1/3] | ⚪ | Cannot statically verify: Success Criterion 3 says the `frontend (bim)` job log for step "Test frontend" shows `tests 2`, `pass 2`, `fail 0`. That step only runs after the PR to master opens. | .github/workflows/test.yml:234 | general | BOB |

## Alice

One low finding (merged into R1). All rubric rules pass.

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

No issues. Blake found the test at `tests/dev/test_ci_workflow.py:188`, the end of `TestFrontendJob`, with the spec's exact text; the commit changes only that file. He ran the test alone (pass), confirmed `package.json:13` holds the exact script value, and found one `*.test.mjs` file under the frontend `src` (`date-widget.test.mjs`, 2 tests). He did not run the scratch mutations or the post-PR CI log check. All blind-rubric rules pass.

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

Claude fallback (see Agent Status). Three low findings (R1, R2, R3). FIX: none. VERIFY: the scratch-mutation runs (`bash docs/dev/tmp/mutate_00239.sh`, not queued: command shape; covered by the coordinator replay above) and the post-PR `frontend (bim)` log. KNOWN: the test passes at base because the PRD pins existing state; the scratch mutations stand in as the proof that it can fail.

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

Verdict: 3 findings
Tests: 9881 passed, 0 failed, 17 skipped (reused from last-verification.json at 2c419f1)
