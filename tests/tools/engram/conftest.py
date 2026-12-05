"""Shared engram test infrastructure: the live-store tripwire.

Every engram test runs with a fake home and an armed audit hook. While armed,
any filesystem or SQLite access under the real ``~/.local/share/engram`` is
recorded and blocked with ``PermissionError``; the fixture then fails the test,
even when the code under test swallowed the exception.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from engram import transcripts

if TYPE_CHECKING:
    from collections.abc import Iterator

# Captured at import, before any fixture patches Path.home().
REAL_ENGRAM_DIR: str = os.path.realpath(Path.home() / ".local" / "share" / "engram")
_violations: list[str] = []
_armed: bool = False

_ONE_PATH_EVENTS = frozenset(
    {
        "open",
        "os.remove",
        "os.mkdir",
        "os.rmdir",
        "os.listdir",
        "os.scandir",
        "os.utime",
        "os.chmod",
        "os.truncate",
        "shutil.rmtree",
        "sqlite3.connect",
    }
)
_TWO_PATH_EVENTS = frozenset({"os.rename", "os.link", "os.symlink"})


def _live_path(arg: object) -> str | None:
    """Return the path text when ``arg`` is a path under the real store."""
    if not isinstance(arg, (str, bytes, os.PathLike)):
        return None
    try:
        path = os.fsdecode(arg)
        real = os.path.realpath(path)
    except (TypeError, ValueError, OSError):
        return None
    if real == REAL_ENGRAM_DIR or real.startswith(REAL_ENGRAM_DIR + os.sep):
        return path
    return None


def _audit(event: str, args: tuple[object, ...]) -> None:
    if not _armed:
        return
    if event in _ONE_PATH_EVENTS:
        candidates = args[:1]
    elif event in _TWO_PATH_EVENTS:
        candidates = args[:2]
    else:
        return
    for arg in candidates:
        path = _live_path(arg)
        if path is not None:
            _violations.append(f"{event}: {path}")
            raise PermissionError(f"engram test touched the real store: {path}")


sys.addaudithook(_audit)


@pytest.fixture(autouse=True)
def _isolate_engram_store(
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[None]:
    global _armed
    home = tmp_path_factory.mktemp("engram-home")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.delenv("BUVIS_CONFIG_DIR", raising=False)
    for name in list(os.environ):
        if name.upper().startswith("BUVIS_ENGRAM_"):
            monkeypatch.delenv(name)
    transcripts._load_error_patterns.cache_clear()
    _violations.clear()
    _armed = True
    try:
        yield
    finally:
        _armed = False
        transcripts._load_error_patterns.cache_clear()
    if _violations:
        found = "; ".join(_violations)
        _violations.clear()
        pytest.fail("touched the real engram store: " + found)
