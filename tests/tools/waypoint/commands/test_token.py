from __future__ import annotations

import errno
import os
import re
import stat
import string
import subprocess
import sys
import threading
import time

import pytest
from buvis.pybase.result import CommandResult
from waypoint.adapters.token_file import TokenFile
from waypoint.commands.token.token import CommandTokenRotate, CommandTokenShow
from waypoint.dependencies import get_token_file
from waypoint.settings import WaypointSettings

FIRST = "first-token_0123456789-ABCDEFGHI"
SECOND = "other-token_9876543210-JKLMNOPQR"

NO_TOKEN = [
    pytest.param(b"", id="empty"),
    pytest.param(b"\n", id="only a newline"),
    pytest.param(FIRST[:-1].encode() + b"\n", id="31 characters"),
    pytest.param(FIRST[:-1].encode() + b"+\n", id="wrong last character"),
    pytest.param(b"." + FIRST.encode() + b"\n", id="wrong character before a token"),
    pytest.param(f"{FIRST}\n{SECOND}\n".encode(), id="two tokens"),
    pytest.param("\u00e9".encode() * 40, id="letters outside ASCII"),
    pytest.param(FIRST.encode() + "\u00a0".encode(), id="space outside ASCII after a token"),
    pytest.param(FIRST.encode() + b"\xff\n", id="token and a byte that is not UTF-8"),
    pytest.param(b"\xff\xfe" * 20, id="only bytes that are not UTF-8"),
    pytest.param(f"{FIRST} {SECOND}".encode(), id="two tokens on one line"),
    *(
        pytest.param(f"{FIRST[:16]}{character}{FIRST[16:]}\n".encode(), id=f"character {ord(character)} inside")
        for character in sorted({*string.printable, "\0"} - {*string.ascii_letters, *string.digits, *"_-"})
    ),
]


@pytest.fixture
def path(tmp_path):
    return tmp_path / "serve-token"


def put(path, content, mode=0o600):
    path.write_bytes(content)
    path.chmod(mode)


def mode_of(path):
    return stat.S_IMODE(path.lstat().st_mode)


def assert_holds(path, token):
    """The path is a private regular file with this new token and nothing else."""
    assert re.fullmatch(r"[A-Za-z0-9_-]{32}", token)
    assert stat.S_ISREG(path.lstat().st_mode)
    assert mode_of(path) == 0o600
    assert path.read_bytes() == token.encode() + b"\n"


def show(path):
    return CommandTokenShow(TokenFile(path)).execute()


def rotate(path):
    return CommandTokenRotate(TokenFile(path)).execute()


