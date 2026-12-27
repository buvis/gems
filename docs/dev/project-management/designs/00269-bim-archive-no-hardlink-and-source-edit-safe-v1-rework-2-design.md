# Design: bim archive keeps the copy when the claim state is unknown (rework, cycle 2)

Source review: docs/dev/project-management/reviews/00269-bim-archive-no-hardlink-and-source-edit-safe-v1-review-2.md (head_sha 77c999cfb20805aaa49c74dd7b9303b6cf725f25)

## Architecture fit

Prior fix: the cycle 1 rework (`src/tools/bim/commands/archive_note/_source_claim.py`, `archive_note.py`, `docs/source/tools/bim.rst`, `tests/tools/bim/test_archive_note_removal.py`, `CHANGELOG.md`) replaced `os.path.lexists(claim)` with `is_gone(claim)`, which treats only `FileNotFoundError` as gone, so that a stat error no longer hides a claim that still holds the source. It regressed because the claim has three states and the code has two: every other stat error now means "present". The 🔴 row's evidence: "If `claim.unlink()` removes the file and raises, and `claim.lstat()` keeps failing with a non-FileNotFoundError, `is_gone` returns False both times in `restore_source`. It raises OSError and `_move_note` rolls back the archived copy, leaving both source and archive folders empty". The CRITICAL was introduced by that fix: "with the previous `lexists` check the archived copy survived".

All changes stay in the archive command's private modules. `CommandArchiveNote`, its `CommandResult`, the CLI and the registered actions are unchanged. This document replaces the restore and vanished-claim rules of the first design's "Failure handling" list; the rest of that design still holds.

## Module placement

- Edit `src/tools/bim/commands/archive_note/_source_claim.py`: `get_stat_error` replaces `is_gone`; `unlink_claim` and `restore_source` use it.
- Edit `src/tools/bim/commands/archive_note/archive_note.py`: `_remove_source` and `_check_removed`.
- Edit `tests/tools/bim/test_archive_note_removal.py`.
- Edit `docs/source/tools/bim.rst`: one sentence. No CHANGELOG change: the regression was never released, and the existing line covers the behaviour.

## Interfaces & contracts

Closes: "Rework regression that loses the note. If `claim.unlink()` removes the file and raises, and `claim.lstat()` keeps failing with a non-FileNotFoundError, `is_gone` returns False both times in `restore_source`."

Rule: the copy at `dest` is rolled back only when the note is known to be in the source folder: it was put back at `source`, or `claim.lstat()` succeeded, or the rename never happened and `source` is still the entry that archive read (same identity). In every other case `dest` stays.

`_source_claim.py`:

```python
def get_stat_error(path: Path) -> OSError | None
```

Calls `path.lstat()`. Returns `None` if that succeeds (the entry is there), else the `OSError`. A `FileNotFoundError` means the entry is gone; any other error means nobody can tell. Replaces `is_gone`, which is deleted.

```python
def unlink_claim(claim: Path) -> None
```

Unchanged behaviour. On an `OSError` from `claim.unlink()`: return if `get_stat_error(claim)` is a `FileNotFoundError`, else re-raise the unlink error.

```python
def restore_source(
    first: BaseException, claim: Path, source: Path, identity: os.stat_result, *, claimed: bool, held: bool
) -> str | None
```

Returns `None` when the note is known to be in the source folder, so the caller re-raises `first`. Returns a text in every other case, whatever the type of `first`. `identity` is `original.identity`. `prefix` below is `f"{first}. "` when `first` is an `OSError`, else empty. Steps:

1. If `held`, `source.rmdir()` with `OSError` suppressed (unchanged).
2. If `get_stat_error(claim)` is a `FileNotFoundError`, the claim does not exist. When `claimed`, return `f"source vanished during removal: {source}"`. When not `claimed`, call `source.lstat()`:
   - same file as `identity` (`os.path.samestat`): the source was left alone, return `None`.
   - another entry (a directory, a new file): return `f"{prefix}source changed before removal: {source}"`.
   - `FileNotFoundError`: return `f"source vanished during removal: {source}"`.
   - another `OSError` `error`: return `f"{prefix}cannot tell whether {source} still exists: {error}"`.
