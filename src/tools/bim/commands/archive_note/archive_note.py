from __future__ import annotations

import errno
import os
import sys
from contextlib import ExitStack, suppress
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from typing import TYPE_CHECKING, NamedTuple

from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.application.use_cases.delete_zettel_use_case import DeleteZettelUseCase
from buvis.pybase.zettel.application.use_cases.update_zettel_use_case import UpdateZettelUseCase

from bim.commands.archive_note._exclusive_publish import publish_exclusive
from bim.commands.archive_note._source_claim import (
    is_gone,
    new_sibling,
    probe_source_folder,
    rescue_late_edit,
    restore_source,
    unlink_claim,
)
from bim.params.archive_note import ArchiveNoteParams
from bim.shared.note_files import note_file_problem

if TYPE_CHECKING:
    from io import FileIO

    from buvis.pybase.zettel.domain.entities.zettel.zettel import Zettel
    from buvis.pybase.zettel.domain.interfaces.zettel_repository import ZettelRepository


class _FileSnapshot(NamedTuple):
    identity: os.stat_result
    digest: bytes


class CommandArchiveNote:
    def __init__(
        self,
        params: ArchiveNoteParams,
        path_archive: Path,
        path_zettelkasten: Path,
        repo: ZettelRepository,
    ) -> None:
        self.params = params
        self.path_archive = path_archive
        self.path_zettelkasten = path_zettelkasten
        self.repo = repo

    def execute(self) -> CommandResult:
        messages: list[str] = []
        warnings: list[str] = []
        archive = not self.params.undo
        destination = self.path_archive if archive else self.path_zettelkasten

        for path in self.params.paths:
            if (problem := note_file_problem(path)) is not None:
                warnings.append(problem)
                continue
            try:
                if path.resolve() == (destination / path.name).resolve():
                    direction = "archive" if archive else "zettelkasten"
                    warnings.append(f"{path} is already in the {direction}")
                    continue
            except (OSError, ValueError, RuntimeError) as exc:
                warnings.append(f"{path.name}: {exc}")
                continue
            try:
                original = _FileSnapshot(path.lstat(), _digest(path))
                zettel = self.repo.find_by_location(str(path))
            except (OSError, ValueError) as exc:
                warnings.append(f"{path.name}: {exc}")
                continue
            moved, warning = self._move_note(zettel, path, original, destination / path.name, archive)
            if warning is not None:
                warnings.append(f"{path.name}: {warning}")
            if moved:
                action = "Archived" if archive else "Unarchived"
                messages.append(f"{action} {path.name}")

        if not messages and warnings:
            return CommandResult(success=False, error="\n".join(warnings), warnings=warnings)

        return CommandResult(
            success=True,
            output="\n".join(messages),
            warnings=warnings,
            metadata={"count": len(messages)},
        )

    def _move_note(
        self, zettel: Zettel, source: Path, original: _FileSnapshot, dest: Path, archive: bool
    ) -> tuple[bool, str | None]:
        changes: dict[str, object] = {"processed": archive}
        if zettel.get_data().metadata.get("type") == "project":
            changes["completed"] = archive

        moved = False
        warning = None
        try:
            if archive:
                dest.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(prefix=".bim-archive-", dir=dest.parent) as temp, ExitStack() as held:
                staged = Path(temp) / "note.tmp"
                saved, warning = self._publish_copy(zettel, changes, staged, dest, held)
                if saved is not None:
                    try:
                        warning = self._remove_source(zettel, source, original, dest)
                    except OSError as exc:
                        warning = _rollback_copy(saved, dest, exc)
                    else:
                        moved = warning is None
        except OSError as exc:
            warning = str(exc) if warning is None else f"{warning}. Staging cleanup failed: {exc}"
        return moved, warning

    def _remove_source(self, zettel: Zettel, source: Path, original: _FileSnapshot, dest: Path) -> str | None:
        """Remove source only while it is the file that was read.

        Returns:
            None if source is gone, or a warning if the copy at dest must be kept.

        Raises:
            OSError: If nothing was removed, so the copy at dest can be rolled back.
        """
        probe_source_folder(source)
        claim = new_sibling(source)
        handle: FileIO | None = None
        claimed = held = False
        try:
            try:
                try:
                    if sys.platform != "win32":
                        # Unbuffered, so a later read sees every write to the file.
                        handle = source.open("rb", buffering=0)
                    source.rename(claim)
                except OSError as exc:
                    raise OSError(f"cannot remove {source}: {exc}") from exc
                claimed = True
                # A directory holds the path, so a save by path fails and the delete call removes no new file.
                try:
                    source.mkdir()
                except FileExistsError as exc:
                    raise OSError(f"source changed before removal: {source}") from exc
                held = True
                self._delete_held_path(zettel, source)
                if not _is_unchanged(claim, handle, original):
                    raise OSError(f"source changed before removal: {source}")
                if source.is_dir() and not source.is_symlink():
                    source.rmdir()
                unlink_claim(claim)
            except BaseException as first:
                present = restore_source(first, claim, source, held=held)
                if claimed and not present and isinstance(first, OSError):
                    # The handle may be all that is left of a late edit.
                    rescue = None if handle is None else rescue_late_edit(handle, original.digest, source, dest)
                    vanished = f"source vanished during removal: {source}; kept copy at {dest}"
                    return vanished if rescue is None else f"{vanished}. {rescue}"
                raise
            return _check_removed(handle, original.digest, source, dest)
        finally:
            if handle is not None:
                with suppress(OSError):
                    handle.close()

    def _delete_held_path(self, zettel: Zettel, source: Path) -> None:
        zettel.get_data().file_path = str(source)
        try:
            DeleteZettelUseCase(self.repo).execute(zettel)
        except OSError as exc:
            # The expected refusal to unlink a directory.
            if exc.errno not in (errno.EISDIR, errno.EPERM, errno.EACCES):
                raise

    def _publish_copy(
        self, zettel: Zettel, changes: dict[str, object], staged: Path, dest: Path, held: ExitStack
    ) -> tuple[_FileSnapshot | None, str | None]:
        data = zettel.get_data()
        source = data.file_path
        try:
            data.file_path = str(staged)
            UpdateZettelUseCase(self.repo).execute(zettel, changes)
        except (OSError, ValueError) as exc:
            return None, str(exc)
        finally:
            data.file_path = source

        # Publish the full note without replacing another move's copy.
        try:
            if sys.platform != "win32":
                # Keep the inode in use until rollback is done, so no other file can reuse its number.
                held.enter_context(staged.open("rb"))
            saved = _FileSnapshot(staged.stat(), _digest(staged))
            publish_exclusive(staged, dest)
        except FileExistsError:
            return None, f"destination already exists: {dest}"
        except OSError as exc:
            return None, str(exc)
        return saved, None


