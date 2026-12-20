"""The ``bim tx`` schedule installer: launchd and cron, with every subprocess mocked.

``launchctl`` and ``crontab`` only run through ``installer._run``, which each
test replaces with a stateful fake host. ``HOME`` and ``XDG_STATE_HOME`` point
under ``tmp_path`` (the package conftest), and a tripwire fails any test that
reaches the real ``subprocess`` module.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from bim.commands.tx.schedule import CommandTxScheduleInstall, CommandTxScheduleStatus, CommandTxScheduleUninstall
from bim.commands.tx.shared.paths import tx_state_dir
from bim.commands.tx.shared.schedule import installer
from bim.commands.tx.shared.schedule.cron import MANAGED_MARKER, render_cron_line
from bim.commands.tx.shared.schedule.installer import UnsupportedPlatformError
from bim.commands.tx.shared.schedule.launchd import render_plist

BIN = "/opt/tools/bim"
BIN2 = "/usr/local/bin/bim"
NOW = dt.datetime(2026, 12, 1, 3, 0, tzinfo=dt.timezone.utc)
NOW2 = dt.datetime(2026, 12, 9, 22, 15, tzinfo=dt.timezone(dt.timedelta(hours=1)))
USER_CRONTAB = "MAILTO=me@example.invalid\n0 0 * * * echo hi\n# bim-tx notes kept by hand\n"
PRINT_ARGV = ["launchctl", "print", "gui/501/net.buvis.bim.tx"]


class HostCrash(OSError):
    """A simulated crash (an ``OSError``) inside a subprocess call."""


class FakeHost:
    """A stateful stand-in for ``launchctl`` and ``crontab`` behind ``_run``."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.crontab: str | None = None
        self.loaded = False
        self.crash_on: str | None = None
        self.read_failure: tuple[int, str] | None = None

    def run(self, args: Any, *, check: bool, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
        argv = [str(a) for a in args]
        self.calls.append(argv)
        is_crontab_write = argv[0] == "crontab" and input_text is not None
        if self.crash_on in argv:
            raise HostCrash(f"crashed during {argv}")
        if self.crash_on == "crontab-write" and is_crontab_write:
            raise HostCrash(f"crashed during {argv}")
        rc, out, err = self._dispatch(argv, input_text)
        if check and rc != 0:
            raise subprocess.CalledProcessError(rc, argv, out, err)
        return subprocess.CompletedProcess(args=argv, returncode=rc, stdout=out, stderr=err)

    def _dispatch(self, argv: list[str], input_text: str | None) -> tuple[int, str, str]:
        if argv[0] == "crontab":
            return self._crontab(argv, input_text)
        if argv[0] == "launchctl":
            if argv[1] == "bootstrap":
                self.loaded = True
            elif argv[1] == "bootout":
                was_loaded, self.loaded = self.loaded, False
                return (0, "", "") if was_loaded else (3, "", "No such process")
            elif argv[1] == "print":
                return (0, "", "") if self.loaded else (113, "", "Could not find service")
            return 0, "", ""
        raise AssertionError(f"unexpected command {argv}")

    def _crontab(self, argv: list[str], input_text: str | None) -> tuple[int, str, str]:
        if input_text is not None:
            self.crontab = input_text
            return 0, "", ""
        if "-r" in argv:
            self.crontab = None
            return 0, "", ""
        if self.read_failure is not None:
            return self.read_failure[0], "", self.read_failure[1]
        if self.crontab is None:
            return 1, "", "no crontab for tester\n"
        return 0, self.crontab, ""

    def text(self) -> str:
        """Return the current crontab, failing when none is installed."""
        assert self.crontab is not None, "no crontab installed"
        return self.crontab

    def launchctl_verbs(self) -> list[str]:
        return [argv[1] for argv in self.calls if argv[0] == "launchctl"]

    def crontab_writes(self) -> int:
        return sum(1 for argv in self.calls if argv[0] == "crontab" and "-l" not in argv)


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
    return fake


@pytest.fixture
def darwin(monkeypatch: pytest.MonkeyPatch, host: FakeHost) -> FakeHost:
    monkeypatch.setattr(sys, "platform", "darwin")
    return host


@pytest.fixture
def linux(monkeypatch: pytest.MonkeyPatch, host: FakeHost) -> FakeHost:
    monkeypatch.setattr(sys, "platform", "linux")
    return host


def _plist() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / "net.buvis.bim.tx.plist"


def _mac_log() -> Path:
    return Path.home() / "Library" / "Logs" / "bim" / "tx.log"


def _linux_log() -> Path:
    return Path(os.environ["XDG_STATE_HOME"]) / "bim" / "tx.log"


def _manifest_path() -> Path:
    return tx_state_dir() / "schedule.json"


def _manifest() -> dict[str, Any]:
    return json.loads(_manifest_path().read_text(encoding="utf-8"))


def _sha(data: str | bytes) -> str:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


def _expected_plist(binary: str, hour: int, minute: int, path_env: str) -> str:
    return render_plist(binary=binary, hour=hour, minute=minute, path_env=path_env, log_path=str(_mac_log()))


def _fragment(binary: str, hour: int, minute: int, path_env: str, log: Path | None = None) -> str:
    log_path = str(log if log is not None else _linux_log())
    return render_cron_line(binary=binary, hour=hour, minute=minute, path_env=path_env, log_path=log_path)


def _begin_count(host: FakeHost) -> int:
    return host.text().count(f"{MANAGED_MARKER} begin")


class TestInstallDarwin:
    def test_install_writes_rendered_plist_and_manifest(self, darwin: FakeHost) -> None:
        res = installer.install(binary=BIN, hour=4, minute=30, path_env="/opt/a:/bin", now=NOW)

        assert res.success is True
        assert res.artifact_path == str(_plist())
        written = _plist().read_text(encoding="utf-8")
        assert written == _expected_plist(BIN, 4, 30, "/opt/a:/bin")
        assert "tx ingest; " in written and "&&" not in written
        assert _mac_log().parent.is_dir()
        assert _manifest() == {
            "version": 1,
            "platform": "darwin",
            "artifact": str(_plist()),
            "sha256": _sha(_plist().read_bytes()),
            "binary": BIN,
            "installed_at": NOW.isoformat(),
        }
        bootstrap = [argv for argv in darwin.calls if argv[:2] == ["launchctl", "bootstrap"]]
        assert len(bootstrap) == 1
        assert "gui/501" in bootstrap[0] and str(_plist()) in bootstrap[0]

    def test_install_captures_default_path_from_environment(
        self, darwin: FakeHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("PATH", "/env/one:/usr/bin")

        res = installer.install(binary=BIN2, hour=22, minute=5, now=NOW2)

        assert res.success is True
        assert _plist().read_text(encoding="utf-8") == _expected_plist(BIN2, 22, 5, "/env/one:/usr/bin")
        manifest = _manifest()
        assert manifest["binary"] == BIN2
        assert manifest["installed_at"] == NOW2.isoformat()

    def test_install_without_now_stamps_aware_current_time(self, darwin: FakeHost) -> None:
        before = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)

        res = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin")

        after = dt.datetime.now(dt.timezone.utc)
        assert res.success is True
        stamped = dt.datetime.fromisoformat(_manifest()["installed_at"])
        assert stamped.tzinfo is not None
        assert before <= stamped <= after

    def test_install_reinstall_boots_out_loaded_label_before_bootstrap(self, darwin: FakeHost) -> None:
        installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)
        darwin.calls.clear()

        res = installer.install(binary=BIN, hour=5, minute=0, path_env="/bin", now=NOW2)

        assert res.success is True
        verbs = darwin.launchctl_verbs()
        assert "bootout" in verbs and "bootstrap" in verbs
        assert verbs.index("bootout") < verbs.index("bootstrap")
        bootout = next(argv for argv in darwin.calls if argv[:2] == ["launchctl", "bootout"])
        assert any("gui/501" in arg for arg in bootout[2:])
        assert _plist().read_text(encoding="utf-8") == _expected_plist(BIN, 5, 0, "/bin")
        assert _manifest()["sha256"] == _sha(_plist().read_bytes())
        assert installer.status().scheduled_time == "05:00"

    def test_install_same_inputs_twice_is_idempotent(self, darwin: FakeHost) -> None:
        first = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)
        before = _plist().read_bytes()

        second = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)

        assert first.success is True and second.success is True
        assert _plist().read_bytes() == before
        assert _manifest()["sha256"] == _sha(before)
        assert sorted(p.name for p in _plist().parent.iterdir()) == ["net.buvis.bim.tx.plist"]


