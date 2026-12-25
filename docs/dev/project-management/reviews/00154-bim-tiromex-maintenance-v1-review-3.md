---
prd: docs/dev/project-management/prds/wip/00154-bim-tiromex-maintenance-v1.md
review: 3
date: 2026-12-24
head_sha: 03e90e552117705025bd25f02ceb4abc4137ac46
codex_thread_id: 01a29515-b9a9-7cc0-b006-92e0de8aad13
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 556e0bb0
  carl: 9e492511
---

# Review: 00154-bim-tiromex-maintenance-v1

Diff range: `f4e0be1cb9fdf99e2ca9df30486956a17dc0978e..03e90e552117705025bd25f02ceb4abc4137ac46`

codex_rung_guard: not fired

## Review Summary

Reviewed: 13 tasks (incremental review of the cycle-2 rework, tasks 10-13)
PRDs checked: 00154-bim-tiromex-maintenance-v1

### Agent Status

- Alice: ✅ Available (Claude subagent, consensus lens, engine `legacy`, incremental)
- Blake: ✅ Available (Claude subagent, blind lens, PRD-only)
- Bob: ✅ Available (codex, doubt lens + de-slop, inlined prompt, resumed the cycle-1 thread)
- Carl: ⚠️ Unavailable: exit 1, gemini-run backend=copilot model=gemini-3.8-flash, `Model "gemini-3.8-flash" is not available`. One-off runtime failure, not latched, no retry of unchanged configuration.
- Eve: ⏸️ Disabled: resolved doubt reviewer is `codex` and no task was codex-implemented.

