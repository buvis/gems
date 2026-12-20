"""Non-blocking locks for ``bim tx`` runs and schedule changes."""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import TYPE_CHECKING

from bim.commands.tx.shared.paths import tx_state_dir
from bim.commands.tx.shared.state import vault_digest

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from bim.commands.tx.shared.paths import TiromexPaths


class LockBusyError(RuntimeError):
    """Another process holds the lock."""


def lock_path(paths: TiromexPaths) -> Path:
    """The lock file of the vault: ``tx_state_dir() / f"{vault_digest(paths)}.lock"``."""
    return tx_state_dir() / f"{vault_digest(paths)}.lock"


@contextmanager
def tx_lock(paths: TiromexPaths) -> Iterator[Path]:
    """Hold the vault lock for the block; release it on any exit. Raise LockBusyError when it is held."""
    with acquire_lock(lock_path(paths)) as target:
        yield target


@contextmanager
def acquire_lock(target: Path) -> Iterator[Path]:
    """Hold an exclusive lock for the block; raise LockBusyError if already held."""
    import fcntl

    target.parent.mkdir(parents=True, exist_ok=True)
    # The file is never unlinked: a run that unlinked it would let the next two runs lock two inodes.
    fd = os.open(target, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise LockBusyError(f"another bim tx run holds the lock {target}") from exc
        try:
            yield target
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


__all__ = ["LockBusyError", "acquire_lock", "lock_path", "tx_lock"]
