---
prd: docs/dev/project-management/prds/wip/00227-rust-front-matter-trailing-empty-key-v1.md
review: 1
date: 2026-11-30
head_sha: 08d3003ed7ced44e93a8692e914725da8d530dc2
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: 29a2883b
  carl: 4a7b0432
---

# Review: 00227-rust-front-matter-trailing-empty-key-v1

Diff range: `f6db8951bc7716d2df849e309eaeb973fd293aba..08d3003ed7ced44e93a8692e914725da8d530dc2`

codex_rung_guard: not fired

## Review Summary

Reviewed: 4 completed tasks
PRDs checked: 00227-rust-front-matter-trailing-empty-key-v1.md
Scope: full review (cycle 1), `review-stage --since work_start_sha` (cycle id `00227-c1-20261130`). Pack: ok. Tautology check: 17 test functions in 1 file, no `[MECH]` hit. Fail-first replay: skipped by the harness (`runner produced no results (exit 0: 39 skipped in 0.10s)`): the base worktree has no built `_core`, so every parity test skips there. Fail-first for the parity cases is recorded in the build (task 3 attempt note: all 5 cases failed against the pre-fix extension) and in the PRD's "Build finding" section; this cycle did not reproduce it.

Mechanical facts: `test_rust_python_trailing_front_matter_parity` 8 lines; the Rust file is not measured by the `ast` block (non-python).

Gate-session checks (same HEAD, built and signed `_core` from HEAD, `.venv` python, env `BUVIS_DEV_MODE=1 BUVIS_SKIP_FRONTEND=1`), script `docs/dev/tmp/check_00227_terminal.py`:
- R5 `note: |+\n  a` as the last line: PyYAML `'a'`, Rust `'a'`. The claimed divergence does not reproduce.
- R2 `note: |\n  a\n   ` as the last line: PyYAML `'a\n '`, Rust `'a\n \n'`. Confirmed divergence, a whitespace-only final line inside a terminal block scalar.
- R7 `source: mailto:` as the last line: PyYAML raises `ScannerError`, Rust returns `'mailto:'`. Pre-existing; the change does not widen it.
- R1: noyalib 0.0.5 declares `default = ["std", "fast-int", "fast-float", "strict-deserialise"]`; `pub mod cst` is gated on `std` only (`noyalib-0.0.5/src/lib.rs:453-454`); serde_yml 0.0.13 depends on noyalib with `default-features = false, features = ["std", "compat-serde-yaml"]`. The lock diff adds `itoa`, `ryu` and `serde_ignored`. Confirmed.

Blake's own runs: `cargo test … trailing_` 7 passed; the parity file with `-k` 12 passed, 0 skipped (the 5 new cases included). Alice ran 19 extra terminal shapes through `_core`; all matched PyYAML except inputs PyYAML rejects.

Verification-check queue: none written. No Eve lane ran. Bob's fallback emitted a VERIFY bucket with two items; neither is one runnable project command (one needs a temporary test edit, one needs two `_core` rebuilds at different commits), so neither is queued (not queued: command shape). The gate session checked the first item directly (R5 above).

### Agent Status
- Alice: ✅ Available (legacy consensus engine, `autopilot:alice`, high effort)
- Blake: ✅ Available (`autopilot:blake`, high effort)
- Bob: ✅ Available through the Claude fallback. `codex-run.sh` exited 3 with `refusing nested dispatch (already inside a CLI agent)`: this session runs under a codex controller (`CODEX_SESSION_ID` is set), so the wrapper's nested-dispatch guard refuses. Per SKILL.md step 5 (exit 3) and the operator's instruction, a separate Claude subagent (`autopilot:worker-opus`, model opus, high effort) ran Bob's exact inlined prompt; the only edits replaced the sandbox and cat/sed reading instructions with the Read tool (`docs/dev/tmp/bob-fallback-prompt-00227-c1-20261130.md`). No codex thread id this cycle.
- Carl: ⚠️ Unavailable: `gemini-run.sh` exited 3 with the same nested-dispatch guard refusal (backend would have been copilot; none was selected). Exit 3 is a dispatch-guard refusal, not exit 4, so Carl is not latched as permanently unavailable for the batch. A retry would hit the same guard, so none was sent. The `ui` lens is recorded as failed.
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented.

