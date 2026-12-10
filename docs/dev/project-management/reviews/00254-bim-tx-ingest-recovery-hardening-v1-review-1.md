---
prd: docs/dev/project-management/prds/wip/00254-bim-tx-ingest-recovery-hardening-v1.md
review: 1
date: 2026-12-10
head_sha: e8c0221eca7e6275aad667a96154d91b6c90c7f9
codex_thread_id: 01a26133-fee1-7df3-9193-f18a11c20b36
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 5062fff4
  carl: 8954e671
---

# Review: 00254-bim-tx-ingest-recovery-hardening-v1

Diff range: `432dfe163750ead4ae93ecd8ee4216ac86d8bbc6..e8c0221eca7e6275aad667a96154d91b6c90c7f9`

codex_rung_guard: not fired

## Review Summary

Reviewed: 11 completed tasks (opus tier; `default_model: opus`)
PRDs checked: 00254-bim-tx-ingest-recovery-hardening-v1.md
Scope: full review, cycle 1. Consensus engine: legacy. Context pack: ok. Settled-decisions ledger: none (cycle 1), so consolidation ran without `--ledger`.

### Agent Status

- Alice: ✅ Available (native subagent, consensus lens)
- Blake: ✅ Available (native subagent, blind lens)
- Bob: ✅ Available (codex, doubt and de-slop lens, inlined prompt of 307880 bytes; exit 0 with a complete review)
- Carl: ✅ Available (backend copilot, model gemini-3.8-flash; exit 0, `[CARL] ✅ No issues found` with all twelve verdicts)

No critical finding. One high (single-voice, Bob, documentation wording), five medium and nine low. Blake and Carl both passed the implementation outright; Blake confirmed all 20 named tests exist and the three file-size limits hold (787 / 422 / 770 lines).

The consensus rubric rendered twelve rules this cycle (no R5 line in the rendered rubric), so twelve verdicts per consensus reviewer is complete, not short.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/4] | ⚪ | Task 9 regresses one narrow case and records it only in the deferred ledger. A note with several `- source::` lines that cites the old path in single quotes used to be refused by the raw-substring guard. The parsed-list guard now misses it, so the move runs, the source record moves, and that note keeps the stale citation. The design chose the parsed list on purpose and the ledger holds the entry, but I found no backlog PRD for the follow-up (rg for "00254" in prds/ finds only the wip PRD and 00252). Open the follow-up PRD, or have the next PRD strip single quotes in the citation parse | src/tools/bim/commands/tx/shared/ingest_steps.py:288 | 9 | ALICE, BOB |
| R2 | [1/4] | 🟠 | The recovery guide tells the owner to check out a branch that contains the pre-transaction SHA. Several branches can contain that SHA. On the wrong branch, recovery can miss the landed transaction, roll back files, and delete the manifest. The damaged-ref instructions also point to the worktree's HEAD reflog, which can include other branches. | docs/source/tools/bim.rst:1555 | 11 | BOB |
| R3 | [1/4] | 🟡 | A source can grow to 1 MiB plus one byte between the initial size check and hashing. If selection records the larger file's hash, the bounded reread returns those same bytes and sends the oversized source to the backend. | src/tools/bim/commands/tx/shared/pipeline.py:287 | 7 | BOB |
| R4 | [1/4] | 🟡 | The partial-commit recovery test first calls `apply_and_commit` and requires the new error. Against the base, it fails in setup before reaching the recovery call it claims to test. | tests/tools/bim/tx/test_staging_hardening.py:311 | 3 | BOB |
| R5 | [1/4] | 🟡 | The partial-commit recovery test snapshots the index after the first recovery attempt. A regression that unstages our entries on that attempt can pass the second-call comparison. | tests/tools/bim/tx/test_staging_hardening.py:193 | 3 | BOB |
| R6 | [1/4] | 🟡 | The grown-source regression test fails on the base at the lookup of `pipeline.read_source`. That failure occurs before the file grows or the old code reaches the guarded `Path.read_bytes` call. | tests/tools/bim/tx/test_ingest_stops.py:348 | 7 | BOB |
| R7 | [1/4] | 🟡 | The unchanged-write test combines landed and partial commits in one parameter table and branches on the expected outcome. Split those cases into two tests so each test name and body describe one rule. | tests/tools/bim/tx/test_staging_hardening.py:331 | 3 | BOB |
| R8 | [1/4] | ⚪ | Three pin tests pass against the pre-change code and the PRD does not name them as pins: `test_quoted_citation_of_another_path_does_not_block_a_move` (tests/tools/bim/tx/test_move_safety.py:1584 in the diff), `test_path_under_a_file_dangling_link_or_nul_byte_is_not_a_source` (tests/tools/bim/tx/test_sources.py:552), and the widened timeout assert in `test_calls_are_scoped_never_push_or_write_config` (tests/tools/bim/test_git_commit.py:481). Each guards behavior kept across a changed implementation, so they are legitimate. A one-line "pin" comment on each would stop the next fail-first replay from flagging them | tests/tools/bim/tx/test_move_safety.py:1584 | general | ALICE, mech-check |
| R9 | [1/4] | ⚪ | The `stored_record` refactor of the `header` dict in `apply_and_commit` has no PRD task. It keeps the function at 48 lines (the 50-line limit), so I accept it, but it is churn outside the contract | src/tools/bim/commands/tx/shared/staging.py:288 | 3 | ALICE |
| R10 | [1/4] | ⚪ | `unstage_paths` now raises when the HEAD probe fails, so the cleanup in `create_note` and `migrate_articles` leaves the index entry staged after it deletes the file. Both callers catch the error and report it (`cleanup failed:` in `create_note`; `contextlib.suppress` in `migrate_articles`), so nothing is silent. Say in the PRD or the docs that this is accepted | src/tools/bim/commands/create_note/create_note.py:168 | 1 | ALICE |
| R11 | [1/4] | ⚪ | Deleting the manifest does not necessarily leave the source without an ingest record. A source ingested earlier can retain its previous record. | docs/source/tools/bim.rst:1550 | 11 | BOB |
| R12 | [1/4] | ⚪ | Cannot statically verify: the supplied gate evidence does not include mypy or the Sphinx build. | N/A | 11 | BOB |
| R13 | [1/4] | ⚪ | The supplied replay records 15 passing baseline cases. Those cases are controls for behavior that should stay the same, including the PRD's explicit pins, so they cannot serve as fail-first evidence. | N/A | general | BOB |
| R14 | [1/4] | 🟡 | 1 touched test passes against the pre-change code: `test_journal_retry_that_fails_again_rides_the_next_commit`. The PRD names it as the third stop test, whose point is that a retry failing with `ApplyError` again still rides the next commit, so the old behavior it pins is deliberate. | tests/tools/bim/tx/test_ingest_stops.py | 6 | mech-check |
| R15 | [1/4] | 🟡 | 4 touched tests pass against the pre-change code, two named: `test_interrupted_apply_keeps_only_a_commit_holding_every_target`, `test_recovery_treats_a_tx_id_commit_missing_a_target_as_not_landed`. The PRD keeps both as their near-miss and every-target cases while moving their partial cases to the new tests, so the retained cases pin unchanged behavior. | tests/tools/bim/tx/test_staging_hardening.py | 3 | mech-check |

