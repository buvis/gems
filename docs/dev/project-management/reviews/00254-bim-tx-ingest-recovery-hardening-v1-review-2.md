---
prd: docs/dev/project-management/prds/wip/00254-bim-tx-ingest-recovery-hardening-v1.md
review: 2
date: 2026-12-10
head_sha: 77c8629b59e7a4d972b0f26ba6edffd79531181a
codex_thread_id: 01a26133-fee1-7df3-9193-f18a11c20b36
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 797e4c78
  carl: de78cb85
---

# Review: 00254-bim-tx-ingest-recovery-hardening-v1

Diff range: `e8c0221eca7e6275aad667a96154d91b6c90c7f9..77c8629b59e7a4d972b0f26ba6edffd79531181a`

codex_rung_guard: not fired

## Review Summary

Reviewed: 12 completed tasks (opus tier; `default_model: opus`)
PRDs checked: 00254-bim-tx-ingest-recovery-hardening-v1.md
Scope: incremental review, cycle 2, scoped to the rework since cycle 1's `head_sha`. Consensus engine: legacy. Context pack: ok. Settled-decisions ledger: present, so consolidation ran with `--ledger --ledger-dismiss BLAKE`.

The rework is documentation only: `docs/source/tools/bim.rst` (31 lines changed) plus autopilot bookkeeping (metrics, the cycle-1 review file, the ledger, the checks queue). No source or test file changed, so the mechanical tautological-test detector checked 0 test functions and the fail-first replay was skipped (`the diff touches no test function`).

### Agent Status

- Alice: ✅ Available (native subagent, consensus lens, incremental)
- Blake: ✅ Available (native subagent, blind lens, PRD-only)
- Bob: ✅ Available (codex, doubt and de-slop lens, inlined prompt of 216300 bytes, resumed thread `01a26133-fee1-7df3-9193-f18a11c20b36`; exit 0 with a complete review)
- Carl: ✅ Available (backend copilot, model gemini-3.8-flash; exit 0, `[CARL] ✅ No issues found` with all twelve verdicts)

Cycle 1's one high finding (R2, the ambiguous branch-checkout instruction) is **resolved** by consensus: Alice reproduced the new `git log --all --reflog --grep='^Tx-Id: …'` step in a scratch repo and Carl re-read the section and passed it. Bob, resuming his own cycle-1 thread, keeps the row open on two narrower grounds (reflog expiry; a stale branch tip read from the HEAD reflog), raised as two new 🟠 rows below. No critical finding. Two high, one medium, and six low.

Both reviewers that checked the non-test gate ran it clean, and this session re-ran it directly at HEAD: `.venv/bin/sphinx-build -q -b html docs/source <scratch>` exit 0 (no warnings) and `.venv/bin/mypy src/lib/ src/tools/` exit 0, `Success: no issues found in 636 source files`. That closes cycle 1's two queued checks, which carried no recorded `result` (rows R8 and R9).

The consensus rubric rendered twelve rules this cycle (no R5 line in the rendered rubric), so twelve verdicts per consensus reviewer is complete, not short.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/4] | 🟠 | Cycle 1 R2 remains open. An empty `git log --all --reflog` result shows only that the search found no matching commit. If reflogs are missing or expired, the new instructions can still direct the owner to a branch that shares the starting SHA, where recovery can roll back files and delete the manifest. | docs/source/tools/bim.rst:1565 | 12 | BOB |
| R2 | [1/4] | 🟠 | The fallback treats the last HEAD reflog entry between two checkout messages as the damaged branch's final tip. The branch can advance while this worktree is on another branch, so restoring that SHA can hide a landed transaction from recovery. | docs/source/tools/bim.rst:1579 | 12 | BOB |
| R3 | [1/4] | 🟡 | Both dispatch logs record two terminal `ok` events for each of the same Bob and Carl dispatch IDs, with different end times and durations. This makes the recorded completion time ambiguous and can double-count completed dispatches. | docs/dev/project-management/autopilot/dispatch-metrics.jsonl:2149 | general | BOB |
| R4 | [1/4] | ⚪ | The repair text tells the owner to use `logs/refs/heads/<branch>` but never says how to learn `<branch>` or how to write the id back. In the damaged-ref state `git symbolic-ref -q HEAD` and `git branch --show-current` both exit 128 (measured on an emptied ref file). The owner must read `.git/HEAD` (`git rev-parse --git-path HEAD`). Name that file, and say to write the id with `git update-ref refs/heads/<branch> <id>`. | docs/source/tools/bim.rst:1574 | 12 | ALICE |
| R5 | [1/4] | ⚪ | The HEAD-reflog fallback starts at "the last `checkout: moving from X to <branch>` line", but a branch that was never switched into has no such line. This covers a branch made by `git init`, a clone or `checkout --orphan`. A scratch `logs/HEAD` showed only `commit` and `branch: Created from` lines. Add a "when no such line exists, start at the first line that names the branch's commits" clause, or state that the fallback assumes the branch was checked out by name. | docs/source/tools/bim.rst:1579 | 12 | ALICE |
| R6 | [1/4] | ⚪ | The cycle 1 summary reports five medium and nine low findings. Its table has seven medium and seven low findings. | docs/dev/project-management/reviews/00254-bim-tx-ingest-recovery-hardening-v1-review-1.md:37 | general | BOB |
| R7 | [1/4] | ⚪ | Cannot statically verify: the supplied Sphinx result covers cycle 1, before the recovery guide rework. | N/A | 12 | BOB |
| R8 | [1/4] | ⚪ | Cycle 1 queued check carried no recorded result: `.venv/bin/mypy src/lib/ src/tools/`. Re-run at this cycle's HEAD: exit 0, `Success: no issues found in 636 source files`. | N/A | 12 | verify-check |
| R9 | [1/4] | ⚪ | Cycle 1 queued check carried no recorded result: `.venv/bin/sphinx-build -b html docs/source docs/build/html`. Re-run at this cycle's HEAD: exit 0, no warnings. | N/A | 12 | verify-check |

