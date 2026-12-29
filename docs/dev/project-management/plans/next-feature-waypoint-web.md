# Waypoint live dashboard | feature/waypoint-web

Scope: Complete Waypoint PRDs 00291–00296 in [PR #386](https://github.com/buvis/gems/pull/386) against `master`.
Show what needs attention and where each worktree stands on an iPhone. Keep auto-merge off during implementation.
Keep the Herdr cutover, Mac service, real phone trial and release separate. Do not start runners or sessions from the dashboard.

Use the [discovery](../intake/processed/00286-waypoint-plans-and-decisions/discovery.md) for the end-to-end checks, especially W8, W9 and W14.
Run each PRD in order with `/autopilot:run-autopilot`. Follow its prerequisites and exit criteria.
Finish the fresh-session review and verify the PRD is in `prds/done/` before starting the next one.

- [x] Run PRD 00291 to match the Herdr plan format
  run: prd 00291
  Confirm Node 22.15+ and the Herdr reference files. Record the synthetic corpus before porting the pure functions.
  Check every export and example. Compare real plans locally and keep their content out of the fixtures.

- [x] Run PRD 00292 to read the plan of a checkout
  run: prd 00292
  Match Herdr's `show` and `check` output and exit codes. Verify the branch, detached HEAD and missing plan cases.
  Check `view --json` against the file bytes and read `spec` from the installed wheel.

>>> - [ ] Run PRD 00293 to edit plans safely and check waits
  run: prd 00293
  Reject stale edits, replace files atomically and preserve staged work in a plan-only commit. CLI edits never commit.
  Verify manual checks launch nothing and command checks use the sandbox and timeout. Close every deferred rule.

- [ ] Run PRD 00294 to list projects and all four inbox kinds
  run: prd 00294
  Combine registered repos, worktrees, extra folders and live local sessions. Read only each checkout's own plan.
  Verify `waypoint ls --json` and `waypoint inbox --json` with and without hc and a runner.
  Check status order and group decisions, runner actions, blocked sessions and manual waits by project.

- [ ] Run PRD 00295 to serve projects, actions and live updates
  run: prd 00295
  Share one snapshot. Require login, known project IDs, same-origin writes and matching plan sums.
  Check waits only on request. Limit runner orders to the five supported actions.
  Test `/api/events` for `inbox`, `projects` and `project:<id>`. Send changes immediately after actions.
  Poll decisions, plans and sessions/runners every 1, 2 and 3 seconds respectively, only with connected clients.

- [ ] Run PRD 00296 to add the Projects tab and actions on iPhone
  run: prd 00296
  Connect Inbox, Projects, project detail and the decision's current step. Keep actions within the selected project.
  Cover plan edits, manual and command waits, blocked sessions and runner controls. Confirm deletes and stops.
  In `src/tools/waypoint/adapters/web/frontend`, run `npm ci`, `npm test`, `npm run build` and `npx playwright test --list`.

- [ ] Verify live updates and actions against the packaged server
  run: session
  Run `uv run --extra waypoint-web pytest -m waypoint` and `uv run pytest tests/dev/test_hatch_build.py`.
  Serve the built wheel in the sandbox with an isolated store, two temporary worktrees and controlled session and runner inputs.
  Log in through WebKit. Use the real HTTP and event endpoints. Compare the pages with both CLI lists.
  Change a plan, decision, session and runner outside the browser. Measure each update within five seconds without reload.
  Verify stable rows, the new-item notice, counts, current step, connection loss and recovery after a missed change.
  Tick a step and verify its commit. Change the file during an edit. A rejected save must keep the draft and the newer file.
  Answer a decision, end a manual wait and accept held steps. Verify the other worktree stays unchanged.
  Record timings and results for the PR. Fix any gaps with regression tests before proceeding.

- [ ] Verify full delivery and CI on PR #386
  run: session
  Confirm 00291–00296 are reviewed and in `prds/done/`. Check the Waypoint guide and changelog against the shipped behavior.
  Sync with `origin/master`, review the diff and push the verified branch. Update #386 with the end-to-end results.
  Run `gh pr checks 386 --watch`. Confirm WebKit passed at 375 and 430 px for Projects and project detail.
  Verify all required checks on the final head before reporting merge readiness.
