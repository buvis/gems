- [x] /autopilot:run-autopilot 00252-bim-tx-ingest-git-errors-v1.md
- [x] /autopilot:run-autopilot 00253-tests-isolate-host-git-config-v1.md
- [x] Optional: call the review-fanout workflow by name, not by scriptPath
    Follow-up of 00253. The Workflow tool refuses the scriptPath form because the path is outside the worktree. The name form starts (probed 2026-12-13).
    Closed 2026-12-13: sessions call it by name (the project memory says so). The fast-track and solo text is already fixed on buvis/agent-plugins master (7d0ceda6, not released). PRD 00122 there (backlog, 42b3045e) fixes the review skill text and the solo model label.
- [x] Make the 00253 test check all the isolated config keys
    Follow-up of 00253, review row R1 (LOW). Closed in 9ba605e2 (2026-12-13), after the review. The full suite ran at 9ba605e2: 12813 passed, 0 failed, 18 skipped.
- [ ] /autopilot:run-autopilot 00255-bim-tx-recovery-refs-and-citations-v1.md
    2026-12-13: stalled (fast_track_blocked), PRD moved to prds/hold. Work is on branch fast-track/00255-bim-tx-recovery-refs-and-citations-v1-c1 (884537f8). It is not on this branch.
>>> - [ ] Finish 00255 by hand
    Check out the branch fast-track/00255-bim-tx-recovery-refs-and-citations-v1-c1 and update six existing tests that now fail, because the off-HEAD search correctly stops where they expect None or a rollback.
    They are test_recovery_leaves_no_index_entry_holding_our_blob (4 cases, tests/tools/bim/tx/test_staging_hardening.py) and two in tests/tools/bim/test_git_commit.py (test_lost_branch_raises_when_the_transaction_began_on_a_commit, test_landed_commit_raises_for_a_commit_that_lacks_a_path).
    Run the full suite, merge the branch into this one, then move the PRD from prds/hold to prds/done (or to prds/backlog and rerun). It must be done before this branch ships.
- [ ] /autopilot:run-autopilot 00154-bim-tiromex-maintenance-v1.md
- [ ] /autopilot:run-autopilot 00155-bim-tiromex-retirement-v1.md
- [ ] Merge origin/master into the branch
    Do it after 00155 is in prds/done. At 9ba605e2 (2026-12-13) the branch was 10 commits behind origin/master (4332dad9).
    Then search prds/backlog for PRDs that cite a PRD of this branch, and run the full suite.
- [ ] Push the branch
    At 9ba605e2 (2026-12-13) the branch was 48 commits ahead of origin/feature/merge-klyreon-to-bim.
- [ ] Open the pull request
    Open it only when no follow-up PRD of this branch is open.
- [x] After the push: compare the CI suite duration with a run before ba84896d
    Follow-up of 00253. Closed 2026-12-13 without a CI comparison: a timing plugin measured the fixture at 3.36 s of a 322 s full local run (about 1 %).
- [ ] After the pull request is merged: move 00207-bim-migrate-articles-hardening-v1.md from prds/hold to prds/backlog
    The PRD holds review rows of 00152. Its header says to hold it until this branch is on master.
