1. [x] DONE 2026-12-12 — closed 256
   Review converged in cycle 2; tail sweep task 7 is done (commit ab1c6590), full gate green (4759 passed). Finalize session moved 00256 to `done/`, rendered its audit and the batch report, and updated the capsule.
2. [x] DONE 2026-12-13 — closed 257
   Build gate: 4 tasks, commits f6c7ffe0..685149b2, full gate green (4814 passed). Review cycle 1 converged: 14 single-voice rows, 3 deferred to PRD 00262 (owner recorded in the batch deferred JSON), 11 discarded. Done gate moved 00257 to `done/`, rendered its audit and the batch report, and updated the capsule.
3. [x] DONE 2026-12-13 — closed 260
   Fast-track lane: commits d71306d9 (tests) and 58b3dbd7 (guard + CHANGELOG), full gate green (10893 passed). Review converged with no CRITICAL or HIGH (`reviews/00260-bim-unreadable-note-stops-batch-v1-review-1.md`). Done gate moved 00260 to `prds/done/`, rendered its audit and the batch report, and updated the capsule.
>>> 4. Implement 264 (00260 review R1, R4, R5: other read sites and the unpinned `UnicodeError` arm)
   SCOPE GUARD (all steps): this branch runs only the PRDs this plan names: 256, 257, 260, 261, 262, 264, 265, 266. Always pass the PRD filename. Never run `/autopilot:run-autopilot` or `autoclaude` without a name: it selects from the whole backlog (it picked unrelated 00160 on 2026-12-13). Never drain, and leave `pause-requested` in place. A PRD not named here needs a plan step first.
   PRD is in `prds/wip/`; 00260 is in `done/`. Build gate finished 2026-12-13: 5 tasks, full gate green (11010 passed), handed off to the review gate. Next, in a fresh session, run it by name: `/autopilot:run-autopilot 00264-bim-unreadable-note-remaining-read-sites-v1.md`. The review gate and the done gate are still open.
5. Implement 265 (00260 review R7: DATA LOSS, the Rust parser rewrites a note whose front matter does not parse; reproduced 2026-12-13)
   PRD is in `prds/backlog/`. Run it by name: `/autopilot:run-autopilot 00265-bim-malformed-front-matter-note-rewritten-v1.md`. It rebuilds the `_core` extension.
6. Implement 266 (00260 review R6: a note that cannot be written or removed stops a batch)
   PRD is in `prds/backlog/`. Run it by name: `/autopilot:run-autopilot 00266-bim-unwritable-note-stops-batch-v1.md`
7. Implement 261 (serve `patch` validates backmatter; 00256 review row R1)
   PRD is in `prds/backlog/`. Run it by name: `/autopilot:run-autopilot 00261-bim-serve-patch-validates-backmatter-v1.md`
8. [x] DONE 2026-12-13 — kept the lone `0`/`False` backmatter fix of 00256 task 7
   Owner decision: keep commit ab1c6590 (a lone `0` or `False` is kept on save, like list items), although the 00256 PRD text says a non-list value is written exactly as today. The old behavior lost data. Nothing to change.
9. [x] DONE 2026-12-13 — decided the project-note indentation loss (found in the 00257 build): backlog PRD 00262
   A project note is saved with the leading spaces of every section line removed, so a nested list given through `--section` or `--body-file` is flattened. A `note` keeps its indentation. Likely source: `src/lib/buvis/pybase/zettel/domain/entities/project/fixers/fix_lists_bullets.py:33`. It was there before 00257. Evidence is in `docs/dev/project-management/meta/assumptions.md`, section "3:".
   The 00257 review reproduced the loss in a scratch vault. The Python fixer and the Rust fixer both remove the indentation. PRD 00262 also owns two more review rows: a `--section` file that cannot be read (R4) and the docs that say contact links cover the body only (R13).
10. Implement 262 (project indentation and `--section` file errors)
    PRD is in `prds/backlog/`, on this branch only, not on master. 00257 is in `prds/done/` now, so its `eligibility:` line holds. Run it by name: `/autopilot:run-autopilot 00262-bim-project-indentation-and-section-file-errors-v1.md`
    The Rust task must rebuild the `_core` extension, or the round-trip test still fails. The PRD names the steps.
11. Check for a second PRD with the same number on `origin/master` (262, 264, 265, 266; before the merge)
    These PRDs are on this branch only, so another branch can take a number (follow-up of the 00257 review, 2026-12-13; no ref had one then). Run `git fetch origin`, then `git ls-tree -r --name-only origin/master docs/dev/project-management/prds docs/dev/project-management/intake`, and look for `00262-`, `00264-`, `00265-` and `00266-`.
    If master has one: give the branch PRD the next free number first, then correct each file that names it (`rg -l <number> docs/dev/project-management`).
12. Merge `origin/master` into the branch (before the PR)
    Measured 2026-12-13, after the 00257 review: the branch is 7 commits behind `origin/master` and 84 ahead (the commit of this plan included). Master commit 6a4ec3f1 changes `prds/backlog/00256-bim-backmatter-operations-v1.md`, which this branch moved to `done/`. Resolve that rename/modify conflict by hand and keep the file in `done/`. The other 6 commits are dependency and CI updates (`uv.lock`, `Cargo.lock`, `Cargo.toml`, `pyproject.toml`, the bim frontend lock, two workflow files); run mypy after the merge.
13. Save PRD draft docs/dev/tmp/discovery-unreadable-note-guard-gaps.md (waiting for the autopilot run on this branch to end; `/create-prd` refuses while `autopilot/state.json` exists)
    Scope: worktree feature/bim-source-links. `bim doc migrate-layout` stops on `UnicodeDecodeError`; `Path.is_file()` raises `PermissionError` outside every guard. Follow-ups gate the PR (step 15). Number it on `master` (shared number series), then run `/create-prd` on it.
14. Save PRD draft docs/dev/tmp/discovery-import-force-overwrites-skipped-input.md (waiting for the autopilot run on this branch to end; same blocker as step 13)
    Scope: worktree feature/bim-source-links. `bim import --force` overwrites an input that was skipped as unreadable when a later note has the same id. Follow-ups gate the PR (step 15).
15. Open the PR (after 256, 257, 260, 261, 262, 264, 265, 266 and the PRDs of steps 13 and 14 are in `done/`, and steps 11 and 12 are done)
16. [x] DONE 2026-12-13 — optional reversal of discarded 00257 review rows R2, R3, R5, R6, R7, R8: not done
    The review discarded these six medium rows. Each one came from one reviewer only (Bob). The reason for each row is in `docs/dev/project-management/reviews/00257-bim-create-sections-and-resources-v1-ledger.json`. The most debatable row is R5 (`bim create` for an article with an unknown `--section` name writes the archive file first and then removes it; the docs describe this rollback, and it leaves no file).
    Owner decision 2026-12-13: keep all six rows discarded. Nothing to change. To reverse one later: add it to PRD 00262 before that PRD runs, or write a new backlog PRD that runs on this branch before the PR.
17. After the PR merges: run 00263-zettel-last-heading-without-newline-v1.md from master, not on this branch (owner decision 2026-12-13: the parser bug is older than the branch, so it does not gate the PR)
