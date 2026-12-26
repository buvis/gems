# PRD 00266 review

## Requirements review

An isolated Codex reviewer checked the backlog PRD before implementation. If source removal and rollback both fail, the batch reports both errors in one warning and continues. The archive must preserve a destination note that already exists, including one created by another move during the save. The PRD now records both decisions.

## Work review

The review used fresh sessions for each lens. Alice ran Claude Sonnet 5 at high effort through Kiro after the native Claude route reached its weekly limit. Blake started with only the PRD and found the relevant implementation and tests. Bob examined the diff for defects, unnecessary complexity, and test gaps with R1–R5 and D1–D5.

| Finding | Disposition |
| --- | --- |
| An existing or concurrently published destination could be overwritten. | Fixed with exclusive publication of a complete staged file. Archive and undo warn and preserve both notes when the destination is occupied. |
| Rollback could remove a replacement destination, even after an identity check. | Fixed by moving the rollback target to a private directory before the final identity check. If another note occupies the destination when a replacement must be restored, the command preserves it in the private directory and names that path in the warning. |
| An in-place edit to the published note could survive the identity check and then be lost. | Fixed by comparing the retained copy with a hash of the staged content taken before publication. Tests cover an append and a same-size edit that preserves the timestamp. |
| Failure to clean the private directory could hide the primary rollback error. | Fixed. The warning keeps the source removal and rollback errors. Recovery notes use a temporary extension so ordinary note queries omit them. |
| Carrying the destination basename into the staging file could exceed the filename limit. | Fixed by using a short staging filename. A 240-byte basename now has a regression test. |
| A staging cleanup error after source removal could make the move appear to fail. | The result counts the completed move and reports the cleanup error. A regression test pins both outcomes. |
| Exclusive publication requires destination hard links. | Accepted compatibility limit for 00266. A check followed by a replacing rename has a reproduced clobber race. A lock only protects callers that acquire it. A hard link publishes the complete note exclusively and leaves the source intact if the filesystem rejects the link. A follow-up should provide equivalent publication on writable filesystems without hard links, including exFAT. |
| A concurrent edit can replace the source after archive reads it. | Deferred. The save-then-unlink order predates 00266. A follow-up should design coordination between edits and moves, including edits through already-open file handles. |

## Verification

The new tests reproduced uncaught save and removal errors, an overwritten destination, and rollback deleting a replacement before the corresponding fixes. The focused suite passed 69 tests, and an independent reviewer passed 105 CLI, API, and TUI tests. A POSIX `chmod 0555` reproduction returned two successes and one warning for edit, archive, undo, and delete. The archive and undo destinations contained only `a.md` and `c.md`.

Alice noted that the filesystem-error test for failed rollback runs in the archive direction. Both directions use the same move and rollback functions. The suite exercises successful rollback in both directions, and Blake independently verified that both preserve an in-place edit with unchanged size and timestamp after source removal fails. Ruff, mypy, and the Sphinx build passed.

Alice's final review raised two warning questions. A replacement with a different inode means the move's copy is already absent. Successful restoration of that replacement has no rollback error to add. The before-check and after-check tests assert that the replacement survives and the source error is reported. A failed restoration reports the recovery path. Directory creation fails before any warning has been collected, so the warning reports the directory error without a staging cleanup message.

Final full suite passed with 11,425 tests passed, 16 skipped, and one expected failure. The skips cover canonical snapshots and opt-in wheel builds. The expected failure is the existing dot diff-view scroll test.
