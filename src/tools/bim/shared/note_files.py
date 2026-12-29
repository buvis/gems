"""Check a note path without letting a filesystem error escape."""

from __future__ import annotations

import errno
import stat
from pathlib import Path

__all__ = ["note_file_problem"]

_ABSENT_ERRNOS = frozenset({errno.ENOENT, errno.ENOTDIR, errno.EBADF, errno.ELOOP})


def note_file_problem(path: Path) -> str | None:
    """Return why ``path`` is not a note file, or None when it is a file.

    ``Path.is_file`` is not used: when a parent folder cannot be searched, it raises
    ``PermissionError`` on Python 3.11 to 3.13 and answers False from 3.14, which would
    report an existing note as missing.
    """
    try:
        is_file = stat.S_ISREG(path.stat().st_mode)
    except OSError as exc:
        if exc.errno not in _ABSENT_ERRNOS:
            return f"{path.name}: {exc}"
        is_file = False
    except ValueError:  # a NUL character in the path
        is_file = False
    return None if is_file else f"{path} doesn't exist"
