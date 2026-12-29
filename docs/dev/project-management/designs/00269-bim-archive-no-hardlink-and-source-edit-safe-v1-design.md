# Design: bim archive and undo without hard links, keeping source edits

## Architecture fit

Everything stays in the bim tool's command layer. `CommandArchiveNote` still returns `CommandResult`; CLI and registered actions are unchanged. The library (`MarkdownZettelRepository.delete`, `atomic_write`) is not changed.

Constraint that shapes the design: the existing tests inject removal failures on `Path.unlink(<source path>)` and must pass unchanged, so `DeleteZettelUseCase` must still run against the source path. A replaced source can only survive if archive first moves it away by rename. Both hold when archive claims the source by rename and then occupies the source path with an empty directory: the delete still runs against that path, can never remove a file, and no writer can put one there while it is held.

## Module placement

- New: `src/tools/bim/commands/archive_note/_exclusive_publish.py` (exclusive publication).
- Edit: `src/tools/bim/commands/archive_note/archive_note.py` (source claim and restore; publication and rollback use the helper).
- New: `tests/tools/bim/test_archive_note_publication.py`.
- Edit: `tests/tools/bim/test_archive_note_safety.py`. Deliberate contract change: `test_unsupported_hard_links_keep_source_and_clean_staging` must also patch `_exclusive_publish._rename_exclusive` to raise `OSError`, so it tests a filesystem with neither primitive. Its assertions stay. The extra fault tests (see Test strategy) go in this file.
- Edit: `CHANGELOG.md`.

## Interfaces & contracts

`_exclusive_publish.py`:

```python
def publish_exclusive(source: Path, dest: Path) -> None
def _rename_exclusive(source: Path, dest: Path) -> None
```

`publish_exclusive` gives `dest` the complete content of `source` and never overwrites. It calls `os.link(source, dest, follow_symlinks=False)`. `FileExistsError` propagates. On any other `OSError` it calls `_rename_exclusive`; if that raises `FileExistsError` it propagates, and on any other `OSError` the original link error is raised (`raise link_error from rename_error`). `source` may or may not exist afterwards, so callers that want it gone call `source.unlink(missing_ok=True)`.

`_rename_exclusive` is an atomic rename that fails on an existing destination:

- `win32`: `os.rename`.
- `darwin`: `ctypes.CDLL(None, use_errno=True).renamex_np(bytes, bytes, 0x00000004)` (`RENAME_EXCL`).
- `linux`: `renameat2(-100, bytes, -100, bytes, 1)` (`AT_FDCWD`, `RENAME_NOREPLACE`).
- any other platform, or a C library without the symbol: `OSError(errno.ENOTSUP, ...)`.
- non-zero return: `raise OSError(err, os.strerror(err), str(source), None, str(dest))`, so `EEXIST` becomes `FileExistsError`.

It never falls back to `O_EXCL` create-and-write or a placeholder plus `os.replace`: both expose a partial note.

`archive_note.py`:

- `_publish_copy` calls `publish_exclusive(staged, dest)`. `FileExistsError` still maps to `destination already exists: {dest}`. The returned `_FileSnapshot` is taken from `staged` before publication, as today. On non-`win32`, `_move_note` holds `staged` open for binary read from before publication until removal and rollback are done, so that the published inode cannot be freed and reused by another file (the hard link used to guarantee this; the rename fallback does not).
- `_remove_published_copy` restores with `publish_exclusive(recovered, dest)` in place of `os.link`, and uses `recovered.unlink(missing_ok=True)`.
- `execute` takes `original = _FileSnapshot(path.lstat(), _digest(path))`. `lstat` so that a symlinked source is identified by the link that gets renamed.
- New `def _remove_source(self, zettel: Zettel, source: Path, original: _FileSnapshot, dest: Path) -> str | None`, called in `_move_note` in place of the recheck and delete, inside the existing `try`/`except OSError`/`else`. Three outcomes: `None` (source gone, its bytes are the ones archive read; `moved = True`); raises (nothing was removed; `_move_note` calls `_rollback_copy` for an `OSError` as today); a warning string (an edit landed after verification and was rescued; `moved = False`, the archived copy is kept, never rolled back). No claim directory.

