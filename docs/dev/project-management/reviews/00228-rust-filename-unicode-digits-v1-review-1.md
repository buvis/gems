---
prd: docs/dev/project-management/prds/wip/00228-rust-filename-unicode-digits-v1.md
review: 1
date: 2026-11-30
head_sha: 15d94cf8d7eecef8ab6a8c1228f7a1cbce599e0c
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: 233e8015
  carl: 491cba6d
---

# Review: 00228-rust-filename-unicode-digits-v1

Diff range: `c2eb47f61c6c5ee8669390cc881111eeaecaf22f..15d94cf8d7eecef8ab6a8c1228f7a1cbce599e0c`

codex_rung_guard: not fired

## Review Summary

Reviewed: 2 completed tasks
PRDs checked: 00228-rust-filename-unicode-digits-v1.md
Scope: full review (cycle 1), `review-stage --since work_start_sha` (cycle id `00228-c1-20261130`). Pack: ok. Stage errors: none. Tautology check: 17 test functions in 1 file, no `[MECH]` hit. Fail-first replay: skipped by the harness (`runner produced no results (exit 0: 42 skipped in 0.17s)`): the base worktree has no built `_core`, so every parity test skips there, and the replay does not run Rust tests.

Mechanical facts: `test_rust_filename_date_utc` 18 lines; the Rust file is not measured by the `ast` block (non-python).

Gate-session checks (same HEAD, same sandbox, test env as the gate command):
- Test gate red: 2 failures, both `tests/tools/bim/test_serve_app.py::TestRemoteTokenHandoff::test_sighup_stops_a_real_server_gracefully_without_traceback` (`[0.0.0.0]` and `[127.0.0.1]`), each `Failed: server did not start` (gate log `docs/dev/tmp/gate-00228-c1-20261130.log`, run took 12:53). Re-run alone at HEAD (`python3 docs/dev/tmp/full_suite.py tests/tools/bim/test_serve_app.py -k TestRemoteTokenHandoff`): `PASS 8 FAIL 0 SKIP 0 EXIT 0`. The diff does not touch `bim serve`. The build session saw the same test fail once (`[127.0.0.1]`) under full-suite load and pass alone. Pre-existing load flake of a real-server start-up timeout, out of scope for this PRD.
- `rg -n "non-ASCII digits" CHANGELOG.md`: line 21 (the 00165 entry) and line 24 (this PRD's entry, word for word as the PRD requires). The PRD's "one line" count cannot hold; build recorded it in `autonomous_decisions`.
- Fail-first order for the Rust tests: `d198774a` and `7f4061e3` change only test code in `src/rust/src/parser/enrichment.rs`, and the fix `a91a61bd` lands after them. The build recorded the red run (task 1 attempt: Devon `exploit_fixed`, 8 wrong implementations rejected).
- No-skip for the 3 new parity cases: Alice and Blake each ran `test_rust_python_parity.py -k filename_date_utc`: 5 passed, 0 skipped. Both ran `test_cache_zone.py`: 7 passed. `cargo test ... unicode_digit` passed 2/2 (Blake), `cargo test enrichment` 11/11 (Alice).
- Alice checked the run-of-ten rule against Python `int(c)` for all 770 Nd characters of Unicode 17.0.0: no mismatch.

Consolidation note: the script's output is copied unchanged, except R8's issue cell, where the test id `[0.0.0.0|127.0.0.1]` became `[0.0.0.0]` / `[127.0.0.1]` so the pipe does not split the table cell. R3 (Blake) and R8 (Bob) name the same red gate but cite different `File:` cells, so the script kept them as two rows.

Verification-check queue: none written. No Eve lane ran. Bob's fallback emitted a VERIFY bucket with two items; neither is one runnable project command at HEAD (one needs a checkout of `c2eb47f6`, one needs a checkout of `7f4061e3` plus a `_core` rebuild), so neither is queued (not queued: command shape). The gate session covered both with the checks above.

### Agent Status
- Alice: ✅ Available (legacy consensus engine, `autopilot:alice`, high effort)
- Blake: ✅ Available (`autopilot:blake`, high effort)
- Bob: ✅ Available through the Claude fallback. `codex-run.sh` exited 3 with `refusing nested dispatch (already inside a CLI agent)`: this session runs under a codex controller (`CODEX_SESSION_ID` is set), so the wrapper's nested-dispatch guard refuses. Per SKILL.md step 5 (exit 3) and the operator's instruction, a separate Claude subagent (`autopilot:worker-opus`, model opus, high effort) ran Bob's exact inlined prompt; the only edits replaced the sandbox and cat/sed reading instructions with the Read tool (`docs/dev/tmp/bob-fallback-prompt-00228-c1-20261130.md`). No codex thread id this cycle.
- Carl: ⚠️ Unavailable: `gemini-run.sh` exited 3 with the same nested-dispatch guard refusal (backend would have been copilot, `mise which copilot` resolves; none was selected). Exit 3 is a dispatch-guard refusal, not exit 4, so Carl is not latched as permanently unavailable for the batch. A retry would hit the same guard, so none was sent. The `ui` lens is recorded as failed.
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented.

Dispatch rows: both CLI rows (`233e8015` bob, `491cba6d` carl) were ended by hand with `--outcome error --detail "exit 3"`.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/3] | ⚪ | The PRD acceptance check `rg -n "non-ASCII digits" CHANGELOG.md` finds two lines, not one, because the PRD 00165 entry already uses the phrase. The new entry matches the PRD's verbatim text, and the orchestrator recorded the deviation in assumptions.md, so no change is needed. | CHANGELOG.md:24 | 1 | ALICE, BLAKE, BOB |
| R2 | [2/3] | ⚪ | `test_invalid_unicode_digit_date_returns_none` cannot fail first. The pre-change code returned `None` for every non-ASCII stem, and ASCII invalid stems return `None` in both versions, so the test passes before and after the fix. The PRD mandates the test, and it guards against normalization turning an invalid date into `Some`. Fail-first replay was skipped (42 skipped), so I reasoned this from the code. | src/rust/src/parser/enrichment.rs:268 | 1 | ALICE, BOB |
| R3 | [1/3] | 🟡 | The cycle's test gate reports 2 failures (9646 passed, 2 failed, 17 skipped). I did not run the full suite, so I can't tell whether they touch this PRD. They need triage before the ship gate on feature/bim-naive-timezone. | N/A | general | BLAKE |
| R4 | [1/3] | 🟡 | In `test_unicode_digit_stems_read_like_ascii`, the `utc_digits` closure does the same job as the new `reading` helper in the same test module: offset check plus UTC digits. Use `assert_eq!(reading(stem), Some((0, "...".to_string())), ...)` and delete the closure. | src/rust/src/parser/enrichment.rs:141 | 1 | BOB |
| R5 | [1/3] | ⚪ | The new test code is much larger than the PRD's five acceptance stems. It adds DIGIT_ZEROS, SPANS, `in_script`, `assert_scripts_read_like`, and a generated-timestamp loop, about 110 lines. It does pin the equivalence obligation across ten digit scripts, and the helpers are small and reused. I would keep it. | src/rust/src/parser/enrichment.rs:180 | 1 | ALICE |
| R6 | [1/3] | ⚪ | The Rust tests go well beyond the spec's listed cases. They add a ten-script sweep, partial and mixed-script rewrites, 40 generated timestamps, and a superscript-two negative case. That is test-only scope growth. It is harmless, but it makes `test_unicode_digit_stems_read_like_ascii` heavy and long. | src/rust/src/parser/enrichment.rs:140 | 1 | BLAKE |
| R7 | [1/3] | ⚪ | Two notes still say that Rust ignores non-ASCII digit stems, which is false after this change: the 00165 note in assumptions.md and the "Known non-goal divergences" bullet in the 00165 design doc. | docs/dev/project-management/meta/assumptions.md:15 | 1 | BOB |
| R8 | [1/3] | ⚪ | The test gate is red with 2 failures: `test_sighup_stops_a_real_server_gracefully_without_traceback[0.0.0.0]` / `[127.0.0.1]` ("server did not start"). The diff does not touch bim serve, so the cause is probably the environment, but nothing proves that yet. | tests/tools/bim/test_serve_app.py:386 | general | BOB |
| R9 | [1/3] | ⚪ | The fail-first replay was skipped (42 skipped, no `_core`), and the gate log does not list the 16 skips. So no mechanical evidence shows that the new Rust tests failed before the fix, or that the 3 new parity cases ran without a skip. | tests/lib/zettel/parity/test_rust_python_parity.py:212 | 2 | BOB |
| R10 | [1/3] | ⚪ | `CACHE_VERSION` stays 6. A dev-build cache written before this change keeps the file-system fallback date for non-ASCII-digit stems until the file changes. | src/rust/src/scanner.rs | 1 | BOB |

