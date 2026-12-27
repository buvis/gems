---
prd: docs/dev/project-management/prds/wip/00269-bim-archive-no-hardlink-and-source-edit-safe-v1.md
review: 1
date: 2026-12-27
head_sha: d2fa4f80ba57c425ed8db464c4ad549941c0143a
codex_thread_id: 01a2b72e-d123-7a10-b1d5-a2aeb2dca5b8
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 11f05bfe
  carl: 0cb356d1
---

# Review: 00269-bim-archive-no-hardlink-and-source-edit-safe-v1

Diff range: `485d17c58a9855cd4683fcb0fb588fb67f26f27c..d2fa4f80ba57c425ed8db464c4ad549941c0143a`

codex_rung_guard: not fired

Carl: unavailable. The runner exited 1 twice (first run and the one retry): copilot reports that the model gemini-3.8-flash is not available.

Bob ran on an inlined prompt: the diff without the project-management files, plus the full archive_note.py at HEAD.

## Review Summary

Reviewed: 2 completed tasks
PRDs checked: 00269-bim-archive-no-hardlink-and-source-edit-safe-v1

Checked in this session: ruff on the archive command and its four test files is clean, mypy on src/tools is clean (464 files). This settles the check that Bob could not run.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/3] | 🟡 | `restore_source` uses `os.path.lexists`, which returns False on any stat error, so an EIO on the claim reports "source vanished during removal" without naming the claim that still holds the source (reproduced: `.bim-claim-*.tmp` left in the folder, warning names only the source and the archived copy); treat only `FileNotFoundError` from `claim.lstat()` as gone, as `unlink_claim` does, otherwise report the retained claim | src/tools/bim/commands/archive_note/_source_claim.py:62 | 2 | ALICE, BLAKE, BOB |
| R2 | [2/3] | 🟡 | `bim archive` docs are now false: they still say the destination must support hard links, there is no copy fallback, and late replacements or open-handle edits "require further coordination"; rewrite for exclusive rename, source rescue and `.bim-claim-*.tmp` recovery | docs/source/tools/bim.rst:532 | general | ALICE, BLAKE |
| R3 | [1/3] | 🟠 | A file saved at the source after `source.rmdir()` and before `unlink_claim()` survives, but archive reports success without identifying the two versions. Check for a recreated source before reporting success and add a regression test using `_at_claim_unlink`. | src/tools/bim/commands/archive_note/archive_note.py:149 | 2 | BOB |
| R4 | [1/3] | 🟠 | `new_sibling(source)` runs outside the rescue error handler after unlink. An `OSError` from name generation reaches `_rollback_copy` and deletes the archived copy while the source is gone. Guard the entire rescue operation and test this failure. | src/tools/bim/commands/archive_note/_source_claim.py:96 | 2 | BOB |
| R5 | [1/3] | 🟠 | If unlink removes the claim and raises, then `claim.lstat()` fails transiently, the vanished-claim branch bypasses rescue and closes the handle containing the latest edit. Run rescue against the verified handle before returning that warning. Test both failures together. | src/tools/bim/commands/archive_note/archive_note.py:154 | 2 | BOB |
| R6 | [1/3] | 🟡 | New branches have no test: the step 7 hash-read failure ("cannot tell whether source changed", which must keep the archived copy), the failed unlink of the rescue sibling ("leftover copy at ..."), and the missing-libc-symbol or unsupported-platform `ENOTSUP` path at src/tools/bim/commands/archive_note/_exclusive_publish.py:50 | src/tools/bim/commands/archive_note/_source_claim.py:92 | 2 | ALICE |
| R7 | [1/3] | 🟡 | Simplification: `_remove_source` wraps a `try/except BaseException` inside a `try/finally`; merge them into one `try/except/else/finally` (move the `rescue_late_edit` return into `else`) to drop one nesting level with the same behavior | src/tools/bim/commands/archive_note/archive_note.py:131 | 2 | ALICE |
| R8 | [1/3] | 🟡 | Probe cleanup unconditionally removes both names even when exclusive creation or publication refused an existing file. Failure of the first unlink also skips the second. Track ownership and attempt both owned cleanups independently. | src/tools/bim/commands/archive_note/_source_claim.py:28 | 2 | BOB |
| R9 | [1/3] | 🟡 | Rescue creates the temporary file with `touch()` and reopens it for writing. Replace both operations with one exclusive `os.open` using mode `0o600` and wrap its descriptor with `os.fdopen`. This simplifies ownership and avoids reopening a replaced path. | src/tools/bim/commands/archive_note/_source_claim.py:116 | 2 | BOB |
| R10 | [1/3] | 🟡 | The fail-first replay collected zero tests because all three test modules failed collection. The publication tests import the new production module directly and through the safety helpers. Isolate implementation-specific imports so the six required behavioral tests collect against the original implementation. | tests/tools/bim/test_archive_note_publication.py:11 | general | BOB |
| R11 | [1/3] | 🟡 | A destination edit through an open handle after the rollback digest check can still be lost. The approved design explicitly excludes this pre-existing destination-side race from source ownership work. | src/tools/bim/commands/archive_note/archive_note.py:232 | general | BOB |
| R12 | [1/3] | 🟡 | Filesystems that change inode numbers during rename can retain an unreported destination after rollback. The design records this limitation and excludes guarantees for specific unverified filesystem implementations. | src/tools/bim/commands/archive_note/archive_note.py:206 | general | BOB |
| R13 | [1/3] | ⚪ | If `fsync` fails after the rescue copy was fully written, the `except OSError` branch deletes that copy, the only remaining one of the late edit once the handle closes; keep a fully copied sibling and name it in the warning | src/tools/bim/commands/archive_note/_source_claim.py:101 | 2 | ALICE |
| R14 | [1/3] | ⚪ | The test patches `bim.commands.archive_note.archive_note.os.link`, but `archive_note.py` no longer calls `os.link`; it works only because `os` is the shared module, so use `patch.object(os, "link", ...)` | tests/tools/bim/test_archive_note_safety.py:154 | 1 | ALICE |
| R15 | [1/3] | ⚪ | A hard kill (SIGKILL, SIGTERM, power loss) between the claim rename and the claim unlink leaves the note only as a hidden `.bim-claim-*.tmp`, possibly with an empty directory at the note's path. A late edit then exists only in that hidden file, nothing reports it, and a later `--undo` of that note fails with "destination already exists" because of the directory. Read from the code, not reproduced. | src/tools/bim/commands/archive_note/archive_note.py:137 | 2 | BLAKE |
| R16 | [1/3] | ⚪ | If the rescue copy of a late in-place edit cannot be written beside the source (full disk, quota, folder gone), the handle is closed and the edit is discarded with only a warning. No other location, such as the destination folder, is tried. | src/tools/bim/commands/archive_note/_source_claim.py:98 | 2 | BLAKE |
| R17 | [1/3] | ⚪ | On win32 no handle is kept, so an in-place write landing between the `_is_unchanged` digest and `unlink_claim`, through a handle that permits the rename, is lost with a success result. Read from the code, not run on Windows. | src/tools/bim/commands/archive_note/archive_note.py:134 | 2 | BLAKE |
| R18 | [1/3] | ⚪ | The bytes compared at removal are not necessarily the bytes archived: the digest and `find_by_location` read the file separately. A change and revert between those reads and the final check (A, B, A) publishes B and deletes A. | src/tools/bim/commands/archive_note/archive_note.py:70 | 2 | BLAKE |
| R19 | [1/3] | ⚪ | `_delete_held_path` calls the delete use case on the placeholder directory, a call that is meant to fail and removes nothing. The real removal is `unlink_claim`, so tests that fault the delete of `source` no longer fault the operation that removes the note. | src/tools/bim/commands/archive_note/archive_note.py:164 | 2 | BLAKE |
| R20 | [1/3] | ⚪ | Unverified: no test exercises a real filesystem without hard links; the tests fake the `os.link` failure and rename on the host filesystem. If `renamex_np(RENAME_EXCL)` is unsupported on a macOS exFAT or SMB volume, archive there still fails as before (source kept). I could not probe this because the warden hook blocked `hdiutil` and `mount`. | src/tools/bim/commands/archive_note/_exclusive_publish.py:46 | 1 | BLAKE |
| R21 | [1/3] | ⚪ | Cannot statically verify the lint and type-check acceptance criteria. Run `uv run ruff check src/tools/bim/commands/archive_note/ tests/tools/bim/test_archive_note*.py` and `uv run mypy src/tools/`. | N/A | 2 | BOB |

