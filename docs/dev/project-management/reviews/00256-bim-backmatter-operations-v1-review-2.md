---
prd: docs/dev/project-management/prds/wip/00256-bim-backmatter-operations-v1.md
review: 2
date: 2026-12-12
head_sha: 9c9ccca28ec4b024e7c48e828c865ff1cada336f
codex_thread_id: 01a263d4-24a4-7241-8394-4ebc06f66dd4
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 1df3cc3b
  carl: 5bad3eec
---

# Review: 00256-bim-backmatter-operations-v1

Diff range: `fa54d12db3729c49c715c0c560de434ec317dff1..9c9ccca28ec4b024e7c48e828c865ff1cada336f`

codex_rung_guard: not fired

Incremental cycle 2, scoped to the cycle-1 rework (the task-6 `format_reference`
fix and its test, plus docs, plan, PRD 00261 and autopilot telemetry). Engram
context pack: ok. Consensus engine: legacy. Doubt reviewer: codex (Bob); Eve not
activated (no codex-implemented task). Carl ran on the copilot backend and
re-ran `pytest -m "bim or lib"`, `ruff` and `mypy` himself. All four reviewers
returned usable output with complete per-rule verdict lines; no retry was
needed. Bob resumed his cycle-1 codex thread.

Mechanical test checks: no tautological shape was found in the 40 checked test
functions. The fail-first replay was **skipped** by the replay runner
(`ModuleNotFoundError: No module named 'inflection'` in the `--no-project`
replay environment), so no `[MECH]` replay row exists this cycle; Alice checked
the new test against the base code by hand instead and reports it fails there.

Verification-check queue: none written. Bob's VERIFY bucket is empty this cycle.

Prior-cycle findings: the one 🟠 (R2 cycle 1, falsy `0`/`False` lost on save) is
**resolved** — Alice verified the fix and its regression test. Every other
cycle-1 row was settled as a deferral or a discard and none was re-raised by an
implementation-aware lens; Blake's spec-contract re-raise is folded into R1
below rather than dismissed, because it names a NEW consequence of the rework
(scalar output changed), not the settled cycle-1 wording.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/4] | 🟡 | The `format_reference` fix also changes scalar output. A scalar `0` or `False` now writes `- key:: 0` where it used to write `- key::`. The PRD says non-list values are written exactly as today, and no test pins the scalar case. The CHANGELOG entry mentions only "a repeated list". This is a data-preserving fix, so no rework is needed. Optionally add a scalar `0` assertion and widen the CHANGELOG wording. | src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py:180 | 6 | ALICE, BLAKE, BOB |
| R2 | [1/4] | 🟡 | The round-trip test cannot distinguish parsed `0` from `False`, and the separate line checks miss reordered items. Assert the exact backmatter block and parsed types. | tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py:195 | 6 | BOB |
| R3 | [1/4] | 🟡 | The new empty-list test duplicates an existing formatter case. Its assertions also pass under the base formatter, which already writes a bare key for an empty list. | tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py:213 | 6 | BOB |
| R4 | [1/4] | 🟡 | PRD 00261 promises to reject line breaks and nulls, but its prescribed checker trims leading and trailing line breaks before checking and converts null list items to text. | docs/dev/project-management/prds/backlog/00261-bim-serve-patch-validates-backmatter-v1.md:40 | general | BOB |
| R5 | [1/4] | ⚪ | The branch diff against master carries changes outside this PRD: src/rust/Cargo.lock, src/rust/Cargo.toml and src/tools/bim/commands/serve/frontend/package-lock.json. They are probably merge or dependency noise from the master merge. I did not verify their origin. `src/tools/bim/commands/serve/_actions.py` changed, but only for the create-note `backmatter` forward that PRD 00250 specifies (00250 PRD line 120). The `patch` handler is untouched, as this PRD requires. | src/rust/Cargo.toml | general | BLAKE |
| R6 | [1/4] | ⚪ | The worktree plan puts `>>>` after the step number and still calls task 6 queued, although the review context marks it complete. | docs/dev/project-management/plans/next-feature-bim-source-links.md:1 | general | BOB |
| R7 | [1/4] | ⚪ | Both dispatch logs record two successful completions with different elapsed times for each of the same two dispatch IDs. | docs/dev/project-management/autopilot/dispatch-metrics.jsonl:2441 | general | BOB |

No 🔴 CRITICAL and no 🟠 HIGH row this cycle. The consolidator merged Alice's,
Blake's and Bob's scalar-output findings into R1 after citation-suffix stripping
(`helpers.py:180` ~ `helpers.py:179`).

