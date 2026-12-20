---
prd: docs/dev/project-management/prds/wip/00226-python-filename-title-digits-v1.md
review: 1
date: 2026-11-29
head_sha: a6a189e8652b3235155ff3874aac49c659378855
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: 18eac405
  carl: f16cc091
---

# Review: 00226-python-filename-title-digits-v1

Diff range: `e9c97e72e9d26f999e59f70217c834f65f865df2..a6a189e8652b3235155ff3874aac49c659378855`

codex_rung_guard: not fired

## Review Summary

Reviewed: 3 completed tasks
PRDs checked: 00226-python-filename-title-digits-v1.md
Scope: full review (cycle 1), `review-stage --since work_start_sha` (cycle id `00226-c1-20261129`). Pack: ok. Tautology check: 22 test functions in 2 files, no `[MECH]` hit. Fail-first replay: 6 touched tests ran against base `e9c97e72`, 4 failed there, 2 passed, 0 uncollectable. The 2 that pass at base are the PRD's no-change controls (`20240115143022-my-note`, `2024011514302-note`); the replay `[MECH]` line is absorbed into R1 (`mech-check` added to its finders).

Mechanical facts: `_get_title_from_filename` 13 lines, `test_title_keeps_digits_after_the_start` 2 lines, `test_rust_python_title_from_filename_parity` 8 lines (all under 50).

Requirement checks run by the gate session (same HEAD, env `CARGO_HOME=docs/dev/tmp/ordered-autopilot/cargo-home BUVIS_SKIP_FRONTEND=1 BUVIS_DEV_MODE=1`):
- `uv run pytest tests/lib/zettel/infrastructure/test_zettel_file_parser.py`: 131 passed.
- `uv run pytest tests/lib/zettel/parity/test_rust_python_parity.py -k title_from_filename -rs`: 7 passed, 0 skipped (the six new cases plus `test_date_title_from_filename`).
- `rg -n "only a leading date is removed" CHANGELOG.md`: one line (CHANGELOG.md:22).
- `uv run mypy src/lib/ src/tools/`: no issues in 596 files (pre-existing note: `pyproject.toml: unused section(s): module = ['tomli']`).
- `uv run ruff check src/ tests/`: all checks passed. `uv run ruff format --check src/ tests/`: 1201 files already formatted.

Verification-check queue: none written. Bob's VERIFY bucket is empty and no Eve lane ran this cycle.

### Agent Status
- Alice: ✅ Available (legacy consensus engine, `autopilot:alice`, opus, high effort)
- Blake: ✅ Available (`autopilot:blake`, high effort)
- Bob: ✅ Available through the Claude fallback. `codex-run.sh` exited 3 with `refusing nested dispatch (already inside a CLI agent)`: this session runs inside a codex session (`CODEX_SESSION_ID` is set), so the wrapper's nested-dispatch guard refuses. Per SKILL.md step 5 (exit 3) and the operator's instruction, a separate Claude subagent (`autopilot:worker-opus`, model opus, high effort) ran Bob's exact inlined prompt; the only edits replaced the sandbox and cat/sed reading instructions with the Read tool (`docs/dev/tmp/bob-fallback-prompt-00226-c1-20261129.md`). No codex thread id this cycle.
- Carl: ⚠️ Unavailable: `gemini-run.sh` exited 3 with the same nested-dispatch guard refusal. Exit 3 is a dispatch-guard refusal, not exit 4, so Carl is not latched as permanently unavailable for the batch. A retry would hit the same guard, so none was sent. The `ui` lens is recorded as failed.
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented.

Dispatch rows: both CLI rows (`18eac405` bob, `f16cc091` carl) were ended by hand with `--outcome error` and the exit-3 detail.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | ⚪ | The fail-first replay shows 2 of the 6 `test_title_keeps_digits_after_the_start` cases (`20240115143022-my-note`, `2024011514302-note`) pass against the old pattern. These are controls the PRD requires: its table marks them as unchanged, and Phase 0 expects only the first four cases to fail. The other 4 cases fail against the old pattern, so the fix is pinned. | tests/lib/zettel/infrastructure/test_zettel_file_parser.py:265 | 1 | BOB, mech-check |

## Alice

No issues found.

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

No issues found. Blake confirmed the pattern at zettel_file_parser.py:22, both new tests, no skip in the parity run (7 passed with `-k title_from_filename`), the CHANGELOG line, and no scope creep. He did not check fail-first himself; the replay block covers it.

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

Claude fallback (see Agent Status). One low finding: R1 (2 of 6 cases pass at base, by design as no-change controls). FIX: none. VERIFY: none. KNOWN: R1, because the PRD requires the two control cases.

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

Verdict: 1 findings
Tests: 9640 passed, 0 failed, 17 skipped (reused from last-verification.json at 917e63a)
