1. [x] DONE 2026-12-12 — closed 256
   Review converged in cycle 2; tail sweep task 7 is done (commit ab1c6590), full gate green (4759 passed). Finalize session moved 00256 to `done/`, rendered its audit and the batch report, and updated the capsule.
2. >>> Implement 257
   Run it by name: `/autopilot:run-autopilot 00257-bim-create-sections-and-resources-v1.md`
   A run without a name selects from the whole backlog, which is outside the scope of this worktree. The loop's own `autopilot select` currently resolves to an unrelated backlog PRD (00160), so `pause-requested` was written after 00256 to stop the loop here rather than let it drain the backlog; resume by running the command above directly.
3. Implement 260
   Run it by name: `/autopilot:run-autopilot 00260-bim-unreadable-note-stops-batch-v1.md`
4. Implement 261 (serve `patch` validates backmatter; 00256 review row R1)
   Run it by name: `/autopilot:run-autopilot 00261-bim-serve-patch-validates-backmatter-v1.md`
5. Optional: reverse the lone `0`/`False` backmatter decision of 00256 task 7
   The PRD says a non-list value is written exactly as today. Commit ab1c6590 keeps a lone `0` or `False` on save and pins it with a test.
   To reverse: restore the truthiness test for non-list values in `format_reference`, and change `test_reference_lone_value_preserves_falsy_non_empty_values` and the CHANGELOG entry.
6. Open the PR (after 00256, 00257, 00260, 00261 are in `done/`)
