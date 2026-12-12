1. [x] DONE 2026-12-12 — closed 256
   Review converged in cycle 2; tail sweep task 7 is done (commit ab1c6590), full gate green (4759 passed). Finalize session moved 00256 to `done/`, rendered its audit and the batch report, and updated the capsule.
2. >>> Implement 257 (PRD is in `prds/wip/`)
   Build gate DONE 2026-12-13: 4 tasks, commits f6c7ffe0..685149b2, full gate green at 685149b2 (4814 passed, ruff and mypy clean). State is `phase: review`, cycle 1. The review gate is not started. The build commits are on origin (pushed 2026-12-13).
   Next: start a fresh session and run it by name: `/autopilot:run-autopilot 00257-bim-create-sections-and-resources-v1.md`. It resumes at the review gate.
   Review inputs: `docs/dev/project-management/meta/assumptions.md`, PRD 00257 sections 1 to 4. Open notes there: the indentation loss (step 6) and one LOW on task 1's test file.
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
7. Merge `origin/master` into the branch (before the PR)
   Measured 2026-12-13: the branch is 6 commits behind `origin/master` and 80 ahead. Master commit 6a4ec3f1 changes `prds/backlog/00256-bim-backmatter-operations-v1.md`, which this branch moved to `done/`. Resolve that rename/modify conflict by hand and keep the file in `done/`. The other 5 commits are dependency and CI updates (`uv.lock`, `Cargo.lock`, `pyproject.toml`, the bim frontend lock); run mypy after the merge.
8. Open the PR (after 00256, 00257, 00260, 00261 and any PRD from step 6 are in `done/`, and step 7 is done)
