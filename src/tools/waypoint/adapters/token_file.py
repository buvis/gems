"""The private file that holds the token of the server."""

from __future__ import annotations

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
            info = os.lstat(self._path)
            if not stat.S_ISREG(info.st_mode) or (sys.platform != "win32" and info.st_mode & 0o077):
                return None
            version = (info.st_ino, info.st_mtime_ns, info.st_ctime_ns)
            if version != self._version:
                content = self._path.read_bytes().strip()
                self._token = content.decode("ascii") if _TOKEN.fullmatch(content) else None
                self._version = version
        except FileNotFoundError:
            return None
        return self._token

    def ensure(self) -> str:
        """Give the token of the file, or make a new one when it holds none."""
        return self.read() or self.rotate()

    def rotate(self) -> str:
        """Write a new token and give it."""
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
            self._path.unlink()
