---
prd: docs/dev/project-management/prds/wip/00230-zettel-string-date-leaves-id-unset-v1.md
review: 1
date: 2026-11-30
head_sha: fba0da73fea1531aa82e2d82abb6b21065384c88
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: d95ae5f0
  carl: ed48c546
---

# Review: 00230-zettel-string-date-leaves-id-unset-v1

Diff range: `782bf1d611c80294b7659a7e431005de8f3d4db8..fba0da73fea1531aa82e2d82abb6b21065384c88`

codex_rung_guard: not fired

## Review Summary

Reviewed: 4 completed tasks
PRDs checked: 00230-zettel-string-date-leaves-id-unset-v1.md
Scope: full review (cycle 1), `review-stage --since work_start_sha` (cycle id `00230-c1-20261130`). Pack: ok. Stage errors: none. Consensus engine: legacy. Tautology check: 24 test functions in 2 files, no `[MECH]` hit. Fail-first replay: 10 touched tests ran at base `782bf1d6`, 10 failed there, 0 passed, so no replay `[MECH]` line.

Mechanical facts: `set_default_id` 24 lines; `test_non_date_value_leaves_id_unset` 7 lines; `test_invalid_date_keeps_metadata_and_sets_no_id` 8 lines; `test_string_date_without_id_loads_and_saves_in_both_runtimes` 16 lines.

Gate-session checks (same HEAD, same sandbox):
- `.venv/bin/python -m mypy src/lib/ src/tools/`: `Success: no issues found in 596 source files`.
- `.venv/bin/ruff check` and `ruff format --check` on the three changed Python files: all checks passed, 3 files already formatted.
- `cargo test --manifest-path src/rust/Cargo.toml` (CARGO_HOME `docs/dev/tmp/ordered-autopilot/cargo-home`): 95 passed, 0 failed, 0 ignored. This PRD changes no file under `src/rust/`.
- Blake ran both changed test files with `-rs`: 54 passed, 0 skipped, so the parity test ran against the `_core` extension.
- R2 verified: `datetime(999, 12, 31, 8).strftime("%Y%m%d%H%M%S")` gives `'09991231080000'` on this host, and Rust `defaults.rs:37` formats the same `%Y%m%d%H%M%S` with chrono, which also pads the year to 4 digits. Both runtimes parse the text to the same integer, and `int()` of a digit string cannot raise, so the `Invalid ID format` branch is unreachable in both. The PRD keeps that raise and gives the docstring text word for word.

Verification-check queue: none written. No Eve lane ran. Bob's fallback VERIFY bucket is empty.

### Agent Status
- Alice: ✅ Available (legacy consensus engine, `autopilot:alice`, high effort)
- Blake: ✅ Available (`autopilot:blake`, high effort)
- Bob: ✅ Available through the Claude fallback. `codex-run.sh` exited 3 with `refusing nested dispatch (already inside a CLI agent)`: this session runs under a codex controller (`CODEX_SESSION_ID` is set), so the wrapper's nested-dispatch guard refuses. Per SKILL.md step 5 (exit 3) and the operator's instruction, a separate Claude subagent (`autopilot:worker-opus`, model opus, high effort) ran Bob's exact inlined prompt; the only edits replaced the sandbox and cat/sed reading instructions with the Read tool (`docs/dev/tmp/bob-fallback-prompt-00230-c1-20261130.md`). No codex thread id this cycle.
- Carl: ⚠️ Unavailable: `gemini-run.sh` exited 3 with the same nested-dispatch guard refusal (backend would have been copilot, `mise which copilot` resolves; none was selected). Exit 3 is a dispatch-guard refusal, not exit 4, so Carl is not latched as permanently unavailable for the batch. A retry would hit the same guard, so none was sent. The `ui` lens is recorded as failed.
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented.

Dispatch rows: both CLI rows (`d95ae5f0` bob, `ed48c546` carl) were ended by hand with `--outcome error --detail "exit 3"`.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | ⚪ | The new CHANGELOG bullet has no final period, but every other bullet under `[Unreleased]` `### Fixed` ends with one. The PRD text also lacks the period. Adding it does not break the acceptance `rg` pattern. | CHANGELOG.md | 4 | BOB |
| R2 | [1/3] | ⚪ | The new `Raises:` line says "If the date cannot form a 14-digit ID", but code cannot reach that branch. `int(date.strftime("%Y%m%d%H%M%S"))` always gets a string of digits, so it never raises `ValueError`. A datetime with a year below 1000 gives an id that is not 14 digits and raises nothing. This is old behavior, and the PRD keeps it unchanged. | src/lib/buvis/pybase/zettel/domain/entities/zettel/fixers/set_default_id.py | 3 | BOB |

## Alice

No findings. All twelve consensus rules pass. Alice checked the only Python caller (`ZettelConsistencyService._DEFAULTS` / `apply_defaults`), which does not require the fixer to set the key, and `Zettel.id`, which returns `None` for a missing id.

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

No findings. Blake confirmed the early return, the unchanged `Invalid ID format` raise, the docstring text, the renamed test with its six parameters, the plain call in `test_invalid_date_keeps_metadata_and_sets_no_id`, the new parity test (Rust read, Python `ensure_consistency`, save through `MarkdownZettelRepository` and `UpdateZettelUseCase`), the `bim.rst` sentence and the exact CHANGELOG line, and that the four commits touch only the spec's files. Narrow run: 54 passed, 0 skipped.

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

Claude fallback (see Agent Status). Two low findings (R1 CHANGELOG bullet without a final period, R2 the `Invalid ID format` branch is unreachable). FIX: R1. VERIFY: none. KNOWN: R2 (old behavior the PRD keeps unchanged).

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

Verdict: 2 findings
Tests: 9847 passed, 0 failed, 17 skipped (reused from last-verification.json at b734a45)
