# Plan for bugfix/bim-note-safety

Scope: note safety for `bim import` and `bim archive` (PRD 00210 and its follow-ups).

- [x] Run PRD 00210 review cycle 4, then push and open the PR
   Cycle 3 found one HIGH (stale cached note), fixed in ee2cc687. Nothing is pushed.
   The rework cap is raised to 4. If cycle 4 does not converge, stop.
   Run in a fresh session: /autopilot:run-autopilot Review and finish PRD 00210 only. Do not start another PRD. Then push the branch and open the PR.
   docs/dev/project-management/reviews/00210-archive-deletes-already-archived-note-v2-review-3.md
   4d684f53 adds one docstring line after the fix; cycle 4 covers it too.
>>> - [ ] Save PRD draft for bim import safety gaps
   Draft: docs/dev/tmp/discovery-bim-import-write-errors.md (untracked scratch, scope: repo).
   Second gap in the draft: a note listed through an alias is written over (cycle 3, R4).
   Then run /create-prd on it. An active autopilot run blocks the save.
   `_import_path` in src/tools/bim/commands/import_note/import_note.py guards neither
   `atomic_write_text` nor `path.unlink()`. 9aa251ba (feature/bim-source-links) covers
   archive, delete and edit only.
- [ ] Merge PR 378 after CI passes (waiting for the user)
- [ ] Drop PRD 00271 after this branch merges (waiting for a session on feature/bim-source-links)
   PRD 00210 already refuses to overwrite an input skipped as unreadable
   (`_get_destination_warning` in import_note.py), and keeps the later input with
   --remove-original. 00271 lives in prds/backlog on feature/bim-source-links.
   That PRD also owns hold stub 00267; the stub goes with it.
   Expect merge conflicts in import_note.py, import_helpers.py and tui/query.py.
