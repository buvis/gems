# Decision Audit Log: 00270-bim-unreadable-note-guard-gaps-v1

PRD: `00270-bim-unreadable-note-guard-gaps-v1.md`
Started: 2026-12-27T12:17:10Z
Completed: 2026-12-27T12:17:10Z
Autonomous: 8  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-27T12:17:10Z

**Decision**: PRD 00270 lists import among the commands to guard with note_file_problem, but import_note.py already uses os.path.isfile, which never raises

**Choice**: Follow the PRD premise rule: leave import_note.py unchanged and leave import out of the parametrized test; an unsearchable input there is already skipped, with the text doesnt-exist

### [autonomous] 2026-12-27T12:17:10Z

**Decision**: Interactive `bim import <path>` (the default, with no --tags, --force or --remove-original) still calls bare `path_note.is_file()`, so on Python 3.11-3.13 a note in an unsearchable folder ends in a PermissionError traceback. This breaks the must-have requirement for `import` and makes the new CHANGELOG line false. Reproduced with an injected PermissionError. Fix: in `_read_import_source`, use `if (problem := note_file_problem(path_note)) is not None:`, then `console.failure(escape(problem))` and keep `return False`; add a test

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-27T12:17:10Z

**Decision**: Scripted `bim import` reports `<path> doesn't exist` for an unsearchable note, because `os.path.isfile` returns False on a stat error. The PRD requires the warning `<name>: <error>` for `import`. There is no traceback and the batch goes on, but the message is wrong. Fix: at this guard use `if (problem := note_file_problem(path)) is not None: return [], [problem], 0`, drop or reword the comment on line 80, and add `import` to the parametrized test `test_batch_skips_a_note_whose_is_file_raises`

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-27T12:17:10Z

**Decision**: No test covers migrate-layout when `is_file()` raises OSError (must-have 4: skip with the helper's text, `could not read: <name>: <error>`). Reverting this guard to `if not source.is_file():` would fail no test. Add an apply test in `TestMigrateLayoutUnreadable` that raises `PermissionError("denied")` for the middle note and asserts the exact skip reason, the unchanged source and both successful moves

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-27T12:17:10Z

**Decision**: `migrate-layout --apply` still stops with a traceback when a per-issuer target folder cannot be searched: `target.exists()` is unguarded and raises on 3.11-3.13. Reproduced with an injected PermissionError: the first note had already moved, then the run died on the second. It is not an `is_file()` site, but it is the same harm the PRD title says is fixed

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-27T12:17:10Z

**Decision**: Build phase assumption on import_note.py is reversed: the scripted import guard now moves to note_file_problem (R2)

**Choice**: queued as rework task 4

**Rationale**: all three reviewers found the import must-have unmet; the existing symlink-loop tests expect doesnt-exist, which the helper still returns

### [autonomous] 2026-12-27T12:17:10Z

**Decision**: R5 (PRD changelog check cannot match), R6 (impossible YAML date stops migrate-layout --apply), R7, R8, R9

**Choice**: discarded

**Rationale**: R5 is a typo in the PRD check and the entry is correct; R6 to R9 are single-voice; R6 was reproduced by Blake and predates this PRD, so name it in the batch report; see the ledger

### [autonomous] 2026-12-27T12:17:10Z

**Decision**: R1 to R7 of review 2: one false-reach changelog claim (the doc audit fails on an unsearchable per-issuer folder before migrate-layout can skip it, pdf_checks.py:132) and six test-quality notes

**Choice**: discarded

**Rationale**: all are single-voice medium or low; R1 was confirmed by reading the code and is outside the PRD requirement, so name it in the batch report; see the ledger
