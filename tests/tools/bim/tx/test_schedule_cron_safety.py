"""The ``bim tx`` cron installer: manifest restore on refusal and altered marker pairs.

Every subprocess stays behind the stateful fake host of ``test_schedule_install``;
``HOME`` and ``XDG_STATE_HOME`` point under ``tmp_path`` (the package conftest).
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
    _manifest,
    _manifest_path,
    host,
    linux,
    no_real_subprocess,
)

__all__ = ["host", "linux", "no_real_subprocess"]

CONCURRENT_LINE = "45 2 * * * echo added-by-someone-else\n"
RunFn = Callable[..., subprocess.CompletedProcess[str]]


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


class TestReplaceOwnedJobUnderConcurrentEdit:
    @pytest.mark.parametrize(
        ("old_binary", "new_binary", "hour"),
        [(BIN, BIN2, 9), (BIN2, BIN, 21)],
    )
    def test_refused_replacement_restores_previous_manifest_bytes(
        self, old_binary: str, new_binary: str, hour: int, linux: FakeHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        linux.crontab = USER_CRONTAB
        assert installer.install(binary=old_binary, hour=3, minute=0, path_env="/bin", now=NOW).success
        installed = linux.text()
        manifest_before = _manifest_path().read_bytes()
        linux.calls.clear()
        _edit_crontab_after_first_read(monkeypatch, linux, CONCURRENT_LINE)

        res = installer.install(binary=new_binary, hour=hour, minute=45, path_env="/usr/bin", now=NOW2)

        assert res.success is False
        assert res.message
        assert linux.crontab == installed + CONCURRENT_LINE
        assert linux.crontab_writes() == 0
        assert new_binary not in linux.text()
        assert _manifest_path().read_bytes() == manifest_before
        assert _manifest()["binary"] == old_binary

    @pytest.mark.parametrize(("old_binary", "new_binary", "hour"), [(BIN, BIN2, 9), (BIN2, BIN, 21)])
    def test_replacement_without_concurrent_edit_publishes_new_manifest(
        self, old_binary: str, new_binary: str, hour: int, linux: FakeHost
    ) -> None:
        linux.crontab = USER_CRONTAB
        assert installer.install(binary=old_binary, hour=3, minute=0, path_env="/bin", now=NOW).success
        manifest_before = _manifest_path().read_bytes()

        res = installer.install(binary=new_binary, hour=hour, minute=45, path_env="/usr/bin", now=NOW2)

        assert res.success is True
        assert _manifest_path().read_bytes() != manifest_before
        assert _manifest()["binary"] == new_binary
        assert _manifest()["installed_at"] == NOW2.isoformat()
        assert linux.text().count(f"{MANAGED_MARKER} begin") == 1
        assert new_binary in linux.text()


class TestBothMarkersAltered:
    def _alter_both(self, linux: FakeHost, suffix: str) -> str:
        linux.crontab = USER_CRONTAB
        assert installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW).success
        installed = linux.text()
        edited = installed.replace(f"{MANAGED_MARKER} begin\n", f"{MANAGED_MARKER} begin{suffix}\n").replace(
            f"{MANAGED_MARKER} end\n", f"{MANAGED_MARKER} end{suffix}\n"
        )
        assert edited.count(suffix) == 2
        linux.crontab = edited
        linux.calls.clear()
        return edited

    @pytest.mark.parametrize("suffix", [" extra", " v2"])
    def test_install_refuses_and_appends_no_second_job(self, suffix: str, linux: FakeHost) -> None:
        edited = self._alter_both(linux, suffix)
        manifest_before = _manifest_path().read_bytes()

        res = installer.install(binary=BIN2, hour=9, minute=45, path_env="/bin", now=NOW2)

        assert res.success is False
        assert res.message
        assert linux.crontab == edited
        assert linux.crontab_writes() == 0
        assert linux.text().count("tx ingest") == 1
        assert BIN2 not in linux.text()
        assert _manifest_path().read_bytes() == manifest_before

    @pytest.mark.parametrize("suffix", [" extra", " v2"])
    def test_status_does_not_report_block_as_absent(self, suffix: str, linux: FakeHost) -> None:
        self._alter_both(linux, suffix)

        with pytest.raises(ValueError, match="marker"):
            installer.status()

    @pytest.mark.parametrize("suffix", [" extra", " v2"])
    def test_uninstall_refuses_and_keeps_crontab_and_manifest(self, suffix: str, linux: FakeHost) -> None:
        edited = self._alter_both(linux, suffix)
        manifest_before = _manifest_path().read_bytes()

        res = installer.uninstall()

        assert res.success is False
        assert res.message
        assert linux.crontab == edited
        assert linux.crontab_writes() == 0
        assert _manifest_path().read_bytes() == manifest_before


class TestNearMissCommentIsNotReserved:
    @pytest.mark.parametrize(
        "comment",
        [
            "# bim-tx notes kept by hand\n",
            f"# {MANAGED_MARKER[2:-1]} look-alike\n",
        ],
    )
    def test_comment_resembling_marker_prefix_does_not_block_install_or_uninstall(
        self, comment: str, linux: FakeHost
    ) -> None:
        assert not comment.startswith(MANAGED_MARKER)
        linux.crontab = USER_CRONTAB + comment

        installed = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)
        removed = installer.uninstall()

        assert installed.success is True
        assert removed.success is True
        assert MANAGED_MARKER not in linux.text()
        assert comment in linux.text()

    def test_clean_block_round_trips_with_status_between(self, linux: FakeHost) -> None:
        linux.crontab = USER_CRONTAB

        assert installer.install(binary=BIN2, hour=21, minute=5, path_env="/bin", now=NOW2).success
        info = installer.status()
        removed = installer.uninstall()

        assert info.installed is True
        assert removed.success is True
        assert [line for line in linux.text().splitlines() if line] == USER_CRONTAB.splitlines()
