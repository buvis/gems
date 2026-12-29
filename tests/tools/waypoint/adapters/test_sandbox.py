from __future__ import annotations

import ctypes
import errno
import importlib.util
import os
import pwd
import stat
import sys
from contextlib import contextmanager
from dataclasses import FrozenInstanceError
from itertools import product
from pathlib import Path
from types import SimpleNamespace

import pytest
from waypoint.adapters import sandbox
from waypoint.adapters.sandbox import Route, access_errno, account_home, route

LAYOUTS = [
    pytest.param(Path("/people/one"), Path("/people/one/bin/run-agent"), id="launcher below home"),
    pytest.param(Path("/people/two"), Path("/tools/start"), id="launcher outside home"),
]
CANNOT_RUN = [errno.ENOENT, errno.EACCES, errno.EPERM, errno.ENOTDIR, errno.ELOOP]
WRITE_ANSWERS = [0, errno.EPERM, errno.EACCES, errno.ENOENT, errno.EROFS]
NO_PROOF = [pair for pair in product(WRITE_ANSWERS, repeat=2) if pair != (errno.EPERM, errno.EPERM)]

needs_immutable_flag = pytest.mark.skipif(
    sys.platform != "darwin", reason="only macOS lets a person who is not root make a file immutable"
)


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


@contextmanager
def immutable(path):
    """Set the flag that makes macOS refuse a write with EPERM. Clear it after, so that the file can go away."""
    os.chflags(path, stat.UF_IMMUTABLE)
    try:
        yield
    finally:
        os.chflags(path, 0)


def load_copy(monkeypatch):
    """Load a second copy of the module, so that it sees the changed system also when it is imported."""
    spec = importlib.util.spec_from_file_location("sandbox_copy", sandbox.__file__)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