## Alice

[ALICE] 🟡 `bim archive` docs are now false: they still say the destination must support hard links, there is no copy fallback, and late replacements or open-handle edits "require further coordination"; rewrite for exclusive rename, source rescue and `.bim-claim-*.tmp` recovery | File: docs/source/tools/bim.rst:532 | Task: general
[ALICE] 🟡 `restore_source` uses `os.path.lexists`, which returns False on any stat error, so an EIO on the claim reports "source vanished during removal" without naming the claim that still holds the source (reproduced: `.bim-claim-*.tmp` left in the folder, warning names only the source and the archived copy); treat only `FileNotFoundError` from `claim.lstat()` as gone, as `unlink_claim` does, otherwise report the retained claim | File: src/tools/bim/commands/archive_note/_source_claim.py:62 | Task: 2
[ALICE] 🟡 New branches have no test: the step 7 hash-read failure ("cannot tell whether source changed", which must keep the archived copy), the failed unlink of the rescue sibling ("leftover copy at ..."), and the missing-libc-symbol or unsupported-platform `ENOTSUP` path at src/tools/bim/commands/archive_note/_exclusive_publish.py:50 | File: src/tools/bim/commands/archive_note/_source_claim.py:92 | Task: 2
[ALICE] 🟡 Simplification: `_remove_source` wraps a `try/except BaseException` inside a `try/finally`; merge them into one `try/except/else/finally` (move the `rescue_late_edit` return into `else`) to drop one nesting level with the same behavior | File: src/tools/bim/commands/archive_note/archive_note.py:131 | Task: 2
[ALICE] ⚪ If `fsync` fails after the rescue copy was fully written, the `except OSError` branch deletes that copy, the only remaining one of the late edit once the handle closes; keep a fully copied sibling and name it in the warning | File: src/tools/bim/commands/archive_note/_source_claim.py:101 | Task: 2
[ALICE] ⚪ The test patches `bim.commands.archive_note.archive_note.os.link`, but `archive_note.py` no longer calls `os.link`; it works only because `os` is the shared module, so use `patch.object(os, "link", ...)` | File: tests/tools/bim/test_archive_note_safety.py:154 | Task: 1

