---
prd: docs/dev/project-management/prds/wip/00154-bim-tiromex-maintenance-v1.md
review: 2
date: 2026-12-17
head_sha: 6d0849267ccce2e2bf40ad3e6da45f48b06b0d23
codex_thread_id: 01a282e3-32d5-72d2-a94f-9bb587fd6be7
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 2d2c85f3
  carl: 2e8140ec
---

# Review: 00154-bim-tiromex-maintenance-v1

Diff range: `d6d6669cd2aafe07f8fd2512a4c802d8a3eb9fdf..6d0849267ccce2e2bf40ad3e6da45f48b06b0d23`

codex_rung_guard: not fired

## Review Summary

Reviewed: 18 completed tasks (incremental review of the cycle-1 rework commits)
PRDs checked: 00154-bim-tiromex-maintenance-v1

### Agent Status

- Alice: ✅ Available (Claude subagent, consensus lens, engine `legacy`)
- Blake: ✅ Available (Claude subagent, blind lens, PRD-only)
- Bob: ✅ Available (codex, doubt lens + de-slop, inlined prompt 315525 bytes, thread 01a282e3 resumed from cycle 1)
- Carl: ⚠️ Unavailable: gemini-run backend=copilot model=gemini-3.8-flash rejected the model ("Model \"gemini-3.8-flash\" is not available"), exit 1 on the first dispatch and on the one retry. Runtime failure, not exit 4, so Carl is not latched for the batch. Second consecutive cycle with the same rejection.
- Eve: ⏸️ Disabled: resolved doubt reviewer is `codex` and no task was codex-implemented, so the Codex doubt-roster guard did not fire.

