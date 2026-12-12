1. >>> after review I need to work on closing 256
   Review converged in cycle 2 on 2026-12-12; tail sweep task 7 is done (commit ab1c6590) and the full gate is green (4759 passed).
   Next: the finalize session moves 00256 to `done/`.
   Run: `python3 /Users/bob/.claude/plugins/cache/buvis-plugins/autopilot/0.10.0/skills/run-autopilot/cli/__main__.py review-once`
2. Implement 257
   Run it by name: `/autopilot:run-autopilot 00257-bim-create-sections-and-resources-v1.md`
   A run without a name selects from the whole backlog, which is outside the scope of this worktree.
3. Implement 260
   Run it by name: `/autopilot:run-autopilot 00260-bim-unreadable-note-stops-batch-v1.md`
4. Implement 261 (serve `patch` validates backmatter; 00256 review row R1)
   Run it by name: `/autopilot:run-autopilot 00261-bim-serve-patch-validates-backmatter-v1.md`
5. Optional: reverse the lone `0`/`False` backmatter decision of 00256 task 7
   The PRD says a non-list value is written exactly as today. Commit ab1c6590 keeps a lone `0` or `False` on save and pins it with a test.
   To reverse: restore the truthiness test for non-list values in `format_reference`, and change `test_reference_lone_value_preserves_falsy_non_empty_values` and the CHANGELOG entry.
6. Open the PR (after 00256, 00257, 00260, 00261 are in `done/`)
