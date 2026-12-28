- [x] /autopilot:run-autopilot 00252-bim-tx-ingest-git-errors-v1.md
- [x] /autopilot:run-autopilot 00253-tests-isolate-host-git-config-v1.md
- [x] Optional: call the review-fanout workflow by name, not by scriptPath
    Follow-up of 00253. The Workflow tool refuses the scriptPath form because the path is outside the worktree. The name form starts (probed 2026-12-13).
    Closed 2026-12-13: sessions call it by name (the project memory says so). The fast-track and solo text is already fixed on buvis/agent-plugins master (7d0ceda6, not released). PRD 00122 there (backlog, 42b3045e) fixes the review skill text and the solo model label.
    Decided 2026-12-13: the two attempt rows of 00253 (autopilot/ledger/attempts.jsonl, lines 304 and 305) keep the label model sonnet, although the session ran on another model.
- [x] Make the 00253 test check all the isolated config keys
    Follow-up of 00253, review row R1 (LOW). Closed in 9ba605e2 (2026-12-13), after the review. The full suite ran at 9ba605e2: 12813 passed, 0 failed, 18 skipped.
    Not run: autopilot lane-check at 9ba605e2 (the done gate had cleared work_start_sha) and a mutation check of the new assertion. Alice's delta review found no issues.
- [x] /autopilot:run-autopilot 00255-bim-tx-recovery-refs-and-citations-v1.md
    2026-12-13: the fast-track run stalled at 884537f8. The manual recovery below merged in 536b84c8. The PRD is in prds/done.
- [x] Finish 00255 by hand
    Check out the branch fast-track/00255-bim-tx-recovery-refs-and-citations-v1-c1 and update six existing tests that now fail, because the off-HEAD search correctly stops where they expect None or a rollback.
    They are test_recovery_leaves_no_index_entry_holding_our_blob (4 cases, tests/tools/bim/tx/test_staging_hardening.py) and two in tests/tools/bim/test_git_commit.py (test_lost_branch_raises_when_the_transaction_began_on_a_commit, test_landed_commit_raises_for_a_commit_that_lacks_a_path).
    Run the full suite, merge the branch into this one, then move the PRD from prds/hold to prds/done (or to prds/backlog and rerun). It must be done before this branch ships.
- [x] After the push: compare the CI suite duration with a run before ba84896d
    Follow-up of 00253. Closed 2026-12-13 without a CI comparison: a timing plugin measured the fixture at 3.36 s of a 322 s full local run (about 1 %).
    The measurement is from one macOS machine. No CI run was measured.
- [x] Commit and push the review-fanout rule in ~/.buvis
    Follow-up of 00253. The installed plugin 0.10.0 tells a session to pass the scriptPath of ~/.claude/workflows/review-fanout.workflow.js. The Workflow tool refuses that path outside ~/.claude. The fix on buvis/agent-plugins master arrives only at the cutover.
    Closed 2026-12-13: one new line at the end of ~/.claude/rules/claude-environment.md, committed in ~/.buvis as 2d1eee2c and pushed (the user approved both warrant requests). The line says to delete it at the autopilot cutover to buvis/agent-plugins.
- [x] Confirm the five extra existing-test sites changed for 00255 (test_run_safety.py x3, test_staging_safety.py, test_ingest_moves.py); the stop named six. Then resolve stall row 7d02f5c01b0d in autopilot/deferred/202611291200-deferred.json. (waiting for the user)
    Evidence: the user asked to update six tests; commits 0b6337f2 and 546475af also changed five more sites of the same kind. Each matches the PRD's intended behavior (Eve, review 00255).
    Decided 2026-12-13: the user keeps all five edits. The done gate already marked stall row 7d02f5c01b0d resolved (merge 536b84c8).
- [x] Add a reftable note to the damaged-ref repair in docs/source/tools/bim.rst
    Blake M, review 00255. Done in this session (see its commit).
- [x] Split a single-quoted whole citation list in sources()
    Eve LOW, review 00255. Done in this session (see its commit).
