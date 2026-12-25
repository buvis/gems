# Decision Audit Log: 00154-bim-tiromex-maintenance-v1

PRD: `00154-bim-tiromex-maintenance-v1.md`
Started: 2026-12-25T21:54:22Z
Completed: 2026-12-25T21:54:22Z
Autonomous: 39  |  Deferred: 45  |  Doubts: 0

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: A concurrent edit can be permanently lost between `_begin` and `target.unlink()`. An edit made while an earlier referrer is rewritten disappears before the post-write comparison, which accepts the absent file. Verify the original bytes at deletion time using a recoverable file move and add a regression test that edits the target during the preceding write.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: The final prune recheck refreshes the internal graph but never refreshes outside backlinks. A private note created after `external_inbound` returns, during the second graph build or candidate calculation, cannot stop deletion. Check backlink scan freshness immediately before applying the deletion and test a late outside link.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: An uncommitted edit removing an outside backlink permits pruning even though the committed outside note still links to the candidate. The scoped prune commit then leaves a dangling link in HEAD. Protect references in the committed and staged versions of changed outside Markdown files as well as their working copies.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: The wikilink regex consumes nested opening brackets. In a `tx-run` note, `[[unfinished` followed by a valid `[[20260411145301]]` produces one incorrect target, and the bare-ID exemption removes the fallback protection. Exclude opening brackets and line breaks from the capture and test this case.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Maintenance can permanently promote or accept a clean concept using uncommitted evidence from another concept. `_converge` checks only the proposed transition targets. A dirty supporter can supply the second source and later lose that edit. Exclude uncommitted supporting evidence from durable transitions and test staged and unstaged supporters.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: `_install_launchd` can unload an unowned service when the expected plist is absent but the label is already loaded. Conversely, `_uninstall_launchd` reports success and removes the manifest when the plist is missing without checking whether the job remains loaded. Check the loaded label and ownership before either operation changes state. Cover both missing-plist cases.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: A failed launchd replacement can report the wrong active schedule. The replacement plist lands before `bootout`, so a failed unload leaves the old job running while status reports the new time, matching hash and loaded state. Preserve the old artifact until successful unload or explicitly report the pending replacement.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Cron install and uninstall replace the entire crontab from an earlier read. The new schedule lock excludes other BIM writers but cannot protect an unrelated crontab edit made during manifest publication. Re-read the crontab immediately before replacement and refuse if it changed. Test preservation of a concurrently added user entry.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Both cron markers can acquire trailing spaces and disappear from `_split_block` detection while the scheduled command remains active. Reinstallation appends a duplicate job, and uninstall can discard ownership without removing the original. Detect altered managed-marker lines and refuse ambiguous blocks.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Schedule installation validates the backend from the selected CLI configuration, but the scheduled commands retain only the binary and PATH. Installing with `--config alt.yaml` can therefore schedule maintenance against a different vault and pruning policy. Preserve the selected configuration in both scheduled invocations or reject an installation that cannot reproduce it.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: `_git` and `_committed_texts` fail open and swallow errors. A non-zero git exit or an `OSError` returns `None`, and `(names or b"")` then reads it as "no committed files". A failed `ls-tree`, `ls-files` or `git show` silently removes the HEAD and index protection that R3 added. A filename that is not valid UTF-8 makes `names.decode()` raise `UnicodeDecodeError` out of `prune`. Fix: on a git failure other than an unborn HEAD, return a sentinel so the candidate is protected. Decode with `errors="surrogateescape"`.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: The R5 dirty-evidence fix covers only `supports`. `TxGraph.inbound` (and `plan_lifecycle`, rules.py:30) still counts relation links from uncommitted notes. A dirty note that adds a link to a clean fleeting concept with its own source promotes it to literature durably. Exclude `self.dirty` sources in `inbound`, or document why lifecycle is exempt, and add a test with a dirty linker.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Prior R1 remains open. A writer can replace the target between `_read(target)` and `unlink()`, losing the new bytes permanently. Move the target atomically to a transaction-specific recovery path, verify the moved bytes, and preserve concurrent replacements during rollback. Test an edit at the deletion boundary.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Prior R2 remains partly open. The final `_outside_references` call scans working copies before rebuilding the graph and reading every Git blob. An unstaged backlink added during those operations escapes detection. Perform the final working-copy check after the expensive Git reads and test a link added during the final blob scan.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: The second outside scan reopens the internal reference race. A relation added during that scan appears in the graph built inside `_outside_references`, but `_plan` receives the earlier graph. Revalidate internal eligibility and referrers against the refreshed graph before applying the deletion.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: `_outside_references` excludes historical blobs according to the working copy's note kind. A committed plain note containing a backlink can become an uncommitted concept at the same path and escape both scans. Classify each historical version independently or conservatively retain references from changed note kinds.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Candidate reporting still uses the working-copy-only reference index. A candidate protected exclusively by HEAD or the index appears in the maintenance report and dry run, although execution refuses it. Include committed and staged references in the detection index and test both reporting modes.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Prior R4 remains open for unfinished aliases. The alias expression `[^\]]*` consumes the nested opening brackets in `[[other|unfinished` followed by a valid wikilink. A run journal then loses the valid reference. Exclude opening brackets and line breaks from aliases and add a run-journal regression.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: An uncommitted removal of a disagreement can still grant permanent assent. The dirty-path filter applies only to `supporters()`, while `open_disagreements()` reads the edited graph. Preserve disagreement blockers from committed and staged versions of dirty concepts and test removal of the sole objection.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Prior R6 remains open when an unowned plist matches the requested render and its label is loaded. `previous` becomes `None`, bypassing `_owned`, and the installer unloads the service. Require verified ownership before unloading any loaded label. Test an identical unowned plist with a loaded service.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Fixing prior R7 introduced an availability regression. Successful `bootout` now precedes directory creation, manifest publication and plist writing. A subsequent filesystem failure leaves the previously working schedule unloaded. Prepare writes before unloading and restore the old job on publication failure. Assert the loaded state in the replacement failure test.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: The new cron concurrency refusal can leave ownership metadata for a replacement that never happened. When `previous` exists, `_install_cron` retains the pending manifest after detecting a concurrent edit. Restore the exact previous manifest on refusal and test replacement of an existing owned job during an unrelated edit.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Prior R9 remains open for edits beyond surrounding whitespace. Adding a suffix to both managed marker lines makes `markers` empty while the job remains active. Reject malformed lines using the reserved marker prefix before treating the block as absent. Test two altered markers together.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Cycle-2 HIGH findings R1-R13 (several 'prior remains open', recurring): residual races and fail-open paths in prune, graph, staging, installer

