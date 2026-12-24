# Plan for bugfix/bim-note-safety

Scope: note safety for `bim import` and `bim archive` (PRD 00210 and its follow-ups).

- [ ] Decide the PRD 00210 cap pause, then push and open the PR (waiting for the user)
   Review cycle 2 found two High findings (R13, R2). Nothing is pushed.
   docs/dev/project-management/reviews/00210-archive-deletes-already-archived-note-v2-review-2.md
- [ ] Save PRD draft for bim import write errors (waiting for the 00210 autopilot run to end)
   Draft: docs/dev/tmp/discovery-bim-import-write-errors.md (untracked scratch, scope: repo).
   Then run /create-prd on it. An active autopilot run blocks the save.
   `_import_path` in src/tools/bim/commands/import_note/import_note.py guards neither
   `atomic_write_text` nor `path.unlink()`. 9aa251ba (feature/bim-source-links) covers
   archive, delete and edit only.
- [ ] Drop PRD 00271 after this branch merges (waiting for a session on feature/bim-source-links)
   PRD 00210 already refuses to overwrite an input skipped as unreadable
   (`_get_destination_warning` in import_note.py), and keeps the later input with
   --remove-original. 00271 lives in prds/backlog on feature/bim-source-links.
   That PRD also owns hold stub 00267; the stub goes with it.
   Expect merge conflicts in import_note.py, import_helpers.py and tui/query.py.