## Alice

Four low findings, all accepted-with-a-note rather than defects (verbatim in `docs/dev/tmp/alice-output-00254c1.txt`): the single-quoted-citation follow-up has no backlog PRD yet (R1), three legitimate pin tests carry no pin comment (R8), the `stored_record` refactor is unasked-for churn that keeps the function inside the 50-line limit (R9), and `unstage_paths` now raising leaves a staged entry behind in two reported-not-silent cleanup paths (R10).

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

`[BLAKE] ✅ No issues found` — blind, PRD-only. He located every changed function himself and matched it against the spec: `ok_codes` and the three-step `_has_head`, the partial-commit raise, the `_begin` ordering with its `OSError` to `ApplyError` conversion, changed-targets-only at both callers, both `runner.stopped` returns, `read_source` with the hash check before the decode, the `S_ISREG(path.stat().st_mode)` probe, and the parsed-citation move guard. All 20 named tests exist. He ran the five touched test files: 218 passed. He did not run the old-code fail checks, sphinx, mypy, or the premise `rg -c` counts.

B1-B19: all pass.

## Bob

Doubt and de-slop lens, codex, read-only sandbox, inlined prompt. One high and nine lower findings (rows R2-R7, R11-R13 above, plus R1 which merged with Alice's). His FIX bucket asks for clearer branch-repair guidance in the docs, an explicit reject of an over-cap read before the hash compare, three replay-mechanics test changes, one test split, and a correction to the record-state sentence after a manual repair.

His VERIFY bucket names two exact commands; both are queued in `00254-bim-tx-ingest-recovery-hardening-v1-checks-1.json` (`source: bob` — his assembled prompt carries the doubt lens's FIX/VERIFY/KNOWN buckets, so he did emit them).

His KNOWN bucket accepts the 15 baseline replay passes as behavior-preserving controls and the single-quoted-citation limit as deliberate and already recorded for follow-up.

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
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

`[CARL] ✅ No issues found` — backend copilot, model gemini-3.8-flash. He read the diff in sections, recomputed every touched function's length against the 50-line limit (no violation), ran the five touched test files and the whole `tests/tools/bim/tx` directory, ran `mypy src/lib/ src/tools/` and the Sphinx build, and searched the changed files for TODO/FIXME/pdb markers (none).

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

Tautological-test detector: no finding. Fail-first replay: five blocks, absorbed above — three folded onto Alice's R8 (the pin tests she already names, in `test_git_commit.py`, `test_move_safety.py` and `test_sources.py`) and two added as rows R14 and R15. A replay row states a computed fact; whether it is a defect depends on the PRD, and in each case here the PRD names the pinned behavior.

Verdict: 15 findings
Tests: 12031 passed, 0 failed, 18 skipped (reused from last-verification.json at 0dc4c0c)