class TestCommands:
    def test_show_makes_a_token_once_and_rotate_replaces_it(self, path):
        first = show(path)
        assert first == CommandResult(success=True, output=first.output)
        assert_holds(path, first.output)
        assert show(path) == first

        second = rotate(path)
        assert second == CommandResult(success=True, output=second.output)
        assert_holds(path, second.output)
        assert show(path) == second

        third = rotate(path)
        assert_holds(path, third.output)
        assert len({first.output, second.output, third.output}) == 3

    @pytest.mark.parametrize("command", [show, rotate])
    @pytest.mark.parametrize("token", [FIRST, SECOND])
    def test_new_token_is_the_random_value_of_24_bytes(self, path, mocker, command, token):
        token_urlsafe = mocker.patch("secrets.token_urlsafe", autospec=True, return_value=token)

        assert command(path) == CommandResult(success=True, output=token)
        assert_holds(path, token)
        token_urlsafe.assert_called_once_with(24)

    def test_two_processes_make_different_tokens(self, tmp_path):
        code = (
            "import pathlib, sys, waypoint.adapters.token_file as files, waypoint.commands.token.token as commands;"
            "print(commands.CommandTokenShow(files.TokenFile(pathlib.Path(sys.argv[1]))).execute().output)"
        )
        env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
        paths = [tmp_path / name / "serve-token" for name in ("one", "two")]
        run = [sys.executable, "-c", code]
        outputs = [subprocess.check_output([*run, path], env=env, text=True, timeout=60) for path in paths]

        assert [path.read_text() for path in paths] == outputs
        assert outputs[0] != outputs[1]

    @pytest.mark.parametrize("token", [FIRST, SECOND])
    def test_show_gives_the_token_that_is_in_the_file(self, path, token):
        put(path, f"{token}\n".encode())

        assert show(path) == CommandResult(success=True, output=token)
        assert path.read_bytes() == f"{token}\n".encode()

    @pytest.mark.parametrize("content", NO_TOKEN)
    def test_show_replaces_a_damaged_file(self, path, content):
        put(path, content)

        token = show(path).output

        assert_holds(path, token)
        assert token not in (FIRST, SECOND)

    @pytest.mark.parametrize("command", [show, rotate])
    @pytest.mark.parametrize(
        ("folder", "code"),
        [("file/state", errno.ENOTDIR), ("a" * 300, errno.ENAMETOOLONG), ("locked", errno.EACCES)],
        ids=["parent is a file", "name too long", "no write access"],
    )
    def test_os_error_is_a_failed_result_with_the_path(self, tmp_path, command, folder, code):
        (tmp_path / "file").write_text("not a folder")
        path = tmp_path / folder / "serve-token"
        (tmp_path / "locked").mkdir(mode=0o500)
        try:
            if folder == "locked" and os.access(path.parent, os.W_OK):
                pytest.skip("this user can write in every folder")
            result = command(path)
        finally:
            (tmp_path / "locked").chmod(0o700)

        assert result == CommandResult(success=False, error=f"Token file {path}: {os.strerror(code)}")

    @pytest.mark.parametrize("command", [show, rotate])
    def test_folder_at_the_path_is_a_failed_result_and_keeps_its_content(self, path, command):
        path.mkdir()
        (path / "keep").write_text("mine")
        result = command(path)

        # The error number differs between macOS and Linux, so only the start is fixed.
        assert result.error.startswith(f"Token file {path}: ")
        assert result == CommandResult(success=False, error=result.error)
        assert (path / "keep").read_text() == "mine"