class TestStatusDarwin:
    def test_install_status_reports_loaded_from_launchctl_print(self, darwin: FakeHost) -> None:
        installer.install(binary=BIN, hour=6, minute=15, path_env="/bin", now=NOW)

        info = installer.status(last_maintain="2026-12-01T03:00:00+01:00")

        assert (info.installed, info.present_on_disk, info.hash_matches, info.loaded) == (True, True, True, True)
        assert info.scheduled_time == "06:15"
        assert info.last_maintain == "2026-12-01T03:00:00+01:00"
        assert info.artifact_path == str(_plist())
        assert PRINT_ARGV in darwin.calls

        darwin.loaded = False
        unloaded = installer.status()
        assert unloaded.loaded is False
        assert unloaded.present_on_disk is True
        assert unloaded.last_maintain is None

    def test_install_status_before_any_install_reports_nothing(self, darwin: FakeHost) -> None:
        info = installer.status()

        assert info.installed is False
        assert info.present_on_disk is False
        assert info.loaded is False
        assert info.scheduled_time is None


class TestUninstallDarwin:
    def test_install_then_uninstall_removes_owned_plist(self, darwin: FakeHost) -> None:
        installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)
        darwin.calls.clear()

        res = installer.uninstall()

        assert res.success is True
        assert not _plist().exists()
        assert "bootout" in darwin.launchctl_verbs()
        info = installer.status()
        assert info.installed is False and info.present_on_disk is False
        assert installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW).success is True

    @pytest.mark.parametrize("variant", ["foreign", "other-hour", "other-path", "trailing-space"])
    def test_install_refuses_unowned_plist_and_leaves_it(self, variant: str, darwin: FakeHost) -> None:
        unowned = {
            "foreign": "<plist>mine</plist>\n",
            "other-hour": _expected_plist(BIN, 4, 0, "/bin"),
            "other-path": _expected_plist(BIN, 3, 0, "/usr/bin:/bin"),
            "trailing-space": _expected_plist(BIN, 3, 0, "/bin") + " \n",
        }[variant]
        _plist().parent.mkdir(parents=True)
        _plist().write_text(unowned, encoding="utf-8")
        before = _plist().read_bytes()
        darwin.loaded = True

        res = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)

        assert res.success is False
        assert str(_plist()) in res.message
        assert _plist().read_bytes() == before
        assert darwin.calls == []
        assert darwin.loaded is True
        assert not _manifest_path().exists()

    def test_install_writes_manifest_before_plist(self, darwin: FakeHost) -> None:
        agents = _plist().parent
        agents.mkdir(parents=True)
        agents.chmod(0o500)
        try:
            with pytest.raises(OSError):
                installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)
        finally:
            agents.chmod(0o700)

        assert not _plist().exists()
        assert _manifest()["sha256"] == _sha(_expected_plist(BIN, 3, 0, "/bin"))
        assert "bootstrap" not in darwin.launchctl_verbs()

        res = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)

        assert res.success is True
        assert _plist().read_text(encoding="utf-8") == _expected_plist(BIN, 3, 0, "/bin")

    def test_install_accepts_unowned_plist_equal_to_fresh_render(self, darwin: FakeHost) -> None:
        _plist().parent.mkdir(parents=True)
        _plist().write_text(_expected_plist(BIN, 3, 0, "/bin"), encoding="utf-8")

        res = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)

        assert res.success is True
        assert _manifest()["sha256"] == _sha(_plist().read_bytes())
        assert installer.status().hash_matches is True

    def test_install_and_uninstall_refuse_hand_edited_plist(self, darwin: FakeHost) -> None:
        installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)
        _plist().write_text(_plist().read_text(encoding="utf-8") + "<!-- hand edit -->\n", encoding="utf-8")
        edited = _plist().read_bytes()
        darwin.calls.clear()

        reinstall = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW2)
        removal = installer.uninstall()

        assert reinstall.success is False and str(_plist()) in reinstall.message
        assert removal.success is False and str(_plist()) in removal.message
        assert darwin.calls == []
        assert darwin.loaded is True
        assert _plist().read_bytes() == edited
        info = installer.status()
        assert info.present_on_disk is True and info.hash_matches is False

    def test_install_after_bootstrap_crash_leaves_owned_reinstallable_plist(self, darwin: FakeHost) -> None:
        darwin.crash_on = "bootstrap"
        with pytest.raises(OSError, match="crashed during") as raised:
            installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)
        assert isinstance(raised.value, HostCrash)
        assert _plist().read_text(encoding="utf-8") == _expected_plist(BIN, 3, 0, "/bin")
        assert _manifest()["sha256"] == _sha(_plist().read_bytes())

        darwin.crash_on = None
        res = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)

        assert res.success is True
        assert installer.status().loaded is True


