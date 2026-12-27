from __future__ import annotations

import ctypes
import errno
import os
import sys
from pathlib import Path

_RENAME_EXCL = 0x00000004  # darwin <sys/stdio.h>
_AT_FDCWD = -100  # linux <fcntl.h>
_RENAME_NOREPLACE = 1  # linux <linux/fs.h>


def publish_exclusive(source: Path, dest: Path) -> None:
    """Give dest the complete content of source without replacing an existing dest.

    The source may or may not exist afterwards.

    Raises:
        FileExistsError: If dest already exists.
        OSError: If the filesystem supports neither hard links nor an exclusive rename.
    """
    try:
        os.link(source, dest, follow_symlinks=False)
    except FileExistsError:
        raise
    except OSError as link_error:
        try:
            _rename_exclusive(source, dest)
        except FileExistsError:
            raise
        except OSError as rename_error:
            raise link_error from rename_error


def _rename_exclusive(source: Path, dest: Path) -> None:
    """Rename source to dest in one atomic step that fails when dest exists."""
    if sys.platform == "win32":
        os.rename(source, dest)
        return

    old, new = os.fsencode(source), os.fsencode(dest)
    libc = ctypes.CDLL(None, use_errno=True)
    status: int
    try:
        if sys.platform == "darwin":
            status = libc.renamex_np(old, new, _RENAME_EXCL)
        elif sys.platform == "linux":
            status = libc.renameat2(_AT_FDCWD, old, _AT_FDCWD, new, _RENAME_NOREPLACE)
        else:
            raise OSError(errno.ENOTSUP, f"no exclusive rename on {sys.platform}")
    except AttributeError as exc:
        raise OSError(errno.ENOTSUP, "no exclusive rename in the C library") from exc
    if status != 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), str(source), None, str(dest))
