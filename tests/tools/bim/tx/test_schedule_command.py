"""The ``bim tx schedule`` commands: install, status, uninstall and resolve_binary.

The installer's single subprocess seam ``_run`` is replaced by a recording fake;
``HOME`` and ``XDG_STATE_HOME`` point under ``tmp_path`` (the package conftest),
and a tripwire fails any test that reaches the real ``subprocess`` module.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from bim.commands.tx.schedule import (
    CommandTxScheduleInstall,
    CommandTxScheduleStatus,
    CommandTxScheduleUninstall,
    resolve_binary,
)
from bim.commands.tx.shared.paths import tx_state_dir
from bim.commands.tx.shared.schedule import installer
from bim.commands.tx.shared.schedule.installer import UnsupportedPlatformError
from bim.commands.tx.shared.schedule.launchd import render_plist

NOW = dt.datetime(2026, 12, 1, 3, 0, tzinfo=dt.timezone.utc)
BACKEND_ERROR = "llm.claude-cli is a command backend without llm.claude-cli.unattended: true"


class FakeHost:
    """Record every ``_run`` call and answer like a host with launchd."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.loaded = False

    def run(self, args: Any, *, check: bool, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
        argv = [str(a) for a in args]
        self.calls.append(argv)
        rc = 0
        if argv[:2] == ["launchctl", "bootstrap"]:
            self.loaded = True
        elif argv[:2] == ["launchctl", "bootout"]:
            rc, self.loaded = (0 if self.loaded else 3), False
        elif argv[:2] == ["launchctl", "print"]:
            rc = 0 if self.loaded else 113
        elif argv[0] != "launchctl":
            raise AssertionError(f"unexpected command {argv}")
        if check and rc != 0:
            raise subprocess.CalledProcessError(rc, argv)
        return subprocess.CompletedProcess(args=argv, returncode=rc, stdout="", stderr="")


@pytest.fixture(autouse=True)
def no_real_subprocess(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError(f"real subprocess reached: {args!r}")

    for name in ("run", "Popen", "call", "check_call", "check_output"):
        monkeypatch.setattr(subprocess, name, refuse)


@pytest.fixture
def host(monkeypatch: pytest.MonkeyPatch) -> FakeHost:
    fake = FakeHost()
    monkeypatch.setattr(installer, "_run", fake.run)
    monkeypatch.setattr(os, "getuid", lambda: 501, raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    return fake


def _plist() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / "net.buvis.bim.tx.plist"


def _expected_plist(binary: str, hour: int, minute: int, path_env: str) -> str:
    log = Path.home() / "Library" / "Logs" / "bim" / "tx.log"
    return render_plist(binary=binary, hour=hour, minute=minute, path_env=path_env, log_path=str(log))


def _manifest_path() -> Path:
    return tx_state_dir() / "schedule.json"


def _install(at: str = "04:30", **kwargs: Any) -> Any:
    kwargs.setdefault("binary", "/opt/bim")
    kwargs.setdefault("path_env", "/p:/bin")
    return CommandTxScheduleInstall(at=at, now=NOW, **kwargs).execute()


def _bim_symlink(tmp_path: Path) -> tuple[Path, Path]:
    real = tmp_path.resolve() / "cellar" / "bim-1.2" / "bim"
    real.parent.mkdir(parents=True)
    real.write_text("#!/bin/sh\n", encoding="utf-8")
    link = tmp_path.resolve() / "shims" / "bim"
    link.parent.mkdir(parents=True)
    link.symlink_to(real)
    return real, link


class TestScheduleCommandInstall:
    @pytest.mark.parametrize(
        "at",
        [
            "25:00",
            "3:60",
            "3am",
            "",
            "24:00",
            "12:5x",
            "+3:-0",
            " 3:05",
            "3:5",
            "03:5",
            chr(0x0660) + chr(0x0663) + ":" + chr(0x0660) + chr(0x0660),
            "03:00 ",
        ],
    )
    def test_schedule_command_rejects_malformed_at(self, at: str, host: FakeHost) -> None:
        res = _install(at=at)

        assert res.success is False
        assert isinstance(res.error, str) and res.error
        assert host.calls == []
        assert not _manifest_path().exists()
        assert not (Path.home() / "Library").exists()

    @pytest.mark.parametrize(("at", "hour", "minute"), [("00:00", 0, 0), ("23:59", 23, 59)])
    def test_schedule_command_install_passes_time_binary_and_path(
        self, at: str, hour: int, minute: int, host: FakeHost
    ) -> None:
        res = _install(at=at, binary="/srv/b/bim", path_env="/only/this")

        assert res.success is True
        assert _plist().read_text(encoding="utf-8") == _expected_plist("/srv/b/bim", hour, minute, "/only/this")
        manifest = json.loads(_manifest_path().read_text(encoding="utf-8"))
        assert manifest["binary"] == "/srv/b/bim"
        assert manifest["installed_at"] == NOW.isoformat()

    def test_schedule_command_backend_error_stops_before_platform(self, host: FakeHost) -> None:
        res = _install(backend_error=BACKEND_ERROR)

        assert res.success is False
        assert res.error == BACKEND_ERROR
        assert host.calls == []
        assert list(Path.home().iterdir()) == []
        assert not _manifest_path().exists()

    def test_schedule_command_install_without_binary_uses_resolved_bim(
        self, host: FakeHost, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        real, link = _bim_symlink(tmp_path)
        monkeypatch.setattr(shutil, "which", lambda name, *a, **k: str(link) if name == "bim" else None)

        res = CommandTxScheduleInstall(at="03:00", path_env="/p", now=NOW).execute()

        assert res.success is True
        manifest = json.loads(_manifest_path().read_text(encoding="utf-8"))
        assert manifest["binary"] == str(real)

    def test_schedule_command_install_refusal_maps_to_failed_result(self, host: FakeHost) -> None:
        _plist().parent.mkdir(parents=True)
        _plist().write_text("<plist>mine</plist>\n", encoding="utf-8")

        res = _install()

        assert res.success is False
        assert isinstance(res.error, str) and str(_plist()) in res.error
        assert _plist().read_text(encoding="utf-8") == "<plist>mine</plist>\n"

    def test_schedule_command_unsupported_platform_maps_to_failed_result(
        self, host: FakeHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(sys, "platform", "win32")
        with pytest.raises(UnsupportedPlatformError) as raised:
            installer.install(binary="/opt/bim", hour=3, minute=0, path_env="/p:/bin", now=NOW)

        res = _install(at="03:00")

        assert res.success is False
        assert res.error == str(raised.value)
        assert host.calls == []


class TestScheduleCommandResolveBinary:
    def test_schedule_command_resolve_binary_prefers_resolved_which(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        real, link = _bim_symlink(tmp_path)
        asked: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

        def fake_which(name: str, *args: Any, **kwargs: Any) -> str | None:
            asked.append((name, args, kwargs))
            return str(link) if name == "bim" else None

        monkeypatch.setattr(shutil, "which", fake_which)
        monkeypatch.setattr(sys, "argv", ["/somewhere/else/bim", "tx"])

        assert resolve_binary() == str(real)
        assert asked == [("bim", (), {})]

    def test_schedule_command_resolve_binary_searches_the_users_path(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        real, link = _bim_symlink(tmp_path)
        real.chmod(0o755)
        decoy = tmp_path.resolve() / "decoy"
        decoy.mkdir()
        (decoy / "bim").write_text("#!/bin/sh\n", encoding="utf-8")
        (decoy / "bim").chmod(0o644)
        monkeypatch.setenv("PATH", f"{tmp_path.resolve() / 'empty'}:{decoy}:{link.parent}")
        monkeypatch.setattr(sys, "argv", ["/somewhere/else/bim", "tx"])

        assert resolve_binary() == str(real)

    def test_schedule_command_resolve_binary_falls_back_to_absolute_argv0(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        argv0 = tmp_path.resolve() / "venv" / "bin" / "bim"
        argv0.parent.mkdir(parents=True)
        argv0.write_text("#!/bin/sh\n", encoding="utf-8")
        monkeypatch.setattr(shutil, "which", lambda *a, **k: None)
        monkeypatch.setattr(sys, "argv", [str(argv0), "tx", "schedule"])

        assert resolve_binary() == str(argv0)

    def test_schedule_command_resolve_binary_ignores_relative_argv0(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(shutil, "which", lambda *a, **k: None)
        monkeypatch.setattr(sys, "argv", ["venv/bin/bim", "tx"])

        assert resolve_binary() == "bim"


class TestScheduleCommandStatus:
    def test_schedule_command_status_reports_install_and_last_maintain(self, host: FakeHost) -> None:
        _install(at="04:30")
        state = tx_state_dir() / "state.json"
        state.write_text(json.dumps({"last_maintain": "2026-12-02T03:00:00+01:00"}), encoding="utf-8")

        res = CommandTxScheduleStatus().execute()

        assert res.success is True
        expected = {
            "installed": True,
            "present_on_disk": True,
            "hash_matches": True,
            "loaded": True,
            "scheduled_time": "04:30",
            "last_maintain": "2026-12-02T03:00:00+01:00",
        }
        assert {key: res.metadata[key] for key in expected} == expected
        assert "2026-12-02T03:00:00+01:00" in (res.output or "")
        assert "04:30" in (res.output or "")

    def test_schedule_command_status_without_install_or_state(self, host: FakeHost) -> None:
        res = CommandTxScheduleStatus().execute()

        assert res.metadata["installed"] is False
        assert res.metadata["present_on_disk"] is False
        assert res.metadata["scheduled_time"] is None
        assert res.metadata["last_maintain"] is None


class TestScheduleCommandUninstall:
    def test_schedule_command_uninstall_removes_owned_plist(self, host: FakeHost) -> None:
        _install()

        res = CommandTxScheduleUninstall().execute()

        assert res.success is True
        assert not _plist().exists()
        assert CommandTxScheduleStatus().execute().metadata["installed"] is False

    def test_schedule_command_uninstall_refusal_maps_to_failed_result(self, host: FakeHost) -> None:
        _install()
        _plist().write_text(_plist().read_text(encoding="utf-8") + "<!-- mine -->\n", encoding="utf-8")
        edited = _plist().read_bytes()

        res = CommandTxScheduleUninstall().execute()

        assert res.success is False
        assert isinstance(res.error, str) and str(_plist()) in res.error
        assert _plist().read_bytes() == edited
