import errno
import os
import sys
from types import SimpleNamespace

import pytest
from engram import store
from engram.store import StoreBusyError

if sys.platform != "win32":
    import fcntl

# Real msvcrt values, plus a distinct pair that proves the constants are read
# from the msvcrt module instead of being hardcoded.
_REAL_CONSTANTS = {"nblck": 2, "unlck": 0}
_DISTINCT_CONSTANTS = {"nblck": 7, "unlck": 5}


def _busy_message(lock_path):
    return f"engram store busy: {lock_path} is held by another harvest or rebuild"


def _open_fds():
    return set(os.listdir("/dev/fd"))


def _probe_is_locked(lock_path):
    fd = os.open(lock_path, os.O_RDWR | os.O_CREAT)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(fd, fcntl.LOCK_UN)
        return False
    finally:
        os.close(fd)


class _FcntlTripwire:
    """Stands in for fcntl on the Windows branch; any use of it fails the test."""

    def __getattr__(self, name):
        raise AssertionError(f"the Windows branch used fcntl.{name}")


def _as_windows(m):
    """Patch the platform to win32 and make any fcntl use on that path fail."""
    m.setattr(sys, "platform", "win32")
    m.setattr(store, "fcntl", _FcntlTripwire(), raising=False)
    m.setitem(sys.modules, "fcntl", _FcntlTripwire())


def _make_fake_msvcrt(nblck=2, unlck=0, lock_error=None):
    """Fake msvcrt: records (fd, mode, nbytes), plus the inode and file offset of the fd.

    Inode and offset are None when the fd was already closed. msvcrt.locking
    locks from the current file offset, so the offset must be 0 for byte 0.
    """
    calls = []
    observed = []

    def locking(fd, mode, nbytes):
        calls.append((fd, mode, nbytes))
        try:
            observed.append((mode, os.fstat(fd).st_ino, os.lseek(fd, 0, os.SEEK_CUR)))
        except OSError:
            observed.append((mode, None, None))
        if mode == nblck and lock_error is not None:
            raise lock_error

    fake = SimpleNamespace(LK_NBLCK=nblck, LK_UNLCK=unlck, locking=locking)
    return fake, calls, observed


@pytest.fixture(params=["engram.db.lock", "other-store.db.lock"])
def lock_path(request, tmp_path):
    return tmp_path / request.param


@pytest.fixture
def near_miss(lock_path):
    # Shares a prefix with lock_path; the lock must never land on it.
    path = lock_path.with_name(lock_path.name + "2")
    path.write_text("near miss")
    return path


# Any OSError means busy: errno and strerror must not decide it.
_BUSY_ERRORS = [
    lambda: OSError(errno.EACCES, "Permission denied"),
    lambda: OSError(errno.EDEADLK, "Resource deadlock avoided"),
    lambda: OSError(errno.EBADF, "Bad file descriptor"),
    lambda: OSError(errno.EINVAL, "Permission denied"),
    lambda: OSError(errno.EACCES, "Invalid argument"),
    lambda: OSError("lock region unavailable"),
]
_BUSY_IDS = ["eacces", "edeadlk", "ebadf", "einval-eacces-text", "eacces-einval-text", "no-errno"]