Every temporary name is a sibling in `source.parent`: `source.parent / f".bim-claim-{secrets.token_hex(8)}"` plus `.tmp` (claim), `.probe`, `.probe2`. A sibling keeps a relative symlink resolving as before.

`_remove_source`, in this order:

1. Probe the source filesystem: create the `.probe` file, `publish_exclusive(probe, probe2)`; in a `finally`, `unlink(missing_ok=True)` both. A failure raises `OSError(f"cannot remove {source}: {exc}")` with the source untouched.
2. On non-`win32`, open `source` for binary read; close it in an outer `finally` that suppresses `OSError` from `close`. `source.rename(claim)`, inside the protected region of the failure handling. A failure raises `OSError(f"cannot remove {source}: {exc}")`.
3. Hold the path: `source.mkdir()`. `FileExistsError` means a new file took the path: raise `OSError(f"source changed before removal: {source}")`.
4. `zettel.get_data().file_path = str(source)` (the delete targets exactly the held path), then `DeleteZettelUseCase(self.repo).execute(zettel)`. An `OSError` whose `errno` is `EISDIR`, `EPERM` or `EACCES` is the expected refusal to unlink a directory and is ignored. Every other exception propagates. (A real permission problem in the folder already failed at step 2.)
5. Verify: `os.path.samestat(claim.lstat(), original.identity)`, on non-`win32` `os.path.samestat(os.fstat(handle.fileno()), claim.stat())` (the handle is bound to the claimed file, or to its target for a symlink), and `_digest(claim) == original.digest`. Else raise `OSError(f"source changed before removal: {source}")`.
6. `source.rmdir()` (skipped if the path is no longer a directory), then `claim.unlink()`. An `OSError` from the unlink with `claim.lstat()` raising `FileNotFoundError` means the entry is gone: continue as success, never roll back. With the claim still present it is an ordinary removal error.
7. Non-`win32` only, rescue: hash the handle from offset 0. A digest different from `original.digest` means a write landed between verification and unlink. Write the handle's bytes to a new sibling `.tmp`, `publish_exclusive` it to `source`, then `unlink(missing_ok=True)` the sibling (give it `os.fstat(handle.fileno()).st_mode` before publishing), and return `source changed during removal: {source} holds the latest version, {dest} the earlier one`; if publication fails, keep the sibling and name it instead of `source`; if the sibling cannot be written, say `the latest edit could not be saved` and name `dest`. Every error in this step is caught here and turned into a warning naming `dest`: nothing after the unlink may reach `_rollback_copy`.

Failure handling, one `except BaseException` around steps 2 (the rename) to 6 that always re-raises. It covers a rename that moved the file and then raised, because it acts on what is on disk:

- If the hold was made and `source` is a directory, try `source.rmdir()`; an `OSError` here is swallowed, because the restore below then fails and reports the claim.
- If `os.path.lexists(claim)`: `publish_exclusive(claim, source)`, then `claim.unlink(missing_ok=True)`.
- If the claim was made (the rename returned), is now absent and was not restored, `_remove_source` returns `source vanished during removal: {source}; kept copy at {dest}` instead of raising, so the archived copy is never rolled back. A non-`OSError` is still re-raised.
- If `publish_exclusive` succeeded and only the claim unlink failed, the source is back: the added text is `leftover copy at {claim}`.
- If that restore fails (including `FileExistsError` from a newer file or a non-empty hold directory), keep the claim. When the first error is an `OSError`, raise `OSError(f"{first}. Source version retained at {claim}: {restore}")`; otherwise re-raise the first error with `add_note` naming the claim. The claim is never deleted when something else occupies the source path, whatever its digest: a writer that appended by path creates a file holding only the appended line.

Every conflict warning contains `source changed` and the source path. Errors raised by the delete use case keep their text byte-identical. A conflict found before the unlink removes the archived copy through `_rollback_copy`; after the unlink (step 7) the copy is kept.