- [x] Decide the Linux cron log of bim tx schedule: it logs only maintain, not ingest (follow-up of 00154; fix { ingest; maintain; } >> log 2>&1 in shared/schedule/cron.py and the bim.rst log cell)
    2026-12-17: 3ac8c31d grouped both commands under the same log redirect and updated the scheduler tests. Track the remaining documentation work in the new step below (review 00154 cycle 2, R17).
- [x] Resolve the held findings for PRD 00154
    Resolve review cycle 2 rows R1 through R7 on a recovery branch. The triage PRDs 00258 through 00265 are in prds/hold. Verify the fixes, then return 00154 to prds/backlog for a fresh Autopilot run.
    2026-12-20: Batch 202611291200 remains in build with no registered loop. Autopilot skips 00155 until 00154 is done and selects 00160 (dotfiles) next. Recovery waits for batch closeout. Resuming the batch here would start work outside this branch plan.
    2026-12-20: The user approved archiving batch 202611291200 as interrupted. The original state and its backup are in autopilot/reports/202611291200-state-interrupted.json and 202611291200-state-before-interruption.json. The report, deferred findings, PRDs and remaining branch steps are preserved. Recovery can start. PRD 00160 stays in the backlog.
    2026-12-20: f27e8fde resolves R1 through R7. The focused run passed 398 tests, including the corrected 00154 acceptance checks, and mypy passed. 6605e48c returns 00154 to the backlog. The original review and triage records remain available for the fresh run.
- [x] /autopilot:run-autopilot 00154-bim-tiromex-maintenance-v1.md
    2026-12-17: Autopilot moved the PRD to prds/hold at the cycle 2 cap with seven high findings (fe1128ee). The full suite recorded 13460 passed, 17 skipped and 1 xfailed at 6d084926. See reviews/00154-bim-tiromex-maintenance-v1-review-2.md and autopilot/deferred/202611291200-deferred.json.
    Resume this step after the recovery step below returns 00154 to prds/backlog. Start a fresh Autopilot run for 00154 explicitly.
    2026-12-25: the run reached review cycle 3 (cap raised to 4 in the PRD frontmatter), then reworked it: tasks 14 to 17 are done (c754ef88, b6e1340d, 341d3aee, 9dca627a, c36c363c, f2628544). The bim tx suite passed (2208 passed, 1 skipped). The state is `phase: review`, cycle 4. Start cycle 4 with this command in a fresh session: the review never runs from the work session.
    2026-12-25: review cycle 4 is saved (reviews/00154-bim-tiromex-maintenance-v1-review-4.md): 41 findings, 0 critical, 11 high. The rework cap (4) is reached, so the state is `paused`. Run this command again to choose: raise the cap, or stop. Carl failed again (model not available).
    2026-12-25: the user chose to close 00154 with all 41 rows deferred and to write one follow-up PRD. The state is `phase: done`. Run this command once more, to move the PRD to prds/done. Then stop: a further run takes the next backlog PRD (the whole backlog) onto this branch.
    Check at cycle 4: the strengthened tests of task 15 (tests/tools/bim/tx/test_prune_git_scope.py, ac6d08a1) failed 44 of 70 on the old prune.py, so fail-first holds. Carl (Gemini) may fail again: see the Gemini step below.
>>> - [ ] Update the Linux cron log description in the BIM guide and PRD 00154 design
    Update the log table in docs/source/tools/bim.rst and the cron example in designs/00154-bim-tiromex-maintenance-v1-design.md. Both ingest and maintain now write to the log.
- [ ] /autopilot:run-autopilot 00155-bim-tiromex-retirement-v1.md
    In prds/backlog. Its eligibility check requires 00154 in prds/done.