@pytest.mark.skipif(sys.platform == "win32", reason="fakes msvcrt on POSIX")
class TestWindowsWriteLock:
    @pytest.mark.parametrize("make_error", _BUSY_ERRORS, ids=_BUSY_IDS)
    def test_windows_lock_held_raises_store_busy(self, lock_path, near_miss, monkeypatch, make_error):
        fake, calls, observed = _make_fake_msvcrt(lock_error=make_error())
        monkeypatch.setitem(sys.modules, "msvcrt", fake)
        body_ran = []
        fds_before = _open_fds()

        with pytest.raises(StoreBusyError) as exc_info:
            with monkeypatch.context() as m:
                _as_windows(m)
                with store.write_lock(lock_path):
                    body_ran.append(True)

        exc = exc_info.value
        assert str(exc) == _busy_message(lock_path)
        assert str(near_miss) not in str(exc)
        assert exc.__suppress_context__ is True
        assert exc.__cause__ is None
        assert body_ran == []
        # Only the lock attempt; a lock that was never taken is never unlocked.
        assert [(mode, nbytes) for _, mode, nbytes in calls] == [(2, 1)]
        assert observed == [(2, lock_path.stat().st_ino, 0)]
        assert _open_fds() == fds_before

    @pytest.mark.parametrize("constants", [_REAL_CONSTANTS, _DISTINCT_CONSTANTS], ids=["real", "distinct"])
    def test_windows_lock_free_yields_and_closes_fd(self, lock_path, near_miss, monkeypatch, constants):
        nblck, unlck = constants["nblck"], constants["unlck"]
        fake, calls, observed = _make_fake_msvcrt(nblck=nblck, unlck=unlck)
        monkeypatch.setitem(sys.modules, "msvcrt", fake)
        calls_in_body = []
        fds_before = _open_fds()

        with monkeypatch.context() as m:
            _as_windows(m)
            with store.write_lock(lock_path):
                calls_in_body.append(list(calls))

        assert len(calls) == 2
        fd = calls[0][0]
        assert calls == [(fd, nblck, 1), (fd, unlck, 1)]
        # Locked before the body ran, unlocked only after it finished.
        assert calls_in_body == [[(fd, nblck, 1)]]
        inode = lock_path.stat().st_ino
        assert inode != near_miss.stat().st_ino
        # A non-None inode at unlock time proves unlock ran before os.close(fd);
        # offset 0 at both calls means lock and unlock cover the same byte 0.
        assert observed == [(nblck, inode, 0), (unlck, inode, 0)]
        assert _open_fds() == fds_before

    @pytest.mark.parametrize(
        "make_body_error",
        [lambda: ValueError("body failed"), lambda: KeyboardInterrupt()],
        ids=["value-error", "keyboard-interrupt"],
    )
    def test_windows_lock_unlocks_when_body_raises(self, lock_path, near_miss, monkeypatch, make_body_error):
        fake, calls, observed = _make_fake_msvcrt()
        monkeypatch.setitem(sys.modules, "msvcrt", fake)
        body_error = make_body_error()
        fds_before = _open_fds()

        with pytest.raises(type(body_error)) as exc_info:
            with monkeypatch.context() as m:
                _as_windows(m)
                with store.write_lock(lock_path):
                    raise body_error

        assert exc_info.value is body_error
        assert not isinstance(exc_info.value, StoreBusyError)
        assert len(calls) == 2
        fd = calls[0][0]
        assert calls == [(fd, 2, 1), (fd, 0, 1)]
        inode = lock_path.stat().st_ino
        assert inode != near_miss.stat().st_ino
        assert observed == [(2, inode, 0), (0, inode, 0)]
        assert _open_fds() == fds_before

    @pytest.mark.parametrize("parts", [("engram.db.lock",), ("share", "engram", "engram.db.lock")])
    def test_windows_lock_creates_missing_parent_dirs(self, tmp_path, monkeypatch, parts):
        target = tmp_path.joinpath("missing", *parts)
        assert not target.parent.exists()
        fake, calls, observed = _make_fake_msvcrt()
        monkeypatch.setitem(sys.modules, "msvcrt", fake)

        with monkeypatch.context() as m:
            _as_windows(m)
            with store.write_lock(target):
                pass

        assert target.is_file()
        assert not (tmp_path / parts[-1]).exists()
        inode = target.stat().st_ino
        assert observed == [(2, inode, 0), (0, inode, 0)]
        assert [(mode, nbytes) for _, mode, nbytes in calls] == [(2, 1), (0, 1)]

    def test_windows_lock_non_oserror_is_not_store_busy(self, lock_path, monkeypatch):
        lock_error = ValueError("not a busy lock")
        fake, calls, _ = _make_fake_msvcrt(lock_error=lock_error)
        monkeypatch.setitem(sys.modules, "msvcrt", fake)
        body_ran = []
        fds_before = _open_fds()

        with pytest.raises(ValueError) as exc_info:
            with monkeypatch.context() as m:
                _as_windows(m)
                with store.write_lock(lock_path):
                    body_ran.append(True)

        assert exc_info.value is lock_error
        assert not isinstance(exc_info.value, StoreBusyError)
        assert body_ran == []
        # The lock was never taken, so it is never unlocked, and the fd still closes.
        assert [(mode, nbytes) for _, mode, nbytes in calls] == [(2, 1)]
        assert _open_fds() == fds_before

    @pytest.mark.parametrize("platform", [None, "cygwin"], ids=["real", "cygwin"])
    def test_non_windows_platform_never_touches_msvcrt(self, lock_path, monkeypatch, platform):
        fake, calls, _ = _make_fake_msvcrt()
        monkeypatch.setitem(sys.modules, "msvcrt", fake)
        held = []

        with monkeypatch.context() as m:
            if platform is not None:
                m.setattr(sys, "platform", platform)
            with store.write_lock(lock_path):
                held.append(_probe_is_locked(lock_path))

        assert calls == []
        assert held == [True]
        assert not _probe_is_locked(lock_path)

    @pytest.mark.parametrize("make_error", _BUSY_ERRORS, ids=_BUSY_IDS)
    def test_windows_lock_helper_maps_oserror(self, lock_path, near_miss, monkeypatch, make_error):
        fake, calls, _ = _make_fake_msvcrt(lock_error=make_error())
        monkeypatch.setitem(sys.modules, "msvcrt", fake)
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT)
        try:
            with pytest.raises(StoreBusyError) as exc_info:
                with monkeypatch.context() as m:
                    _as_windows(m)
                    store._lock_nonblocking_windows(fd, lock_path)
        finally:
            os.close(fd)

        exc = exc_info.value
        assert str(exc) == _busy_message(lock_path)
        assert str(near_miss) not in str(exc)
        assert exc.__suppress_context__ is True
        assert exc.__cause__ is None
        assert calls == [(fd, 2, 1)]

    @pytest.mark.parametrize("constants", [_REAL_CONSTANTS, _DISTINCT_CONSTANTS], ids=["real", "distinct"])
    def test_windows_lock_helper_free_lock_returns_none(self, lock_path, monkeypatch, constants):
        fake, calls, observed = _make_fake_msvcrt(nblck=constants["nblck"], unlck=constants["unlck"])
        monkeypatch.setitem(sys.modules, "msvcrt", fake)
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT)
        try:
            with monkeypatch.context() as m:
                _as_windows(m)
                result = store._lock_nonblocking_windows(fd, lock_path)
            offset_after = os.lseek(fd, 0, os.SEEK_CUR)
        finally:
            os.close(fd)

        assert result is None
        assert calls == [(fd, constants["nblck"], 1)]
        assert observed == [(constants["nblck"], lock_path.stat().st_ino, 0)]
        assert offset_after == 0

    def test_windows_lock_helper_does_not_convert_non_oserror(self, lock_path, monkeypatch):
        lock_error = ValueError("not a busy lock")
        fake, _, _ = _make_fake_msvcrt(lock_error=lock_error)
        monkeypatch.setitem(sys.modules, "msvcrt", fake)
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT)
        try:
            with pytest.raises(ValueError) as exc_info:
                with monkeypatch.context() as m:
                    _as_windows(m)
                    store._lock_nonblocking_windows(fd, lock_path)
        finally:
            os.close(fd)

        assert exc_info.value is lock_error
        assert not isinstance(exc_info.value, StoreBusyError)