Concurrency boundary: every write completed before the unlink survives, within the accepted limit below (step 5 catches it, or step 7 rescues it). A write through an old handle after step 7 is after removal. Accepted limit: a write that lands between steps 5 and 6 exists only in the open handle until step 7 writes it back, so a crash or a full disk inside that window loses it. Closing it needs the claim to be kept for ever, which would leave a hidden copy of every archived note in the vault. On Windows step 7 does not exist (not claimed).

Supported matrix:

| Host | Source filesystem | Destination filesystem | Behaviour | Claimed | Test |
|---|---|---|---|---|---|
| macOS, Linux | hard links | hard links | `os.link` | yes | existing tests |
| macOS, Linux | exclusive rename, no hard links | same | `renamex_np` / `renameat2` | yes | `os.link` fault tests |
| macOS, Linux | any | neither primitive | per-note failure, source kept | yes | edited safety test |
| macOS, Linux | neither primitive | any | per-note failure at the probe, source untouched | yes | new safety test |
| Windows | any | any | same steps with `os.rename` | no (not in CI) | none |

Rows are keyed on the primitive, not on a filesystem name: which real filesystems (exFAT, FAT32, SMB, NFS) offer exclusive rename or keep inode numbers across a rename was not verified. Where they do not, the outcome is a per-note failure with the source kept.

## Data flow

read snapshot, then stage copy in `dest.parent`, then `publish_exclusive(staged, dest)`, then `_remove_source` (probe, claim, hold, delete, verify, release, unlink claim), then on failure restore the source and `_rollback_copy`.

## Reuse inventory

- `_digest`, `_FileSnapshot`, `_rollback_copy`, `_remove_published_copy` in `archive_note.py`: reused.
- `atomic_write_text` (`buvis.pybase.filesystem`): overwrites by design, not usable for exclusive publication.
- Exclusive rename: nothing found, greps tried: `fcntl|flock|RENAME_EXCL|renameat2|renamex_np|O_EXCL`. The `O_EXCL` users (`sysup/runlog.py`, `create_zettel_use_case.py`) create then write, which exposes partial content.
- `os.link` move in `migrate_layout.py`: hard-link only.

## Alternatives considered

1. Smallest diff: only add an exclusive-rename fallback and recheck the digest again right before `unlink`. Rejected: check-then-unlink still destroys an edit that lands between the two.
2. Claim by rename and delete the claimed path (`data.file_path = claim`). Cleaner, but the existing tests inject failures on the source path and would stop exercising removal failures, which the PRD forbids.
3. Claim by rename, then delete the now-absent source path and accept `FileNotFoundError`. Rejected: a file saved to that path between the two calls would be deleted.
4. Chosen: claim by rename plus a directory holding the source path. The extra size over 1 closes the loss window; over 3 it removes the last one.

## Risks & edge cases

- A crash between claim and unlink leaves the note in `.bim-claim-*.tmp` and possibly an empty directory at the source path. Nothing is lost; recovery is manual.
- A writer that saves while the path is held gets an error (the path is a directory) instead of a silent loss. Deleting that directory and writing a file between steps 3 and 4 would take a deliberate act; it is not defended.
- The source path is absent between the rename and the `mkdir`. A file created there is never overwritten and the claim is kept and reported.
- The accepted limit under Concurrency boundary.
- A rollback of one move (`_remove_published_copy`) can rename another move's hold directory when an archive and an undo of the same note run at once; `os.link` refuses a directory and the exclusive rename puts it back. Loss needs a third writer saving inside that gap. Not defended: it takes a lock shared by both moves.
- Unchanged from 00266, outside this PRD: `_remove_published_copy` can lose an edit made to the destination through an open handle during rollback; a `ValueError` or `KeyboardInterrupt` from the delete leaves the published copy beside the restored source; the source is parsed and hashed by two separate reads.
- On filesystems whose inode numbers change on rename, verification reports a conflict and keeps the source, and `_rollback_copy` cannot identify the published copy, so it stays at the destination.
- Likely next changes: the same publication for `bim doc` migration (the helper stays private to archive_note until a second caller exists); Windows CI.

## Test strategy outline

Real `MarkdownZettelRepository`, real files. Faults:

- Hard links unsupported: `os.link` raises `OSError(errno.ENOTSUP, ...)` (archive and undo).
- Destination race: the `os.link` fake writes the destination only when its second argument is the destination, then raises `ENOTSUP`.
- Source edits: inject once at the first of `Path.rename(source, ...)` or `Path.unlink(source)`, so the fault lands after the read on both old and new code. Replacement (`os.replace` of a sibling onto source) goes before the real call. In-place write uses a handle opened before the run and writes at the same point. Assert the latest bytes are at the source and no archived copy remains (the in-place write lands before the delete call returns, so step 5 catches it).
- Batch: after the real `rename` of the first note (or before its `unlink`), write a new file at that source; assert the new bytes are at source, later notes are archived, and the warning contains the source path.

All six fail on today's code.

Extra tests in `test_archive_note_safety.py`, one per remaining path: source filesystem with neither primitive (no debris left); relative symlink source; append by path between rename and `mkdir` (claim retained and named); `claim.unlink` failure (source restored, copy rolled back); unlink that removes the claim and then raises (archive copy kept); write through an old handle just before the unlink (rescued to the source); non-empty hold directory (claim retained and named); `KeyboardInterrupt` from the delete call (source restored, exception escapes).

## Review log

dispatch 1 (claude): cardinal-sin 0, blocker 4, non-blocker 7, question 2
- blockers B1-B4 fixed: safety test contract, rollback invariant, claim gap and retained claim, source filesystem probe.
- non-blockers N1-N7 (relative symlink restore, interrupt masking, claim-setup error path, conflict text, link error reason, handle close order, untested paths): folded into the contracts while fixing the blockers.
- question Q1: which real macOS filesystem lacks hard links and supports RENAME_EXCL - not verified (hdiutil blocked); matrix says so.
- question Q2: whether inode numbers survive rename there - not verified; the outcome is a safe per-note failure.
dispatch 2 (codex): cardinal-sin 1, blocker 8, non-blocker 4, question 1
- fixed by removing the post-unlink rescue and held handle: late-edit-only-in-handle (cardinal), rollback after unlink, handle bound to another file, Windows final digest, verification boundary now stated (question).
- fixed: finally ordering and hold release, probe cleanup.
- rejected: directory occupation can be undone only by another process deliberately removing our directory; the delete seam on the claim would stop the existing tests injecting removal failures (PRD: they pass unchanged).
- out of scope, recorded under Risks: destination edit during rollback (00266 behaviour) and the two-read snapshot (today's code).
- non-blockers (after-identity-check test timing, identity change on rename, errno refusal, duplicate on exceptional exit): the middle two and the last are recorded above; the first concerns an existing test the PRD freezes.
dispatch 3 (codex): cardinal-sin 0, blocker 3, non-blocker 0, question 0
- after this dispatch, unverified: ambiguous claim unlink fixed (step 6); edit between verify and unlink rescued again (step 7, bound handle, no rollback); concurrent archive plus undo recorded under Risks, not fixed.
- result of this run: failed (open cardinal sins/blockers).

Second run (one permitted re-invocation).
dispatch 1 (claude): cardinal-sin 0, blocker 0, non-blocker 5, question 0
- apply at implementation: (1) a claim that was made, is now absent and was not restored is never rolled back; warn naming dest. (2) suppress OSError on handle close; say "latest edit could not be saved" when the rescue write fails; unlink the rescue sibling after publishing. (3) after a successful restore publish, a failing claim unlink reports only "leftover copy at {claim}". (4) `_remove_source` takes `dest: Path` last; the rollback sentence covers only conflicts found before the unlink; "survives in normal operation" is bounded by the accepted limit. (5) give the rescue sibling the source mode (`os.fstat(handle).st_mode`).
dispatch 2 (codex): cardinal-sin 0, blocker 2, non-blocker 2, question 1
- blockers fixed: claim rename inside the protected region; staged inode pinned by an open handle. Question fixed: delete bound to the held path. The queued dispatch 1 items are now in the contracts.
- non-blockers kept: probe and claim names are random 64-bit, an occupant is not realistic; a retained destination on unstable-inode filesystems may go unreported.
dispatch 3 (codex): cardinal-sin 0, blocker 0, non-blocker 0, question 0
