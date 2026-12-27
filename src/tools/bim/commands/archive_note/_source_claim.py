from __future__ import annotations

import os
import secrets
import shutil
import stat
from contextlib import suppress
from hashlib import file_digest
from typing import TYPE_CHECKING

from bim.commands.archive_note._exclusive_publish import publish_exclusive

if TYPE_CHECKING:
    from io import FileIO
    from pathlib import Path


def new_sibling(source: Path, suffix: str = ".tmp") -> Path:
    """Return an unused name beside source, where a relative symlink still resolves."""
    return source.parent / f".bim-claim-{secrets.token_hex(8)}{suffix}"


def probe_source_folder(source: Path) -> None:
    """Fail while source is untouched if its folder could not take a claimed file back."""
    probe = new_sibling(source, ".probe")
    published = probe.with_suffix(".probe2")
    try:
        try:
            probe.touch(exist_ok=False)
            publish_exclusive(probe, published)
        finally:
            probe.unlink(missing_ok=True)
            published.unlink(missing_ok=True)
    except OSError as exc:
        raise OSError(f"cannot remove {source}: {exc}") from exc


def unlink_claim(claim: Path) -> None:
    """Unlink claim. An error after the entry is gone counts as success."""
    try:
        claim.unlink()
    except OSError:
        try:
            claim.lstat()
        except FileNotFoundError:
            return
        except OSError:
            pass
        raise


def is_gone(path: Path) -> bool:
    """Return True only if path surely does not exist. A stat error does not mean it is gone."""
    try:
        path.lstat()
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return False


def restore_source(first: BaseException, claim: Path, source: Path, *, held: bool) -> bool:
    """Put the claimed file back at source without replacing anything. Return False if the claim is gone.

    Raises:
        OSError: If first is an OSError and a file stays at claim. Any other first gets a note instead.
    """
    if held:
        # If the directory stays, publishing below fails and reports the claim.
        with suppress(OSError):
            source.rmdir()
    if is_gone(claim):
        return False
    try:
        publish_exclusive(claim, source)
    except OSError as exc:
        if is_gone(claim):
            return False
        problem = f"Source version retained at {claim}: {exc}"
    else:
        try:
            claim.unlink(missing_ok=True)
        except OSError:
            problem = f"leftover copy at {claim}"
        else:
            return True
    if isinstance(first, OSError):
        raise OSError(f"{first}. {problem}") from first
    first.add_note(problem)
    return True


def rescue_late_edit(handle: FileIO, digest: bytes, source: Path, dest: Path) -> str | None:
    """Save the unlinked file behind handle if it no longer matches digest. Return a warning if so.

    Never raises OSError: the source is gone, so the caller must not roll back dest.
    """
    try:
        handle.seek(0)
        if file_digest(handle, "sha256").digest() == digest:
            return None
    except OSError as exc:
        return f"cannot tell whether source changed during removal: {source}: {exc}. Kept copy at {dest}"

    changed = f"source changed during removal: {source}"
    rescued: Path | None = None
    try:
        rescued = new_sibling(source)
        _copy_open_file(handle, rescued)
    except OSError as exc:
        if rescued is not None:
            with suppress(OSError):
                rescued.unlink(missing_ok=True)
        return f"{changed}; the latest edit could not be saved: {exc}. {dest} holds the earlier version"
    try:
        publish_exclusive(rescued, source)
    except OSError as exc:
        return f"{changed} could not be restored ({exc}); {rescued} holds the latest version, {dest} the earlier one"
    warning = f"{changed} holds the latest version, {dest} the earlier one"
    try:
        rescued.unlink(missing_ok=True)
    except OSError:
        return f"{warning}. leftover copy at {rescued}"
    return warning


def _copy_open_file(handle: FileIO, target: Path) -> None:
    target.touch(mode=0o600, exist_ok=False)
    handle.seek(0)
    with target.open("wb") as copy:
        shutil.copyfileobj(handle, copy)
        copy.flush()
        os.fsync(copy.fileno())
    # A mode that cannot be set must not cost the edit; the copy then stays private.
    with suppress(OSError):
        target.chmod(stat.S_IMODE(os.fstat(handle.fileno()).st_mode))