class TestInstallLinux:
    def test_install_appends_fragment_to_existing_crontab(self, linux: FakeHost) -> None:
        linux.crontab = USER_CRONTAB

        res = installer.install(binary=BIN, hour=5, minute=15, path_env="/p:/bin", now=NOW)

        assert res.success is True
        fragment = _fragment(BIN, 5, 15, "/p:/bin")
        assert linux.text().startswith(USER_CRONTAB)
        assert fragment in linux.text()
        assert _begin_count(linux) == 1
        assert _linux_log().parent.is_dir()
        manifest = _manifest()
        assert {k: manifest[k] for k in ("version", "platform", "sha256", "binary", "installed_at")} == {
            "version": 1,
            "platform": "linux",
            "sha256": _sha(fragment),
            "binary": BIN,
            "installed_at": NOW.isoformat(),
        }
        assert isinstance(manifest["artifact"], str) and manifest["artifact"]

    def test_install_logs_under_home_state_without_xdg(self, linux: FakeHost, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("XDG_STATE_HOME")
        monkeypatch.setenv("PATH", "/env/two:/bin")
        log = Path.home() / ".local" / "state" / "bim" / "tx.log"

        res = installer.install(binary=BIN2, hour=23, minute=59, now=NOW2)

        assert res.success is True
        fragment = _fragment(BIN2, 23, 59, "/env/two:/bin", log=log)
        assert linux.text().strip("\n") == fragment.strip("\n")
        assert log.parent.is_dir()
        assert _manifest()["sha256"] == _sha(fragment)

    def test_install_twice_keeps_one_block_and_new_time_rerenders(self, linux: FakeHost) -> None:
        linux.crontab = USER_CRONTAB
        installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)
        after_first = linux.crontab

        again = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)
        assert again.success is True
        assert linux.crontab == after_first

        moved = installer.install(binary=BIN, hour=4, minute=45, path_env="/bin", now=NOW2)

        assert moved.success is True
        assert _begin_count(linux) == 1
        assert _fragment(BIN, 4, 45, "/bin") in linux.text()
        assert _fragment(BIN, 3, 0, "/bin") not in linux.text()
        assert linux.text().startswith(USER_CRONTAB)
        assert _manifest()["sha256"] == _sha(_fragment(BIN, 4, 45, "/bin"))
        assert installer.status().scheduled_time == "04:45"

    def test_install_status_reports_fragment_presence(self, linux: FakeHost) -> None:
        linux.crontab = USER_CRONTAB
        installer.install(binary=BIN, hour=6, minute=15, path_env="/bin", now=NOW)

        info = installer.status(last_maintain="2026-12-02T03:00:00+01:00")

        assert (info.installed, info.present_on_disk, info.hash_matches, info.loaded) == (True, True, True, True)
        assert info.scheduled_time == "06:15"
        assert info.last_maintain == "2026-12-02T03:00:00+01:00"

        linux.crontab = linux.text().replace("15 6 * * *", "20 6 * * *")
        edited = installer.status()
        assert (edited.present_on_disk, edited.hash_matches) == (True, False)

        linux.crontab = USER_CRONTAB
        gone = installer.status()
        assert (gone.present_on_disk, gone.loaded) == (False, False)