Pack: ok. Consolidation: `consolidate_findings.py` (3 reviewers), settled ledger passed with `--ledger-dismiss BLAKE` (no Blake finding matched a settled entry closely enough to be auto-dismissed). Mechanical blocks (facts, tautological shapes, fail-first replay) ran and their `[MECH]` lines are absorbed below.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟠 | Rework regression: `_split_block` now raises `_CorruptMarkersError`, but `_status_cron` calls it with no guard. `bim tx schedule status` on a crontab with one stray managed marker dies with a raw exception, and `CommandTxScheduleStatus.execute` catches only `UnsupportedPlatformError`. Fix: catch it in `_status_cron` and report "present but corrupt", or map it to a failed `CommandResult`. Add a status test with a stray marker. Blake raised the same guard gap and, at the same citation, a second one: `_status_cron` discards the error from `_read_crontab()[0]`, so an unreadable crontab reports "no schedule installed" — fix both in the same pass. | src/tools/bim/commands/tx/shared/schedule/installer.py:318 | 16 | ALICE, BLAKE |
| R2 | [2/3] | 🟠 | R14 is fixed for Linux only. `_install_launchd` still writes the new hash (line 185) before `atomic_write_text(plist)` (line 186). If the plist write fails during a re-install at a new time, the old plist stays but its hash no longer matches `schedule.json`. Later install and uninstall then refuse it as unowned. The new test covers only the Linux crash (`tests/tools/bim/tx/test_schedule_install.py:1308`). On Linux, a crash after `crontab -` succeeds but before the second `_write_manifest` (line 305) leaves the same orphan. Fix: write the manifest after the artifact on replacement, or keep the old and new hashes until publication, and add a darwin failed-replacement test. | src/tools/bim/commands/tx/shared/schedule/installer.py:185 | 10 | ALICE, BOB |
| R3 | [1/3] | 🟠 | Phase 2 acceptance "uv run pytest tests/tools/bim/tx/test_maintain.py tests/tools/bim/tx/test_schedule.py -k settings" selects zero tests. I ran it: "83 deselected", exit code 5, so the literal criterion fails. No test in test_maintain.py or test_schedule.py has "settings" in its name or body. Per-setting override coverage exists, but in other files (tests/tools/bim/tx/test_maintain_command.py:279 and :291, test_settings.py). The same split applies to the interface tests: the tx serve tests are in tests/tools/bim/test_serve_tx_actions.py, not in the test_serve_actions.py or test_serve_security.py files the spec names. | tests/tools/bim/tx/test_maintain.py | Phase 2 task 2 | BLAKE |
| R4 | [1/3] | 🟠 | Prior R9 remains open for symlinks. The walk now reports unreadable directories, but `is_file()` and `read_text()` can follow a Markdown symlink outside the work tree. The resolved-path exclusion also hides outside aliases of Tiromex concepts. Check containment before reading, use worktree paths for exclusions, and test both cases. | src/tools/bim/commands/tx/shared/prune.py:149 | 15 | BOB |
| R5 | [1/3] | 🟠 | Prior R12 remains open. `_step` still commits lifecycle and assent transitions without checking whether the concept was already dirty when the graph loaded. Check `dirty_paths` before planning the write and verify that staged and unstaged edits stay out of maintenance commits. | src/tools/bim/commands/tx/shared/sweep.py:94 | 15 | BOB |
| R6 | [1/3] | 🟠 | Prior R14 is only partly fixed. Launchd still records the replacement hash before writing the plist. Cron replacement now has the reverse failure window: if the new crontab lands and the manifest write fails, uninstall refuses the live job and retrying with different options also fails. Record both owned hashes before publication, then retire the previous hash after success. Test failures on both sides of publication. | src/tools/bim/commands/tx/shared/schedule/installer.py:283 | 15 | BOB |
| R7 | [1/3] | 🟠 | Prior R16 is fixed for a single missing marker. `_split_block` still accepts duplicate marker pairs and leaves a second job running after uninstall reports success. Its new exception also escapes `schedule status` for unmatched markers. Require exactly one ordered pair and return a failed result from all three commands for malformed markers. | src/tools/bim/commands/tx/shared/schedule/installer.py:256 | 15 | BOB |
| R8 | [1/3] | 🟡 | R16 is only partly fixed. `_split_block` rejects a lone or reversed marker, but a crontab with two complete begin/end pairs (for example a hand-pasted copy) passes. Install and uninstall act on the first pair, and the second keeps running. Fix: reject a marker count other than one begin and one end. | src/tools/bim/commands/tx/shared/schedule/installer.py:264 | 10 | ALICE |
| R9 | [1/3] | 🟡 | Missing tests for the rework: (a) R5 asked for a command-level test, and none exists for `CommandTxScheduleInstall.execute` returning a failed result on `ValueError` (`%` in the log path) or `OSError`; `rg` finds no `ValueError`, `OSError` or `%` in `tests/tools/bim/tx/test_schedule_command.py`. (b) The `launchctl bootout` failure on install (installer.py:188-191) has no test; only the uninstall branch does. (c) The new `except (ApplyError, GitCommitError)` branches in `_sync_mocs` (sweep.py:151-157) and `_prune` (sweep.py:170-176) have no test; only `_step` is exercised (`tests/tools/bim/tx/test_maintain.py:867`). | tests/tools/bim/tx/test_schedule_command.py:1 | 16 | ALICE |
| R10 | [1/3] | 🟡 | R9 is only partly fixed. Walk errors and `.git` pruning are done, but there is still no symlink containment check. `os.walk` lists a Markdown symlink pointing outside `top`, and `file.is_file()` and `read_text` follow it. The design says the scan is bounded by the repository. `file.resolve() in skipped` still uses resolved paths, so an outside alias of a concept is skipped. Fix: skip or fail closed on symlinks whose resolved path is outside `top`, and add a test. | src/tools/bim/commands/tx/shared/prune.py:152 | 6 | ALICE |
| R11 | [1/3] | 🟡 | Pruning makes one commit per candidate, in a loop. The spec says "one grouped scoped prune commit". The implementation groups the note, its doubters and its indexes into one commit per candidate. Several candidates give several commits. The reading is ambiguous but arguably does not match. | src/tools/bim/commands/tx/shared/sweep.py:169 | Phase 1 prune | BLAKE |
| R12 | [1/3] | 🟡 | The new post-prune assent pass makes dry-run output incomplete. A real run can accept a concept after pruning its only objector, but dry run repeats assent on the unchanged graph and omits that transition. Use read-only prune planning to preview applicable deletions and test both outcomes against the same fixture. | src/tools/bim/commands/tx/shared/sweep.py:224 | 15 | BOB |
| R13 | [1/3] | 🟡 | Prior R5 now maps install errors to a failed result. The supplied tests still exercise `%` at the renderer and filesystem failures at the installer only. Add command-level checks for invalid cron values and an unavailable scheduler. | src/tools/bim/commands/tx/schedule.py:61 | 16 | BOB |
| R14 | [1/3] | 🟡 | The maintain metadata test still passes against the base because `attr` accepts both dataclasses and dictionaries and the assertion checks only paths. Assert the exact JSON-ready records for diagnostics, transitions, and prune candidates to pin the serialization fix. | tests/tools/bim/tx/test_maintain_command.py:166 | 16 | BOB, mech-check |
| R15 | [1/3] | 🟡 | The prune recheck materializes the full sorted candidate list twice to test one target. Share a per-note eligibility predicate between `find_candidates` and `prune`, and use it for the target before and after the backlink scan. | src/tools/bim/commands/tx/shared/prune.py:268 | 15 | BOB |
| R16 | [1/3] | 🟡 | `ServeParams.bim_settings` uses `Any` even though the CLI supplies a `BimSettings` instance and `create_app` expects that type. Declare it as `BimSettings \| None` so invalid callers fail at parameter validation. | src/tools/bim/params/serve.py:30 | 17 | BOB |
| R17 | [1/3] | 🟡 | The Linux cron renderer now logs both commands, but the user guide still says the log contains only maintain output. Update the log table and the design's cron example to match the shipped behavior. | docs/source/tools/bim.rst:1875 | 14 | BOB |
| R18 | [1/3] | ⚪ | `run_maintain` now always rebuilds `TxGraph` (a full vault read) and runs a third assent convergence, even when pruning is off or `result.pruned` is empty. Guard both with `if result.pruned:` for a no-op run that does no extra reads. | src/tools/bim/commands/tx/shared/sweep.py:225 | 8 | ALICE |
| R19 | [1/3] | ⚪ | The backlink protection only recognises wikilinks (`[[...]]`) and bare 14-digit ids. A Markdown-style link such as `[t](path/slug.md)` to a candidate whose filename has no 14-digit id is not detected as an external backlink. Unreadable files and walk errors do fail closed. | src/tools/bim/commands/tx/shared/prune.py:46 | Phase 1 prune | BLAKE |
| R20 | [1/3] | ⚪ | Cron rendering rejects `%` in the binary, PATH and log values but not a newline. A PATH or binary value containing a newline could add extra crontab lines even though it is shell-quoted. The value comes from the local environment, not from HTTP. | src/tools/bim/commands/tx/shared/schedule/cron.py:38 | Phase 1 schedule | BLAKE |
| R21 | [1/3] | ⚪ | Beyond the spec's five-step order, `run_maintain` adds a second assent convergence pass after prune. It is needed for a second-run no-op, because pruning strips doubt targets, but the spec does not mention it. | src/tools/bim/commands/tx/shared/sweep.py:226 | Phase 0 maintain | BLAKE |
| R22 | [1/3] | ⚪ | MOC drift is computed as a set comparison. A members block with the right members in unsorted order is not rewritten, although the spec says to rewrite only sorted blocks. | src/tools/bim/commands/tx/shared/moc_sync.py:48 | Phase 0 maintain | BLAKE |
| R23 | [1/3] | ⚪ | Four replay cases pass on the base by design. Titled MOC members, pruning with a readable tree, pruning with a valid index block, and the journal's MOC path are compatibility controls. Their coverage belongs alongside the cases that fail on the base. | N/A | general | BOB, mech-check |

