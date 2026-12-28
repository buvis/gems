from __future__ import annotations

import errno
import importlib.util
import os
import pwd
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path
from types import SimpleNamespace

import pytest
from waypoint.adapters import sandbox
from waypoint.adapters.sandbox import Route, access_errno, account_home, route

LAYOUTS = [
    pytest.param(Path("/people/one"), Path("/people/one/bin/run-agent"), id="launcher below home"),
    pytest.param(Path("/people/two"), Path("/tools/start"), id="launcher outside home"),
]


def make_access(home, launcher, *, home_write, folder_write, launcher_run):
    """Give a fake access(2) that knows the three questions of the rule. Another question is a KeyError."""
    answers = {
        (home, os.W_OK): home_write,
        (launcher.parent, os.W_OK): folder_write,
        (launcher, os.X_OK): launcher_run,
    }

    def access(path, mode):
        return answers[path, mode]

    return access


def make_file(path, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n")
    path.chmod(mode)
    return path


def load_on_windows(monkeypatch):
    """Load a second copy of the module while the platform says win32."""
    monkeypatch.setattr(sys, "platform", "win32")
    spec = importlib.util.spec_from_file_location("sandbox_on_windows", sandbox.__file__)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


class TestRoute:
    def test_routes_with_another_kind_or_another_launcher_are_not_equal(self):
        through = Route("through", Path("/tools/start"))

        assert through == Route(kind="through", launcher=Path("/tools/start"))
        assert through != Route("through", Path("/tools/start-two"))
        assert Route("direct") == Route("direct", None)
        assert Route("direct") != Route("none")

    def test_route_cannot_change(self):
        answer = Route("none")

        with pytest.raises(FrozenInstanceError):
            answer.kind = "direct"


class TestRule:
    @pytest.mark.parametrize("launcher_run", [0, errno.EPERM, errno.EACCES, errno.ENOENT])
    @pytest.mark.parametrize(("home", "launcher"), LAYOUTS)
    def test_direct_when_both_writes_get_eperm(self, home, launcher, launcher_run):
        access = make_access(
            home, launcher, home_write=errno.EPERM, folder_write=errno.EPERM, launcher_run=launcher_run
        )

        assert route(home, launcher, access) == Route("direct", None)

    @pytest.mark.parametrize("folder_write", [0, errno.EPERM, errno.EACCES])
    @pytest.mark.parametrize(("home", "launcher"), LAYOUTS)
    def test_through_when_home_is_writable_and_launcher_runs(self, home, launcher, folder_write):
        access = make_access(home, launcher, home_write=0, folder_write=folder_write, launcher_run=0)

        assert route(home, launcher, access) == Route("through", launcher)

    @pytest.mark.parametrize("launcher_run", [errno.ENOENT, errno.EACCES, errno.EPERM, errno.ENOTDIR])
    @pytest.mark.parametrize(("home", "launcher"), LAYOUTS)
    def test_none_without_launcher(self, home, launcher, launcher_run):
        access = make_access(home, launcher, home_write=0, folder_write=0, launcher_run=launcher_run)

        assert route(home, launcher, access) == Route("none", None)

    @pytest.mark.parametrize(
        ("home_write", "folder_write"),
        [
            (errno.EACCES, errno.EACCES),
            (errno.EACCES, errno.EPERM),
            (errno.EPERM, errno.EACCES),
        ],
    )
    @pytest.mark.parametrize(("home", "launcher"), LAYOUTS)
    def test_eacces_is_no_proof(self, home, launcher, home_write, folder_write):
        runs = make_access(home, launcher, home_write=home_write, folder_write=folder_write, launcher_run=0)
        missing = make_access(
            home, launcher, home_write=home_write, folder_write=folder_write, launcher_run=errno.ENOENT
        )

        assert route(home, launcher, runs) == Route("through", launcher)
        assert route(home, launcher, missing) == Route("none", None)

    @pytest.mark.parametrize("other", [0, errno.ENOENT, errno.EROFS])
    @pytest.mark.parametrize(("home", "launcher"), LAYOUTS)
    def test_eperm_on_only_one_folder_is_no_proof(self, home, launcher, other):
        for home_write, folder_write in ((errno.EPERM, other), (other, errno.EPERM)):
            runs = make_access(home, launcher, home_write=home_write, folder_write=folder_write, launcher_run=0)
            missing = make_access(
                home, launcher, home_write=home_write, folder_write=folder_write, launcher_run=errno.ENOENT
            )

            assert route(home, launcher, runs) == Route("through", launcher)
            assert route(home, launcher, missing) == Route("none", None)

    @pytest.mark.parametrize("name", ["run-agent", "start"])
    def test_asks_the_real_system_without_a_given_access(self, tmp_path, name):
        home = tmp_path / "person"
        launcher = make_file(home / "bin" / name, 0o755)
        plain = make_file(home / "bin" / f"{name}-two", 0o644)

        assert route(home, launcher) == Route("through", launcher)
        assert route(home, plain) == Route("none", None)
        assert route(home, home / "bin" / f"{name}-three") == Route("none", None)


class TestAccessErrno:
    @pytest.mark.parametrize("name", ["folder", "with space", "p\u0159\u00edklad"])
    def test_real_folder_is_allowed_and_a_missing_path_gives_enoent(self, tmp_path, name):
        folder = tmp_path / name
        folder.mkdir()

        assert access_errno(folder, os.W_OK) == 0
        assert access_errno(tmp_path / f"{name}-two", os.W_OK) == errno.ENOENT
        assert access_errno(tmp_path / name[:-1], os.W_OK) == errno.ENOENT
        assert access_errno(folder, os.W_OK) == 0

    def test_answer_depends_on_the_mode(self, tmp_path):
        read_only = make_file(tmp_path / "read-only", 0o444)
        program = make_file(tmp_path / "program", 0o555)

        assert access_errno(read_only, os.R_OK) == 0
        assert access_errno(read_only, os.X_OK) == errno.EACCES
        assert access_errno(read_only, os.W_OK) == errno.EACCES
        assert access_errno(read_only, os.R_OK | os.X_OK) == errno.EACCES
        assert access_errno(program, os.R_OK | os.X_OK) == 0

    def test_path_below_a_file_gives_enotdir(self, tmp_path):
        file = make_file(tmp_path / "file", 0o644)

        assert access_errno(file / "below", os.W_OK) == errno.ENOTDIR

    def test_windows_gives_only_allowed_or_eacces(self, tmp_path, monkeypatch):
        plain = make_file(tmp_path / "plain", 0o644)
        program = make_file(tmp_path / "program", 0o755)

        windows = load_on_windows(monkeypatch)

        assert windows.access_errno(tmp_path, os.W_OK) == 0
        assert windows.access_errno(program, os.X_OK) == 0
        assert windows.access_errno(plain, os.X_OK) == errno.EACCES
        assert windows.access_errno(tmp_path / "missing", os.W_OK) == errno.EACCES


class TestAccountHome:
    @pytest.mark.parametrize("name", ["one", "two"])
    def test_ignores_a_changed_home(self, tmp_path, monkeypatch, name):
        accounts = {
            4101: SimpleNamespace(pw_dir="/accounts/one"),
            4102: SimpleNamespace(pw_dir="/accounts/two"),
        }
        user = {"one": 4101, "two": 4102}[name]
        monkeypatch.setattr(pwd, "getpwuid", accounts.__getitem__)
        monkeypatch.setattr(os, "getuid", lambda: user)

        for changed in ("first", "second"):
            monkeypatch.setenv("HOME", str(tmp_path / changed))

            assert account_home() == Path("/accounts") / name

    def test_reads_the_real_account_database(self, tmp_path, monkeypatch):
        monkeypatch.setenv("HOME", str(tmp_path / "changed"))

        assert account_home() == Path(pwd.getpwuid(os.getuid()).pw_dir)

    @pytest.mark.parametrize("name", ["one", "two"])
    def test_account_without_an_entry_gives_the_home_of_the_environment(self, tmp_path, monkeypatch, name):
        monkeypatch.setattr(pwd, "getpwuid", {}.__getitem__)
        monkeypatch.setenv("HOME", str(tmp_path / name))

        assert account_home() == tmp_path / name

    @pytest.mark.parametrize("name", ["one", "two"])
    def test_windows_gives_the_home_of_the_environment(self, tmp_path, monkeypatch, name):
        monkeypatch.setenv("HOME", str(tmp_path / name))

        windows = load_on_windows(monkeypatch)

        assert windows.account_home() == tmp_path / name
