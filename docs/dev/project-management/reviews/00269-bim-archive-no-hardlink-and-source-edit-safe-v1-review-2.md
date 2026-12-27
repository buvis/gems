---
prd: docs/dev/project-management/prds/wip/00269-bim-archive-no-hardlink-and-source-edit-safe-v1.md
review: 2
date: 2026-12-27
head_sha: 77c999cfb20805aaa49c74dd7b9303b6cf725f25
codex_thread_id: 01a2b72e-d123-7a10-b1d5-a2aeb2dca5b8
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: f94c6bc9
  carl: 6b75a21a
---

# Review: 00269-bim-archive-no-hardlink-and-source-edit-safe-v1

Diff range: `d2fa4f80ba57c425ed8db464c4ad549941c0143a..77c999cfb20805aaa49c74dd7b9303b6cf725f25`

codex_rung_guard: not fired

Carl: unavailable. The runner exited 1 twice (first run and the one retry): copilot reports that the model gemini-3.8-flash is not available.

Bob ran on an inlined prompt: the context, the rework diff without the project-management files, and the full archive command files at HEAD.

## Review Summary

Reviewed: 5 completed tasks (incremental: the cycle 1 rework, tasks 3, 4 and 5)
PRDs checked: 00269-bim-archive-no-hardlink-and-source-edit-safe-v1

Checked in this session: ruff on the archive command and four of its test files is clean, mypy on src/tools is clean (464 files). Fail-first replay: 6 touched tests ran, all 6 failed against the base.

Consolidation: the script kept the finding about the vanished-claim branch as two rows, one from ALICE and one from BOB. Both name archive_note.py:158, the same defect and the same fix, so they are merged by hand into R2.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🔴 | Rework regression that loses the note. If `claim.unlink()` removes the file and raises, and `claim.lstat()` keeps failing with a non-FileNotFoundError, `is_gone` returns False both times in `restore_source`. It raises OSError and `_move_note` rolls back the archived copy, leaving both source and archive folders empty while the warning says "Source version retained at .bim-claim-*.tmp". Reproduced in a temp dir with injected EIO; with the previous `lexists` check the archived copy survived. Roll back only when the claim is confirmed present; when its presence is unknown, keep `dest` and name both paths, and add a regression test for the persistent stat failure. | src/tools/bim/commands/archive_note/_source_claim.py:78 | 3 | ALICE, BOB |
| R2 | [2/3] | 🟡 | The vanished-claim branch bypasses `_check_removed`. Combining a recreated source with the transient unlink and stat failures produces a misleading `source vanished` warning. Reuse `_check_removed` for verified removals and test both faults together. | src/tools/bim/commands/archive_note/archive_note.py:158 | 4 | ALICE, BOB |
| R3 | [1/3] | 🟠 | The vanished-claim branch rescues the handle even when `_is_unchanged` never verified its identity. A replacement between opening and renaming the source can leave the handle bound to a different file. Track successful verification and restrict late-edit rescue to the verified handle. | src/tools/bim/commands/archive_note/archive_note.py:158 | 4 | BOB |
| R4 | [1/3] | 🟡 | Simplification: `is_gone` has a redundant `except OSError: return False` before an identical `return False`, and `unlink_claim` repeats the same "only FileNotFoundError means gone" logic inline. Reduce `is_gone` to one `return False` after `except OSError: pass`, and write the `unlink_claim` handler as `if not is_gone(claim): raise`. | src/tools/bim/commands/archive_note/_source_claim.py:38 | 3 | ALICE |
| R5 | [1/3] | 🟡 | When a late edit is rescued but a newer file already occupies the source path, the warning calls the rescued file "the latest version". It gives the source only as "could not be restored", not as holding a third and newer version, so a user who trusts the label can overwrite the newest text | src/tools/bim/commands/archive_note/_source_claim.py:119 | general | BLAKE |
| R6 | [1/3] | 🟡 | `_check_removed` reports a source change when `source.lstat()` fails with `EIO` or `EACCES`. Preserve the inspection error and report that the source could not be checked. Add a test that confirms the destination survives. | src/tools/bim/commands/archive_note/archive_note.py:207 | 4 | BOB |
| R7 | [1/3] | 🟡 | The revised documentation promises restoration to the source path and warnings naming two versions. An occupied source can leave the rescued edit in a sibling, and an early conflict can roll back the destination. Describe these outcomes separately. | docs/source/tools/bim.rst:565 | 5 | BOB |
| R8 | [1/3] | ⚪ | The delete call unlinks whatever is at the source path without a check and is only expected to fail on the holding directory. If another process (for example a sync client) removes that empty directory and writes a file there between mkdir and the call, the new file is deleted and success is reported (narrow window, found by reading the code) | src/tools/bim/commands/archive_note/archive_note.py:148 | general | BLAKE |
| R9 | [1/3] | ⚪ | The publication tests fake os.link failure on the test host's own filesystem, so the exclusive-rename fallback is not shown to work on any real filesystem without hard links (exFAT, FAT, SMB). I could not check it either: creating a disk image was blocked by the warden hook | tests/tools/bim/test_archive_note_publication.py:74 | general | BLAKE |

### Auto-dismissed (ledger)

- [BLAKE] 🟡 On Windows no handle is kept on the source, so there is no late-edit rescue. An in-place write through a delete-sharing handle, landing between the digest check and the claim unlink, is lost and the move reports success. (src/tools/bim/commands/archive_note/archive_note.py:135) - single-voice
- [BLAKE] ⚪ A hard kill or power loss between the claim rename and the unlink leaves the note under a non-.md .bim-claim-*.tmp name, possibly with an empty directory at its path. (src/tools/bim/commands/archive_note/archive_note.py:138) - single-voice