3. `publish_exclusive(claim, source)`. Do this also when the state is unknown.
4. If step 3 raises `OSError` `exc`, call `get_stat_error(claim)` again:
   - `FileNotFoundError`: as step 2.
   - another error `unsure`: the state is unknown. Return `f"{prefix}cannot tell whether {claim} still holds the source version of {source}: {unsure}"`.
   - `None` (present): `problem = f"Source version retained at {claim}: {exc}"`.
5. If step 3 succeeds, `claim.unlink(missing_ok=True)`; on `OSError` `problem = f"leftover copy at {claim}"`, else return `None`.
6. With a `problem`: raise `OSError(f"{first}. {problem}") from first` when `first` is an `OSError`, else `first.add_note(problem)` and return `None` (unchanged).

`archive_note.py`, `_remove_source`:

- Signature: `def _remove_source(self, zettel: Zettel, source: Path, original: _FileSnapshot, dest: Path, claim: Path) -> str | None`. `_move_note` computes `claim = new_sibling(source)` inside its outer `try`, before `_publish_copy`, so a failed name generation publishes nothing and has nothing to roll back.
- `probe_source_folder(source)` moves inside the outer protected `try`, as its first statement and before the inner `try` that opens and renames. Its error text is unchanged.
- `held = False` directly after the successful `source.rmdir()`, so recovery never removes a directory that bim did not make.
- New local `verified = False`, set to `True` directly after the `_is_unchanged` check passes and before the hold directory is removed. While it is `False`, bim has not tried to unlink the claim.
- The `except BaseException as first` body becomes: `lost = restore_source(first, claim, source, original.identity, claimed=claimed, held=held)`; if `lost is None`, `raise`. Otherwise, before looking at the type of `first`, `late = _check_removed(handle if verified else None, original.digest, source, dest)` and `warning = f"{lost}; kept copy at {dest}"`, followed by `f". {late}"` when `late` is not `None`. If `first` is an `OSError`, return `warning`; else `first.add_note(warning)` and `raise`. So an interrupt that lands after the unlink also saves a late edit. The handle is used only when verification bound it to the claimed file.
- `_remove_source` stays within 50 lines; put the two `late` / `warning` statements in a module function if it does not.

`_check_removed(handle: FileIO | None, digest: bytes, source: Path, dest: Path) -> str | None`, never raises `OSError`:

1. `rescue_late_edit` when `handle` is not `None`; return its warning if there is one (unchanged).
2. `error = get_stat_error(source)`. `FileNotFoundError`: return `None`. `None`: return `f"source changed during removal: {source} may hold a newer version, {dest} the earlier one"` (unchanged text). Any other error: return `f"cannot check {source} after removal: {error}. Kept copy at {dest}"`.

`rescue_late_edit`, `_is_unchanged`, `_rollback_copy`, `_remove_published_copy` and `publish_exclusive` are unchanged.

`docs/source/tools/bim.rst`, after "Rollback preserves a destination that was replaced or changed.": "If bim cannot tell whether the source still exists, it keeps the destination, and the warning names both paths."

## Data flow

A removal step fails, then `restore_source` tries to put the claim back. The state in the table is the decisive one: the first probe when it says "gone", else the probe after a failed publication.

| Claim | Put back | `dest` when `first` is an `OSError` | Result |
|---|---|---|---|
| present or unknown | yes | rolled back | `first`, plus "leftover copy" if only the claim unlink failed |
| present | no | rolled back | `first` plus retained claim |
| unknown | no | kept | "cannot tell" warning plus `_check_removed` |
| gone, rename had returned | no | kept | "source vanished" warning plus `_check_removed` |
| gone, rename had failed, source is the entry that was read | not needed | rolled back | `first` |
| gone, rename had failed, source gone, replaced or unknown | no | kept | matching warning plus `_check_removed` |