class TestOwnershipLinux:
    def test_uninstall_strips_only_the_managed_block(self, linux: FakeHost) -> None:
        linux.crontab = USER_CRONTAB
        installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)
        linux.crontab = linux.text() + "30 1 * * * echo after\n"

        res = installer.uninstall()

        assert res.success is True
        kept = [line for line in linux.text().splitlines() if line]
        assert kept == [*USER_CRONTAB.splitlines(), "30 1 * * * echo after"]
        assert MANAGED_MARKER not in linux.text()
        assert installer.status().installed is False

    def test_install_and_uninstall_refuse_hand_edited_block(self, linux: FakeHost) -> None:
        linux.crontab = USER_CRONTAB
        installer.install(binary=BIN, hour=5, minute=15, path_env="/bin", now=NOW)
        edited = linux.text().replace("15 5 * * *", "20 5 * * *")
        assert edited != linux.crontab
        linux.crontab = edited
        writes_before = linux.crontab_writes()

        reinstall = installer.install(binary=BIN, hour=5, minute=15, path_env="/bin", now=NOW2)
        removal = installer.uninstall()

        assert reinstall.success is False and reinstall.message
        assert removal.success is False and removal.message
        assert linux.crontab == edited
        assert linux.crontab_writes() == writes_before

    @pytest.mark.parametrize("variant", ["foreign", "other-time"])
    def test_install_refuses_unowned_marker_block(self, variant: str, linux: FakeHost) -> None:
        foreign = {
            "foreign": f"{MANAGED_MARKER} begin\n0 1 * * * echo someone-else\n{MANAGED_MARKER} end\n",
            "other-time": _fragment(BIN, 4, 30, "/bin"),
        }[variant]
        linux.crontab = USER_CRONTAB + foreign

        res = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)

        assert res.success is False and res.message
        assert linux.crontab == USER_CRONTAB + foreign
        assert linux.crontab_writes() == 0
        assert not _manifest_path().exists()

    def test_install_accepts_unowned_block_equal_to_fresh_render(self, linux: FakeHost) -> None:
        linux.crontab = USER_CRONTAB + _fragment(BIN, 3, 0, "/bin")

        res = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)

        assert res.success is True
        assert _begin_count(linux) == 1
        assert linux.text().startswith(USER_CRONTAB)
        assert _manifest()["sha256"] == _sha(_fragment(BIN, 3, 0, "/bin"))

    def test_install_crash_before_crontab_write_leaves_reinstallable_state(self, linux: FakeHost) -> None:
        linux.crontab = USER_CRONTAB
        linux.crash_on = "crontab-write"
        with pytest.raises(OSError, match="crashed during") as raised:
            installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)
        assert isinstance(raised.value, HostCrash)
        assert _manifest()["sha256"] == _sha(_fragment(BIN, 3, 0, "/bin"))
        assert linux.crontab == USER_CRONTAB

        linux.crash_on = None
        res = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)

        assert res.success is True
        assert _begin_count(linux) == 1
        assert installer.status().hash_matches is True