Pack: ok. Consolidation: `consolidate_findings.py` (3 reviewers), settled ledger passed with `--ledger-dismiss BLAKE`. Dispatch rows for Bob (ok) and Carl (error, exit 1) closed. The gate ran the suite once this cycle (staged by a scratchpad junit runner printing the PASS/FAIL/SKIP/EXIT line). Skipped count is 18, one above cycle 2's 17; not investigated. Mechanical test checks: the `test_proceeds_when_head_is_unborn` hedge row is R2 below; the replay lines (39 of 74 touched cases pass against the base) are covered by R21, R22, R23, R25, R26 and the KNOWN row R34, since several are deliberate compatibility controls.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟠 | The R9 fix does not cover a dirty concept that was deleted. `_prior_doubts` iterates `graph.dirty`, and dirty is derived only from concepts present in `graph.concepts`. A `git rm` or `rm` of the only disagreeing concept, not yet committed, drops its committed doubt from `open_disagreements`. The target then reaches assent durably. Also, `_prior_doubts` treats any failed `git show` or parse error as "no doubts", so it cannot tell an absent blob from a git failure (fail open, unlike prune's sentinel). Fix: take dirty paths from `git status` including deletions, read their HEAD and index versions, and fail closed (keep the block) when git errors rather than the blob being absent. | src/tools/bim/commands/tx/shared/sweep.py:119 | 13 | ALICE, BOB |
| R2 | [2/3] | 🟡 | `test_proceeds_when_head_is_unborn` cannot fail. The vault is `git init` with an untracked target, so `_plan` returns "uncommitted changes". The only assertion is `outcome.skipped is None or outcome.skipped.strip()`, which any outcome satisfies. Removing the new `rev-parse` unborn guard would give a skip text of "referenced by .git (unreadable)", and the test would still pass. The replay confirms it passes on the base. Assert the exact outcome, for example commit the vault with no HEAD-dependent state and assert `skipped is None` or the dirty reason. Also assert that the reason does not mention `.git (unreadable)`. | tests/tools/bim/tx/test_prune_failclosed.py:175 | 10 | ALICE, BOB, mech-check |
| R3 | [2/3] | 🟡 | Two more hedged assertions. `(outcome.sha is None) != (outcome.skipped is None)` is true for every well-formed `PruneOutcome`, so the non-UTF-8 test pins only "does not raise". State the expected outcome instead. In the launchd failure test, `try: install(...) except OSError ... else: assert res.success is False` accepts both a raised error and a failed result. The code always raises, so pin that with `pytest.raises(OSError)`. | tests/tools/bim/tx/test_prune_failclosed.py:190 | 10 | ALICE, BOB |
| R4 | [1/3] | 🟠 | The R2 fix covers only concept linkers. `TxGraph.inbound` skips `self.dirty`, but `sweep._converge` fills `dirty` from `graph.concepts` only (all_files is built from concepts). An uncommitted or untracked plain, index or run note in the tiromex folder that adds a relation link to a clean fleeting concept still counts as inbound evidence. The concept is then promoted to literature durably. This is the same hole as prior R2, and the new docstring ("any clean note") overstates the fix. No test uses a plain or index linker. Fix: compute dirty over `all_notes` (all_files from `graph.all_notes`), and add a dirty plain-linker case to the tests. | src/tools/bim/commands/tx/shared/graph.py:51 | 13 | ALICE |
| R5 | [1/3] | 🟠 | Prior R1 remains partly open. Any failure of `rev-parse --verify -q HEAD` is treated as an unborn HEAD. A failed probe silently removes committed backlink protection. Distinguish a confirmed unborn branch from other Git failures and protect candidates on the latter. | src/tools/bim/commands/tx/shared/prune.py:149 | 10 | BOB |
| R6 | [1/3] | 🟠 | Prior R6 introduced a regression. Both historical reference scanners exclude every concept and index regardless of location. A committed concept outside tiromex whose working copy drops its backlink no longer protects the target. Exclude graph notes only inside the configured tiromex folder and test HEAD-only and index-only outside concepts. | src/tools/bim/commands/tx/shared/prune.py:221 | 10 | BOB |
| R7 | [1/3] | 🟠 | Historical graph exclusions can leave committed relations dangling. If an uncommitted deletion removes a concept that links to the candidate, the current graph loses the relation and the historical scanner excludes the committed concept. Preserve actual relation blockers from changed or missing graph notes before pruning. | src/tools/bim/commands/tx/shared/prune.py:244 | 10 | BOB |
| R8 | [1/3] | 🟠 | Prior R4's race returns during the new final graph rebuild. An unstaged outside backlink created during `TxGraph.build` or `find_candidates` after the final outside scan escapes detection. Validate reference-scan freshness across the final graph calculation and refuse deletion when the relevant snapshot changes. | src/tools/bim/commands/tx/shared/prune.py:356 | 10 | BOB |
| R9 | [1/3] | 🟠 | Prior R2 remains open for non-concept linkers. `_converge` collects dirty paths from `graph.concepts`, while `inbound()` reads `all_notes`. An edited plain note or index can still supply the decisive lifecycle link. Collect dirty paths for every potential linker and test both kinds. | src/tools/bim/commands/tx/shared/sweep.py:141 | 13 | BOB |
| R10 | [1/3] | 🟠 | Prior R3's recovery path is absent from the transaction manifest. An interruption after `os.replace` can strand another writer's bytes in a randomly named `.recover` file while normal recovery restores the older planned bytes. Record the recovery path before moving the file and reconcile it during unwind and interrupted recovery. | src/tools/bim/commands/tx/shared/staging.py:285 | 12 | BOB |
| R11 | [1/3] | 🟠 | The move-aside deletion still loses edits made through an already-open file descriptor after `_read(recovery)` returns. Renaming preserves that descriptor's inode, which `recovery.unlink()` then removes. Retain the moved file through transaction completion and detect or preserve intervening writes. Test a writer holding the file open across the rename. | src/tools/bim/commands/tx/shared/staging.py:292 | 12 | BOB |
| R12 | [1/3] | 🟠 | Prior R11's rollback ignores the return code from the recovery `launchctl bootstrap`. A failed reload leaves the old job inactive while the caller receives only the original write error. Check the reload result, report both failures and test an unsuccessful recovery bootstrap. | src/tools/bim/commands/tx/shared/schedule/installer.py:228 | 11 | BOB |
| R13 | [1/3] | 🟡 | Committed-blob classification changed from path-based to kind-based, which weakens R6 and R3 protection. `_outside_references` and `_add_committed_references` now skip any HEAD or index blob that parses as concept or index. The working-copy scan still skips only graph notes inside the tiromex folder. A private note outside the folder that carries `concept-type` or the index type is no longer protected when its link was removed uncommitted. The candidate then loses a link that HEAD still holds. Fix: skip a committed blob only when its path is inside the tiromex folder and its kind is concept or index. Keep scanning every other blob. | src/tools/bim/commands/tx/shared/prune.py:244 | 10 | ALICE |
| R14 | [1/3] | 🟡 | `_committed_texts` reads a failed `rev-parse --verify -q HEAD` as an unborn HEAD. A corrupt HEAD ref or a git error silently skips the whole HEAD scan, while the index scan still works. That is the fail-open shape R1 removed. `bim.shared.git_commit._has_head` already tells unborn from unreadable and raises on the latter. Reuse it, and turn a raise into the unreadable sentinel. | src/tools/bim/commands/tx/shared/prune.py:149 | 10 | ALICE |
| R15 | [1/3] | 🟡 | Simplification: the committed-blob classification block (`try: parse_note(...).kind except ValueError: None; if kind not in (CONCEPT, INDEX)`) is copied in `_add_committed_references` and `_outside_references`. `_reference_keys` then parses the same blob a third time. Extract one helper such as `_committed_references(top)` that yields `(rel, keys)` for non-graph blobs, and have both callers use it. This stays behavior-preserving, and it is also where the path-versus-kind fix above belongs. | src/tools/bim/commands/tx/shared/prune.py:217 | 10 | ALICE |
| R16 | [1/3] | 🟡 | `sweep.py` imports the private `prune._git` under the alias `git_read`. A cross-module import of a private name adds hidden coupling. Make it a public helper (for example `read_git`) in `prune.py`, or in `bim.shared.git_commit`, and import that. | src/tools/bim/commands/tx/shared/sweep.py:17 | 13 | ALICE |
| R17 | [1/3] | 🟡 | `docs/source/tools/bim.rst` is stale against the rework. The prune paragraph still says maintain scans "every `*.md` file in the git work tree". It omits that HEAD and the index are scanned too, that a failed git read keeps the note, and that the report agrees with execution. The lifecycle and assent paragraph omits that an uncommitted note is no evidence (only the changelog says so). It also omits that a delete moves the file aside first. The checklist asks for docs to match shipped behavior. | docs/source/tools/bim.rst:1813 | general | ALICE |
| R18 | [1/3] | 🟡 | The committed-reference detection path silently suppresses all candidates on Git failure. `_GIT_UNREADABLE` enters the index, but `_prune` produces an empty report without explaining why. Emit a warning that reference verification failed and deletion was withheld. | src/tools/bim/commands/tx/shared/sweep.py:191 | 12 | BOB |
| R19 | [1/3] | 🟡 | `_add_committed_references` and `_outside_references` duplicate historical parsing, note-kind exclusions and unreadable handling. Extract one shared historical-reference iterator so detection and deletion apply the same folder and classification rules. | src/tools/bim/commands/tx/shared/prune.py:211 | 10 | BOB |
| R20 | [1/3] | 🟡 | The new `committed=True` detection scan runs even when no candidates exist. This extends the previously deferred per-file Git cost to every maintenance report and dry run, including empty candidate sets. Calculate candidates first and build the committed index only when needed. | src/tools/bim/commands/tx/shared/sweep.py:191 | 12 | BOB |
| R21 | [1/3] | 🟡 | The Git failure regression passes against the previous implementation for some parameters. The fixture leaves the backlink in both HEAD and the index, so the surviving snapshot can protect the candidate independently. Isolate each failed snapshot and assert the unreadable-Git refusal reason. | tests/tools/bim/tx/test_prune_failclosed.py:138 | 10 | BOB |
| R22 | [1/3] | 🟡 | `_committed_link` leaves the backlink in the index as well as HEAD. Stage the working-copy removal to isolate HEAD-only protection. The enabled-pruning test also passes against the base because it checks deletion results without checking the candidate report. Assert that only U appears in `prune_candidates`. | tests/tools/bim/tx/test_sweep_committed_references.py:63 | 12 | BOB |
| R23 | [1/3] | 🟡 | Both disagreement-removal fixtures start with the objection in HEAD. Neither proves that an objection present exclusively in the index blocks assent. Add a case that stages a new objection and then removes it from the working copy. | tests/tools/bim/tx/test_sweep_dirty_inbound.py:225 | 13 | BOB |
| R24 | [1/3] | 🟡 | Prior R31 remains untested. The recorded `-k untracked` check exited 5 because it selected no tests. Add untracked supporters providing the decisive lifecycle and assent evidence, then assert that the clean targets remain unchanged. | tests/tools/bim/tx/test_sweep_dirty_support.py:129 | 13 | BOB |
| R25 | [1/3] | 🟡 | The delete-boundary case labelled `same-length` replaces `b"e old\n"` with the longer `b"e OLD!\n"`. Use equal-length bytes and assert the fixture lengths before applying the transaction. | tests/tools/bim/tx/test_staging_delete_boundary.py:112 | 12 | BOB |
| R26 | [1/3] | 🟡 | The launchd publication tests accept both an exception and a failed result, and one silently catches any `OSError`. Assert the installer's specific write failure with `pytest.raises` and verify the exact recovery bootstrap call and restored state. | tests/tools/bim/tx/test_schedule_launchd_safety.py:122 | 11 | BOB |
| R27 | [1/3] | 🟡 | `_edit_crontab_after_first_read` duplicates the existing helper in `test_schedule_robustness.py` verbatim. Share that helper with the new cron safety tests instead of maintaining two subprocess wrappers. | tests/tools/bim/tx/test_schedule_cron_safety.py:37 | 11 | BOB |
| R28 | [1/3] | 🟡 | The two new prune suites repeat candidate setup, Git isolation, vault paths, prune invocation and protection assertions. Move their common setup into a focused prune fixture module and retain scenario-specific data in each suite. | tests/tools/bim/tx/test_prune_final_scan.py:67 | 10 | BOB |
| R29 | [1/3] | ⚪ | `_delete_checked` leaves a hidden `.<name>.<id>.recover` file in the vault when the process dies between `os.replace` and `unlink`. It also leaves one when a writer re-creates the target (`FileExistsError`). On a filesystem without hard links, `os.link` raises a bare `OSError`. The writer's bytes then sit only in the recovery file, and `rollback` rewrites `original` at the target without naming the recovery path. Add the recovery path to the error text, and either catch `OSError` around `os.link` or have recovery clean the stray file. | src/tools/bim/commands/tx/shared/staging.py:296 | 12 | ALICE |
| R30 | [1/3] | ⚪ | `prune_window_days` (and `max_sources_per_run`, `source_timeout_seconds`) have no lower bound. A zero or negative `prune_window_days` makes every unlinked fleeting note a prune candidate immediately once pruning is enabled. `mirror_settle_minutes` has `ge=0`, so the validation style is inconsistent. | src/tools/bim/commands/tx/shared/settings.py:15 | general | BLAKE |
| R31 | [1/3] | ⚪ | docs/source/tools/bim.rst:1870 says the Linux log holds the "output of bim tx maintain". The cron entry wraps both commands in `{ ...; } >> log 2>&1` (src/tools/bim/commands/tx/shared/schedule/cron.py:42), so the log holds ingest output too. | docs/source/tools/bim.rst:1870 | general | BLAKE |
| R32 | [1/3] | ⚪ | In `_install_cron`, a failed `crontab -` write on a first install leaves a manifest with no block. Status then reports "recorded but its artifact is missing" and uninstall cleans it up. Harmless, but the manifest is not restored as it is on the launchd and crontab-changed paths. | src/tools/bim/commands/tx/shared/schedule/installer.py:360 | general | BLAKE |
| R33 | [1/3] | ⚪ | `bim tx schedule install` refuses `--config` and `--config-dir` (src/tools/bim/tx_cli.py:237). This is not in the PRD. It is a safety guard with a changelog entry, so it is minor scope growth. | src/tools/bim/tx_cli.py:237 | general | BLAKE |
| R34 | [1/3] | ⚪ | The replay reports 39 of 74 touched cases passing against the base. Several are deliberate compatibility controls for successful scheduling, clean evidence, unchanged deletion and near-miss references. Retain those controls alongside the failing regressions. The specific weak assertions are listed above. | N/A | general | BOB |
| R35 | [1/3] | ⚪ | Dispatch `ebe7b93f` has two successful terminal records with different durations in both metrics files. Correct duplicate completion recording in the Autopilot producer, which belongs to the separate agent-plugins repository. | docs/dev/project-management/autopilot/dispatch-metrics.jsonl:3200 | general | BOB |