## Alice

No Critical, High or Medium findings. Three low notes: R2 (the invalid-date test cannot fail first), R5 (test helpers grow past the five PRD stems; keep them), R1 (CHANGELOG check finds two lines). Ran `cargo test enrichment` 11/11, the `filename_date_utc` parity tests 5 passed with no skip, `test_cache_zone.py` 7 passed, and the run-of-ten rule against `int(c)` for all 770 Nd characters.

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

One medium finding (R3, the red test gate, untriaged by him) and two low notes (R1 CHANGELOG count, R6 test-only scope growth). Blake confirmed `DECIMAL_DIGIT_RE`, `decimal_digit_value`, the `digits` rewrite, the deleted old test, `CACHE_VERSION` 6 against master 5, the three `chr()` parity cases and the changelog line. Ran `cargo test ... unicode_digit` 2/2, `filename_date_utc` parity 5/5 with no skip, `test_cache_zone.py` 7/7.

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

Claude fallback (see Agent Status). One medium (R4, `utc_digits` duplicates `reading`) and six low findings (R7 stale 00165 notes, R2 invalid-date test cannot fail first, R1 CHANGELOG count, R8 red gate, R9 fail-first evidence, R10 dev cache). FIX: R4, R7. VERIFY: R8 and R9 (not queued: command shape; the gate session checked both, see Review Summary). KNOWN: R2, R1, R10.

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

Verdict: 10 findings
Tests: 9646 passed, 2 failed, 17 skipped (suite run this cycle, exit 1, treated as failed)
