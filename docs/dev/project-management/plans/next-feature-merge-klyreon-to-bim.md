- [x] /autopilot:run-autopilot 00252-bim-tx-ingest-git-errors-v1.md
- [ ] /autopilot:run-autopilot 00253-tests-isolate-host-git-config-v1.md
    Build and review are done (2026-12-13, ba84896d). Run the command again in a new session for the done gate.
- [ ] Optional: let these sessions load ~/.claude/workflows/review-fanout.workflow.js
    Follow-up of 00253. The Workflow tool refuses the path because it is outside the worktree, so the consensus review falls back to Alice.
    Add ~/.claude/workflows as a readable directory, or report it against the autopilot plugin.
- [ ] /autopilot:run-autopilot 00255-bim-tx-recovery-refs-and-citations-v1.md
- [ ] /autopilot:run-autopilot 00154-bim-tiromex-maintenance-v1.md
- [ ] /autopilot:run-autopilot 00155-bim-tiromex-retirement-v1.md
- [ ] After the push: compare the CI suite duration with a run before ba84896d
    Follow-up of 00253. The new fixture makes one temporary directory for each test. The cost was not measured.