When `first` is not an `OSError` (an interrupt), `_move_note` does not catch it: `dest` is always kept, the text goes into a note on the exception, and the exception escapes.

## Reuse inventory

- `_check_removed` in `archive_note.py`: reused by the lost branch in place of its own copy of the rescue call. This closes the 🟡 row on the same line (a recreated source after a vanished claim).
- `rescue_late_edit`, `publish_exclusive`: reused unchanged.
- Test helpers `_at_claim_unlink`, `_edited_before_the_claim_unlink`, `_is_claim`, `_same_size_edit`, `_paths`, `_move`: reused.
- A three-state stat helper: nothing found, greps tried: `lexists|FileNotFoundError|def .*exists|lstat\(` in `src/lib/buvis/pybase/filesystem` and `src/tools/bim`.

## Alternatives considered

1. Smallest diff: go back to `os.path.lexists`. Rejected: it restores the cycle 1 finding, a claim that still holds the source is not named.
2. Smallest diff that closes the loss: raise a private `OSError` subclass from `restore_source` for the unknown state and skip `_rollback_copy` for it in `_move_note`. Rejected: a second channel for "keep dest" beside the returned warning, and the late edit in the handle would not be rescued.
3. Chosen: return a text whenever the note is not known to be in the folder. One channel, one rule, about the same size as 2.

## Risks & edge cases

- Unknown state with the claim still on disk: the note stays in two places, the claim and `dest`, and the warning names both. A duplicate is the price of not losing the note.
- Unknown state with a late edit: the verified handle is rescued to `source`; the claim, if it exists, holds the same bytes.
- An unverified handle is never rescued. bim unlinks the claim only after verification, so bim itself loses no edit by that. Accepted loss: another process deletes the claim before verification, and the source had an edit after the read; the open handle may then hold the last copy, but nothing proves that it is the claimed file.
- A successful `lstat` is trusted, also after a publication that failed with `ENOENT` (a network client with stale attributes could disagree). Not shown on any supported filesystem.
- Another process that deletes the source before the claim no longer makes bim delete the archived copy too.
- `get_stat_error` runs again after a failed publication, so an error that clears in between gives a known state.
- A failed `source.rmdir()` with an unknown claim makes `_check_removed` report the hold directory as a possible newer version. Accepted: `dest` is kept and named.
- Likely next changes: Windows CI (no handle, so only the source check runs) and a second caller in `bim doc` migration. Neither is boxed in.

## Test strategy outline

In `tests/tools/bim/test_archive_note_removal.py`, for archive and undo unless noted. The command tests fail on today's code, except `test_source_is_restored_when_the_claim_cannot_be_statted`, which pins a row of the table that today's code already obeys.

