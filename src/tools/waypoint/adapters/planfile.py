"""Read a worktree plan and its checksum."""

from __future__ import annotations

import contextlib
import hashlib
import os
import tempfile
from pathlib import Path

__all__ = ["PlanChanged", "read_plan", "write_plan"]

NEW_FILE_MODE = 0o644


class PlanChanged(Exception):
    """The file on disk is not the text that the caller read."""

    def __init__(self) -> None:
        super().__init__("the plan changed")


def read_plan(path: Path) -> tuple[str | None, str | None]:
    """Return UTF-8 text and the SHA-256 digest of the same bytes."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return None, None
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Plan is not valid UTF-8: {path}") from exc
    return text, hashlib.sha256(data).hexdigest()


def write_plan(path: Path, text: str, base_sum: str | None) -> str:
    """Replace the plan only when it still holds the text the caller read.

    A symlinked plan is replaced by a plain file, as ``atomic_write`` does. Two writers that start from the
    same sum can still both pass the comparison: agents take no lock, so the window is kept short instead.

    Args:
        path: The plan file. Its folder is made when it is missing.
        text: The new text, written as UTF-8 with its line endings unchanged.
        base_sum: The SHA-256 digest of the bytes the caller read, or None when the caller saw no file.

    Returns:
        The SHA-256 digest of the bytes written.

    Raises:
        PlanChanged: The file's digest is not ``base_sum``, a file exists and the caller saw none, or the
            file is gone and the caller saw one.
        ValueError: The file or the text is not valid UTF-8.
    """
    try:
        data = text.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError(f"Plan is not valid UTF-8: {path}") from exc
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        # Nothing else happens between the comparison and the replace.
        mode = _check_base(path, base_sum)
        os.chmod(temporary, mode)
        if base_sum is None:
            # A file that appeared since the comparison is never replaced.
            try:
                os.link(temporary, path)
            except FileExistsError:
                raise PlanChanged from None
        else:
            os.replace(temporary, path)
    finally:
        with contextlib.suppress(OSError):
            temporary.unlink(missing_ok=True)
    return hashlib.sha256(data).hexdigest()


def _check_base(path: Path, base_sum: str | None) -> int:
    """Compare the file with the sum the caller read. Return the mode the new file must get."""
    try:
        with path.open("rb") as handle:
            mode = os.fstat(handle.fileno()).st_mode & 0o777
            current = handle.read()
    except FileNotFoundError:
        if base_sum is not None:
            raise PlanChanged from None
        return NEW_FILE_MODE
    try:
        current.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Plan is not valid UTF-8: {path}") from exc
    if base_sum != hashlib.sha256(current).hexdigest():
        raise PlanChanged
    return mode
