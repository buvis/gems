---
prd: docs/dev/project-management/prds/wip/00225-zettel-extract-reference-split-v1.md
review: 1
date: 2026-11-29
head_sha: 32f93a7955cd2f9eeac22d697779d4e54b6ed263
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: 54fa3fbf
  carl: 92d6d66f
---

# Review: 00225-zettel-extract-reference-split-v1

Diff range: `c14ec27bcc9f382b7708d4dc105bebf3c2c65ac7..32f93a7955cd2f9eeac22d697779d4e54b6ed263`

codex_rung_guard: not fired

## Review Summary

Reviewed: 2 completed tasks
PRDs checked: 00225-zettel-extract-reference-split-v1.md
Scope: full review (cycle 1), `review-stage --since work_start_sha` (cycle id `00225-c1-20261129`). Pack: ok. Tautology check: 22 test functions in 1 file, no `[MECH]` hit. Fail-first replay: 2 touched tests ran against base `c14ec27b`, both passed there, 0 uncollectable. The PRD requires both new tests to pass before and after the split (behavior-preserving refactor), so passing at base is by design; the replay `[MECH]` line is absorbed into R1 (`mech-check` added to its finders).

Mechanical facts: `_merge_reference_items` 24 lines, `extract_reference` 32 lines (both under 50).

Verification-check queue: none written. Bob's VERIFY bucket is empty and no Eve lane ran this cycle.

### Agent Status
- Alice: ✅ Available (legacy consensus engine, `autopilot:alice`)
- Blake: ✅ Available (`autopilot:blake`)
- Bob: ✅ Available through the Claude fallback. `codex-run.sh` exited 3 with `refusing nested dispatch (already inside a CLI agent)`: this session runs inside a codex session (`CODEX_SESSION_ID` is set), so the wrapper's nested-dispatch guard refuses. Per SKILL.md step 5 (exit 3) and the operator's instruction, a separate Claude subagent (`autopilot:worker-opus`, model opus, high effort) ran Bob's exact inlined prompt; the only edit replaced the cat/sed reading instruction with the Read tool (`docs/dev/tmp/bob-fallback-prompt-00225-c1-20261129.md`). No codex thread id this cycle.
- Carl: ⚠️ Unavailable: `gemini-run.sh` exited 3 with the same nested-dispatch guard refusal. Exit 3 is a dispatch-guard refusal, not exit 4, so Carl is not latched as permanently unavailable for the batch. A retry would hit the same guard, so none was sent. The `ui` lens is recorded as failed.
- Eve: ⏸️ Disabled: doubt_reviewer is codex and no task was codex-implemented.

Dispatch rows: both CLI rows (`54fa3fbf` bob, `92d6d66f` carl) were ended by hand with `--outcome error` and the exit-3 detail.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | ⚪ | The fail-first replay flags `test_non_list_reference_raises` and `test_non_mapping_item_raises` because both pass against the pre-change code at c14ec27b. The PRD requires this: they must pass "before and after the split". They still pin intent, because they fail if the split changes the error text or if the moved `ValueError` gets caught or wrapped. | tests/lib/zettel/test_markdown_helpers.py | 1 | BOB, mech-check |
| R2 | [1/3] | ⚪ | `_merge_reference_items` declares `reference_raw: list[dict[str, Any]]` and then checks `isinstance(reference_raw, list)` on its first line. The annotation repeats the caller's unsound `cast`, so the type says the guard can never fire, but the new test shows it does. `object` or `Any` would be the honest parameter type. The PRD fixes the helper text verbatim. | src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py | 2 | BOB |
| R3 | [1/3] | ⚪ | A back-matter item with a key that is not a string (for example `- 1: x` or `- true: x`) raises a bare `AttributeError` from `key.rstrip(":")`, not the `Failed to parse reference` `ValueError`. This bug existed before this change and moved byte-identical. The PRD forbids any behavior change. | src/lib/buvis/pybase/zettel/infrastructure/persistence/file_parsers/parsers/markdown/helpers.py | 2 | BOB |

Gate notes (decision gate, cycle 1): R3 was verified in this session. `extract_reference("## C\n\nB.\n\n---\n- 1: x")` raises `AttributeError: 'int' object has no attribute 'rstrip'`, and `MarkdownZettelRepository.find_all` catches only `OSError` and `ValueError` per file, so one such note stops the Python-path scan. The bug predates this PRD, which forbids behavior changes. Follow-up PRD `docs/dev/project-management/prds/backlog/00240-zettel-reference-non-string-key-v1.md` owns R3 and R2 and joins the branch ship gate.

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

No issues found.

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

Claude fallback (see Agent Status). Three low findings: R1 (new tests pass at base, by design), R2 (parameter annotation contradicts the list guard), R3 (non-string key raises `AttributeError`, pre-existing). FIX: none. VERIFY: none. KNOWN: all three, each with an out-of-scope reason (the PRD requires characterization tests that pass at base; the PRD sets the helper text verbatim; the PRD forbids behavior changes and the Rust parser is out of scope).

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
Tests: 9628 passed, 0 failed, 17 skipped (reused from last-verification.json at 615678b)
