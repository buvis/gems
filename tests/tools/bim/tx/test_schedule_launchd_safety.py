"""The ``bim tx`` schedule installer: launchd ownership before unload and restore on failure.

Pins that a loaded launchd label is never booted out without verified ownership,
and that a failed plist or manifest publication leaves the old job loaded. Every
subprocess stays behind the stateful fake host of ``test_schedule_install``.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from bim.commands.tx.shared.schedule import installer

from tests.tools.bim.tx.test_schedule_install import (
    BIN,
    BIN2,
    NOW,
    NOW2,
    FakeHost,
    _expected_plist,
    _manifest,
    _manifest_path,
    _plist,
    _sha,
    darwin,
    host,
    no_real_subprocess,
)

__all__ = ["darwin", "host", "no_real_subprocess"]


def _seed_unowned_plist(text: str) -> None:
    _plist().parent.mkdir(parents=True, exist_ok=True)
    _plist().write_text(text, encoding="utf-8")


def _fail_write_of(monkeypatch: pytest.MonkeyPatch, target: Path) -> None:
    """Make ``atomic_write_text`` raise ``OSError`` for ``target`` only."""
    write = installer.atomic_write_text

    def fail(path: Path, text: str) -> None:
        if path == target:
            raise OSError(f"write failed: {path.name}")
        write(path, text)

    monkeypatch.setattr(installer, "atomic_write_text", fail)


class TestUnownedLoadedLabelDarwin:
    @pytest.mark.parametrize(("binary", "hour", "path_env"), [(BIN, 3, "/bin"), (BIN2, 21, "/usr/bin")])
    def test_install_refuses_identical_unowned_plist_while_label_loaded(
        self, binary: str, hour: int, path_env: str, darwin: FakeHost
    ) -> None:
        rendered = _expected_plist(binary, hour, 0, path_env)
        _seed_unowned_plist(rendered)
        darwin.loaded = True

        res = installer.install(binary=binary, hour=hour, minute=0, path_env=path_env, now=NOW)

        assert res.success is False
        assert res.message
        assert "bootout" not in darwin.launchctl_verbs()
        assert "bootstrap" not in darwin.launchctl_verbs()
        assert darwin.loaded is True
        assert _plist().read_text(encoding="utf-8") == rendered
        assert not _manifest_path().exists()

    @pytest.mark.parametrize(("hour", "minute"), [(4, 0), (3, 1)])
    def test_install_refuses_unowned_plist_differing_in_one_field_while_label_loaded(
        self, hour: int, minute: int, darwin: FakeHost
    ) -> None:
        near_miss = _expected_plist(BIN, hour, minute, "/bin")
        assert near_miss != _expected_plist(BIN, 3, 0, "/bin")
        _seed_unowned_plist(near_miss)
        darwin.loaded = True

        res = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)

        assert res.success is False
        assert "bootout" not in darwin.launchctl_verbs()
        assert darwin.loaded is True
        assert _plist().read_text(encoding="utf-8") == near_miss
        assert not _manifest_path().exists()

    def test_install_accepts_identical_unowned_plist_when_label_not_loaded(self, darwin: FakeHost) -> None:
        _seed_unowned_plist(_expected_plist(BIN, 3, 0, "/bin"))

        res = installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW)

        assert res.success is True
        assert darwin.loaded is True
        assert _manifest()["sha256"] == _sha(_plist().read_bytes())

    @pytest.mark.parametrize(("binary", "hour", "path_env"), [(BIN, 3, "/bin"), (BIN2, 21, "/usr/bin")])
    def test_install_accepts_identical_owned_plist_while_label_loaded(
        self, binary: str, hour: int, path_env: str, darwin: FakeHost
    ) -> None:
        assert installer.install(binary=binary, hour=hour, minute=0, path_env=path_env, now=NOW).success
        assert darwin.loaded is True

        res = installer.install(binary=binary, hour=hour, minute=0, path_env=path_env, now=NOW2)

        assert res.success is True
        assert darwin.loaded is True
        assert _plist().read_text(encoding="utf-8") == _expected_plist(binary, hour, 0, path_env)
        assert _manifest()["sha256"] == _sha(_plist().read_bytes())


class TestPublicationFailureKeepsOldJobLoadedDarwin:
    @pytest.mark.parametrize("which", ["plist", "manifest"])
    def test_failed_replacement_keeps_old_job_loaded_with_old_files(
        self, which: str, darwin: FakeHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW).success
        plist_before = _plist().read_bytes()
        manifest_before = _manifest_path().read_bytes()
        target = _plist() if which == "plist" else _manifest_path()
        _fail_write_of(monkeypatch, target)

        try:
            res = installer.install(binary=BIN2, hour=5, minute=30, path_env="/usr/bin", now=NOW2)
        except OSError as exc:
            assert f"write failed: {target.name}" in str(exc)
        else:
            assert res.success is False
            assert res.message

        assert darwin.loaded is True
        assert _plist().read_bytes() == plist_before
        assert _manifest_path().read_bytes() == manifest_before
        assert _manifest()["installed_at"] == NOW.isoformat()
        assert _manifest()["sha256"] == _sha(plist_before)

    @pytest.mark.parametrize("which", ["plist", "manifest"])
    def test_old_schedule_stays_reported_after_failed_replacement(
        self, which: str, darwin: FakeHost, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW).success
        _fail_write_of(monkeypatch, _plist() if which == "plist" else _manifest_path())

        try:
            installer.install(binary=BIN2, hour=5, minute=30, path_env="/usr/bin", now=NOW2)
        except OSError:
            pass

        info = installer.status()
        assert info.scheduled_time == "03:00"
        assert (info.installed, info.present_on_disk, info.hash_matches, info.loaded) == (True, True, True, True)

    def test_successful_replacement_ends_with_new_plist_manifest_and_loaded_label(self, darwin: FakeHost) -> None:
        assert installer.install(binary=BIN, hour=3, minute=0, path_env="/bin", now=NOW).success
        old_sha = _manifest()["sha256"]

        res = installer.install(binary=BIN2, hour=5, minute=30, path_env="/usr/bin", now=NOW2)

        assert res.success is True
        assert darwin.loaded is True
        assert _plist().read_text(encoding="utf-8") == _expected_plist(BIN2, 5, 30, "/usr/bin")
        assert _manifest()["sha256"] == _sha(_plist().read_bytes()) != old_sha
        assert _manifest()["binary"] == BIN2
        assert _manifest()["installed_at"] == NOW2.isoformat()
        assert installer.status().scheduled_time == "05:30"
