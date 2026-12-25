---
prd: docs/dev/project-management/prds/wip/00256-bim-backmatter-operations-v1.md
review: 1
date: 2026-12-11
head_sha: fa54d12db3729c49c715c0c560de434ec317dff1
codex_thread_id: 01a263d4-24a4-7241-8394-4ebc06f66dd4
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 44b07113
  carl: 3aefabe2
---

# Review: 00256-bim-backmatter-operations-v1

Diff range: `06f87586454598e9294096c33359e9d0b8057603..fa54d12db3729c49c715c0c560de434ec317dff1`

codex_rung_guard: not fired

Engram context pack: ok. Consensus engine: legacy. Doubt reviewer: codex (Bob);
Eve not activated (no codex-implemented task). Carl ran on the copilot backend.
All four reviewers returned usable output with complete per-rule verdict lines;
no retry was needed.

Mechanical test checks: the two `[MECH]` fail-first replay rows were absorbed
into consolidated rows R6 and R7, which already name the same test files and
tests; `mech-check` is a co-finder on those two rows. No tautological-shape row
was reported.

Verification-check queue: none written. Bob's single VERIFY item asks for a new
serve deletion test and then names `uv run pytest
tests/tools/bim/test_serve_actions.py -k patch_action_deletes_backmatter` —
a command that cannot pass until the test it asks for exists, so it is not a
check of present state and is not queued (queue contract). It stays the ordinary
medium-severity finding R5 and is classified there.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/4] | 🟡 | The serve `patch` action with `target: reference_extend` skips the CLI's `check_backmatter` rules (one line, no empty value). `_extend` appends an empty or `None` value as given, so extending `us: A` with `""` writes an extra empty `- us::` line. The existing `reference` target has the same gap, so this is not new. The PRD scopes API validation out, so record it as a backlog note only. | src/lib/buvis/pybase/zettel/application/use_cases/update_zettel_use_case.py:49 | 2 | ALICE, BOB |
| R2 | [1/4] | 🟠 | Saving a repeated backmatter field silently turns `0` and `False` into empty slots. Preserve these values in list items and add a round-trip regression test. | src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py:180 | 1 | BOB |
| R3 | [1/4] | 🟡 | `_extend` rebuilds the set of stripped values for every incoming item. Build it once and update it after each append. | src/lib/buvis/pybase/zettel/application/use_cases/update_zettel_use_case.py:49 | 2 | BOB |
| R4 | [1/4] | 🟡 | The duplicate-add test reads the note only after both calls. Compare the bytes before and after the second call to prove the retry leaves the note unchanged. | tests/tools/bim/test_edit_note_backmatter.py:224 | 3 | BOB |
| R5 | [1/4] | 🟡 | The serve test covers extension. Add a real patch test for deletion that confirms the named field disappears and another field stays. | tests/tools/bim/test_serve_actions.py:110 | 4 | BOB |
| R6 | [1/4] | 🟡 | Fail-first replay found 3 formatter cases that pass on the base revision. They cover existing scalar and empty-list output. | tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py:232 | 1 | BOB, mech-check |
| R7 | [1/4] | 🟡 | Fail-first replay found 18 touched edit cases that pass on the base revision. Keep the existing validation cases in their original test and put the new regressions in a separate test. | tests/tools/bim/test_edit_note_backmatter.py:206 | 3 | BOB, mech-check |
| R8 | [1/4] | ⚪ | `format_reference` tests `if item:`, so a falsy but real item (an integer `0` or `False`, which the parser produces for `- n:: 0`) is written back as `- n::` and the value is lost on save. This already happened for scalars before the diff, and the PRD pins this exact code. The new list loop extends it to list items, and no test pins the `0` case. Consider `item not in (None, "")` as a follow-up PRD, not as rework here. | src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py:180 | 1 | ALICE |
| R9 | [1/4] | ⚪ | Two new parametrized cases of `test_edit_bad_backmatter_fails_and_leaves_file` ("repeated-key-multiline-second" and "repeated-key-carriage-return-third") pass against the pre-change code, because last-wins also hits the bad value. They guard validation but do not prove the new collect behavior. The other two new cases do prove it, so no rework is needed. | tests/tools/bim/test_edit_note_backmatter.py:178 | 3 | ALICE |
| R10 | [1/4] | ⚪ | Both dispatch metrics files exceed the 800-line limit and this change adds 46 lines to each. | docs/dev/project-management/autopilot/dispatch-metrics.jsonl:2391 | general | BOB |

