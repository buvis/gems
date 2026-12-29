# Decision Audit Log: 00286-waypoint-decisions-v1

PRD: `00286-waypoint-decisions-v1.md`
Started: 2026-12-28T11:40:24Z
Completed: 2026-12-28T11:40:24Z
Autonomous: 9  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-28T11:40:24Z

**Decision**: Design of waypoint decisions (PRD 00286)

**Choice**: domain rules, SQLite store, seven command classes and a thin Click adapter as separate modules; JSON output past the console as the fourth sanctioned exception; unknown id on append, reply and dismiss says Request not found

**Rationale**: PRD 00288 runs the same command classes over HTTP. Three review dispatches; the two blockers of dispatch 3 are fixed in the text and no reviewer has read those fixes. Open non-blockers 1.1 to 1.7, 2.1 to 2.3, 2.6, 2.7 and 3.1 are listed in the Review log with a task instruction each

### [autonomous] 2026-12-28T11:40:24Z

**Decision**: When the store path is a symlink to a file that does not exist yet, the reference `ask` creates the target and succeeds, but waypoint fails with "unable to open database file" (probed on both). `O_CREAT` with `O_EXCL` raises `FileExistsError` on the link, which is suppressed, and `mode=rw` then finds no file. Create the file at `os.path.realpath(self._path)`.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-28T11:40:24Z

**Decision**: A stored `messages` value with a lone surrogate escape (`["\ud800"]`, only possible from a hand edit or a third writer) makes `read` print a raw `UnicodeEncodeError` traceback, because the encode is outside every handler (probed). `line.encode("utf-8", "backslashreplace")` prints the JSON escape, as the reference does.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-28T11:40:24Z

**Decision**: The isolation fixture removes only uppercase environment names, but settings are case-insensitive. An inherited `buvis_waypoint_decision_store` can direct CLI tests to the real store. Match prefixes with `name.upper()` and test mixed-case overrides.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-28T11:40:24Z

**Decision**: R5: reply and dismiss commit before messages is decoded

**Choice**: discarded

**Rationale**: Review cycle 1. The reference does the same (run on both programs) and the PRD requires its behavior; neither program can write a damaged messages value

### [autonomous] 2026-12-28T11:40:24Z

**Decision**: R1 and R4: messages value that is no list; pending hides an access error

**Choice**: discarded

**Rationale**: Review cycle 1. The reference behaves the same in both cases, and the approved design requires the existence check of R4

### [autonomous] 2026-12-28T11:40:24Z

**Decision**: R7 to R19: medium and low findings of one reviewer

**Choice**: discarded

**Rationale**: Review cycle 1. single-voice rule; each finding is in the ledger with its text

### [autonomous] 2026-12-28T11:40:24Z

**Decision**: R20: documentation build without a new warning

**Choice**: routed to verification

**Rationale**: Review cycle 1. Queued command: uv run sphinx-build -b html docs/source docs/build/html

### [autonomous] 2026-12-28T11:40:24Z

**Decision**: Cycle 2, R1 to R5: medium and low findings of one reviewer each

**Choice**: discarded

**Rationale**: Review cycle 2. R1, R3, R4, R5: single-voice rule. R2: checked on a scratch copy, the isolation test fails with the old fixture and passes with the new one. Each finding is in the ledger with its text