### Auto-dismissed (ledger)

- [BLAKE] 🟡 `manifest.toml` lists no `tx_ingest` row. | File: src/tools/bim/manifest.toml:27 - verified real but single-voice medium, already deferred to batch end in cycle 1
- [BLAKE] ⚪ `run_maintain` runs a third `plan_assent` round after prune. | File: src/tools/bim/commands/tx/shared/sweep.py:253 - single-voice, settled in cycle 2 (R21)
- [BLAKE] ⚪ The TUI forwards only `dry_run`. | File: src/tools/bim/tui/tx.py:60 - single-voice, settled in cycle 2 (R37)

## Alice

- R1, R2, R3, R4, R13 to R17, R29 above. Cycle-2 rework R1, R3 to R8, R10 to R14 verified fixed with the residual gaps listed. Verification: 98 tests pass across the eight changed or new test files.

R1: pass
R2: fail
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

## Blake

- R30 to R33 above plus the three auto-dismissed lines. Blind rubric B1 to B19 all pass. No Critical or High. Ran the four PRD test files (202 passed); no `bim` probe.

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

- R1 to R12 (🟠 as raised by Bob: R5 to R12 and the matching ones), R18 to R28 (🟡), R34, R35 (KNOWN). No VERIFY items.

R1: fail
R2: fail
R3: pass
R4: fail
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

Verdict: 35 findings
Tests: 13608 passed, 0 failed, 18 skipped (suite run this cycle)