Consolidator notes: row R2 merged citations matching only after suffix stripping (`installer.py:185 ~ installer.py:176`). Blake's two `installer.py:318` findings folded onto R1 (first-seen wording is Alice's); the second one (swallowed crontab read error) is preserved verbatim in R1's text so it is not lost.

Mechanical absorption: the tautological-shape block produced no `[MECH]` lines (179 test functions checked, none unfailable). The fail-first replay produced four `[MECH]` lines covering five touched tests; `test_maintain_command_metadata_carries_the_sweep_values` joined R14, and the other four tests (titled MOC members, readable work tree, well-formed index block, journal MOC path) joined R23, which names all four cases.

No verification-check queue file was written for this cycle: Bob's VERIFY bucket is empty and Eve did not run. Cycle 1 wrote no queue file either, so there is nothing to carry forward.

## Alice

Consensus lens, implementation-aware, incremental. Full output: `docs/dev/tmp/alice-output-00154c2.txt`. She read the scoped diff and the changed sources and ran 8 changed test files (305 passed, 0 failed). Of the 37 cycle-1 rows she reports R1, R2, R3, R4, R5 (install only), R6, R7, R8, R10, R11, R13 and R15 resolved; R9, R14 and R16 partly resolved; R12 resolved via the dirty-path check inside `apply_and_commit` (`staging.py:196`) plus `_step`'s new `ConcurrentChangeError` catch. Two 🟠 (status-guard regression, launchd hash ordering), three 🟡 and one ⚪, as rendered above.

R1: fail
R2: pass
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

## Blake

Blind lens, PRD-only prompt; he located the implementation himself and did not rerun the full suite (he read the staged `## Test gate` block). Full output: `docs/dev/tmp/blake-output-00154c2.txt`. He verified the maintain step order and convergence, the rule predicates and single-line front-matter edits, the no-op and dry-run write rules, prune protections and the just-before-delete recheck, the schedule label/marker/PATH/log contract and hash ownership refusals, the backend refusal, action registration with token and path confinement, the TUI render-only screen, and the CHANGELOG/manifest/SKILL updates. One 🟠 (Phase 2 acceptance command selects zero tests), three 🟡 and four ⚪.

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
B16: fail
B17: pass
B18: pass
B19: pass

## Bob

Doubt lens + de-slop (codex, static-only sandbox, inlined prompt, cycle-1 thread resumed). Full output: `docs/dev/tmp/bob-output-00154c2.txt`. FIX bucket: five 🟠 (prior R9 symlink containment, prior R12 dirty check, prior R14 launchd/cron hash ordering, prior R15 reinstall unload order, prior R16 duplicate marker pairs) and six 🟡. VERIFY bucket: `(none)`. KNOWN bucket: one ⚪ (four replay cases pass on base by design).

R1: fail
R2: fail
R3: pass
R4: fail
R6: pass
R7: fail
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

Not run. `gemini-run.sh` resolved backend=copilot model=gemini-3.8-flash and the backend rejected that model ("Model \"gemini-3.8-flash\" is not available"), exit 1 on the first dispatch and on the single retry — the same deterministic rejection as cycle 1. Exit 1 is a runtime failure, not exit 4, so Carl is not latched for the batch. The UI/design lens is missing from this cycle; no frontend-specific finding was raised by the other lenses.

Verdict: 23 findings
Tests: 13460 passed, 0 failed, 18 skipped (reused from last-verification.json at 6d08492)