- [ ] Save PRD draft docs/dev/tmp/quote-unsafe-strings-discovery.md (waiting for 00154 and 00155 in prds/done)
    Wait check: ls docs/dev/project-management/prds/done/00154-* docs/dev/project-management/prds/done/00155-*
    Discovery doc is written (elicit-requirements, review-discovery-doc skipped). It could not be numbered and committed on master: state.json is present, so a merge under a running loop is refused.
    When to do it: after 00154 and 00155 are in prds/done and no Autopilot batch is active in the worktree. Any session on this branch can do it; it needs no memory of the session that wrote the draft.
    How: 1) Check that docs/dev/tmp/quote-unsafe-strings-discovery.md still exists (a /purge-devtmp may have removed it; the step "clean docs/dev/tmp" runs after this one, so do this one first). 2) Run /create-prd on that file. Skip /review-discovery-doc. Have create-prd put the line `Scope: repo` below the title. Title: back matter values that start with a quote and hold more text parse as broken YAML. 3) Change this step to `Filed PRD <NNNNN> (scope: repo)` and tick it. It does not gate the pull request of this branch.
    Cause: quote_unsafe_strings (back_matter_preprocessor.py lines 36-41) treats a value that starts with `"` but does not end with one as already quoted. Probe: `"mirror:git/a.md", mirror:git/b.md` and `'a', "b"` give "Failed to parse reference". Safe today: bim tx blocks a move by the raw-bytes check.
- [x] Save the 00154 follow-up PRD to the backlog (waiting for 00154 in prds/done)
    Wait check: ls docs/dev/project-management/prds/done/00154-*
    Draft: docs/dev/tmp/prd-draft-bim-tx-safety-followup.md (written 2026-12-25). It holds review-4 rows R1 to R41 and the seven cycle-3 cleanup items. Save it before any /purge-devtmp. The branch opens no PR until this PRD is done.
    create-prd refuses to save while autopilot/state.json is present. Close or archive the batch first (the user approved this once, 2026-12-20). Then run /create-prd on the draft.
    The done step of 00154 mints triage stubs in prds/hold for the HIGH rows. Quote their ledger keys in the first 20 lines of the PRD, so that it owns them, and remove the stubs.
    2026-12-25: 00154 is in prds/done. The stubs are prds/hold/00266 to 00276. The ledger is autopilot/deferred/202612202042-deferred.json (45 rows). state.json is still present (batch 202612202042, no loop).
    2026-12-25: batch 202612202042 is closed (autopilot/reports/202612202042-state-final.json). Filed PRD 00281 (prds/backlog; renumbered to 00307 on 2026-12-28, because bugfix/backlog-small-fixes finished 00281-doc-rules-test-match-output-markup) on this branch only: not on master, not pushed. It owns the 11 rows; stubs 00266 to 00276 are removed. It also covers the cycle-1 row on outside file names in the maintain journal.
- [ ] /autopilot:run-autopilot 00307-bim-tx-safety-followup-v1.md
    The follow-up of 00154. The branch opens no pull request until this PRD is in prds/done.
- [ ] Before the pull request: clean docs/dev/tmp and the merged fast-track branch (waiting for 00255, 00154 and 00155 in prds/done)
    Wait check: ls docs/dev/project-management/prds/done/00255-* docs/dev/project-management/prds/done/00154-* docs/dev/project-management/prds/done/00155-*
    Do it after 00255, 00154 and 00155 are in prds/done. Run /purge-devtmp: docs/dev/tmp holds the scratch files of 00152, 00153, 00252, 00253, 00254 and 00255 (2026-12-13).
    Delete the branch fast-track/00255-bim-tx-recovery-refs-and-citations-v1-c1 when the 00255 session does not use it. It is merged (536b84c8).
- [ ] Merge origin/master into the branch
    Do it after 00155 is in prds/done. At 9ba605e2 (2026-12-13) the branch was 10 commits behind origin/master (4332dad9).
    Then search prds/backlog for PRDs that cite a PRD of this branch, and run the full suite.
    Recheck `tests/tools/backup/test_progress.py::TestCliLiveProgress::test_cli_real_rich_status_restarts_after_all_labels_finish` in that run. It was the only failure in the 2026-12-20 recovery run (13470 passed, 17 skipped, 1 xfailed). The backup suite passed before the recovery merge (1053 passed), and the failed test passed when rerun alone after the merge. The recovery changed no backup or shared library code. The full run started before the final scheduler lock change, which was covered by the final focused run.