**Choice**: auto-fix via 4 D-tasks (10-13) at sonnet; no escalation (spec was precise, fixes were incomplete not misread)

**Rationale**: recurring-issue check: each prior fix was partial; proceed. State rework_cap=3 (contract card said 2; state is authoritative), cycle 2<3 so rework allowed

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Recurring HIGH classes at cycle 3: dirty-evidence filter (3rd, R4/R9/R1), staging move-aside (3rd, R10/R11), outside-backlink race (3rd, R8), git-probe fail-open (2nd, R5), launchd rollback (2nd, R12), historical scanner scope (R6/R7)

**Choice**: Protocol B proceed on user decision: cap raised 3 to 4 and rework queued at opus with one coherent change per area

**Rationale**: Protocol B escalates a 3rd recurrence, so the user decided it: they chose 'raise and proceed' on the cap-pause report. Root cause is partial point fixes. Different approach: one dirty-path helper over all notes incl. deletions, fail-closed git probe, held recovery file recorded in the manifest, freshness check across the final graph calc. Tier raised to opus because the sonnet cycle-2 tasks produced partial fixes on concurrency obligations (implementation quality, not a spec misread).

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Cycle 3 single-voice Medium/Low rows R13-R23, R25-R34 (R24 excepted)

**Choice**: discard, appended to the ledger as single-voice

**Rationale**: Single-voice Medium/Low never becomes a task. R13, R14, R21, R22 are closed as a side effect of the R5/R6 tasks. R24 is the carried-forward failed -k untracked check from cycle 2, so it is kept as a fix task (additive tests) instead of letting the cycle converge over an unrun check. R35 belongs to the agent-plugins repo and is deferred.

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: R24 (carried-forward failed -k untracked check, single-voice medium)

**Choice**: defer, not fix: review-close refuses a single-voice medium as a task (single_voice_fix)

