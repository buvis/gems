# Plan for the gems backlog lane, `bugfix/backlog-small-fixes`

Scope: the small backlog PRDs that the `autoclaude` batch 202612270031 ran on this branch, the defects that the batch left on it, and the closeout to `master`. Work on other PRDs leaves this lane.

State measured on 2026-12-27 at 15:30: the loop runs in this checkout, the branch was never pushed, and `origin/master` has 3 commits that the branch lacks. Last full suite: 12090 passed, 0 failed, 17 skipped (at 03cdac0b, from the 00282 review).

>>> 1. Drain the gems backlog with autoclaude (waiting for the gems loop)
   Wait check: `! rg -q worktrees/gems/bugfix-backlog-small-fixes /Users/bob/.claude/autopilot-loops`
   Why: the loop finishes 00282, then runs a product QA run of up to one hour. 00252 to 00255 stay in the backlog: they need code that is not on this branch.
   Do: nothing in this checkout while the loop runs. Space `bugfix-backlog-small-fixes`, tab `autoclaude`.
   Check: the loop has no file in `~/.claude/autopilot-loops/`, and `git status --short` is empty. No leftover test shells of the QA run: `ps -Ao pid,ppid,pgid,etime,pcpu,command -r`.
2. Undo the code of PRD 00269
   Why: `bim archive` can lose a note. When the removal of the source and the check after it both fail with a disk error, the rollback deletes the archived copy too (critical, reproduced with injected EIO; PRD 00283, `_source_claim.py:78`, introduced by 6f450a67). Two rework designs ended with open blockers.
   Do: `git revert` these commits, newest first: 356a5795 c213289f efe2c998 6f450a67 a4442b18 8620ec0d 2336fb68 562c1089 be6f14b7 068b7592 5eba2aca. Remove the 00269 line from `CHANGELOG.md` when the revert leaves it.
   Do: copy the findings of 00283 and 00284 and the open blockers (`deferred/202612270031-deferred.json`) into PRD 00269 as constraints for a new design. Then delete the stubs 00283 and 00284. 00269 stays in `prds/hold/`.
   Check: `src/tools/bim/commands/archive_note/_source_claim.py` is gone, the note guard of 8fe66bc8 is still in `archive_note.py`, and `uv run pytest -m bim` passes.
   Decided: undo, not a third fix. Why: the design is not solved, and the old behavior fails only when a note changes during its archive or the disk has no hard links. Undo: revert the reverts.
3. Run the missing Fable reviews of seven PRDs
   Why: the Fable limit was used up in the night, so the doubt lens of Eve did not run on 00163, 00164, 00167, 00168, 00212, 00213 and 00216 (`reviews/<PRD>-review-1.md`). The user's rules require each lens.
   Do: dispatch `autopilot:eve` once per PRD on its commits. Fix what survives verification, with a test.
   Check: each of the seven review files has a result from Eve.
4. Decide the QA findings and the deferred items of the batch
   Do: read `audit-results/agoge-2026-12-27.md` (git ignores it, only this worktree has it) and `deferred/202612270031-deferred.json`. Fix, write a PRD or drop each item.
   Deferred 00167: `dot setup` prints a remote URL with its token on stderr under `--debug`. This branch made the debug records visible, so fix it before the merge: mask the user part of the URL in `ShellAdapter._log_command`, with a test.
   Deferred 00164: `console.confirm` still passes escape bytes of a file name to the terminal, also in the delete prompt (`note_write_cli.py:547`).
   Check: each item has a disposition in `reviews/agoge-2026-12-27-triage.md`.
5. Return the held PRDs: revert b1064e5d
   Why: that commit moved 13 PRDs to `prds/hold/` for this lane only. A merge without the revert hides them on `master`.
   Do: also delete PRD 00251. Its premise is false: pydantic-settings does not put the prefix before an alias, and no shipped settings class has an alias (see its Blocked section).
   Check: `prds/backlog/` holds 00160, 00197 to 00199, 00214, 00215, 00217 to 00221, 00259 and 00263, unless `master` moved them.
6. Merge `origin/master` into this branch
   Do: expect one conflict in the PRD folders. `master` deleted 00271 (af8bebd7), and this branch finished it: keep the file in `prds/done/`.
   Check: each PRD is in one folder only.
7. Run the full test suite on the merge commit
   Do: `uv run pytest`, then `uv run ruff check` and `uv run mypy src/tools/`.
   Check: 0 failed. Report the skipped count.
8. Open the pull request and check CI
   Order: steps 2 to 7 change the branch, so they come first.
9. Merge the pull request and clean up the lane
   Do: copy the QA report and its `.json` to `audit-results/` of the main checkout first. Then delete this plan, the branch and the worktree.