## Alice

Incremental consensus lens. She confirmed cycle 1's R2 resolved by reproducing the new instruction in a scratch repo (`checkout --orphan` plus `branch -D main`, then the `Tx-Id` grep prints the landed commit from the HEAD reflog), checked `tx_id` is the real manifest key (`src/tools/bim/commands/tx/shared/staging.py:289`), and confirmed the damaged-ref text now prefers the branch's own reflog. She re-raised none of the settled rows. Her regression check found no code or test change and a clean Sphinx build. Two low findings remain, both documentation gaps in the same reworked section (R4, R5).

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

`[BLAKE] ✅ No issues found` — blind, PRD-only, no diff and no history. He located every named change himself and matched it against the spec: `ok_codes`, the three-step `_has_head` in order with the exact error texts, the partial-commit raise after both early returns, `unstage_paths` probing before any index write, the `_begin` ordering with its `OSError`-to-`ApplyError` conversion, changed-targets-only at both `landed_commit` callers, both `runner.stopped` returns, `read_source` with the hash check before the decode and its `MAX_SOURCE_BYTES + 1` bound, the `S_ISREG(path.stat().st_mode)` probe with its three error classes, and the parsed-citation move guard. All 20 named tests exist, the cycle-1 R14 rework is in place (no `pytest.raises((ApplyError, RecoveryRequiredError))` left), the root skip is a parameter-level `marks=`, and the three file-size limits hold (787 lines). He read the docs section and the CHANGELOG entries. He did not run sphinx and could not run the old-code fail checks.

B1-B19: all pass.

## Bob

Doubt and de-slop lens, codex, read-only sandbox, inlined prompt, resumed from his cycle-1 thread. Two high and three lower findings (rows R1-R3, R6-R7). His FIX bucket asks to keep the manifest when the recovery outcome is uncertain, to require independent confirmation of a branch tip before restoring it, to keep one terminal event per dispatch id, and to correct cycle 1's severity totals.

His VERIFY bucket names one exact command, the Sphinx build; it is queued in `00254-bim-tx-ingest-recovery-hardening-v1-checks-2.json` (`source: bob`) with its measured result, since this session ran it directly at HEAD (exit 0).

His KNOWN bucket is empty: the settled rows were fed to him as settled and he did not re-argue them.

R1: pass
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: fail
R10: fail
R11: pass
R12: pass
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

`[CARL] ✅ No issues found` — backend copilot, model gemini-3.8-flash. He read the diff in full (386 lines), the engram pack and the reworked `docs/source/tools/bim.rst:1545-1600`, ran `.venv/bin/sphinx-build -b html docs/source docs/build/html && .venv/bin/mypy src/lib/ src/tools/` clean, and inspected the four rework commits individually.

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

## Mechanical checks

Tautological-test detector: 0 test functions in 0 test files (the diff touches no test). Fail-first replay: skipped for the same reason. Neither block contributed a finding.

## Auto-dismissed (ledger)

None. Blake reported no issues, so the `--ledger-dismiss BLAKE` filter had nothing to dismiss.

Verdict: 9 findings
Tests: none (docs-only)