CRONTAB_READ_FAILURES = [
    pytest.param((1, "crontab: permission denied\n"), id="rc1-permission-denied"),
    pytest.param((2, ""), id="rc2-empty-stderr"),
    pytest.param((127, "crontab: command not found\n"), id="rc127-missing-binary"),
]


class TestCrontabReadFailureLinux:
    @pytest.mark.parametrize("failure", CRONTAB_READ_FAILURES)
    def test_install_refuses_when_crontab_read_fails(self, failure: tuple[int, str], linux: FakeHost) -> None:
        linux.crontab = USER_CRONTAB
        linux.read_failure = failure

        res = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)

        assert res.success is False
        assert "crontab" in res.message.lower()
        assert linux.crontab == USER_CRONTAB
        assert linux.crontab_writes() == 0
        assert not _manifest_path().exists()

    @pytest.mark.parametrize("failure", CRONTAB_READ_FAILURES)
    def test_install_then_uninstall_refuses_when_crontab_read_fails(
        self, failure: tuple[int, str], linux: FakeHost
    ) -> None:
        linux.crontab = USER_CRONTAB
        installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)
        installed_crontab = linux.text()
        manifest_before = _manifest_path().read_bytes()
        linux.calls.clear()
        linux.read_failure = failure

        res = installer.uninstall()

        assert res.success is False
        assert "crontab" in res.message.lower()
        assert linux.crontab == installed_crontab
        assert linux.crontab_writes() == 0
        assert _manifest_path().read_bytes() == manifest_before


