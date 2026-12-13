- [x] /autopilot:run-autopilot 00252-bim-tx-ingest-git-errors-v1.md
- [x] /autopilot:run-autopilot 00253-tests-isolate-host-git-config-v1.md
- [ ] Optional: let these sessions load ~/.claude/workflows/review-fanout.workflow.js
    Follow-up of 00253. The Workflow tool refuses the path because it is outside the worktree, so the consensus review falls back to Alice.
    Add ~/.claude/workflows as a readable directory, or report it against the autopilot plugin.
- [x] Make the 00253 test check all the isolated config keys
    Follow-up of 00253, review row R1 (LOW). Closed in 9ba605e2 (2026-12-13), after the review. The narrow run reported 60 passed; the full suite did not run again.
>>> - [ ] /autopilot:run-autopilot 00255-bim-tx-recovery-refs-and-citations-v1.md
    Run it in a new session. Pass the filename: without it, autopilot selects 00154 first.
- [ ] /autopilot:run-autopilot 00154-bim-tiromex-maintenance-v1.md
- [ ] /autopilot:run-autopilot 00155-bim-tiromex-retirement-v1.md
- [ ] Merge origin/master into the branch
    Do it after 00155 is in prds/done. At 9ba605e2 (2026-12-13) the branch was 10 commits behind origin/master (4332dad9).
    Then search prds/backlog for PRDs that cite a PRD of this branch, and run the full suite.
- [ ] Push the branch
    At 9ba605e2 (2026-12-13) the branch was 48 commits ahead of origin/feature/merge-klyreon-to-bim.
- [ ] Open the pull request
    Open it only when no follow-up PRD of this branch is open.
- [ ] After the push: compare the CI suite duration with a run before ba84896d
    Follow-up of 00253. The new fixture makes one temporary directory for each test. The cost was not measured.
- [ ] After the pull request is merged: move 00207-bim-migrate-articles-hardening-v1.md from prds/hold to prds/backlog
    The PRD holds review rows of 00152. Its header says to hold it until this branch is on master.