Dispatch rows: both CLI rows (`29a2883b` bob, `4a7b0432` carl) were ended by hand with `--outcome error` and the exit-3 detail.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/3] | 🟡 | `noyalib = "=0.0.5"` is added with default features, so it turns on `fast-int`, `fast-float` and `strict-deserialise`. `serde_yml` pulls noyalib with `default-features = false` and only `std` and `compat-serde-yaml`. Cargo's feature unification now applies these to the parser every note goes through, and `itoa`, `ryu` and `serde_ignored` enter `Cargo.lock`. The PRD asks for the existing backend and no new dependency surface. Use `default-features = false` plus only what the `cst` module needs, and re-run `cargo test`. The full suite passes today, so this is a surface-area concern, not a failing behavior. | src/rust/Cargo.toml:15 | 1 | ALICE, BLAKE, BOB |
| R2 | [1/3] | ⚪ | The block-scalar fix mishandles a terminal block scalar whose last line is only whitespace. For `k: |\n  a\n   `, PyYAML gives `"a\n "` and Rust gives `"a\n \n"`. `parse_terminal` treats a whitespace-only last line as terminated (`!l.trim().is_empty()`), so it skips the strip indicator. The PRD's named cases are unaffected. | src/rust/src/parser/front_matter.rs:85 | 1 | BLAKE |
| R3 | [1/3] | ⚪ | Spot-checks of the other terminal cases matched PyYAML: `empty: # c`, three-level nesting, `|-`, `>+`, `|\n  a\n\n  b:` and a comment-like last line. So did a case after a list and an explicit-key `? a\n:`. I could not check the claim that the first two parity cases fail against the pre-fix extension, because I did not rebuild `_core`. | N/A | general | BLAKE |
| R4 | [1/3] | ⚪ | The new capsule line says "Rust retries a failed front-matter parse with one appended newline; block scalars untouched". The code does more: it adds a strip-chomp `-` to terminal block-scalar headers, and it parses a terminal bare key with the newline first even when the first parse succeeds. | docs/dev/project-management/meta/project-capsule.md | general | BOB |
| R5 | [1/3] | ⚪ | A terminal keep-chomp block scalar whose last line has no line break (`note: |+\n  a`) is not corrected, because `strip_chomp` returns `None` when it sees `+`. PyYAML gives `"a"`. No test pins what serde_yml gives, so a trailing newline divergence may remain. | src/rust/src/parser/front_matter.rs | 1 | BOB |
| R6 | [1/3] | ⚪ | The fail-first replay was skipped (no `_core` in the base worktree, 39 skipped), and the gate reports 17 skips with no breakdown. Nothing on record shows that the 5 trailing parity cases ran rather than skipped, or that the first two fail against the pre-fix extension (Task 3 acceptance). | tests/lib/zettel/parity/test_rust_python_parity.py | 3 | BOB |
| R7 | [1/3] | ⚪ | A terminal plain scalar that ends in a colon (for example `source: mailto:`) is marked `bare_key`. The fallback parse without the newline still gives Rust the string `"mailto:"`, while PyYAML raises "mapping values are not allowed here". This divergence existed before the change and the change does not widen it. | src/rust/src/parser/front_matter.rs | 1 | BOB |

## Alice

One medium finding: R1 (noyalib default features unify into serde_yml's backend). No other defects. The 7 `trailing_` Rust tests pass, and 19 extra terminal shapes matched PyYAML through the built `_core`, except inputs PyYAML itself rejects (`b: foo:`, `b: |>`), which behave as before.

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

One medium finding (R1, the new direct noyalib dependency) and two low notes (R2 whitespace-only final block line, R3 spot-check summary). Blake ran `cargo test … trailing_` (7 passed) and the parity file with `-k` (12 passed, 0 skipped), confirmed the changelog line and an untouched `scanner.rs`. B8 fail is the R1 dependency scope point.

B1: pass
B2: pass
B3: pass
B4: pass
B5: pass
B6: pass
B7: pass
B8: fail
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

Claude fallback (see Agent Status). One medium (R1) and four low findings (R4 capsule wording, R5 keep-chomp, R6 fail-first evidence, R7 pre-existing colon scalar). FIX: R1 (`default-features = false, features = ["std"]`), R4 (capsule wording). VERIFY: R5 (gate session checked it, refuted), R6 (not queued: command shape). KNOWN: R7.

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

Verdict: 7 findings
Tests: 9645 passed, 0 failed, 17 skipped (suite run this cycle)