class TestPrivateFile:
    def test_token_is_in_no_second_file(self, tmp_path):
        before = {*tmp_path.rglob("*")}
        path = tmp_path / "mine" / "serve-token"

        for command, next_mode in [(show, 0o600), (rotate, 0o644), (show, 0o600), (rotate, 0o600)]:
            assert command(path).success is True
            assert {*tmp_path.rglob("*")} - before == {path.parent, path}
            path.chmod(next_mode)

    def test_failed_write_keeps_the_old_token_and_leaves_no_other_file(self, tmp_path, mocker):
        path = tmp_path / "mine" / "serve-token"
        path.parent.mkdir()
        put(path, f"{FIRST}\n".encode())
        text = os.strerror(errno.ENOSPC)
        mocker.patch("os.replace", side_effect=OSError(errno.ENOSPC, text))

        assert rotate(path) == CommandResult(success=False, error=f"Token file {path}: {text}")
        assert (path.read_bytes(), mode_of(path)) == (f"{FIRST}\n".encode(), 0o600)
        assert os.listdir(path.parent) == ["serve-token"]

    @pytest.mark.parametrize(
        ("command", "mode"), [(show, None), (show, 0o644), (rotate, None), (rotate, 0o600), (rotate, 0o644)]
    )
    def test_new_file_is_private_before_it_gets_its_name(self, path, monkeypatch, command, mode):
        if mode is not None:
            put(path, f"{FIRST}\n".encode(), mode)
        moves, real_replace = [], os.replace

        def replace(source, target):
            moves.append((stat.S_IMODE(os.lstat(source).st_mode), os.fspath(target)))
            real_replace(source, target)

        monkeypatch.setattr(os, "replace", replace)

        assert_holds(path, command(path).output)
        assert moves == [(0o600, str(path))]

    @pytest.mark.parametrize("command", [show, rotate])
    def test_token_file_is_private(self, tmp_path, command):
        existing = tmp_path / "existing"
        existing.mkdir()
        existing.chmod(0o755)
        path = existing / "one" / "two" / "serve-token"

        old_umask = os.umask(0o022)
        try:
            token = command(path).output
        finally:
            os.umask(old_umask)

        assert_holds(path, token)
        assert [mode_of(folder) for folder in (path.parent, path.parent.parent, existing)] == [0o700, 0o700, 0o755]

    @pytest.mark.parametrize("mode", [0o600, 0o644, 0o400, 0o700])
    def test_rotation_gives_mode_0600_from_each_mode(self, path, mode):
        put(path, f"{FIRST}\n".encode(), mode)

        token = rotate(path).output

        assert_holds(path, token)
        assert token != FIRST

    def test_rotation_goes_on_when_another_process_removes_the_open_file_first(self, path, monkeypatch):
        put(path, f"{FIRST}\n".encode(), 0o644)
        real_lstat = os.lstat

        def lstat_and_lose_the_file(name, **options):
            info = real_lstat(name, **options)
            if os.fspath(name) == str(path):
                os.unlink(path)
            return info

        with monkeypatch.context() as patch:
            patch.setattr(os, "lstat", lstat_and_lose_the_file)
            result = rotate(path)

        assert result == CommandResult(success=True, output=result.output)
        assert_holds(path, result.output)

    @pytest.mark.parametrize("mode", [0o644, 0o640, 0o604, 0o620, 0o602, 0o610, 0o601])
    def test_file_open_to_others_holds_no_token_and_show_makes_a_new_one(self, path, mode):
        put(path, f"{FIRST}\n".encode(), mode)
        assert TokenFile(path).read() is None

        token = show(path).output

        assert_holds(path, token)
        assert token != FIRST

    @pytest.mark.parametrize("mode", [0o600, 0o400, 0o700])
    def test_file_of_the_person_only_holds_a_token(self, path, mode):
        put(path, f"{FIRST}\n".encode(), mode)

        assert TokenFile(path).read() == FIRST

    def test_mode_does_not_count_on_windows(self, path, monkeypatch):
        put(path, f"{FIRST}\n".encode(), 0o644)
        monkeypatch.setattr(sys, "platform", "win32")

        assert TokenFile(path).read() == FIRST

    @pytest.mark.parametrize("command", [show, rotate])
    @pytest.mark.parametrize("mode", [0o600, 0o644])
    def test_link_is_no_token_and_its_target_stays_unchanged(self, tmp_path, path, command, mode):
        target = tmp_path / "target"
        put(target, f"{FIRST}\n".encode(), mode)
        path.symlink_to(target)
        assert TokenFile(path).read() is None

        token = command(path).output

        assert_holds(path, token)
        assert token != FIRST
        assert (target.read_bytes(), mode_of(target)) == (f"{FIRST}\n".encode(), mode)

    def test_rotation_of_a_broken_link_does_not_make_its_target(self, tmp_path, path):
        path.symlink_to(tmp_path / "missing")
        assert TokenFile(path).read() is None

        assert_holds(path, rotate(path).output)
        assert not (tmp_path / "missing").exists()


