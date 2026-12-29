"""The private file that holds the token of the server."""

from __future__ import annotations

import errno
import os
import re
import secrets
import stat
import sys
from typing import TYPE_CHECKING

from buvis.pybase.filesystem import atomic_write_text

if TYPE_CHECKING:
    from pathlib import Path

_TOKEN = re.compile(rb"[A-Za-z0-9_-]{32,}")
# Windows has neither flag. Without them, the open follows a link and waits for the writer of a pipe.
_OPEN_FLAGS = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)


def _is_private_file(info: os.stat_result) -> bool:
    return stat.S_ISREG(info.st_mode) and (sys.platform == "win32" or not info.st_mode & 0o077)


class TokenFile:
    """Read and replace the token in one file."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._version: tuple[int, int, int] | None = None
        self._token: str | None = None

    @property
    def path(self) -> Path:
        return self._path

    def read(self) -> str | None:
        """Give the token, or None when there is no file or no valid token in it.

        A link, and a file that group or others can access, hold no token.

        Raises:
            OSError: The file is there, but it cannot be read.
        """
        try:
            # Finds a link also on Windows.
            if not _is_private_file(os.lstat(self._path)):
                return None
            descriptor = os.open(self._path, _OPEN_FLAGS)
            try:
                # Another file can be at the path now, so the rule applies to the opened file.
                info = os.fstat(descriptor)
                if not _is_private_file(info):
                    return None
                version = (info.st_ino, info.st_mtime_ns, info.st_ctime_ns)
                if version != self._version:
                    with os.fdopen(descriptor, "rb", closefd=False) as file:
                        content = file.read().strip()
                    self._token = content.decode("ascii") if _TOKEN.fullmatch(content) else None
                    self._version = version
            finally:
                os.close(descriptor)
        except FileNotFoundError:
            return None
        except OSError as error:
            # The path became a link after the check.
            if error.errno == errno.ELOOP:
                return None
            raise
        return self._token

    def ensure(self) -> str:
        return self.read() or self.rotate()

    def rotate(self) -> str:
        # Path.mkdir(parents=True) would give the mode to the last folder only.
        for folder in reversed(self._path.parents):
            if not folder.exists():
                folder.mkdir(mode=0o700, exist_ok=True)
        self._remove_unless_private()
        token = secrets.token_urlsafe(24)
        atomic_write_text(self._path, token + "\n", mode=0o600)
        return token

    def _remove_unless_private(self) -> None:
        """Remove a link or an open file: the write keeps the mode of an existing file."""
        try:
            mode = os.lstat(self._path).st_mode
        except FileNotFoundError:
            return
        if not stat.S_ISREG(mode) or stat.S_IMODE(mode) != 0o600:
            self._path.unlink(missing_ok=True)
