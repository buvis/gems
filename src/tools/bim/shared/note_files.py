"""Check a note path without letting a filesystem error escape."""

from __future__ import annotations

from pathlib import Path

__all__ = ["note_file_problem"]


def note_file_problem(path: Path) -> str | None:
    """Return why ``path`` is not a note file, or None when it is a file.

    ``Path.is_file`` raises ``PermissionError`` on Python 3.11 to 3.13 when a
    parent folder cannot be searched, so the answer must be caught.
    """
    try:
        return None if path.is_file() else f"{path} doesn't exist"
    except OSError as exc:
        return f"{path.name}: {exc}"