class TestRead:
    def test_missing_file_and_a_folder_are_no_token(self, tmp_path, path):
        path.mkdir()
        (path / "keep").write_text("mine")

        assert TokenFile(path).read() is None
        assert (path / "keep").read_text() == "mine"
        assert TokenFile(tmp_path / "missing" / "serve-token").read() is None
        assert not (tmp_path / "missing").exists()

    @pytest.mark.parametrize("content", NO_TOKEN)
    def test_damaged_file_is_no_token(self, path, content):
        put(path, content)

        assert TokenFile(path).read() is None
        assert (path.read_bytes(), mode_of(path)) == (content, 0o600)

    def test_read_keeps_a_link_and_its_target(self, tmp_path, path):
        target = tmp_path / "target"
        path.symlink_to(target)
        assert TokenFile(path).read() is None

        put(target, f"{FIRST}\n".encode())
        assert TokenFile(path).read() is None
        assert path.readlink() == target
        assert target.read_bytes() == f"{FIRST}\n".encode()

    @pytest.mark.parametrize(
        ("content", "token"),
        [
            (FIRST.encode(), FIRST),
            (b" \t" + SECOND.encode() + b"\r\n\n", SECOND),
            (FIRST.encode() + SECOND.encode() + b"\n", FIRST + SECOND),
        ],
        ids=["no newline", "white space around", "64 characters"],
    )
    def test_valid_token_is_read_in_full(self, path, content, token):
        put(path, content)

        assert TokenFile(path).read() == token

    def test_each_read_sees_the_file_as_it_is_now(self, tmp_path, path):
        token_file = TokenFile(path)
        assert token_file.read() is None

        put(path, f"{FIRST}\n".encode())
        assert [token_file.read(), token_file.read()] == [FIRST, FIRST]

        path.chmod(0o644)
        assert token_file.read() is None
        path.chmod(0o600)
        assert token_file.read() == FIRST

        new = rotate(path).output
        assert token_file.read() == new

        path.rename(tmp_path / "moved")
        assert token_file.read() is None
        path.symlink_to(tmp_path / "moved")
        assert token_file.read() is None

    @pytest.mark.parametrize(("content", "token"), [(f"{SECOND}\n".encode(), SECOND), (b"\xff" * 33, None)])
    def test_change_with_the_old_modification_time_is_seen(self, path, content, token):
        put(path, f"{FIRST}\n".encode())
        token_file = TokenFile(path)
        assert token_file.read() == FIRST
        before = path.stat()

        path.write_bytes(content)
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
        # The clock of the file system can be coarse: go on until the change time differs.
        for _ in range(1000):
            if path.stat().st_ctime_ns != before.st_ctime_ns:
                break
            time.sleep(0.002)
            os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))

        after = path.stat()
        assert (after.st_ino, after.st_size, after.st_mtime_ns) == (before.st_ino, before.st_size, before.st_mtime_ns)
        assert after.st_ctime_ns != before.st_ctime_ns
        assert token_file.read() == token

    def test_os_error_other_than_a_missing_file_is_raised(self, tmp_path, path):
        (tmp_path / "file").write_text("not a folder")
        with pytest.raises(NotADirectoryError):
            TokenFile(tmp_path / "file" / "serve-token").read()

        put(path, f"{FIRST}\n".encode(), 0o000)
        if os.access(path, os.R_OK):
            pytest.skip("this user can read every file")
        with pytest.raises(PermissionError):
            TokenFile(path).read()

    def test_path_is_read_only(self, tmp_path, path):
        token_file = TokenFile(path)
        with pytest.raises(AttributeError):
            token_file.path = tmp_path / "other"

        assert token_file.path == path
        assert TokenFile(tmp_path / "other").path == tmp_path / "other"


def by_a_link(path, held):
    put(path.parent / "target", f"{SECOND}\n".encode())
    path.unlink()
    path.symlink_to(path.parent / "target")


def by_an_open_file(path, held):
    put(path.parent / "aside", f"{SECOND}\n".encode(), 0o644)
    os.replace(path.parent / "aside", path)


def by_a_folder(path, held):
    path.unlink()
    path.mkdir()


def by_a_pipe(path, held):
    path.unlink()
    os.mkfifo(path)
    path.chmod(0o600)


def by_a_pipe_that_holds_a_token(path, held):
    by_a_pipe(path, held)
    held.append(os.open(path, os.O_RDWR | os.O_NONBLOCK))
    os.write(held[0], f"{SECOND}\n".encode())