**Rationale**: Corrects the previous entry, which planned a fix task. R24 is recorded in deferred_decisions so it stays visible at batch end. The sweep rework task is asked to add the untracked-supporter test beside its own dirty-evidence tests.

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: The R9 fix does not cover a dirty concept that was deleted. `_prior_doubts` iterates `graph.dirty`, and dirty is derived only from concepts present in `graph.concepts`. A `git rm` or `rm` of the only disagreeing concept, not yet committed, drops its committed doubt from `open_disagreements`. The target then reaches assent durably. Also, `_prior_doubts` treats any failed `git show` or parse error as "no doubts", so it cannot tell an absent blob from a git failure (fail open, unlike prune's sentinel). Fix: take dirty paths from `git status` including deletions, read their HEAD and index versions, and fail closed (keep the block) when git errors rather than the blob being absent.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: `test_proceeds_when_head_is_unborn` cannot fail. The vault is `git init` with an untracked target, so `_plan` returns "uncommitted changes". The only assertion is `outcome.skipped is None or outcome.skipped.strip()`, which any outcome satisfies. Removing the new `rev-parse` unborn guard would give a skip text of "referenced by .git (unreadable)", and the test would still pass. The replay confirms it passes on the base. Assert the exact outcome, for example commit the vault with no HEAD-dependent state and assert `skipped is None` or the dirty reason. Also assert that the reason does not mention `.git (unreadable)`.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Two more hedged assertions. `(outcome.sha is None) != (outcome.skipped is None)` is true for every well-formed `PruneOutcome`, so the non-UTF-8 test pins only "does not raise". State the expected outcome instead. In the launchd failure test, `try: install(...) except OSError ... else: assert res.success is False` accepts both a raised error and a failed result. The code always raises, so pin that with `pytest.raises(OSError)`.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: The R2 fix covers only concept linkers. `TxGraph.inbound` skips `self.dirty`, but `sweep._converge` fills `dirty` from `graph.concepts` only (all_files is built from concepts). An uncommitted or untracked plain, index or run note in the tiromex folder that adds a relation link to a clean fleeting concept still counts as inbound evidence. The concept is then promoted to literature durably. This is the same hole as prior R2, and the new docstring ("any clean note") overstates the fix. No test uses a plain or index linker. Fix: compute dirty over `all_notes` (all_files from `graph.all_notes`), and add a dirty plain-linker case to the tests.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Prior R1 remains partly open. Any failure of `rev-parse --verify -q HEAD` is treated as an unborn HEAD. A failed probe silently removes committed backlink protection. Distinguish a confirmed unborn branch from other Git failures and protect candidates on the latter.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Prior R6 introduced a regression. Both historical reference scanners exclude every concept and index regardless of location. A committed concept outside tiromex whose working copy drops its backlink no longer protects the target. Exclude graph notes only inside the configured tiromex folder and test HEAD-only and index-only outside concepts.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Historical graph exclusions can leave committed relations dangling. If an uncommitted deletion removes a concept that links to the candidate, the current graph loses the relation and the historical scanner excludes the committed concept. Preserve actual relation blockers from changed or missing graph notes before pruning.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Prior R4's race returns during the new final graph rebuild. An unstaged outside backlink created during `TxGraph.build` or `find_candidates` after the final outside scan escapes detection. Validate reference-scan freshness across the final graph calculation and refuse deletion when the relevant snapshot changes.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Prior R2 remains open for non-concept linkers. `_converge` collects dirty paths from `graph.concepts`, while `inbound()` reads `all_notes`. An edited plain note or index can still supply the decisive lifecycle link. Collect dirty paths for every potential linker and test both kinds.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Prior R3's recovery path is absent from the transaction manifest. An interruption after `os.replace` can strand another writer's bytes in a randomly named `.recover` file while normal recovery restores the older planned bytes. Record the recovery path before moving the file and reconcile it during unwind and interrupted recovery.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: The move-aside deletion still loses edits made through an already-open file descriptor after `_read(recovery)` returns. Renaming preserves that descriptor's inode, which `recovery.unlink()` then removes. Retain the moved file through transaction completion and detect or preserve intervening writes. Test a writer holding the file open across the rename.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-25T21:54:22Z

**Decision**: Prior R11's rollback ignores the return code from the recovery `launchctl bootstrap`. A failed reload leaves the old job inactive while the caller receives only the original write error. Check the reload result, report both failures and test an unsuccessful recovery bootstrap.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [deferred] 2026-12-25T21:54:22Z

**Decision**: A first maintenance dry run creates the state directory and a persistent lock file through `acquire_lock`, against the zero-write dry-run contract.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-12-25T21:54:22Z

**Decision**: A late backlink causes `_recheck` to include private filenames in its skip message, which `_write_journal` then commits into a tiromex note.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-12-25T21:54:22Z

**Decision**: Prior R31 remains untested. The recorded `-k untracked` check exited 5 because it selected no tests. Add untracked supporters providing the decisive lifecycle and assent evidence, then assert that the clean targets remain unchanged.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-12-25T21:54:22Z

**Decision**: Dispatch `ebe7b93f` has two successful terminal records with different durations in both metrics files. Correct duplicate completion recording in the Autopilot producer, which belongs to the separate agent-plugins repository.

**Choice**: deferred

**Rationale**: deferred by review-close

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R1: Cycle-3 R12 is still open at the user boundary. `_reload_old_job` records the failed `launchctl bootstrap` with `exc.add_note`, but `CommandTxScheduleInstall.execute` returns `error=str(exc)`, which drops notes. Probe: a failed plist write plus a failed reload gives `error='write failed: plist'` with the old job left unloaded. The CHANGELOG claim that install reports both failures is false. The new tests hide this by joining `__notes__` themselves. Fix: put the notes into the command error and add a command-level test

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R2: `_complete` raises `ConcurrentChangeError` after the commit has landed and `_finish` has removed its manifest. The caller receives no returned SHA and can report the committed deletion as skipped, omitting it from maintenance commits and the journal. Return the landed SHA with a separate warning for preserved bytes and test the complete maintenance result.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R3: test_refuses_while_the_uncommitted_graph_note_still_relates_to_the_candidate_in_head hedges with `or`: either outcome satisfies it. Assert `_lists(committed.external_inbound(U), K)` alone

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R4: The CHANGELOG entry names the wrong command. It says `bim tx ingest` records the recovery file of a deleted note, but only the prune step of `bim tx maintain` deletes notes

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R5: The hedge shape fixed for cycle-3 R2 and R3 is back in new tests. `test_unborn_head_gets_no_unreadable_git_refusal` asserts `(sha is None) != (skipped is None)` and then accepts either branch. The test at line 531 also accepts both a prune and a refusal. `test_landed_commit_reported_as_failed_leaves_no_recovery_file` accepts a raise or a return (tests/tools/bim/tx/test_staging_recovery_path.py:536), although the code always returns the landed sha. State each expected outcome

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R6: Prune deletes a note that has a backlink from outside tiromex when the linking file sits in a symlinked directory inside the vault: `os.walk` does not follow directory symlinks and does not mark them unreadable (symlinked files are handled, directories are silently skipped). Reproduced with pruning on: `vault/linked -> ../outside` holding `[[notes/tiromex/<id>]]`, and the note was pruned. This breaks "a note with any inbound link outside tiromex cannot be a candidate".

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R7: One concept note with a non-list `doubts` (e.g. `doubts: 1` or `true`) crashes `bim tx maintain` with a raw `TypeError` traceback whenever a tentative note exists. Lifecycle commits already made stay, no journal or `last_maintain` is written, and every later run, scheduled ones included, crashes the same way. Lint flags `doubts-shape` but the graph iterates the value anyway. The same unguarded iteration is in `_prior_doubts` (sweep.py:144), `_referrers` (prune.py:345) and `_relation_keys` (prune.py:113). Reproduced.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R8: The WebUI discards every tx command result: `doExec` ignores the envelope returned by `execAction` and shows only "<label>: done" for 3 seconds. The `tx_status` dashboard, `tx_maintain` transitions, candidates, prunes and lint warnings, ingest output, and the "nothing done, lock held" warning are never shown, and a lock-busy run reads as done. The spec requires equivalent outcomes surfaced through each interface.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R9: `_changed_graph_referrers` reads every Markdown path with `read_bytes()`, including symlinks that the existing reference walk refuses. This reintroduces reads outside the permitted vault boundary. Apply the same symlink and containment checks before reading and add an in-folder symlink regression.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R10: Prior R8 remains partly open. `_outside_references` finishes the outside working-copy scan before `_changed_graph_referrers` traverses and reads the entire tiromex folder. An outside backlink added during that traversal escapes detection. Validate the reference snapshot across both scans and test an outside edit during the final folder traversal.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R11: `_changed_graph_referrers` checks changed concepts using `_reference_keys`, which misses a newly added `doubts[].target.to` naming a nonnumeric path such as `notes/tiromex/alpha.md`. The stale graph then omits the required doubt cleanup. Parse changed graph notes and check their structured targets before allowing deletion.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R12: `_prior_doubts` determines historical membership using the current file's resolved path. Replacing the sole committed disagreeing concept with a symlink outside the folder excludes its historical objection and permits permanent assent. Determine membership from the Git-relative pathname independently of the working copy. Test a tracked file-type change.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R13: `_own_recovery` accepts any sibling with a `.recover` suffix. A damaged manifest can associate one transaction's recovery file with another target whose original bytes match, causing recovery to consume the wrong file. Validate the generated target-specific filename, reject duplicate recovery paths and accept recovery fields only on delete entries.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R14: A recovery bootstrap that raises `OSError` replaces the original publication exception and any recorded manifest-restoration failure. Catch failures to start `launchctl` alongside nonzero exits and preserve all failure details.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R15: After a failed commit, a moved-aside file that another writer changed is not put back. `_restore_moved` returns early and leaves the target absent. Probe: `git status` shows ` D <note>.md` plus an untracked `.recover` file, so the note vanishes from the vault and the writer's edit sits in a hidden file. `_delete_checked` links changed bytes back to the target in the same situation. Fix: link the changed bytes to the absent target here too

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R16: One unreadable note version silently blocks every assent. `_prior_doubts` returns None when any dirty folder note has an unparseable HEAD or index version, or when git fails, and `open_disagreements` then returns True for all concepts. Probe: editing a committed `readme.md` without front matter in the tiromex folder turns a planned `accepted` into no transition, with `warnings=[]`. Fix: add a warning that names the file or git read that blocked assent

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R17: `_unchanged` runs one `git status` per in-folder concept or index blob, once for HEAD and once for the index. This rework added those calls. Probe: one `build_reference_index(committed=True)` over 200 concepts made 400 `status` and 400 `show` calls and took 8.2 s. The sweep runs this scan once, and each pruned candidate runs it twice more. Fix: call `dirty_paths` once per scan for all in-folder files and test membership in the result

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R18: `prune._git` runs git with the inherited environment and no timeout, while `bim.shared.git_commit._run` strips `GIT_DIR`, `GIT_WORK_TREE` and `GIT_INDEX_FILE`. With `GIT_DIR` set (hooks, bare-repo shells), the HEAD/index backlink scan reads another repository and a note linked only from HEAD is pruned. Reproduced: same vault, kept without `GIT_DIR`, deleted with it. `_prior_doubts` uses the same helper for the committed disagreement blockers, and its `git status` also lacks `GIT_OPTIONAL_LOCKS=0`, so a dry run can rewrite the index.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R19: A schedule install refuses `--config` and `--config-dir` as not reproducible by the job, but silently accepts `BUVIS_CONFIG_DIR`, `BUVIS_BIM_*` and `XDG_STATE_HOME` from the install shell, and only `PATH` is captured. The job can then ingest and maintain a different vault from the one checked at install. A differing `XDG_STATE_HOME` also gives the job a different lock file, so it can run concurrently with a manual run on the same vault.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R20: Every maintain run, with pruning off and with zero candidates, spawns one `git show` per Markdown file in HEAD and again in the index (`build_reference_index(committed=True)` runs before candidates are known). Each pruned candidate repeats this up to twice more. On a vault with thousands of notes this is tens of thousands of subprocesses per run.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R21: `_prior_doubts` collects disagreements from every historical note kind. A dirty plain note containing disagreement metadata can block assent even though `open_disagreements` considers only concepts in the current graph. Check each historical note's kind before adding its doubts.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R22: `_prior_doubts` decodes Git pathnames with `errors="replace"`, changing non-UTF-8 filenames before `git show`. This can block unrelated assent decisions because the requested blob appears unreadable. Use `surrogateescape` consistently with the prune scanner and add a tracked dirty filename case.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R23: A failed historical disagreement probe sets `doubts_unknown` and suppresses every assent transition without a warning. Report the failed verification once per run so users can distinguish withheld assent from a genuine absence of eligible transitions.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R24: `_relation_keys` treats every wikilink in a dirty historical concept as a relation, including prose and `parent`. An unrelated body edit can therefore change prune eligibility. Use parsed relations and structured doubt targets for concepts, with separate member-block handling for indexes.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R25: Prior R24 remains partly open. The untracked supporter fixtures supply at most one non-own source, so assent cannot qualify even if the dirty filter is removed. Add a tentative target with one committed and one untracked distinct supporter, then assert acceptance only after committing the second supporter.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R26: `assert crash_on not in seen["files"]` compares a basename with repository-relative dictionary keys. It succeeds even when the target remains present. Compare `(paths.folder / crash_on).relative_to(top).as_posix()` against the snapshot instead.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R27: The status-failure regression discards the injected call list and starts with an existing disagreement. It can pass without exercising the failed status probe. Assert that the probe fired and use an otherwise eligible target to isolate the conservative fallback.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R28: `_first_git_arg` searches arbitrary positional and keyword containers although `git_read` has the known signature `(top, *args)`. Give the test wrapper that signature and inspect `args[0]` directly.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R29: The outside-history baseline test repeats the vault-relative case already covered by `LINK_FORMS` and the sibling-folder case covered by `OUTSIDE_DEPTHS`. Consolidate the overlapping parameter sets while retaining each distinct location, link form and Git placement.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R30: 1 touched test(s) pass against the pre-change code: test_proceeds_when_head_is_unborn

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R31: 1 touched test(s) pass against the pre-change code: test_successful_recovery_bootstrap_re_raises_only_the_original_write_error

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R32: 2 touched test(s) pass against the pre-change code: test_failed_replacement_keeps_old_job_loaded_with_old_files

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R33: 27 touched test(s) pass against the pre-change code: test_fleeting_is_promoted_on_a_link_from_a_committed_clean_plain_or_index_note, test_tentative_is_accepted_beside_an_unrelated_tracked_note_with_a_dirty_body, test_tentative_is_accepted_once_the_disagreeing_concepts_deletion_is_committed, test_dry_run_plans_acceptance_only_once_the_disagreeing_concepts_deletion_is_committed +21 more

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R34: A wikilink in the prose of another concept note (or in index prose outside the members block) neither protects a candidate nor gets rewritten: those files are excluded from the reference index and `graph.inbound` reads only relation keys, so pruning leaves a dangling link. Reproduced. This is within tiromex, so the outside-backlink rule does not cover it.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R35: A `link-shape` lint message contains `[[target|title]]` and is copied into the maintain journal. Run notes are scanned for wikilinks, so the journal later counts as an outside backlink and protects that target from pruning for good (from code reading, not run).

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R36: The TUI starts `ingest` or `maintain` (which can prune) on a single Enter with no confirmation, unlike the WebUI. It also never renders `result.info`, so the `source-not-on-host` notices of `validate` are lost.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R37: The Tiromex TUI screen is reachable only through `bim query --tui` with at least one row and a non-kanban output. On a fresh vault `bim query -Q tx --tui` prints "No results" and returns, so the screen cannot be opened that way.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R38: The bundled WebUI actions declare no `args`, so dry run cannot be selected from the WebUI although the API accepts `dry_run`.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R39: The manifest command list omits `tx_ingest`, one of the four required operations, although the task says to update the manifest.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R40: The supplied replay records 61 of 156 touched cases passing against the base. Several preserve existing behavior for clean evidence, successful rollback and unaffected references. Retain those compatibility controls alongside the 95 failing regressions. The specific weak assertions are listed under FIX.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD

### [deferred] 2026-12-25T21:54:22Z

**Decision**: R41: `_settle_moved` retains a final read-to-unlink interval for writes through an open descriptor. Worktree plan step 18a already assigns this residual limitation to the follow-up staging PRD.

**Choice**: deferred

**Rationale**: rework cap reached with this finding unresolved; user chose on 2026-12-25 to close 00154 and fix it in one follow-up PRD
