---
prd: docs/dev/project-management/prds/wip/00240-zettel-reference-non-string-key-v1.md
review: 1
date: 2026-11-30
head_sha: 3acad5668a2846d199b99bbab928460f3d5b9279
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: 5ad2ceec
  carl: 8e07be19
---

# Review: 00240-zettel-reference-non-string-key-v1

Diff range: `fbdf7e71569338f0919bdc846bd8b4bec8fc4e59..3acad5668a2846d199b99bbab928460f3d5b9279`

codex_rung_guard: not fired

## Review Summary

Reviewed: 2 completed tasks
PRDs checked: 00240-zettel-reference-non-string-key-v1.md
Scope: full review (cycle 1), `review-stage --since work_start_sha` (cycle id `00240-c1-20261130`). Pack: ok. Stage errors: none. Consensus engine: legacy. Tautology check: 23 test functions in 1 file, no `[MECH]` hit. Fail-first replay: 1 touched test ran at base `fbdf7e715693`, 1 failed, 0 passed (`test_non_string_key_raises`), so no `[MECH]` line. No carry-forward (cycle 1, no earlier checks file). No settled-decisions ledger (cycle 1). Consolidation: `consolidate_findings.py` (script, not model-side), result `No issues found - all agents passed`.

Mechanical facts: `_merge_reference_items` 27 lines (line 135), `extract_reference` 31 lines (line 164), both under the 50-line limit.

Coordinator checks at HEAD `3acad566` (all with the scratch `CARGO_HOME` and `BUVIS_SKIP_FRONTEND=1`), covering the PRD's full gate:
- `uv run mypy src/lib/ src/tools/`: `Success: no issues found in 596 source files`.
- `uv run ruff check src/ tests/`: `All checks passed!`.
- `uv run ruff format --check src/ tests/`: `1201 files already formatted`.
- The full suite (which includes `tests/lib`) is the gate run below. Blake ran `tests/lib/zettel/test_markdown_helpers.py` alone: 23 passed.
- `markdown_zettel_repository.py:122` catches `(OSError, ValueError)` per file, so the new `ValueError` reaches the scan as a per-file parse error.

Verification-check queue: nothing queued this cycle, so no checks file (Bob's VERIFY bucket is empty; Eve did not run).

### Agent Status
- Alice: ✅ Available (legacy consensus engine, `autopilot:alice`, high effort)
- Blake: ✅ Available (`autopilot:blake`, high effort)
- Bob: ✅ Available through the Claude fallback. `codex-run.sh` exited 3 with `refusing nested dispatch (already inside a CLI agent)`: this session runs under a CLI controller (`CODEX_SESSION_ID` is set), so the wrapper's nested-dispatch guard refuses. Per SKILL.md step 5 (exit 3) and the operator's instruction, a separate Claude subagent (`autopilot:worker-opus`, model opus, high effort) ran Bob's exact inlined prompt. The only edits replaced the sandbox and cat/sed reading instructions with the Read tool (`docs/dev/tmp/bob-fallback-prompt-00240-c1-20261130.md`, built by `docs/dev/tmp/build_bob_prompt_00240.py`). No codex thread id this cycle.
- Carl: ⚠️ Unavailable: `gemini-run.sh` exited 3 with the same nested-dispatch guard refusal. No backend or model was selected. Exit 3 is a dispatch-guard refusal, not exit 4, so Carl is not latched as permanently unavailable for the batch. A retry would hit the same guard, so none was sent. The `ui` lens is recorded as failed.
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented.

Dispatch rows: both CLI rows (`5ad2ceec` bob, `8e07be19` carl) were ended with `--outcome error --detail "exit 3"`.

## Consolidated Findings

No issues found - all agents passed.

## Alice

No issues. She confirmed the guard text, the `object` annotation, the dropped `cast` with the S506 comment kept on the `Loader=` line, the CHANGELOG line under `### Fixed`, the exact test text, and the fail-first replay. The only callers are `markdown.py` and the package `__init__.py`, and the scan path already catches `ValueError`. She ran no tests and relied on the gate and the replay.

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

No issues. Blake found the guard at `helpers.py:146` before `key.rstrip(":")`, the `object` signature at line 135, and the cast-free YAML load at line 174; the `cast` import stays for `extract_metadata`. The test commit `63039a3e` only adds lines and comes before the fix commit `4288392e`, which carries the CHANGELOG line. The Rust parser is untouched. A narrow run of the test file gave 23 passed. He did not run mypy or ruff; the coordinator checks above cover them.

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

Claude fallback (see Agent Status). No issues. FIX: none. VERIFY: none. KNOWN: none.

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

Verdict: converged
Tests: 9882 passed, 0 failed, 17 skipped (suite run this cycle)
