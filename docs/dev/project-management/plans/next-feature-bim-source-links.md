1. [x] DONE 2026-12-12 — closed 256
   Review converged in cycle 2; tail sweep task 7 is done (commit ab1c6590), full gate green (4759 passed). Finalize session moved 00256 to `done/`, rendered its audit and the batch report, and updated the capsule.
>>> 2. Implement 257 (PRD is in `prds/wip/`)
   Build gate DONE 2026-12-13: 4 tasks, commits f6c7ffe0..685149b2, full gate green at 685149b2 (4814 passed, ruff and mypy clean).
   Review gate DONE 2026-12-13: cycle 1 converged, with no critical or high finding. All 14 rows are single-voice: 3 are deferred to PRD 00262 (step 6) and 11 are discarded. No code changed in the review. Review file: `docs/dev/project-management/reviews/00257-bim-create-sections-and-resources-v1-review-1.md`; the ledger beside it gives the reason for each row.
   State is `phase: done`. The done gate is not started.
   Next: start a fresh session and run it by name: `/autopilot:run-autopilot 00257-bim-create-sections-and-resources-v1.md`. It resumes at the done gate and moves the PRD to `prds/done/`.
   A run without a name selects from the whole backlog, which is outside the scope of this worktree. The loop's own `autopilot select` currently resolves to an unrelated backlog PRD (00160), so `pause-requested` was written after 00256 to stop the loop here rather than let it drain the backlog; resume by running the command above directly.
3. Implement 260 (PRD is in `prds/backlog/`)
   Run it by name: `/autopilot:run-autopilot 00260-bim-unreadable-note-stops-batch-v1.md`
4. Implement 261 (serve `patch` validates backmatter; 00256 review row R1; PRD is in `prds/backlog/`)
   Run it by name: `/autopilot:run-autopilot 00261-bim-serve-patch-validates-backmatter-v1.md`
5. Optional: reverse the lone `0`/`False` backmatter decision of 00256 task 7
   The PRD says a non-list value is written exactly as today. Commit ab1c6590 keeps a lone `0` or `False` on save and pins it with a test.
   To reverse: restore the truthiness test for non-list values in `format_reference`, and change `test_reference_lone_value_preserves_falsy_non_empty_values` and the CHANGELOG entry.
6. Dispose the project-note indentation loss (found in the 00257 build, 2026-12-13)
   A project note is saved with the leading spaces of every section line removed, so a nested list given through `--section` or `--body-file` is flattened. A `note` keeps its indentation. Likely source: `src/lib/buvis/pybase/zettel/domain/entities/project/fixers/fix_lists_bullets.py:33`. It was there before 00257.
   The 00257 review decides: fix, backlog PRD, or reject. Evidence is in `docs/dev/project-management/meta/assumptions.md`, section "3:". A backlog PRD from this step runs on this branch before the PR.
   - [x] Decide (00257 review, 2026-12-13): backlog PRD 00262. The review reproduced the loss in a scratch vault. The Python fixer and the Rust fixer both remove the indentation. PRD 00262 also owns two more review rows: a `--section` file that cannot be read (R4) and the docs that say contact links cover the body only (R13).
   - [ ] Implement 262 (PRD is in `prds/backlog/`, on this branch only, not on master)
     Run it by name after 00257 is in `prds/done/` (its `eligibility:` line waits for that): `/autopilot:run-autopilot 00262-bim-project-indentation-and-section-file-errors-v1.md`
     The Rust task must rebuild the `_core` extension, or the round-trip test still fails. The PRD names the steps.
7. Merge `origin/master` into the branch (before the PR)
   Measured 2026-12-13, after the 00257 review: the branch is 7 commits behind `origin/master` and 84 ahead (the commit of this plan included). Master commit 6a4ec3f1 changes `prds/backlog/00256-bim-backmatter-operations-v1.md`, which this branch moved to `done/`. Resolve that rename/modify conflict by hand and keep the file in `done/`. The other 6 commits are dependency and CI updates (`uv.lock`, `Cargo.lock`, `Cargo.toml`, `pyproject.toml`, the bim frontend lock, two workflow files); run mypy after the merge.
8. Open the PR (after 00256, 00257, 00260, 00261 and 00262, the PRD from step 6, are in `done/`, and step 7 is done)