## Alice

[ALICE] 🔴 Rework regression that loses the note. If `claim.unlink()` removes the file and raises, and `claim.lstat()` keeps failing with a non-FileNotFoundError, `is_gone` returns False both times in `restore_source`. It raises OSError and `_move_note` rolls back the archived copy, leaving both source and archive folders empty while the warning says "Source version retained at .bim-claim-*.tmp". Reproduced in a temp dir with injected EIO; with the previous `lexists` check the archived copy survived. Roll back only when the claim is confirmed present; when its presence is unknown, keep `dest` and name both paths, and add a regression test for the persistent stat failure. | File: src/tools/bim/commands/archive_note/_source_claim.py:78 | Task: 3
[ALICE] 🟡 Simplification: `is_gone` has a redundant `except OSError: return False` before an identical `return False`, and `unlink_claim` repeats the same "only FileNotFoundError means gone" logic inline. Reduce `is_gone` to one `return False` after `except OSError: pass`, and write the `unlink_claim` handler as `if not is_gone(claim): raise`. | File: src/tools/bim/commands/archive_note/_source_claim.py:38 | Task: 3
[ALICE] ⚪ The vanished-claim branch repeats the rescue expression of `_check_removed` but skips its source-exists check. A file saved at the source when the claim has vanished is reported only as "source vanished during removal", with no word of a newer version (read from the code, not reproduced). Calling `_check_removed` there fixes both. | File: src/tools/bim/commands/archive_note/archive_note.py:158 | Task: 4

R1: pass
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

## Blake

[BLAKE] 🟡 On Windows no handle is kept on the source, so there is no late-edit rescue. An in-place write through a delete-sharing handle, landing between the digest check and the claim unlink, is lost and the move reports success. The must-have says in-place edits survive; bim.rst documents "not on Windows" (found by reading the code, not run on Windows) | File: src/tools/bim/commands/archive_note/archive_note.py:135 | Task: general
[BLAKE] 🟡 When a late edit is rescued but a newer file already occupies the source path, the warning calls the rescued file "the latest version". It gives the source only as "could not be restored", not as holding a third and newer version, so a user who trusts the label can overwrite the newest text | File: src/tools/bim/commands/archive_note/_source_claim.py:119 | Task: general
[BLAKE] ⚪ The delete call unlinks whatever is at the source path without a check and is only expected to fail on the holding directory. If another process (for example a sync client) removes that empty directory and writes a file there between mkdir and the call, the new file is deleted and success is reported (narrow window, found by reading the code) | File: src/tools/bim/commands/archive_note/archive_note.py:148 | Task: general
[BLAKE] ⚪ A hard kill or power loss between the claim rename and the unlink leaves the note under a non-.md .bim-claim-*.tmp name, possibly with an empty directory at its path. A rerun only says "doesn't exist", and recovery is manual (documented in bim.rst) | File: src/tools/bim/commands/archive_note/archive_note.py:138 | Task: general
[BLAKE] ⚪ The publication tests fake os.link failure on the test host's own filesystem, so the exclusive-rename fallback is not shown to work on any real filesystem without hard links (exFAT, FAT, SMB). I could not check it either: creating a disk image was blocked by the warden hook | File: tests/tools/bim/test_archive_note_publication.py:74 | Task: general

B1: fail
B2: pass
B3: pass
B4: pass
B5: pass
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
- [BOB] 🔴 Persistent `lstat` errors after an unlink that removed the claim and raised can delete the last copy. Both `is_gone` calls return false, restoration fails, and `_rollback_copy` removes the destination. Distinguish an unknown claim state from confirmed presence. Keep the destination and rescue the verified handle when removal is uncertain. Add a regression test with repeated `EIO` errors. | File: src/tools/bim/commands/archive_note/_source_claim.py:79 | Task: 3
- [BOB] 🟠 The vanished-claim branch rescues the handle even when `_is_unchanged` never verified its identity. A replacement between opening and renaming the source can leave the handle bound to a different file. Track successful verification and restrict late-edit rescue to the verified handle. | File: src/tools/bim/commands/archive_note/archive_note.py:158 | Task: 4
- [BOB] 🟡 The vanished-claim branch bypasses `_check_removed`. Combining a recreated source with the transient unlink and stat failures produces a misleading `source vanished` warning. Reuse `_check_removed` for verified removals and test both faults together. | File: src/tools/bim/commands/archive_note/archive_note.py:158 | Task: 4
- [BOB] 🟡 `_check_removed` reports a source change when `source.lstat()` fails with `EIO` or `EACCES`. Preserve the inspection error and report that the source could not be checked. Add a test that confirms the destination survives. | File: src/tools/bim/commands/archive_note/archive_note.py:207 | Task: 4
- [BOB] 🟡 The revised documentation promises restoration to the source path and warnings naming two versions. An occupied source can leave the rescued edit in a sibling, and an early conflict can roll back the destination. Describe these outcomes separately. | File: docs/source/tools/bim.rst:565 | Task: 5

VERIFY:
- (none)

KNOWN:
- (none)

R1: fail
R2: pass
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

Verdict: 9 findings
Tests: 12052 passed, 0 failed, 17 skipped (reused from last-verification.json at 356a579)