def load_on_windows(monkeypatch):
    """Load the module as Windows does: no pwd module, and no library without a name."""
    real_library = ctypes.CDLL

    def open_library(name, *arguments, **options):
        if name is None:
            raise TypeError("Windows opens no library without a name")
        return real_library(name, *arguments, **options)

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "pwd", None)
    monkeypatch.setattr(ctypes, "CDLL", open_library)
    return load_copy(monkeypatch)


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

    @pytest.mark.parametrize("launcher_run", [0, *CANNOT_RUN])
    @pytest.mark.parametrize("below", ["person/bin/run-agent", "tools/start"])
    def test_direct_for_a_home_and_a_launcher_of_any_name(self, tmp_path, below, launcher_run):
        home = tmp_path / "person"
        launcher = tmp_path / below
        access = make_access(
            home, launcher, home_write=errno.EPERM, folder_write=errno.EPERM, launcher_run=launcher_run
        )

        assert route(home, launcher, access) == Route("direct", None)

    @needs_immutable_flag
    def test_direct_only_when_the_real_system_gives_eperm_for_both_folders(self, tmp_path):
        home = tmp_path / "person"
        home.mkdir()
        launcher = make_file(tmp_path / "tools" / "start", 0o755)

        with immutable(home):
            assert route(home, launcher) == Route("through", launcher)
            with immutable(launcher.parent):
                assert route(home, launcher) == Route("direct", None)
        with immutable(launcher.parent):
            assert route(home, launcher) == Route("through", launcher)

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

    @pytest.mark.parametrize(("home_write", "folder_write"), [pair for pair in NO_PROOF if errno.EACCES in pair])
    @pytest.mark.parametrize(("home", "launcher"), LAYOUTS)
    def test_eacces_is_no_proof(self, home, launcher, home_write, folder_write):
        self.check_no_proof(home, launcher, home_write, folder_write)

    @pytest.mark.parametrize(("home_write", "folder_write"), [pair for pair in NO_PROOF if errno.EACCES not in pair])
    @pytest.mark.parametrize(("home", "launcher"), LAYOUTS)
    def test_only_eperm_on_both_folders_is_proof(self, home, launcher, home_write, folder_write):
        self.check_no_proof(home, launcher, home_write, folder_write)

    def check_no_proof(self, home, launcher, home_write, folder_write):
        """Check that only a launcher that runs gives a route."""
        runs = make_access(home, launcher, home_write=home_write, folder_write=folder_write, launcher_run=0)
        assert route(home, launcher, runs) == Route("through", launcher)

        for error in CANNOT_RUN:
            fails = make_access(home, launcher, home_write=home_write, folder_write=folder_write, launcher_run=error)
            assert route(home, launcher, fails) == Route("none", None), errno.errorcode[error]

    @pytest.mark.parametrize("linked", [False, True], ids=["itself", "through a link"])
    @pytest.mark.parametrize(
        ("name", "is_folder", "kind"),
        [
            pytest.param("run-agent", False, "through", id="program"),
            pytest.param("start", False, "through", id="program of another name"),
            pytest.param("run-agent", True, "none", id="folder"),
            pytest.param("start", True, "none", id="folder of another name"),
        ],
    )
    def test_only_a_program_is_a_launcher(self, tmp_path, name, is_folder, kind, linked):
        home = tmp_path / "person"
        home.mkdir()
        target = tmp_path / "tools" / name
        if is_folder:
            target.mkdir(parents=True, mode=0o755)
        else:
            make_file(target, 0o755)
        launcher = target
        if linked:
            launcher = tmp_path / "tools" / f"{name}-link"
            launcher.symlink_to(target)

        assert route(home, launcher) == Route(kind, launcher if kind == "through" else None)

    def test_direct_with_proof_when_the_launcher_is_a_folder(self, tmp_path):
        home = tmp_path / "person"
        launcher = tmp_path / "tools" / "start"
        launcher.mkdir(parents=True)
        access = make_access(home, launcher, home_write=errno.EPERM, folder_write=errno.EPERM, launcher_run=0)

        assert route(home, launcher, access) == Route("direct", None)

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

    def test_link_gives_the_answer_of_its_target(self, tmp_path):
        targets = {
            "to-plain": make_file(tmp_path / "plain", 0o644),
            "to-program": make_file(tmp_path / "program", 0o755),
            "dangling": tmp_path / "missing",
            "loop": tmp_path / "loop",
        }
        for name, target in targets.items():
            (tmp_path / name).symlink_to(target)

        answers = {name: access_errno(tmp_path / name, os.X_OK) for name in targets}

        assert answers == {"to-plain": errno.EACCES, "to-program": 0, "dangling": errno.ENOENT, "loop": errno.ELOOP}

    def test_path_in_a_closed_folder_gives_eacces(self, tmp_path):
        closed = tmp_path / "closed"
        program = make_file(closed / "program", 0o755)
        assert access_errno(program, os.X_OK) == 0

        closed.chmod(0o000)
        try:
            answers = [access_errno(program, os.X_OK), access_errno(closed / "missing", os.X_OK)]
        finally:
            closed.chmod(0o700)

        assert answers == [errno.EACCES, errno.EACCES]

    @needs_immutable_flag
    def test_immutable_file_and_folder_give_eperm_for_a_write(self, tmp_path):
        file = make_file(tmp_path / "file", 0o644)
        folder = tmp_path / "folder"
        folder.mkdir()

        for path in (file, folder):
            with immutable(path):
                assert access_errno(path, os.W_OK) == errno.EPERM
                assert access_errno(path, os.R_OK) == 0
            assert access_errno(path, os.W_OK) == 0

    def test_gives_the_error_number_that_the_system_library_sets(self, tmp_path, monkeypatch):
        folder = tmp_path / "folder"
        folder.mkdir()
        answers = {
            (os.fsencode(folder), os.W_OK): errno.EPERM,
            (os.fsencode(folder), os.X_OK): errno.EROFS,
            (os.fsencode(folder), os.R_OK): 0,
            (os.fsencode(tmp_path / "missing"), os.W_OK): 0,
        }

        def access(path, mode):
            answer = answers[path, mode]
            if answer == 0:
                return 0
            ctypes.set_errno(answer)
            return -1

        def open_library(name, *, use_errno=False):
            assert (name, use_errno) == (None, True)
            return SimpleNamespace(access=access)

        monkeypatch.setattr(ctypes, "CDLL", open_library)
        copy = load_copy(monkeypatch)

        assert copy.access_errno(folder, os.W_OK) == errno.EPERM
        assert copy.access_errno(folder, os.R_OK) == 0
        assert copy.access_errno(folder, os.X_OK) == errno.EROFS
        assert copy.access_errno(tmp_path / "missing", os.W_OK) == 0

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

    @pytest.mark.parametrize("name", ["one", "two"])
    def test_windows_asks_path_home_and_not_the_variable(self, tmp_path, monkeypatch, name):
        monkeypatch.setenv("HOME", str(tmp_path / "variable"))
        monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / name))

        windows = load_on_windows(monkeypatch)

        assert windows.account_home() == tmp_path / name