R1: fail
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: fail
R10: pass
R11: pass
R12: pass
R13: pass

Note: 233 tests passed (five archive and mutation-failure test files, macOS only).

## Blake

[BLAKE] 🟡 A transient error on the claim file hides the latest edit under an unreported name. `os.path.lexists` returns False on any OSError, so `restore_source` treats the claim as gone, leaves it unrestored and reports "source vanished during removal ... kept copy at {dest}". Reproduced in a temp dir (source edited in place before the rename, `os.lstat` on the claim raising EIO): the edit survives only in `.bim-claim-<hex>.tmp`, `dest` holds the older version, and the warning never names the claim. This breaks "the warning names the paths that hold each version". Line 67 has the same test. | File: src/tools/bim/commands/archive_note/_source_claim.py:62 | Task: 2
[BLAKE] 🟡 The user docs contradict the new behavior. They still say the destination must support hard links, that publication fails without them with "no copy fallback", and that replacement after the final check and edits through an open handle "require further coordination". The docs also never mention the `.bim-claim-*` files a user may have to recover from. | File: docs/source/tools/bim.rst:532 | Task: general
[BLAKE] ⚪ A hard kill (SIGKILL, SIGTERM, power loss) between the claim rename and the claim unlink leaves the note only as a hidden `.bim-claim-*.tmp`, possibly with an empty directory at the note's path. A late edit then exists only in that hidden file, nothing reports it, and a later `--undo` of that note fails with "destination already exists" because of the directory. Read from the code, not reproduced. | File: src/tools/bim/commands/archive_note/archive_note.py:137 | Task: 2
[BLAKE] ⚪ If the rescue copy of a late in-place edit cannot be written beside the source (full disk, quota, folder gone), the handle is closed and the edit is discarded with only a warning. No other location, such as the destination folder, is tried. | File: src/tools/bim/commands/archive_note/_source_claim.py:98 | Task: 2
[BLAKE] ⚪ On win32 no handle is kept, so an in-place write landing between the `_is_unchanged` digest and `unlink_claim`, through a handle that permits the rename, is lost with a success result. Read from the code, not run on Windows. | File: src/tools/bim/commands/archive_note/archive_note.py:134 | Task: 2
[BLAKE] ⚪ The bytes compared at removal are not necessarily the bytes archived: the digest and `find_by_location` read the file separately. A change and revert between those reads and the final check (A, B, A) publishes B and deletes A. | File: src/tools/bim/commands/archive_note/archive_note.py:70 | Task: 2
[BLAKE] ⚪ `_delete_held_path` calls the delete use case on the placeholder directory, a call that is meant to fail and removes nothing. The real removal is `unlink_claim`, so tests that fault the delete of `source` no longer fault the operation that removes the note. | File: src/tools/bim/commands/archive_note/archive_note.py:164 | Task: 2
[BLAKE] ⚪ Unverified: no test exercises a real filesystem without hard links; the tests fake the `os.link` failure and rename on the host filesystem. If `renamex_np(RENAME_EXCL)` is unsupported on a macOS exFAT or SMB volume, archive there still fails as before (source kept). I could not probe this because the warden hook blocked `hdiutil` and `mount`. | File: src/tools/bim/commands/archive_note/_exclusive_publish.py:46 | Task: 1

