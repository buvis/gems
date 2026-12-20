"""``bim tx schedule install`` refuses a non-default configuration selection.

The scheduled job runs with the default configuration, so an installation that
cannot reproduce ``--config`` / ``--config-dir`` must fail and install nothing.
``HOME`` and ``XDG_STATE_HOME`` point under ``tmp_path`` (the package conftest)
and the installer's ``_run`` seam is a recording fake.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from bim.cli import cli
from bim.commands.tx.schedule import CommandTxScheduleInstall, CommandTxScheduleStatus
from bim.commands.tx.shared.paths import tx_state_dir
from click.testing import CliRunner, Result

from tests.tools.bim.tx import test_interfaces
from tests.tools.bim.tx.test_interfaces import FakeHost

host = test_interfaces.host


@pytest.fixture(autouse=True)
def no_real_subprocess(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError(f"real subprocess reached: {args!r}")

    for name in ("run", "Popen", "call", "check_call", "check_output"):
        monkeypatch.setattr(subprocess, name, refuse)


def _invoke(*args: str) -> Result:
    return CliRunner().invoke(cli, list(args), catch_exceptions=False)


def _plist() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / "net.buvis.bim.tx.plist"


def _manifest() -> Path:
    return tx_state_dir() / "schedule.json"


def _assert_nothing_installed(host: FakeHost) -> None:
    assert host.calls == []
    assert not _plist().exists()
    assert not _manifest().exists()
    assert not (Path.home() / "Library").exists()


def _config_file(tmp_path: Path) -> str:
    path = tmp_path / "other.yaml"
    path.write_text("{}\n", encoding="utf-8")
    return str(path)


def _config_dir(tmp_path: Path) -> str:
    path = tmp_path / "other-config"
    path.mkdir()
    return str(path)


def _install(**kwargs: Any) -> Any:
    return CommandTxScheduleInstall(binary="/opt/bim", path_env="/p:/bin", **kwargs).execute()


class TestScheduleInstallConfigErrorCommand:
    @pytest.mark.parametrize(
        "message",
        ["--config selects another configuration", "--config-dir /elsewhere cannot be reproduced by the job"],
    )
    def test_install_with_config_error_fails_with_that_text(self, message: str, host: FakeHost) -> None:
        res = _install(config_error=message)

        assert res.success is False
        assert isinstance(res.error, str)
        assert message in res.error

    def test_install_with_config_error_installs_nothing(self, host: FakeHost) -> None:
        _install(config_error="--config X")

        _assert_nothing_installed(host)

    def test_install_with_config_error_leaves_an_existing_install_untouched(self, host: FakeHost) -> None:
        assert _install().success is True
        before = (_plist().read_bytes(), _manifest().read_bytes())
        calls = list(host.calls)

        res = CommandTxScheduleInstall(config_error="--config X", binary="/opt/other", path_env="/q").execute()

        assert res.success is False
        assert (_plist().read_bytes(), _manifest().read_bytes()) == before
        assert host.calls == calls

    @pytest.mark.parametrize("kwargs", [{}, {"config_error": None}], ids=["omitted", "none"])
    def test_install_without_config_error_installs(self, kwargs: dict[str, Any], host: FakeHost) -> None:
        res = _install(**kwargs)

        assert res.success is True
        assert _plist().exists()
        assert _manifest().exists()
        assert any(call[:2] == ["launchctl", "bootstrap"] for call in host.calls)


class TestScheduleInstallConfigSelectionCli:
    def test_cli_install_with_config_file_exits_1_naming_the_option(self, tmp_path: Path, host: FakeHost) -> None:
        result = _invoke("--config", _config_file(tmp_path), "tx", "schedule", "install")

        assert result.exit_code == 1
        assert "--config" in result.output
        assert "--config-dir" not in result.output
        _assert_nothing_installed(host)

    def test_cli_install_with_config_dir_exits_1_naming_the_option(self, tmp_path: Path, host: FakeHost) -> None:
        result = _invoke("--config-dir", _config_dir(tmp_path), "tx", "schedule", "install")

        assert result.exit_code == 1
        assert "--config-dir" in result.output
        _assert_nothing_installed(host)

    def test_cli_install_with_config_and_at_still_refuses(self, tmp_path: Path, host: FakeHost) -> None:
        result = _invoke("--config", _config_file(tmp_path), "tx", "schedule", "install", "--at", "04:30")

        assert result.exit_code == 1
        _assert_nothing_installed(host)

    def test_cli_install_without_selection_installs_and_exits_0(self, host: FakeHost) -> None:
        result = _invoke("tx", "schedule", "install")

        assert result.exit_code == 0, result.output
        assert any(call[:2] == ["launchctl", "bootstrap"] for call in host.calls)
        assert _plist().exists()
        assert _manifest().exists()


class TestScheduleStatusUninstallIgnoreConfigSelection:
    def test_cli_status_with_config_file_still_reports_the_install(self, tmp_path: Path, host: FakeHost) -> None:
        _invoke("tx", "schedule", "install", "--at", "05:15")

        result = _invoke("--config", _config_file(tmp_path), "tx", "schedule", "status")

        assert result.exit_code == 0, result.output
        assert "05:15" in result.output

    def test_cli_status_with_config_dir_still_reports_the_install(self, tmp_path: Path, host: FakeHost) -> None:
        _invoke("tx", "schedule", "install", "--at", "06:20")

        result = _invoke("--config-dir", _config_dir(tmp_path), "tx", "schedule", "status")

        assert result.exit_code == 0, result.output
        assert "06:20" in result.output
        assert CommandTxScheduleStatus().execute().metadata["scheduled_time"] == "06:20"

    def test_cli_uninstall_with_config_file_removes_the_owned_plist(self, tmp_path: Path, host: FakeHost) -> None:
        _invoke("tx", "schedule", "install")
        assert _plist().exists()

        result = _invoke("--config", _config_file(tmp_path), "tx", "schedule", "uninstall")

        assert result.exit_code == 0, result.output
        assert not _plist().exists()

    def test_cli_uninstall_with_config_dir_removes_the_owned_plist(self, tmp_path: Path, host: FakeHost) -> None:
        _invoke("tx", "schedule", "install")

        result = _invoke("--config-dir", _config_dir(tmp_path), "tx", "schedule", "uninstall")

        assert result.exit_code == 0, result.output
        assert not _plist().exists()