def by_nothing(path, held):
    path.unlink()


def by_a_private_file(path, held):
    put(path.parent / "aside", f"{SECOND}\n".encode())
    os.replace(path.parent / "aside", path)


def read_at_once(token_file, held):
    """Read in a thread, so that a read that waits for a writer of a pipe fails and does not hang."""
    answers, errors = [], []

    def read():
        try:
            answers.append(token_file.read())
        except Exception as error:
            errors.append(error)

    thread = threading.Thread(target=read, daemon=True)
    thread.start()
    thread.join(5)
    waited = thread.is_alive()
    if waited:
        # A writer that comes and goes ends the wait of the reader.
        os.close(held.pop() if held else os.open(token_file.path, os.O_WRONLY | os.O_NONBLOCK))
        thread.join(5)
    assert not waited, "read() waited"
    assert errors == []
    return answers[0]


needs_pipes = pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="this system has no named pipes")


class TestReplacedBetweenCheckAndOpen:
    @pytest.mark.parametrize("read_before", [False, True], ids=["new object", "object that read before"])
    @pytest.mark.parametrize(
        ("replace", "token"),
        [
            pytest.param(by_a_link, None, id="link to a private file"),
            pytest.param(by_an_open_file, None, id="file open to others"),
            pytest.param(by_a_folder, None, id="folder"),
            pytest.param(by_a_pipe, None, id="named pipe", marks=needs_pipes),
            pytest.param(by_a_pipe_that_holds_a_token, None, id="named pipe with a token", marks=needs_pipes),
            pytest.param(by_nothing, None, id="nothing"),
            pytest.param(by_a_private_file, SECOND, id="another private file"),
        ],
    )
    def test_rule_applies_to_the_file_that_is_opened(self, path, monkeypatch, replace, token, read_before):
        put(path, f"{FIRST}\n".encode())
        token_file = TokenFile(path)
        if read_before:
            assert token_file.read() == FIRST
        real_lstat = os.lstat
        held, replaced = [], []

        def lstat_and_replace_the_file(name, **options):
            info = real_lstat(name, **options)
            if os.fspath(name) == str(path) and not replaced:
                replaced.append(name)
                replace(path, held)
            return info

        try:
            with monkeypatch.context() as patch:
                patch.setattr(os, "lstat", lstat_and_replace_the_file)
                answer = read_at_once(token_file, held)

            assert answer == token
            assert read_at_once(token_file, held) == token
        finally:
            for descriptor in held:
                os.close(descriptor)


class TestDependencies:
    @pytest.mark.parametrize("name", ["one", "two"])
    def test_token_file_is_in_the_state_dir_of_the_settings(self, tmp_path, name):
        settings = WaypointSettings(state_dir=tmp_path / name)

        token_file = get_token_file(settings)

        assert token_file.path == tmp_path / name / "serve-token"
        assert not (tmp_path / name).exists()
        assert_holds(tmp_path / name / "serve-token", CommandTokenShow(token_file).execute().output)

    def test_token_commands_import_no_web_framework(self, tmp_path):
        code = """
import sys
from pathlib import Path
from waypoint.commands.token.token import CommandTokenRotate, CommandTokenShow
from waypoint.dependencies import get_token_file
from waypoint.settings import WaypointSettings

token_file = get_token_file(WaypointSettings(state_dir=Path(sys.argv[1])))
assert CommandTokenShow(token_file).execute().success
assert CommandTokenRotate(token_file).execute().success
print(sorted({"fastapi", "starlette", "uvicorn"} & set(sys.modules)))
"""
        done = subprocess.run(
            [sys.executable, "-c", code, str(tmp_path / "mine")],
            env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )

        assert (done.returncode, done.stdout, done.stderr) == (0, "[]\n", "")
        assert (tmp_path / "mine" / "serve-token").is_file()