class TestUnsupportedPlatform:
    @pytest.mark.parametrize("action", ["install", "status", "uninstall"])
    @pytest.mark.parametrize("platform", ["win32", "emscripten"])
    def test_install_status_uninstall_on_unsupported_platform_raise_and_write_nothing(
        self, platform: str, action: str, host: FakeHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(sys, "platform", platform)
        call = {
            "install": lambda: installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW),
            "status": lambda: installer.status(last_maintain="2026-12-01T03:00:00+01:00"),
            "uninstall": installer.uninstall,
        }[action]

        with pytest.raises(UnsupportedPlatformError):
            call()

        assert host.calls == []
        assert not _manifest_path().exists()
        assert not (Path.home() / "Library").exists()


class TestReinstallFailureLinux:
    """Regression for review finding: a failed replacement must not orphan the previous owned job."""

    def test_crash_during_reinstall_with_a_new_time_leaves_the_old_job_owned(self, linux: FakeHost) -> None:
        linux.crontab = USER_CRONTAB
        installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)
        installed = linux.text()

        linux.crash_on = "crontab-write"
        with pytest.raises(OSError, match="crashed during"):
            installer.install(binary=BIN, hour=4, minute=45, path_env="/bin", now=NOW2)
        assert linux.text() == installed

        linux.crash_on = None
        res = installer.uninstall()

        assert res.success is True
        assert MANAGED_MARKER not in linux.text()


class TestReinstallOwnership:
    def test_a_replacement_excludes_other_schedule_writers(
        self, linux: FakeHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW).success
        write = installer.atomic_write_text

        def attempt_overlap(path: Path, text: str) -> None:
            if path == _manifest_path() and "previous_sha256" in json.loads(text):
                with monkeypatch.context() as nested:
                    nested.setattr(installer, "atomic_write_text", write)
                    install = CommandTxScheduleInstall(at="05:00", binary=BIN, path_env="/bin").execute()
                    uninstall = CommandTxScheduleUninstall().execute()
                assert not install.success
                assert install.error and "holds the lock" in install.error
                assert not uninstall.success
                assert uninstall.error and "holds the lock" in uninstall.error
            write(path, text)

        monkeypatch.setattr(installer, "atomic_write_text", attempt_overlap)

        assert installer.install(binary=BIN, hour=4, minute=0, path_env="/bin", now=NOW2).success
        assert installer.status().scheduled_time == "04:00"
        assert installer.status().hash_matches
        assert installer.uninstall().success

    def test_plist_replacement_failure_leaves_the_old_job_owned(
        self, darwin: FakeHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW).success
        before = _plist().read_bytes()
        write = installer.atomic_write_text

        def fail_plist(path: Path, text: str) -> None:
            if path == _plist():
                raise OSError("plist write failed")
            write(path, text)

        monkeypatch.setattr(installer, "atomic_write_text", fail_plist)
        with pytest.raises(OSError, match="plist write failed"):
            installer.install(binary=BIN, hour=4, minute=0, path_env="/bin", now=NOW2)

        assert _plist().read_bytes() == before
        assert installer.status().hash_matches
        assert installer.uninstall().success

    @pytest.mark.parametrize("platform", ["darwin", "linux"])
    def test_published_replacement_remains_owned_when_manifest_cleanup_fails(
        self, platform: str, host: FakeHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(sys, "platform", platform)
        assert installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW).success
        write = installer.atomic_write_text

        def fail_after_publish(path: Path, text: str) -> None:
            published = (
                "0 4 * * *" in host.text() if platform == "linux" else b"<integer>4</integer>" in _plist().read_bytes()
            )
            if path == _manifest_path() and published:
                raise OSError("manifest cleanup failed")
            write(path, text)

        monkeypatch.setattr(installer, "atomic_write_text", fail_after_publish)
        with pytest.raises(OSError, match="manifest cleanup failed"):
            installer.install(binary=BIN, hour=4, minute=0, path_env="/bin", now=NOW2)

        assert installer.status().scheduled_time == "04:00"
        assert installer.status().hash_matches
        monkeypatch.setattr(installer, "atomic_write_text", write)
        assert installer.install(binary=BIN, hour=5, minute=0, path_env="/bin", now=NOW2).success
        assert installer.status().scheduled_time == "05:00"
        assert installer.uninstall().success


