---
prd: docs/dev/project-management/prds/wip/00154-bim-tiromex-maintenance-v1.md
review: 4
date: 2026-12-25
head_sha: ca731470b9ce5d5537f9cf145a7bea3e4d3f4020
codex_thread_id: 01a29515-b9a9-7cc0-b006-92e0de8aad13
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: ac88d58d
  carl: 1858ad4e
---

# Review: 00154-bim-tiromex-maintenance-v1

Diff range: `03e90e552117705025bd25f02ceb4abc4137ac46..ca731470b9ce5d5537f9cf145a7bea3e4d3f4020`

codex_rung_guard: not fired

## Review Summary

Reviewed: 17 tasks (incremental review of the cycle-3 rework, tasks 14-17)
PRDs checked: 00154-bim-tiromex-maintenance-v1
Counts: 0 critical, 11 high, 22 medium, 8 low

### Agent Status

- Alice: ✅ Available (Claude subagent, consensus lens, engine `legacy`, incremental)
- Blake: ✅ Available (Claude subagent, blind lens, PRD-only)
- Bob: ✅ Available (codex, doubt lens + de-slop, inlined prompt, resumed thread)
- Carl: ⚠️ Unavailable: exit 1, gemini-run backend=copilot model=gemini-3.8-flash, `Model "gemini-3.8-flash" is not available`. Runtime failure, not latched, not retried.
- Eve: ⏸️ Disabled: resolved doubt reviewer is `codex` and no task was codex-implemented.

