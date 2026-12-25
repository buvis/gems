"""The ``bim tx`` schedule installer: the launchd rollback reports a failed reload of the old job.

When a replacement unloaded the old job and the plist write then fails, the rollback loads
the old job again with ``launchctl bootstrap``. A failed reload must reach the caller beside
the write error; a successful one leaves only the write error. Every subprocess stays behind
a fake host built on the one of ``test_schedule_install``.
"""

from __future__ import annotations

import errno
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.shared.paths import tx_state_dir
from bim.commands.tx.shared.schedule import installer

from tests.tools.bim.tx.test_schedule_install import BIN, BIN2, NOW, NOW2, FakeHost, _plist, no_real_subprocess

if TYPE_CHECKING:
    from collections.abc import Callable

__all__ = ["no_real_subprocess"]

WRITE_ERROR = "write failed: net.buvis.bim.tx.plist"
EIO = "5: Input/output error"
IN_PROGRESS = "37: Operation already in progress"
WRITE_ERRORS: dict[str, Callable[[str], OSError]] = {
    "oserror": lambda text: OSError(text),
    "permission": lambda text: PermissionError(text),
    "enospc": lambda text: OSError(errno.ENOSPC, text),
}


class ReloadHost(FakeHost):
    """A fake host whose ``launchctl bootstrap`` can be set to fail with an exit code and stderr."""

    def __init__(self) -> None:
        super().__init__()
        self.bootstrap_failure: tuple[int, str] | None = None

    def _dispatch(self, argv: list[str], input_text: str | None) -> tuple[int, str, str]:
        if argv[:2] == ["launchctl", "bootstrap"] and self.bootstrap_failure is not None:
            code, detail = self.bootstrap_failure
            return code, "", detail
        return super()._dispatch(argv, input_text)


@pytest.fixture
def mac(monkeypatch: pytest.MonkeyPatch) -> ReloadHost:
    fake = ReloadHost()
    monkeypatch.setattr(installer, "_run", fake.run)
    monkeypatch.setattr(os, "getuid", lambda: 501, raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    return fake


def _schedule_manifest() -> Path:
    """The installer's schedule manifest, ``schedule.json`` in the tx state directory."""
    return tx_state_dir() / "schedule.json"


def _fail_write_of(monkeypatch: pytest.MonkeyPatch, target: Path, kind: str = "oserror") -> None:
    """Make ``atomic_write_text`` raise the ``kind`` of ``OSError`` for ``target`` only."""
    write = installer.atomic_write_text

    def fail(path: Path, text: str) -> None:
        if path == target:
            raise WRITE_ERRORS[kind](f"write failed: {path.name}")
        write(path, text)

    monkeypatch.setattr(installer, "atomic_write_text", fail)


def _replace_outcome() -> str:
    """Run a replacing install; return the error text the caller gets (raised or reported)."""
    try:
        res = installer.install(binary=BIN2, hour=5, minute=30, path_env="/usr/bin", now=NOW2)
    except Exception as exc:
        return "\n".join([str(exc), *getattr(exc, "__notes__", [])])
    assert res.success is False  # a failed reload never reads as a working schedule
    return res.message


def _bootstraps_since(host: ReloadHost, start: int) -> list[list[str]]:
    return [argv for argv in host.calls[start:] if argv[:2] == ["launchctl", "bootstrap"]]


class TestRecoveryBootstrapDarwin:
    @pytest.mark.parametrize(
        ("code", "detail", "other"), [(5, EIO, IN_PROGRESS), (37, IN_PROGRESS, EIO)], ids=["eio", "in-progress"]
    )
    def test_failed_recovery_bootstrap_is_reported_with_the_write_error(
        self, code: int, detail: str, other: str, mac: ReloadHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW).success
        start = len(mac.calls)
        mac.bootstrap_failure = (code, detail)
        _fail_write_of(monkeypatch, _plist())

        text = _replace_outcome()

        assert WRITE_ERROR in text
        assert detail in text
        assert other not in text
        assert "bootout" in [argv[1] for argv in mac.calls[start:]]
        assert _bootstraps_since(mac, start) == [["launchctl", "bootstrap", "gui/501", str(_plist())]]
        assert mac.loaded is False

    @pytest.mark.parametrize("kind", ["permission", "enospc"])
    @pytest.mark.parametrize("failed", ["plist", "manifest"])
    def test_failed_recovery_bootstrap_is_reported_with_any_write_error_of_plist_or_manifest(
        self, kind: str, failed: str, mac: ReloadHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW).success
        plist_before, manifest_before = _plist().read_bytes(), _schedule_manifest().read_bytes()
        target = _plist() if failed == "plist" else _schedule_manifest()
        start = len(mac.calls)
        mac.bootstrap_failure = (5, EIO)
        _fail_write_of(monkeypatch, target, kind)

        text = _replace_outcome()

        assert f"write failed: {target.name}" in text
        assert EIO in text
        assert "bootout" in [argv[1] for argv in mac.calls[start:]]
        assert _bootstraps_since(mac, start) == [["launchctl", "bootstrap", "gui/501", str(_plist())]]
        assert mac.loaded is False
        assert _plist().read_bytes() == plist_before
        assert _schedule_manifest().read_bytes() == manifest_before

    def test_failed_manifest_restore_does_not_hide_the_failed_recovery_bootstrap(
        self, mac: ReloadHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW).success
        start = len(mac.calls)
        mac.bootstrap_failure = (5, EIO)
        _fail_write_of(monkeypatch, _plist())

        def fail_restore(_old: bytes | None) -> None:
            raise OSError("restore failed: schedule.json")

        monkeypatch.setattr(installer, "_restore_manifest", fail_restore)

        text = _replace_outcome()

        assert WRITE_ERROR in text
        assert "restore failed: schedule.json" in text
        assert EIO in text  # the reload failure is reported although the restore also failed
        assert _bootstraps_since(mac, start) == [["launchctl", "bootstrap", "gui/501", str(_plist())]]
        assert mac.loaded is False

    def test_successful_recovery_bootstrap_re_raises_only_the_original_write_error(
        self, mac: ReloadHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW).success
        plist_before = _plist().read_bytes()
        start = len(mac.calls)
        _fail_write_of(monkeypatch, _plist())

        with pytest.raises(OSError) as raised:
            installer.install(binary=BIN2, hour=5, minute=30, path_env="/usr/bin", now=NOW2)

        assert type(raised.value) is OSError
        assert str(raised.value) == WRITE_ERROR
        assert not getattr(raised.value, "__notes__", [])
        assert _bootstraps_since(mac, start) == [["launchctl", "bootstrap", "gui/501", str(_plist())]]
        assert mac.loaded is True
        assert _plist().read_bytes() == plist_before