R2 and R8 are the same defect at the same file and line (falsy backmatter values
lost on save), raised at different severities by Bob and Alice; the consolidator
kept them apart because the wordings share no overlap. The decision gate treats
R8 as a duplicate of R2.

## Alice

Consensus lens, implementation-aware. Three ⚪ findings (R1, R8, R9), all judged
pre-existing or adequate as shipped; her notes confirm the production code matches
the PRD contract verbatim, that every caller of a changed signature is updated,
and that function and file sizes stay within limits (`edit_note` 46 lines).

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

Blind lens, PRD only; located the code himself.

[BLAKE] ✅ No issues found

He checked the formatter loop and docstring, both new `UpdateZettelUseCase`
targets and `_extend`, the six pair-parsing helpers, the widened create-path
annotations, the two new CLI options with the one-kind rule placed before
`resolve_paths`, and the SKILL.md, `bim.rst` and CHANGELOG text. He found all 14
specified test names present, ran the five backmatter test files (260 passed),
and found no scope creep: no create-side add/del flags, no TUI or WebUI control,
`_actions.py` unchanged.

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

Doubt lens (D1-D5) plus de-slop, codex, static-only sandbox with the context and
diff inlined. Eight findings (R2-R7, R10, and the R1 half he shares with Alice).

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: fail
R8: pass
R9: fail
R10: pass
R11: pass
R12: pass
R13: fail

FIX:

- Falsy list items lose their values — src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py:180 — Treat only `None` and empty strings as empty list items. Pin the round trip for zero and false.
- The new patch targets lack backmatter validation at the update boundary — src/lib/buvis/pybase/zettel/application/use_cases/update_zettel_use_case.py:37 — Reuse the CLI key and value rules at the serve boundary and reject invalid changes before saving.
- Set membership is rebuilt on every iteration — src/lib/buvis/pybase/zettel/application/use_cases/update_zettel_use_case.py:49 — Build the set once and add each accepted value to it.
- The retry test misses changes made by the second call — tests/tools/bim/test_edit_note_backmatter.py:224 — Capture the file bytes after the first call and compare them after the second.
- The edited validation test mixes baseline and regression cases — tests/tools/bim/test_edit_note_backmatter.py:206 — Put invalid values followed by a valid value for the same key in a dedicated regression test and confirm it fails on the base revision.

VERIFY:

- Serve deletion integration — tests/tools/bim/test_serve_actions.py:110 — Add `test_patch_action_deletes_backmatter` with the existing authenticated client. Assert HTTP 200, removal of every value for the named field, and preservation of another field. Run `uv run pytest tests/tools/bim/test_serve_actions.py -k patch_action_deletes_backmatter`. (not queued: the command cannot run before the test it asks for exists; carried as R5.)

KNOWN:

- Three formatter cases pass on the base revision — tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py:232 — They pin compatibility for scalar and empty-list output, which the PRD requires.
- The dispatch metrics files already exceeded the line limit — docs/dev/project-management/autopilot/dispatch-metrics.jsonl:2391 — Changing telemetry retention falls outside the backmatter PRD.

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Bob's own R-verdict fails are his static-sandbox reading of the rubric against
his findings (R1/R2 for the replay rows, R7 for the serve-boundary validation
gap, R9 for the falsy-value loss, R13 for the pre-existing oversized
`dispatch-metrics.jsonl` telemetry file). Alice, Blake and Carl pass every one of
those rules on the same diff; the decision gate adjudicates the underlying
findings rather than the verdict letters.

## Carl

Frontend and design specialist, gemini on the copilot backend. He read the
context and diff, ran `uv run pytest -m "bim or lib"`, `ruff` and `mypy`
himself, and inspected the serve action path.

[CARL] ✅ No issues found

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

Verdict: 10 findings
Tests: 4756 passed, 0 failed, 0 skipped (reused from last-verification.json at fa54d12)