def _check_removed(handle: FileIO | None, digest: bytes, source: Path, dest: Path) -> str | None:
    """Return a warning if a late edit or a new file means two versions now exist."""
    rescue = None if handle is None else rescue_late_edit(handle, digest, source, dest)
    if rescue is None and not is_gone(source):
        return f"source changed during removal: {source} may hold a newer version, {dest} the earlier one"
    return rescue


def _rollback_copy(saved: _FileSnapshot, dest: Path, removal_error: OSError) -> str:
    try:
        try:
            current = dest.lstat()
        except FileNotFoundError:
            return str(removal_error)
        if os.path.samestat(current, saved.identity) and _remove_published_copy(saved, dest):
            return f"{removal_error}. Rollback failed for {dest}: published copy changed"
    except OSError as exc:
        return f"{removal_error}. Rollback failed for {dest}: {exc}"
    return str(removal_error)


def _remove_published_copy(saved: _FileSnapshot, dest: Path) -> bool:
    recovery_dir = Path(mkdtemp(prefix=".bim-rollback-", dir=dest.parent))
    recovered = recovery_dir / "note.tmp"
    try:
        dest.rename(recovered)
    except OSError as exc:
        try:
            recovery_dir.rmdir()
        except FileNotFoundError:
            pass
        except OSError as cleanup_exc:
            raise OSError(f"{exc}. Recovery folder cleanup failed: {cleanup_exc}") from exc
        raise

    # Check after moving the file to a private path. Another move could have
    # replaced the destination between the first check and the rename.
    try:
        current = recovered.lstat()
        same_copy = os.path.samestat(current, saved.identity)
        changed = same_copy and _digest(recovered) != saved.digest
        if not same_copy or changed:
            publish_exclusive(recovered, dest)
        recovered.unlink(missing_ok=True)
    except OSError as exc:
        raise OSError(f"{exc}. File retained at {recovered}") from exc
    recovery_dir.rmdir()
    return changed


def _is_unchanged(claim: Path, handle: FileIO | None, original: _FileSnapshot) -> bool:
    return (
        os.path.samestat(claim.lstat(), original.identity)
        # The rescue reads through the handle, so it must be bound to the claimed file.
        and (handle is None or os.path.samestat(os.fstat(handle.fileno()), claim.stat()))
        and _digest(claim) == original.digest
    )


def _digest(path: Path) -> bytes:
    with path.open("rb") as file:
        return file_digest(file, "sha256").digest()
