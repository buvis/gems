"""Archive an article's original text, dated like the vault's ``articles`` tree."""

from __future__ import annotations

import os
import re
import tempfile
from datetime import datetime
from pathlib import Path, PurePosixPath

ARTICLES_FOLDER = "articles"


def archive_file_name(title: str) -> str:
    """The original title, not slugified; only characters a path cannot hold are replaced."""
    name = re.sub(r"[/\\:\x00-\x1f]", "-", title).strip().rstrip(".")
    if not name:
        raise ValueError(f"title '{title}' cannot be used as a file name")
    return name


def archive_path(path_articles: Path, title: str, now: datetime) -> Path:
    """``<path_articles>/<YYYY>/<YYYYMM>00/<title>.md``: the month folder of the vault's archive."""
    return path_articles.expanduser() / f"{now:%Y}" / f"{now:%Y%m}00" / f"{archive_file_name(title)}.md"


def archive_rel_path(title: str, now: datetime) -> PurePosixPath:
    """``articles/<YYYY>/<YYYYMM>00/<title>.md``, relative to the mirror root."""
    return PurePosixPath(ARTICLES_FOLDER, f"{now:%Y}", f"{now:%Y%m}00", f"{archive_file_name(title)}.md")


def archive_text(title: str, original: str, web: str) -> str:
    return f"# {title}\n\n{original}\n" + (f"\n---\n\nSource: {web}\n" if web else "")


def write_exclusive(target: Path, data: bytes) -> None:
    """Write ``data`` to a fsynced temp beside ``target``, then hard-link it into place.

    Raises:
        FileExistsError: When ``target`` exists; it is never replaced.
    """
    fd, tmp = tempfile.mkstemp(prefix=".bim-", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            os.fchmod(handle.fileno(), 0o644)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.link(tmp, target)
    finally:
        os.unlink(tmp)


def archive_original(target: Path, title: str, original: str, web: str) -> None:
    """Write the archive text to ``target``, creating its folders; never overwrite.

    Raises:
        FileExistsError: When ``target`` already exists.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    write_exclusive(target, archive_text(title, original, web).encode("utf-8"))


__all__ = [
    "ARTICLES_FOLDER",
    "archive_file_name",
    "archive_original",
    "archive_path",
    "archive_rel_path",
    "archive_text",
    "write_exclusive",
]
