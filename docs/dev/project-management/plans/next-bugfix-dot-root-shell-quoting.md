# Plan for bugfix/dot-root-shell-quoting
- [x] Decide: does the PR for this branch wait for PRDs 00275 and 00276 (dot run quoting, adapter env expansion)?
  Decided: the PR waits for 00275 only. 00276 and 00277 ship in later PRs.
- [x] Run PRD 00275 dot-run-root-unquoted
- [x] Push the branch and open the PR with gh, after PRD 00275 is done on this branch (waiting for the user)
- [x] Filed PRD 00276 (scope: repo)
- [x] Filed PRD 00277 (scope: repo)
- [x] Filed PRD 00278 (scope: repo)
- [x] Finalize PRD 00276 with run-autopilot in a new session (waiting for the user)
  Run /autopilot:run-autopilot in this worktree. Do not push while PR 366 is open.
  Name the PRD file on later runs: a run without a name can pick an unrelated PRD.
- [x] Run PRD 00277 with run-autopilot, by full file name
  00277-dot-git-service-unquoted-branch-and-temp-path-v1.md
  Why: the build is done (commit a8229c15, state 524309a6). state.json shows phase and next_phase "done", so only the finalize session is left.
  Do: run `autopilot review-once` in this worktree, or `/autopilot:run-autopilot 00277-dot-git-service-unquoted-branch-and-temp-path-v1.md` in a new session.
  Check: PRD 00277 is in prds/done/ and next_phase is empty.
  Order: a `review-once` done session pushed the branch last time (agent-plugins intake 00150). Check `git fetch` and `git log origin/bugfix/dot-root-shell-quoting` afterwards.
- [x] Fix the Gemini model pin in buvis/agent-plugins (obsolete)
  Obsolete 2026-12-24: agent-plugins master already pins `COPILOT_MODEL = "gemini-4-neon"` (plugins/autopilot/scripts/gemini.py line 37). Only the installed 0.10.0 cache runner `gemini-run.sh` keeps the dead `gemini-3.8-flash`. That cache is not edited. The Copilot credits are also gone, so a pin fix would not give a Carl review. Fallback: backlog PRD 00147 in buvis/agent-plugins (Kiro, grok-4.7).
  Why: the fast-track Carl lane failed twice for PRD 00277. Copilot has no model gemini-3.8-flash (use-gemini/scripts/gemini-run.sh line 76, pin verified 2026-09-05).
  Do: in buvis/agent-plugins plugins/autopilot, update DEFAULT_COPILOT_MODEL to a model that `copilot /model` lists, or drop Carl from the fast-track roster. No agent-plugins backlog PRD covers it.
  Check: `gemini-run.sh` returns a review on a small prompt through the copilot backend.
  Order: independent of this branch.
- [x] Run PRD 00278 with run-autopilot, by full file name (waiting for the user)
  00278-alias-expansion-docs-and-root-quoting-tests-v1.md
  Why: the review of PRD 00276 left six LOW and MEDIUM test and docstring rows (PRD 00278, backlog).
  Do: in a new session in this worktree, run `/autopilot:run-autopilot 00278-alias-expansion-docs-and-root-quoting-tests-v1.md`.
  Check: PRD 00278 is in prds/done/. Then run `git fetch` and `git status -sb`: all commits after 8dadaeb0 must stay unpushed while PR 366 is open.
  Order: the run needs state.json, so the PRD draft save below waits for this batch to end.
  2026-12-25: build done (b97853c7, 913bdf69; full lane). Next: the same command in a new session runs the review. Tell that session not to push.
  Do not use `autopilot review-once`: its done session pushed the branch before (agent-plugins intake 00150).
  2026-12-25: review converged, 2 findings fixed (009e4000, c53a65f0). Next: the same command in a new session finalizes. Do not push.
- [x] Filed PRD 00280 (scope: repo)
  Why: review of PRD 00277 (reviews/00277-...-review-1.md): Eve MEDIUM, nine apply tests parse the temp path with split; Bob MEDIUM, two weak asserts in the real-git test.
  Do: after the batch ends and state.json is gone or archived, run `/create-prd docs/dev/tmp/discovery-dot-git-service-apply-test-hygiene.md` with `Scope: repo`. Then change this line to `Filed PRD <NNNNN> (scope: repo)` and finish it.
  Check: a backlog PRD exists and `uv run pytest tests/tools/dot/test_git_service.py` passes with a spaced TMPDIR.
  2026-12-25: an interactive batch end keeps state.json. When phase is "done" and next_phase is empty, move it to autopilot/reports/<batch id>-state-final.json first.
  Order: the save stops while docs/dev/project-management/autopilot/state.json is present in this worktree.
  2026-12-25: PRD 00278 is done and batch 202612250142 is closed. Move state.json as above, then save the draft.
>>> - [ ] Ship 00276 and its follow-ups in a later PR (waiting for PR 366 to merge)
  Commits after 8dadaeb0 are local only.
  Wait check: test "$(gh pr view 366 --json state -q .state)" = MERGED