## Alice

Consensus lens, implementation-aware. She re-ran the formatter and edit test
files together (121 passed) and verified the cycle-1 🟠 is resolved: the new
guard writes an empty slot only for a falsy item that is not an `int` or
`float`, `bool` being an `int` subclass, so `False` and `0` survive while
`None`, `""` and `[]` still write `- key::`. Her regression check found no
regression: the rest of the scoped diff is telemetry, review artifacts, the plan
file, the capsule and the new backlog PRD 00261. `format_reference` is 21 lines.
One ⚪ finding (the scalar-output change, R1), judged data-preserving and not
rework.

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

Blind lens, PRD only; located the code himself and ran the four main test files
(227 passed), reading the cycle's `Tests:` line rather than re-running the
suite.

[BLAKE] 🟡 `format_reference` deviates from the spec snippet and from "a value that is not a list is written exactly as today". The spec uses `if item:`, so a scalar `0`, `0.0` or `False` is written as `- key::` (today's behavior). The code uses `if not item and not isinstance(item, (int, float))`, so those values are now written as `- key:: 0` or `- key:: False`. The change also reaches scalars, not only list items. It came from commits d7ba6260 and 5e167c9f, and CHANGELOG.md:35 adds a Fixed entry the PRD did not ask for. It is probably harmless, because the parsers yield strings. It still contradicts the stated contract, and no PRD text pins the new behavior. | File: src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py:179 | Task: 1

[BLAKE] ⚪ The branch diff against master carries changes outside this PRD: src/rust/Cargo.lock, src/rust/Cargo.toml and src/tools/bim/commands/serve/frontend/package-lock.json. They are probably merge or dependency noise from the master merge. I did not verify their origin. `src/tools/bim/commands/serve/_actions.py` changed, but only for the create-note `backmatter` forward that PRD 00250 specifies (00250 PRD line 120). The `patch` handler is untouched, as this PRD requires. | File: src/rust/Cargo.toml | Task: general

Everything else he checked matches the spec: both new `UpdateZettelUseCase`
targets and `_extend`, the six pair-parsing helpers, the two new CLI options
with the one-kind rule placed before `resolve_paths`, the widened create-path
annotations, the empty-reference guard, and the SKILL.md, `bim.rst` and
CHANGELOG text. All 14 specified test names exist. No scope creep in the code
owned by this PRD.

B1: fail
B2: fail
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
diff inlined, resuming his cycle-1 thread. Six findings (R1-R4 medium, R6-R7
low).

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: fail
R10: pass
R11: pass
R12: pass
R13: pass

FIX:

- Standalone values change on save — src/lib/buvis/pybase/zettel/infrastructure/formatting/markdown_zettel_formatter/helpers.py:180 — Keep the original scalar rule and apply the new rule to list items. Pin both behaviors in the same test.
- The round-trip test misses order and type changes — tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py:195 — Compare the exact ordered backmatter block and check the types of the parsed integer and boolean.
- Empty-list coverage is duplicated — tests/lib/zettel/infrastructure/formatting/markdown/test_markdown_zettel_formatter.py:213 — Keep the existing matrix case and remove the duplicate.
- The PRD 00261 guard leaves gaps — docs/dev/project-management/prds/backlog/00261-bim-serve-patch-validates-backmatter-v1.md:40 — Specify checks on each raw item before normalization. Require cases for a trailing line break and a null list item.
- The plan marker and status are stale — docs/dev/project-management/plans/next-feature-bim-source-links.md:1 — Start the line with `>>> 1.` and mark task 6 complete with cycle 2 review in progress.

VERIFY:

- (none)

KNOWN:

- Duplicate dispatch completions — docs/dev/project-management/autopilot/dispatch-metrics.jsonl:2441 — Correcting Autopilot's telemetry writer falls outside the formatter rework.

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Bob's R-verdict fails are his static-sandbox reading of the rubric against his
own findings (R1/R2 for the test-strength and duplicate-coverage rows, R9 for
the scalar-output contract deviation). Alice, Blake and Carl pass those rules on
the same diff; the decision gate adjudicates the findings, not the verdict
letters.

## Carl

Frontend and design specialist, gemini on the copilot backend. He read the
scoped diff and the pack, read `helpers.py` and the new test, and ran
`uv run pytest -m "bim or lib"`, `ruff` and `mypy` plus the formatter test file
himself, then inspected the rework commit.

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

Verdict: 7 findings
Tests: 4758 passed, 0 failed, 0 skipped (reused from last-verification.json at 5e167c9)