Pack: ok. Consolidation: `consolidate_findings.py`, then merged by hand: six duplicate rows that cite the same defect at another file or line (schedule add_note, landed prune, changelog command, two hedge-test groups), and `mech-check` replay rows added. No earlier queued check to carry forward. No VERIFY items.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟠 | Cycle-3 R12 is still open at the user boundary. `_reload_old_job` records the failed `launchctl bootstrap` with `exc.add_note`, but `CommandTxScheduleInstall.execute` returns `error=str(exc)`, which drops notes. Probe: a failed plist write plus a failed reload gives `error='write failed: plist'` with the old job left unloaded. The CHANGELOG claim that install reports both failures is false. The new tests hide this by joining `__notes__` themselves. Fix: put the notes into the command error and add a command-level test | src/tools/bim/commands/tx/schedule.py:81 | 14 | ALICE, BOB |
| R2 | [2/3] | 🟠 | `_complete` raises `ConcurrentChangeError` after the commit has landed and `_finish` has removed its manifest. The caller receives no returned SHA and can report the committed deletion as skipped, omitting it from maintenance commits and the journal. Return the landed SHA with a separate warning for preserved bytes and test the complete maintenance result. | src/tools/bim/commands/tx/shared/staging.py:335 | 14 | ALICE, BOB |
| R3 | [2/3] | 🟡 | test_refuses_while_the_uncommitted_graph_note_still_relates_to_the_candidate_in_head hedges with `or`: either outcome satisfies it. Assert `_lists(committed.external_inbound(U), K)` alone | tests/tools/bim/tx/test_prune_git_scope.py:591 | 15 | ALICE, BOB |
| R4 | [2/3] | 🟡 | The CHANGELOG entry names the wrong command. It says `bim tx ingest` records the recovery file of a deleted note, but only the prune step of `bim tx maintain` deletes notes | CHANGELOG.md:68 | 14 | ALICE, BOB |
| R5 | [2/3] | 🟡 | The hedge shape fixed for cycle-3 R2 and R3 is back in new tests. `test_unborn_head_gets_no_unreadable_git_refusal` asserts `(sha is None) != (skipped is None)` and then accepts either branch. The test at line 531 also accepts both a prune and a refusal. `test_landed_commit_reported_as_failed_leaves_no_recovery_file` accepts a raise or a return (tests/tools/bim/tx/test_staging_recovery_path.py:536), although the code always returns the landed sha. State each expected outcome | tests/tools/bim/tx/test_prune_git_scope.py:345 | 15 | ALICE, BOB, mech-check |
| R6 | [1/3] | 🟠 | Prune deletes a note that has a backlink from outside tiromex when the linking file sits in a symlinked directory inside the vault: `os.walk` does not follow directory symlinks and does not mark them unreadable (symlinked files are handled, directories are silently skipped). Reproduced with pruning on: `vault/linked -> ../outside` holding `[[notes/tiromex/<id>]]`, and the note was pruned. This breaks "a note with any inbound link outside tiromex cannot be a candidate". | src/tools/bim/commands/tx/shared/prune.py:206 | general | BLAKE |
| R7 | [1/3] | 🟠 | One concept note with a non-list `doubts` (e.g. `doubts: 1` or `true`) crashes `bim tx maintain` with a raw `TypeError` traceback whenever a tentative note exists. Lifecycle commits already made stay, no journal or `last_maintain` is written, and every later run, scheduled ones included, crashes the same way. Lint flags `doubts-shape` but the graph iterates the value anyway. The same unguarded iteration is in `_prior_doubts` (sweep.py:144), `_referrers` (prune.py:345) and `_relation_keys` (prune.py:113). Reproduced. | src/tools/bim/commands/tx/shared/graph.py:87 | general | BLAKE |
| R8 | [1/3] | 🟠 | The WebUI discards every tx command result: `doExec` ignores the envelope returned by `execAction` and shows only "<label>: done" for 3 seconds. The `tx_status` dashboard, `tx_maintain` transitions, candidates, prunes and lint warnings, ingest output, and the "nothing done, lock held" warning are never shown, and a lock-busy run reads as done. The spec requires equivalent outcomes surfaced through each interface. | src/tools/bim/commands/serve/frontend/src/lib/components/ActionBar.svelte:37 | general | BLAKE |
| R9 | [1/3] | 🟠 | `_changed_graph_referrers` reads every Markdown path with `read_bytes()`, including symlinks that the existing reference walk refuses. This reintroduces reads outside the permitted vault boundary. Apply the same symlink and containment checks before reading and add an in-folder symlink regression. | src/tools/bim/commands/tx/shared/prune.py:301 | 15 | BOB |
| R10 | [1/3] | 🟠 | Prior R8 remains partly open. `_outside_references` finishes the outside working-copy scan before `_changed_graph_referrers` traverses and reads the entire tiromex folder. An outside backlink added during that traversal escapes detection. Validate the reference snapshot across both scans and test an outside edit during the final folder traversal. | src/tools/bim/commands/tx/shared/prune.py:289 | 15 | BOB |
| R11 | [1/3] | 🟠 | `_changed_graph_referrers` checks changed concepts using `_reference_keys`, which misses a newly added `doubts[].target.to` naming a nonnumeric path such as `notes/tiromex/alpha.md`. The stale graph then omits the required doubt cleanup. Parse changed graph notes and check their structured targets before allowing deletion. | src/tools/bim/commands/tx/shared/prune.py:306 | 15 | BOB |
| R12 | [1/3] | 🟠 | `_prior_doubts` determines historical membership using the current file's resolved path. Replacing the sole committed disagreeing concept with a symlink outside the folder excludes its historical objection and permits permanent assent. Determine membership from the Git-relative pathname independently of the working copy. Test a tracked file-type change. | src/tools/bim/commands/tx/shared/sweep.py:131 | 16 | BOB |
| R13 | [1/3] | 🟠 | `_own_recovery` accepts any sibling with a `.recover` suffix. A damaged manifest can associate one transaction's recovery file with another target whose original bytes match, causing recovery to consume the wrong file. Validate the generated target-specific filename, reject duplicate recovery paths and accept recovery fields only on delete entries. | src/tools/bim/commands/tx/shared/staging.py:442 | 14 | BOB |
| R14 | [1/3] | 🟠 | A recovery bootstrap that raises `OSError` replaces the original publication exception and any recorded manifest-restoration failure. Catch failures to start `launchctl` alongside nonzero exits and preserve all failure details. | src/tools/bim/commands/tx/shared/schedule/installer.py:202 | 14 | BOB |
| R15 | [1/3] | 🟡 | After a failed commit, a moved-aside file that another writer changed is not put back. `_restore_moved` returns early and leaves the target absent. Probe: `git status` shows ` D <note>.md` plus an untracked `.recover` file, so the note vanishes from the vault and the writer's edit sits in a hidden file. `_delete_checked` links changed bytes back to the target in the same situation. Fix: link the changed bytes to the absent target here too | src/tools/bim/commands/tx/shared/staging.py:184 | 14 | ALICE |
| R16 | [1/3] | 🟡 | One unreadable note version silently blocks every assent. `_prior_doubts` returns None when any dirty folder note has an unparseable HEAD or index version, or when git fails, and `open_disagreements` then returns True for all concepts. Probe: editing a committed `readme.md` without front matter in the tiromex folder turns a planned `accepted` into no transition, with `warnings=[]`. Fix: add a warning that names the file or git read that blocked assent | src/tools/bim/commands/tx/shared/sweep.py:143 | 16 | ALICE |
| R17 | [1/3] | 🟡 | `_unchanged` runs one `git status` per in-folder concept or index blob, once for HEAD and once for the index. This rework added those calls. Probe: one `build_reference_index(committed=True)` over 200 concepts made 400 `status` and 400 `show` calls and took 8.2 s. The sweep runs this scan once, and each pruned candidate runs it twice more. Fix: call `dirty_paths` once per scan for all in-folder files and test membership in the result | src/tools/bim/commands/tx/shared/prune.py:259 | 15 | ALICE |
| R18 | [1/3] | 🟡 | `prune._git` runs git with the inherited environment and no timeout, while `bim.shared.git_commit._run` strips `GIT_DIR`, `GIT_WORK_TREE` and `GIT_INDEX_FILE`. With `GIT_DIR` set (hooks, bare-repo shells), the HEAD/index backlink scan reads another repository and a note linked only from HEAD is pruned. Reproduced: same vault, kept without `GIT_DIR`, deleted with it. `_prior_doubts` uses the same helper for the committed disagreement blockers, and its `git status` also lacks `GIT_OPTIONAL_LOCKS=0`, so a dry run can rewrite the index. | src/tools/bim/commands/tx/shared/prune.py:152 | general | BLAKE |
| R19 | [1/3] | 🟡 | A schedule install refuses `--config` and `--config-dir` as not reproducible by the job, but silently accepts `BUVIS_CONFIG_DIR`, `BUVIS_BIM_*` and `XDG_STATE_HOME` from the install shell, and only `PATH` is captured. The job can then ingest and maintain a different vault from the one checked at install. A differing `XDG_STATE_HOME` also gives the job a different lock file, so it can run concurrently with a manual run on the same vault. | src/tools/bim/tx_cli.py:236 | general | BLAKE |
| R20 | [1/3] | 🟡 | Every maintain run, with pruning off and with zero candidates, spawns one `git show` per Markdown file in HEAD and again in the index (`build_reference_index(committed=True)` runs before candidates are known). Each pruned candidate repeats this up to twice more. On a vault with thousands of notes this is tens of thousands of subprocesses per run. | src/tools/bim/commands/tx/shared/sweep.py:205 | general | BLAKE |
| R21 | [1/3] | 🟡 | `_prior_doubts` collects disagreements from every historical note kind. A dirty plain note containing disagreement metadata can block assent even though `open_disagreements` considers only concepts in the current graph. Check each historical note's kind before adding its doubts. | src/tools/bim/commands/tx/shared/sweep.py:141 | 16 | BOB |
| R22 | [1/3] | 🟡 | `_prior_doubts` decodes Git pathnames with `errors="replace"`, changing non-UTF-8 filenames before `git show`. This can block unrelated assent decisions because the requested blob appears unreadable. Use `surrogateescape` consistently with the prune scanner and add a tracked dirty filename case. | src/tools/bim/commands/tx/shared/sweep.py:129 | 16 | BOB |
| R23 | [1/3] | 🟡 | A failed historical disagreement probe sets `doubts_unknown` and suppresses every assent transition without a warning. Report the failed verification once per run so users can distinguish withheld assent from a genuine absence of eligible transitions. | src/tools/bim/commands/tx/shared/sweep.py:158 | 16 | BOB |
| R24 | [1/3] | 🟡 | `_relation_keys` treats every wikilink in a dirty historical concept as a relation, including prose and `parent`. An unrelated body edit can therefore change prune eligibility. Use parsed relations and structured doubt targets for concepts, with separate member-block handling for indexes. | src/tools/bim/commands/tx/shared/prune.py:110 | 15 | BOB |
| R25 | [1/3] | 🟡 | Prior R24 remains partly open. The untracked supporter fixtures supply at most one non-own source, so assent cannot qualify even if the dirty filter is removed. Add a tentative target with one committed and one untracked distinct supporter, then assert acceptance only after committing the second supporter. | tests/tools/bim/tx/test_sweep_dirty_evidence.py:643 | 16 | BOB |
| R26 | [1/3] | 🟡 | `assert crash_on not in seen["files"]` compares a basename with repository-relative dictionary keys. It succeeds even when the target remains present. Compare `(paths.folder / crash_on).relative_to(top).as_posix()` against the snapshot instead. | tests/tools/bim/tx/test_staging_recovery_path.py:339 | 14 | BOB |
| R27 | [1/3] | 🟡 | The status-failure regression discards the injected call list and starts with an existing disagreement. It can pass without exercising the failed status probe. Assert that the probe fired and use an otherwise eligible target to isolate the conservative fallback. | tests/tools/bim/tx/test_sweep_dirty_evidence.py:592 | 16 | BOB |
| R28 | [1/3] | 🟡 | `_first_git_arg` searches arbitrary positional and keyword containers although `git_read` has the known signature `(top, *args)`. Give the test wrapper that signature and inspect `args[0]` directly. | tests/tools/bim/tx/test_sweep_dirty_evidence.py:502 | 16 | BOB |
| R29 | [1/3] | 🟡 | The outside-history baseline test repeats the vault-relative case already covered by `LINK_FORMS` and the sibling-folder case covered by `OUTSIDE_DEPTHS`. Consolidate the overlapping parameter sets while retaining each distinct location, link form and Git placement. | tests/tools/bim/tx/test_prune_git_scope.py:458 | 15 | BOB |
| R30 | [1/3] | 🟡 | 1 touched test(s) pass against the pre-change code: test_proceeds_when_head_is_unborn | tests/tools/bim/tx/test_prune_failclosed.py | general | mech-check |
| R31 | [1/3] | 🟡 | 1 touched test(s) pass against the pre-change code: test_successful_recovery_bootstrap_re_raises_only_the_original_write_error | tests/tools/bim/tx/test_schedule_launchd_recovery.py | general | mech-check |
| R32 | [1/3] | 🟡 | 2 touched test(s) pass against the pre-change code: test_failed_replacement_keeps_old_job_loaded_with_old_files | tests/tools/bim/tx/test_schedule_launchd_safety.py | general | mech-check |
| R33 | [1/3] | 🟡 | 27 touched test(s) pass against the pre-change code: test_fleeting_is_promoted_on_a_link_from_a_committed_clean_plain_or_index_note, test_tentative_is_accepted_beside_an_unrelated_tracked_note_with_a_dirty_body, test_tentative_is_accepted_once_the_disagreeing_concepts_deletion_is_committed, test_dry_run_plans_acceptance_only_once_the_disagreeing_concepts_deletion_is_committed +21 more | tests/tools/bim/tx/test_sweep_dirty_evidence.py | general | mech-check |
| R34 | [1/3] | ⚪ | A wikilink in the prose of another concept note (or in index prose outside the members block) neither protects a candidate nor gets rewritten: those files are excluded from the reference index and `graph.inbound` reads only relation keys, so pruning leaves a dangling link. Reproduced. This is within tiromex, so the outside-backlink rule does not cover it. | src/tools/bim/commands/tx/shared/prune.py:193 | general | BLAKE |
| R35 | [1/3] | ⚪ | A `link-shape` lint message contains `[[target | title]]` and is copied into the maintain journal. Run notes are scanned for wikilinks, so the journal later counts as an outside backlink and protects that target from pruning for good (from code reading, not run). | src/tools/bim/commands/tx/shared/sweep.py:234 | general | BLAKE |
| R36 | [1/3] | ⚪ | The TUI starts `ingest` or `maintain` (which can prune) on a single Enter with no confirmation, unlike the WebUI. It also never renders `result.info`, so the `source-not-on-host` notices of `validate` are lost. | src/tools/bim/tui/tx.py:52 | general | BLAKE |
| R37 | [1/3] | ⚪ | The Tiromex TUI screen is reachable only through `bim query --tui` with at least one row and a non-kanban output. On a fresh vault `bim query -Q tx --tui` prints "No results" and returns, so the screen cannot be opened that way. | src/tools/bim/note_read_cli.py:211 | general | BLAKE |
| R38 | [1/3] | ⚪ | The bundled WebUI actions declare no `args`, so dry run cannot be selected from the WebUI although the API accepts `dry_run`. | src/tools/bim/commands/query/tx.yaml:38 | general | BLAKE |
| R39 | [1/3] | ⚪ | The manifest command list omits `tx_ingest`, one of the four required operations, although the task says to update the manifest. | src/tools/bim/manifest.toml:27 | general | BLAKE |
| R40 | [1/3] | ⚪ | The supplied replay records 61 of 156 touched cases passing against the base. Several preserve existing behavior for clean evidence, successful rollback and unaffected references. Retain those compatibility controls alongside the 95 failing regressions. The specific weak assertions are listed under FIX. | N/A | general | BOB |
| R41 | [1/3] | ⚪ | `_settle_moved` retains a final read-to-unlink interval for writes through an open descriptor. Worktree plan step 18a already assigns this residual limitation to the follow-up staging PRD. | src/tools/bim/commands/tx/shared/staging.py:198 | 14 | BOB |

### Auto-dismissed (ledger)

- [BLAKE] ⚪ The docs say the Linux log holds the output of `bim tx maintain`, but the cron entry redirects both `ingest` and `maintain` into it. | File: docs/source/tools/bim.rst:1869 — single-voice

## Alice

- Findings in the table above. Cycle-3 R1 to R10 verified resolved; R11 keeps the late write with two follow-on defects; R12 resolved in the installer only. 202 tests passed across seven files; 7 probes on scratch vaults.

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

## Blake

- Findings in the table above. Blind lens, reproductions on scratch vaults where the row says so.

B1: fail
B2: pass
B3: fail
B4: pass
B5: fail
B6: pass
B7: pass
B8: pass
B9: pass
B10: pass
B11: pass
B12: fail
B13: pass
B14: fail
B15: fail
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

- Findings in the table above (static analysis of inlined text). No VERIFY items.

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

Verdict: 41 findings
Tests: 13760 passed, 0 failed, 18 skipped (suite run this cycle)
