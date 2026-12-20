"""The ``bim tx`` schedule installer: ownership and atomicity hardening.

Pins launchd loaded-label ownership, launchd replacement failure, the cron
concurrent-edit guard and cron marker tampering. Every subprocess stays behind
the stateful fake host of ``test_schedule_install``; ``HOME`` and
``XDG_STATE_HOME`` point under ``tmp_path`` (the package conftest).
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from typing import Any

import pytest
from bim.commands.tx.shared.schedule import installer
from bim.commands.tx.shared.schedule.cron import MANAGED_MARKER

from tests.tools.bim.tx.test_schedule_install import (
    BIN,
    BIN2,
    NOW,
    NOW2,
    USER_CRONTAB,
    FakeHost,
    _expected_plist,
    _manifest,
    _manifest_path,
    _plist,
    _sha,
    darwin,
    host,
    linux,
    no_real_subprocess,
)

__all__ = ["darwin", "host", "linux", "no_real_subprocess"]

CONCURRENT_LINE = "45 2 * * * echo added-by-someone-else\n"
RunFn = Callable[..., subprocess.CompletedProcess[str]]


def _fail_bootout(monkeypatch: pytest.MonkeyPatch, host: FakeHost) -> None:
    """Make every ``launchctl bootout`` fail while the label stays loaded."""
    real: RunFn = host.run

    def run(args: Any, *, check: bool, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
        argv = [str(a) for a in args]
        if argv[:2] != ["launchctl", "bootout"]:
            return real(args, check=check, input_text=input_text)
        host.calls.append(argv)
        if check:
            raise subprocess.CalledProcessError(1, argv, "", "bootout failed")
        return subprocess.CompletedProcess(args=argv, returncode=1, stdout="", stderr="bootout failed")

    monkeypatch.setattr(installer, "_run", run)


def _edit_crontab_after_first_read(monkeypatch: pytest.MonkeyPatch, host: FakeHost, extra: str) -> None:
    """Append ``extra`` to the crontab right after the installer first reads it."""
    real: RunFn = host.run
    reads: list[int] = []

    def run(args: Any, *, check: bool, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
        argv = [str(a) for a in args]
        result = real(args, check=check, input_text=input_text)
        if argv[0] == "crontab" and "-l" in argv and not reads:
            reads.append(1)
            host.crontab = (host.crontab or "") + extra
        return result

    monkeypatch.setattr(installer, "_run", run)


class TestLoadedLabelOwnershipDarwin:
    @pytest.mark.parametrize(("binary", "hour"), [(BIN, 3), (BIN2, 21)])
    def test_install_refuses_when_label_loaded_without_plist(self, binary: str, hour: int, darwin: FakeHost) -> None:
        darwin.loaded = True

        res = installer.install(binary=binary, hour=hour, minute=0, path_env="/bin", now=NOW)

        assert res.success is False
        assert res.message
        assert "bootout" not in darwin.launchctl_verbs()
        assert "bootstrap" not in darwin.launchctl_verbs()
        assert darwin.loaded is True
        assert not _plist().exists()
        assert not _manifest_path().exists()

    def test_install_succeeds_when_label_not_loaded_and_plist_absent(self, darwin: FakeHost) -> None:
        res = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)

        assert res.success is True
        assert darwin.loaded is True
        assert _manifest()["binary"] == BIN

    def test_uninstall_reports_loaded_job_and_keeps_manifest_when_plist_missing(self, darwin: FakeHost) -> None:
        installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)
        _plist().unlink()
        manifest_before = _manifest_path().read_bytes()

        res = installer.uninstall()

        assert res.success is False
        assert "loaded" in res.message.lower()
        assert _manifest_path().read_bytes() == manifest_before

    def test_uninstall_cleans_stale_manifest_when_plist_missing_and_label_not_loaded(self, darwin: FakeHost) -> None:
        installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)
        _plist().unlink()
        darwin.loaded = False

        res = installer.uninstall()

        assert res.success is True
        assert not _manifest_path().exists()
        assert installer.status().installed is False
        assert installer.install(binary=BIN2, hour=4, minute=0, path_env="/bin", now=NOW2).success is True


class TestReplacementFailureDarwin:
    def test_install_keeps_old_plist_and_manifest_when_bootout_fails(
        self, darwin: FakeHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW).success
        plist_before = _plist().read_bytes()
        manifest_before = _manifest_path().read_bytes()
        _fail_bootout(monkeypatch, darwin)

        res = installer.install(binary=BIN, hour=5, minute=30, path_env="/bin", now=NOW2)

        assert res.success is False
        assert res.message
        assert _plist().read_bytes() == plist_before
        assert _manifest_path().read_bytes() == manifest_before
        assert _manifest()["installed_at"] == NOW.isoformat()
        assert _manifest()["sha256"] == _sha(plist_before)
        assert darwin.loaded is True

    def test_status_reports_old_schedule_after_failed_replacement(
        self, darwin: FakeHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW).success
        _fail_bootout(monkeypatch, darwin)
        assert installer.install(binary=BIN, hour=5, minute=30, path_env="/bin", now=NOW2).success is False

        info = installer.status()

        assert info.scheduled_time == "03:00"
        assert info.scheduled_time != "05:30"
        assert (info.installed, info.present_on_disk, info.hash_matches, info.loaded) == (True, True, True, True)

    def test_successful_replacement_ends_with_new_plist_manifest_and_loaded_label(self, darwin: FakeHost) -> None:
        assert installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW).success
        old_sha = _manifest()["sha256"]

        res = installer.install(binary=BIN2, hour=5, minute=30, path_env="/usr/bin", now=NOW2)

        assert res.success is True
        assert _plist().read_text(encoding="utf-8") == _expected_plist(BIN2, 5, 30, "/usr/bin")
        assert _manifest()["sha256"] == _sha(_plist().read_bytes()) != old_sha
        assert _manifest()["binary"] == BIN2
        assert _manifest()["installed_at"] == NOW2.isoformat()
        assert darwin.loaded is True
        assert installer.status().scheduled_time == "05:30"


class TestConcurrentEditLinux:
    def test_install_refuses_when_crontab_changed_since_first_read(
        self, linux: FakeHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        linux.crontab = USER_CRONTAB
        _edit_crontab_after_first_read(monkeypatch, linux, CONCURRENT_LINE)

        res = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)

        assert res.success is False
        assert res.message
        assert linux.crontab == USER_CRONTAB + CONCURRENT_LINE
        assert linux.crontab_writes() == 0
        assert MANAGED_MARKER not in linux.text()

    def test_install_refuses_when_crontab_changes_during_manifest_publication(
        self, linux: FakeHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        linux.crontab = USER_CRONTAB
        real_write = installer._write_manifest

        def write_then_edit(manifest: Any, **kwargs: Any) -> None:
            real_write(manifest, **kwargs)
            linux.crontab = (linux.crontab or "") + CONCURRENT_LINE

        monkeypatch.setattr(installer, "_write_manifest", write_then_edit)

        res = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)

        assert res.success is False
        assert linux.crontab == USER_CRONTAB + CONCURRENT_LINE
        assert linux.crontab_writes() == 0
        assert not installer._manifest_path().exists()

    def test_uninstall_refuses_when_crontab_changed_since_first_read(
        self, linux: FakeHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        linux.crontab = USER_CRONTAB
        assert installer.install(binary=BIN2, hour=4, minute=10, path_env="/bin", now=NOW).success
        installed = linux.text()
        linux.calls.clear()
        _edit_crontab_after_first_read(monkeypatch, linux, CONCURRENT_LINE)

        res = installer.uninstall()

        assert res.success is False
        assert res.message
        assert linux.crontab == installed + CONCURRENT_LINE
        assert linux.crontab_writes() == 0
        assert _manifest()["binary"] == BIN2


class TestMarkerTamperingLinux:
    @pytest.mark.parametrize(
        ("target", "tampered"),
        [
            pytest.param(f"{MANAGED_MARKER} begin\n", f"{MANAGED_MARKER} begin \n", id="begin-marker"),
            pytest.param(f"{MANAGED_MARKER} end\n", f"{MANAGED_MARKER} end \n", id="end-marker"),
            pytest.param("command", "command", id="command-line"),
        ],
    )
    def test_install_and_uninstall_refuse_block_with_trailing_whitespace(
        self, target: str, tampered: str, linux: FakeHost
    ) -> None:
        assert installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW).success
        installed = linux.text()
        if target == "command":
            job = installed.splitlines()[1]
            assert job.strip() and not job.startswith("#")
            edited = installed.replace(f"{job}\n", f"{job} \n")
        else:
            edited = installed.replace(target, tampered)
        assert edited != installed
        linux.crontab = edited
        manifest_before = _manifest_path().read_bytes()
        linux.calls.clear()

        reinstall = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW2)
        removal = installer.uninstall()

        for res in (reinstall, removal):
            assert res.success is False
            assert "ambiguous" in res.message.lower()
            assert MANAGED_MARKER in res.message
        assert linux.crontab == edited
        assert linux.crontab_writes() == 0
        assert _manifest_path().read_bytes() == manifest_before

    def test_install_does_not_append_second_job_beside_tampered_block(self, linux: FakeHost) -> None:
        linux.crontab = USER_CRONTAB
        assert installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW).success
        linux.crontab = linux.text().replace(f"{MANAGED_MARKER} begin\n", f"{MANAGED_MARKER} begin \n")
        jobs_before = linux.text().count("tx ingest")

        res = installer.install(binary=BIN2, hour=9, minute=45, path_env="/bin", now=NOW2)

        assert res.success is False
        assert linux.text().count("tx ingest") == jobs_before == 1
        assert BIN2 not in linux.text()

    def test_clean_block_round_trips_through_install_and_uninstall(self, linux: FakeHost) -> None:
        linux.crontab = USER_CRONTAB

        installed = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)
        removed = installer.uninstall()

        assert installed.success is True and removed.success is True
        assert [line for line in linux.text().splitlines() if line] == USER_CRONTAB.splitlines()
        assert MANAGED_MARKER not in linux.text()