- `test_copy_is_kept_when_the_removed_claim_can_never_be_statted`: the claim unlink removes the file and raises `EIO`; every later `Path.lstat` of the claim raises `EIO`. `dest` keeps the note, the result is a failure, and the single warning says "cannot tell", names the claim, `source` and `dest`, and does not say "retained".
- `test_late_edit_is_rescued_when_the_removed_claim_can_never_be_statted`: the same with an in-place edit just before the unlink; `source` holds the latest bytes and `dest` the earlier ones.
- `test_file_saved_at_the_source_is_reported_when_the_claim_vanished`: a transient stat error after the unlink plus a new file at `source`; the warning contains "source vanished" and "may hold a newer version", and the new file is untouched.
- `test_copy_is_kept_when_the_source_vanished_before_the_claim`: another process deletes `source` after publication and before the open; `dest` is kept and the warning says "source vanished". Second case: it deletes the whole source folder, so the probe itself fails.
- `test_copy_is_kept_when_a_directory_replaced_the_source`: another process puts a directory at `source` before the open; `dest` is kept, the directory stays, and the warning says "source changed".
- `test_interrupt_after_the_claim_unlink_saves_a_late_edit`: an in-place edit, then the unlink takes effect and raises `KeyboardInterrupt`; the same exception escapes with a note, `source` holds the latest bytes and `dest` the earlier ones.
- `test_directory_made_after_the_hold_is_not_removed`: an empty directory appears at `source` just before a failing claim unlink; it stays, and the retained claim is named.
- `test_failed_name_generation_publishes_nothing`: `new_sibling` raises `OSError` in `_move_note`; `source` is untouched and `dest` is absent.
- `test_source_is_restored_when_the_claim_cannot_be_statted`: the claim unlink raises without removing, every later `Path.lstat` of the claim raises `EIO`, and publication works; `source` is back, `dest` is rolled back, and no claim file is left.
- `test_unverified_handle_is_never_rescued`: another file replaces `source` between the open and the rename, the replaced file is then edited through an old handle, and the claim disappears before verification; `source` is not created from the replaced file, and `dest` is kept.
- `test_source_that_cannot_be_checked_after_removal_is_reported`: a direct call of `_check_removed` with `Path.lstat` raising `EIO` returns the "cannot check" text with `dest`.
- `test_restore_names_the_claim_that_cannot_be_statted`: deliberate contract change. It pinned the raise that caused the loss; `restore_source` must now return a text that names the claim. A second case, with the claim present and publication failing, must still raise "Source version retained at".

Then the whole archive test set: `tests/tools/bim/test_archive_note.py` (unchanged), `test_archive_note_publication.py`, `test_archive_note_safety.py`, `test_archive_note_removal.py`; `ruff check` on the changed files; `mypy src/tools/`.

## Review log

dispatch 1 (claude): cardinal-sin 0, blocker 1, non-blocker 3, question 1
- blocker fixed: an absent claim with a failed rename keeps `dest` unless `source` is confirmed; the probe follows the same rule.
- non-blockers folded in while fixing it: uniform return of `restore_source`, a test for the "unknown, put back" row, the accepted loss named under Risks.
- question recorded under Risks: a successful `lstat` is trusted.
dispatch 2 (codex): cardinal-sin 0, blocker 3, non-blocker 5, question 0
- blockers fixed: the claim name is made before publication; a late edit is rescued before the exception type is looked at; a source that was not renamed counts only with the identity that archive read.
- non-blockers folded in: decisive probe and interrupts in the table, `held` cleared after the hold is removed, probe test that makes the probe fail, warning text that must admit the uncertainty.
dispatch 3 (codex): cardinal-sin 0, blocker 3, non-blocker 3, question 1
- OPEN blocker 1: a restored claim need not contain the original note. Another process that replaces the source with a directory between the open and the rename gets that directory restored, and `dest` is rolled back.
- OPEN blocker 2: restoration can discard both copies after a successful publication. If another process removes `source` between the restoring hard link and the claim unlink, the unlink removes the last link and `dest` is rolled back.
- OPEN blocker 3: an interrupt during the post-unlink digest or during `restore_source` can still lose a late edit that only the handle holds.
- non-blocker: `held` does not prove who made the directory when `rmdir` takes effect and raises.
- non-blocker: the name-generation test must assert that `_publish_copy` was never called.
- non-blocker: one persistent-EIO case needs a second note, to show that the batch continues.
- question: the probe belongs inside the `try` paired with `except BaseException as first`, not the outermost one, which has only a `finally`.
- proposed for the next run, not reviewed: blockers 1 and 2 share one answer. Decide the rollback after all restoration work, by one check: roll `dest` back only if `source` or the claim is confirmed by `lstat` to be a file or a symlink, not a directory; else keep `dest`. That replaces the state table and the `identity` parameter. Blocker 3 may belong to the limit the first design accepted for a crash between verification and rescue; that needs a decision there.
result: failed (open cardinal sins/blockers)