B1: fail
B2: pass
B3: pass
B4: pass
B5: fail
B6: pass
B7: pass
B8: pass
B9: pass
B10: pass
B11: pass
B12: pass
B13: pass
B14: pass
B15: pass
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

FIX:
- [BOB] 🟠 A file saved at the source after `source.rmdir()` and before `unlink_claim()` survives, but archive reports success without identifying the two versions. Check for a recreated source before reporting success and add a regression test using `_at_claim_unlink`. | File: src/tools/bim/commands/archive_note/archive_note.py:149 | Task: 2
- [BOB] 🟠 `new_sibling(source)` runs outside the rescue error handler after unlink. An `OSError` from name generation reaches `_rollback_copy` and deletes the archived copy while the source is gone. Guard the entire rescue operation and test this failure. | File: src/tools/bim/commands/archive_note/_source_claim.py:96 | Task: 2
- [BOB] 🟠 If unlink removes the claim and raises, then `claim.lstat()` fails transiently, the vanished-claim branch bypasses rescue and closes the handle containing the latest edit. Run rescue against the verified handle before returning that warning. Test both failures together. | File: src/tools/bim/commands/archive_note/archive_note.py:154 | Task: 2
- [BOB] 🟡 `os.path.lexists()` treats inspection errors as absence. A transient filesystem error can leave the source under its hidden claim name without reporting that recovery path. Use `lstat()` and distinguish `FileNotFoundError` from other errors. | File: src/tools/bim/commands/archive_note/_source_claim.py:63 | Task: 2
- [BOB] 🟡 Probe cleanup unconditionally removes both names even when exclusive creation or publication refused an existing file. Failure of the first unlink also skips the second. Track ownership and attempt both owned cleanups independently. | File: src/tools/bim/commands/archive_note/_source_claim.py:28 | Task: 2
- [BOB] 🟡 Rescue creates the temporary file with `touch()` and reopens it for writing. Replace both operations with one exclusive `os.open` using mode `0o600` and wrap its descriptor with `os.fdopen`. This simplifies ownership and avoids reopening a replaced path. | File: src/tools/bim/commands/archive_note/_source_claim.py:116 | Task: 2
- [BOB] 🟡 The fail-first replay collected zero tests because all three test modules failed collection. The publication tests import the new production module directly and through the safety helpers. Isolate implementation-specific imports so the six required behavioral tests collect against the original implementation. | File: tests/tools/bim/test_archive_note_publication.py:11 | Task: general

VERIFY:
- [BOB] ⚪ Cannot statically verify the lint and type-check acceptance criteria. Run `uv run ruff check src/tools/bim/commands/archive_note/ tests/tools/bim/test_archive_note*.py` and `uv run mypy src/tools/`. | File: N/A | Task: 2

KNOWN:
- [BOB] 🟡 A destination edit through an open handle after the rollback digest check can still be lost. The approved design explicitly excludes this pre-existing destination-side race from source ownership work. | File: src/tools/bim/commands/archive_note/archive_note.py:232 | Task: general
- [BOB] 🟡 Filesystems that change inode numbers during rename can retain an unreported destination after rollback. The design records this limitation and excludes guarantees for specific unverified filesystem implementations. | File: src/tools/bim/commands/archive_note/archive_note.py:206 | Task: general

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: fail
R10: fail
R11: pass
R12: pass
R13: pass
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 21 findings
Tests: 12046 passed, 0 failed, 17 skipped (reused from last-verification.json at a4442b1)
