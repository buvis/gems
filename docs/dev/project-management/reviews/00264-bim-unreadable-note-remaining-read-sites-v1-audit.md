# Decision Audit Log: 00264-bim-unreadable-note-remaining-read-sites-v1

PRD: `00264-bim-unreadable-note-remaining-read-sites-v1.md`
Started: 2026-12-13T21:42:37Z
Completed: 2026-12-13T21:42:37Z
Autonomous: 2  |  Deferred: 1  |  Doubts: 0

### [autonomous] 2026-12-13T21:42:37Z

**Decision**: `test_edit_never_runs_the_app_when_note_is_unreadable` passes against the pre-change code, per the fail-first replay. `CliRunner` also gives exit code 1 when the exception is uncaught, and `EditNoteApp.run` is never reached either way. The test cannot pin the new guard. Assert `isinstance(result.exception, SystemExit)` and `"c.md:" in result.output`, or drop the test.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-13T21:42:37Z

**Decision**: The new test file repeats `_BAD_BYTES`, `_NOTE`, `_READ_ERRORS`, `_Batch`, the `parser` fixture and `_fail_on_b` from `test_unreadable_note_batch.py`. Move the shared pieces into one helper module or conftest.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [deferred] 2026-12-13T21:42:37Z

**Decision**: Scripted `bim import --force` can overwrite an unreadable input it just skipped when a later note resolves to that input's path. The design defers this case, but the PRD and changelog promise that skipped files keep their bytes.

**Choice**: deferred

**Rationale**: deferred by review-close