class TestUninstallBootoutFailureDarwin:
    """Regression for review finding: a failed unload must not be reported as a successful removal."""

    def test_uninstall_fails_and_keeps_the_plist_when_bootout_fails_while_loaded(
        self, darwin: FakeHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)
        darwin.loaded = True
        real_run = installer._run

        def flaky_run(args: Any, *, check: bool, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
            if [str(a) for a in args][:2] == ["launchctl", "bootout"]:
                return subprocess.CompletedProcess(args=args, returncode=1, stdout="", stderr="still loaded")
            return real_run(args, check=check, input_text=input_text)

        monkeypatch.setattr(installer, "_run", flaky_run)

        res = installer.uninstall()

        assert res.success is False
        assert _plist().exists()
        assert darwin.loaded is True
        assert _manifest_path().exists()


class TestCorruptMarkersLinux:
    """Regression for review finding: a hand-removed marker must be rejected, not read as 'no block'."""

    def test_status_reports_an_unreadable_crontab(self, linux: FakeHost) -> None:
        linux.read_failure = (2, "permissions denied")

        result = CommandTxScheduleStatus().execute()

        assert not result.success
        assert result.error == "cannot read the crontab: permissions denied"

    @pytest.mark.parametrize("markers", [("begin",), ("end", "begin"), ("begin", "end", "begin", "end")])
    def test_all_commands_refuse_malformed_blocks(self, markers: tuple[str, ...], linux: FakeHost) -> None:
        installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)
        managed_job = linux.text().splitlines()[1]
        linux.crontab = USER_CRONTAB + "".join(
            f"{MANAGED_MARKER} {marker}\n" + (f"{managed_job}\n" if marker == "begin" else "") for marker in markers
        )
        before = linux.text()
        manifest_before = _manifest_path().read_bytes()
        linux.calls.clear()

        status = CommandTxScheduleStatus().execute()
        install = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)
        uninstall = installer.uninstall()

        assert not status.success
        assert status.error and "marker" in status.error
        assert not install.success
        assert not uninstall.success
        assert linux.text() == before
        assert linux.crontab_writes() == 0
        assert _manifest_path().read_bytes() == manifest_before

    @pytest.mark.parametrize(
        "stray",
        [
            f"{MANAGED_MARKER} end\n0 1 * * * echo orphan\n",
            f"{MANAGED_MARKER} begin\n0 1 * * * echo orphan\n",
        ],
        ids=["end-without-begin", "begin-without-end"],
    )
    def test_install_rejects_a_crontab_with_an_unmatched_marker(self, stray: str, linux: FakeHost) -> None:
        linux.crontab = USER_CRONTAB + stray

        res = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)

        assert res.success is False
        assert linux.crontab == USER_CRONTAB + stray
        assert linux.crontab_writes() == 0
        assert not _manifest_path().exists()