- [ ] Push the branch
    At 9ba605e2 (2026-12-13) the branch was 48 commits ahead of origin/feature/merge-klyreon-to-bim.
- [ ] Open the pull request
    Open it only when no follow-up PRD of this branch is open.
- [ ] After the pull request is merged: move 00207-bim-migrate-articles-hardening-v1.md from prds/hold to prds/backlog
    The PRD holds review rows of 00152. Its header says to hold it until this branch is on master.
- [ ] Review PRD 00122 in buvis/agent-plugins before it runs (waiting for the user: /review-prd-backlog in that repo)
    Wait check: false
    Follow-up of 00253. File: ~/git/src/github.com/buvis/agent-plugins/docs/dev/project-management/prds/backlog/00122-autopilot-review-workflow-by-name-and-solo-model-v1.md (42b3045e, pushed).
    Run /review-prd-backlog in that repo. The PRD has one guess: the form of the model id for a host that is not Claude. It had no discovery doc.
    Its design differs from the chosen options in two points. The workflow call is by name only, with no path step. A new field orchestrator_model holds the real model, and model stays unchanged.
    It does not gate the pull request of this branch, because the work is in another repo.
- [ ] Run the codex review lane with -y under Seatbelt, and fix it in the plugin (waiting for a session in buvis/agent-plugins)
    Wait check: false
    codex-run.sh exits 0 but codex logs `sandbox_apply: Operation not permitted`, so no file can be read (twice, 2026-12-13). The profile is ~/.config/seatbelt/ai-agents.sb; the agent does not change it.
    Decided 2026-12-13: run codex without its own sandbox; the outer Seatbelt confines it. Probe, same day: `codex-run.sh -y -f <prompt> -o <out>` read a scratchpad file and answered (sandbox: danger-full-access). Not tested on a real review prompt; codex can then write inside the project dirs, so the reviewer's read-only rule rests on the prompt and Seatbelt.
    Next review before the plugin fix: dispatch the codex lane with `-y` by hand. The fix belongs in buvis/agent-plugins/plugins/autopilot (the use-codex script or the fast-track and review dispatch text); buvis/claude-autopilot is frozen.
    Prompt for the agent-plugins session (covers this step and the next): docs/dev/tmp/agent-plugins-prompt-00255.txt (scratch, may be purged; the details of both steps hold the same evidence). When that session reports done, tick both steps with the commits it names.
- [ ] Fix the changelog field parse quirk in cards_from_prd.py (waiting for a session in buvis/agent-plugins)
    Wait check: false
    Seen on 00255: the card's `changelog` field held a task line, not the PRD's CHANGELOG text. The script is in the autopilot plugin; buvis/claude-autopilot is frozen, so the fix goes to buvis/agent-plugins/plugins/autopilot.
- [ ] Restore the optional Gemini review in Autopilot
    In both 00154 review cycles, Copilot rejected the Gemini model selected by gemini-run.sh. Check the supported model IDs and verify a review dispatch in the plugin workspace.
- [ ] Fix the duplicate dispatch completion record (waiting for a session in buvis/agent-plugins)
    Wait check: false
    Why: review 00154 cycle 3, row R35 (reviews/00154-bim-tiromex-maintenance-v1-review-3.md). Dispatch `ebe7b93f` has two successful terminal records with different durations in both metrics files (docs/dev/project-management/autopilot/dispatch-metrics.jsonl line 3200 and ledger/dispatch-metrics.jsonl).
    Do: in buvis/agent-plugins/plugins/autopilot, find the producer that writes a terminal row (the `record_dispatch.py end` path) and make a second `end` for the same id a no-op or an update. buvis/claude-autopilot is frozen.
    Check: two `end` calls for one id leave one terminal row. It does not gate the pull request of this branch, because the work is in another repo.
