"""Install, report and remove the daily ``bim tx`` schedule: launchd on macOS, cron on Linux.

macOS writes ``~/Library/LaunchAgents/net.buvis.bim.tx.plist`` and bootstraps it
into ``gui/<uid>``; Linux keeps one marker-delimited block in the user's crontab.
``tx_state_dir() / "schedule.json"`` records the artifact and its content hash.
A replacement records both hashes before publishing and keeps the new hash
after success, so either artifact remains owned if an install is interrupted.
An artifact that is unowned or changed by hand is never overwritten or removed,
unless it equals the fresh render.

Every subprocess call (``launchctl``, ``crontab``) goes through :func:`_run`.
The platform is read from ``sys.platform`` at call time; any platform other than
``darwin`` or ``linux`` raises :class:`UnsupportedPlatformError` before any work.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from buvis.pybase.filesystem import atomic_write_text

from bim.commands.tx.shared.lock import acquire_lock
from bim.commands.tx.shared.paths import tx_state_dir
from bim.commands.tx.shared.schedule.cron import MANAGED_MARKER, render_cron_line
from bim.commands.tx.shared.schedule.launchd import LABEL, render_plist

__all__ = ["ScheduleInfo", "ScheduleResult", "UnsupportedPlatformError", "install", "status", "uninstall"]

_BEGIN = f"{MANAGED_MARKER} begin"
_END = f"{MANAGED_MARKER} end"
_CRON_ARTIFACT = f"crontab ({MANAGED_MARKER} block)"


class UnsupportedPlatformError(RuntimeError):
    """Raised on a platform with neither launchd nor cron support."""


class _CorruptMarkersError(ValueError):
    """Raised when a crontab has malformed managed markers."""


@dataclass(frozen=True, slots=True)
class ScheduleResult:
    """What one install or uninstall did."""

    success: bool
    message: str
    artifact_path: str | None


@dataclass(frozen=True, slots=True)
class ScheduleInfo:
    """What ``status`` found."""

    installed: bool
    message: str
    artifact_path: str | None
    present_on_disk: bool
    hash_matches: bool
    loaded: bool
    scheduled_time: str | None
    last_maintain: str | None


def _run(args: list[str], *, check: bool, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
    """Run one ``launchctl`` or ``crontab`` command: the only subprocess call site."""
    return subprocess.run(args, capture_output=True, text=True, input=input_text, check=check)


def _platform() -> str:
    if sys.platform in ("darwin", "linux"):
        return sys.platform
    msg = f"no supported scheduler on platform {sys.platform!r}: bim tx schedule needs macOS launchd or Linux cron"
    raise UnsupportedPlatformError(msg)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _manifest_path() -> Path:
    return tx_state_dir() / "schedule.json"


def _load_manifest() -> dict[str, Any] | None:
    try:
        data = json.loads(_manifest_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _owned(current: bytes) -> bool:
    """Return whether the manifest records ``current`` as the installed artifact."""
    manifest = _load_manifest()
    return manifest is not None and _sha(current) in (manifest.get("sha256"), manifest.get("previous_sha256"))


def _manifest(platform: str, artifact: str, rendered: str, binary: str, now: dt.datetime) -> dict[str, int | str]:
    return {
        "version": 1,
        "platform": platform,
        "artifact": artifact,
        "sha256": _sha(rendered.encode("utf-8")),
        "binary": binary,
        "installed_at": now.isoformat(),
    }


def _write_manifest(manifest: dict[str, int | str], *, previous: bytes | None = None) -> None:
    payload = {**manifest, "previous_sha256": _sha(previous)} if previous is not None else manifest
    path = _manifest_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps(payload, indent=2) + "\n")


def _read_manifest_bytes() -> bytes | None:
    path = _manifest_path()
    return path.read_bytes() if path.exists() else None


def _restore_manifest(old: bytes | None) -> None:
    """Put back the exact manifest bytes ``old`` (``None``: no manifest existed)."""
    if old is None:
        _manifest_path().unlink(missing_ok=True)
    else:
        atomic_write_text(_manifest_path(), old.decode("utf-8"))


def _failure_detail(done: subprocess.CompletedProcess[str]) -> str:
    return done.stderr.strip() or f"exit {done.returncode}"


def _refusal(artifact: str, action: str) -> ScheduleResult:
    message = f"refusing to {action} {artifact}: bim tx does not own it or it was changed by hand"
    return ScheduleResult(success=False, message=message, artifact_path=artifact)


def _status_message(*, installed: bool, present: bool, matches: bool, loaded: bool) -> str:
    if not installed:
        return "schedule artifact present but not owned by bim tx" if present else "no schedule installed"
    if not present:
        return "schedule recorded but its artifact is missing"
    if not matches:
        return "schedule artifact was changed by hand since install"
    return "schedule installed and loaded" if loaded else "schedule installed but not loaded"


def _info(
    *, artifact: str, current: bytes | None, loaded: bool, scheduled_time: str | None, last_maintain: str | None
) -> ScheduleInfo:
    installed = _load_manifest() is not None
    present = current is not None
    matches = current is not None and _owned(current)
    return ScheduleInfo(
        installed=installed,
        message=_status_message(installed=installed, present=present, matches=matches, loaded=loaded),
        artifact_path=artifact,
        present_on_disk=present,
        hash_matches=matches,
        loaded=loaded,
        scheduled_time=scheduled_time,
        last_maintain=last_maintain,
    )


# --- macOS launchd -----------------------------------------------------------


def _plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def _mac_log() -> Path:
    return Path.home() / "Library" / "Logs" / "bim" / "tx.log"


def _domain() -> str:
    return f"gui/{os.getuid()}"


def _launchd_loaded() -> bool:
    return _run(["launchctl", "print", f"{_domain()}/{LABEL}"], check=False).returncode == 0


def _reload_old_job(exc: OSError, plist: Path, old_manifest: bytes | None, *, restore: bool) -> None:
    """Undo a failed replace: restore the old manifest, load the old job, and note each failure on ``exc``."""
    try:
        if restore:
            _restore_manifest(old_manifest)
    except OSError as err:
        exc.add_note(f"restoring the old {LABEL} manifest also failed: {err}")
    reload = _run(["launchctl", "bootstrap", _domain(), str(plist)], check=False)
    if reload.returncode != 0:
        exc.add_note(f"launchctl bootstrap of the old {LABEL} job also failed: {_failure_detail(reload)}")


def _install_launchd(binary: str, hour: int, minute: int, path_env: str, now: dt.datetime) -> ScheduleResult:
    plist = _plist_path()
    rendered = render_plist(binary=binary, hour=hour, minute=minute, path_env=path_env, log_path=str(_mac_log()))
    current = plist.read_bytes() if plist.exists() else None
    previous = current if current != rendered.encode("utf-8") else None
    unowned = current is not None and not _owned(current)
    if unowned and previous is not None:
        return _refusal(str(plist), "overwrite")
    loaded = _launchd_loaded()
    if unowned and loaded:
        return _refusal(str(plist), "overwrite")
    if current is None and loaded:
        message = f"refusing to install: {LABEL} is loaded but {plist} is missing, so bim tx cannot own it"
        return ScheduleResult(False, message, str(plist))
    _mac_log().parent.mkdir(parents=True, exist_ok=True)
    plist.parent.mkdir(parents=True, exist_ok=True)
    manifest = _manifest("darwin", str(plist), rendered, binary, now)
    old_manifest = _read_manifest_bytes()
    if loaded:
        bootout_done = _run(["launchctl", "bootout", f"{_domain()}/{LABEL}"], check=False)
        if bootout_done.returncode != 0:
            message = f"launchctl bootout failed, schedule unchanged: {_failure_detail(bootout_done)}"
            return ScheduleResult(False, message, str(plist))
    manifest_written = False
    try:
        _write_manifest(manifest, previous=previous)
        manifest_written = True
        atomic_write_text(plist, rendered)
    except OSError as exc:
        if loaded:  # the old job was unloaded: put back its manifest and load it again
            _reload_old_job(exc, plist, old_manifest if manifest_written else None, restore=manifest_written)
        raise
    done = _run(["launchctl", "bootstrap", _domain(), str(plist)], check=False)
    if done.returncode != 0:
        message = f"wrote {plist} but launchctl bootstrap failed: {_failure_detail(done)}"
        return ScheduleResult(False, message, str(plist))
    if previous is not None:
        _write_manifest(manifest)
    return ScheduleResult(True, f"installed {LABEL} daily at {hour:02d}:{minute:02d} ({plist})", str(plist))


def _plist_time(current: bytes | None) -> str | None:
    if current is None:
        return None
    text = current.decode("utf-8", errors="replace")
    hour = re.search(r"<key>Hour</key>\s*<integer>(\d+)</integer>", text)
    minute = re.search(r"<key>Minute</key>\s*<integer>(\d+)</integer>", text)
    if hour is None or minute is None:
        return None
    return f"{int(hour.group(1)):02d}:{int(minute.group(1)):02d}"


def _status_launchd(last_maintain: str | None) -> ScheduleInfo:
    plist = _plist_path()
    current = plist.read_bytes() if plist.is_file() else None
    return _info(
        artifact=str(plist),
        current=current,
        loaded=_launchd_loaded(),
        scheduled_time=_plist_time(current),
        last_maintain=last_maintain,
    )


def _uninstall_launchd() -> ScheduleResult:
    plist = _plist_path()
    if not plist.exists():
        if _launchd_loaded():
            message = f"{LABEL} is loaded but {plist} is missing; run launchctl bootout {_domain()}/{LABEL} first"
            return ScheduleResult(False, message, str(plist))
        _manifest_path().unlink(missing_ok=True)
        return ScheduleResult(True, f"no schedule at {plist}; nothing to remove", str(plist))
    if not _owned(plist.read_bytes()):
        return _refusal(str(plist), "remove")
    if _launchd_loaded():
        done = _run(["launchctl", "bootout", f"{_domain()}/{LABEL}"], check=False)
        if done.returncode != 0:
            message = f"launchctl bootout failed while {LABEL} was loaded: {_failure_detail(done)}"
            return ScheduleResult(False, message, str(plist))
    plist.unlink()
    _manifest_path().unlink(missing_ok=True)
    return ScheduleResult(True, f"removed {LABEL} ({plist})", str(plist))


# --- Linux cron --------------------------------------------------------------


def _cron_log() -> Path:
    return tx_state_dir().parent / "tx.log"


def _read_crontab() -> tuple[str, str | None]:
    """Return the crontab text and a read error (``None`` on success); "no crontab" reads as empty."""
    done = _run(["crontab", "-l"], check=False)
    if done.returncode == 0:
        return done.stdout, None
    if done.returncode == 1 and "no crontab" in done.stderr:
        return "", None
    return "", f"cannot read the crontab: {_failure_detail(done)}"


def _split_block(crontab: str) -> tuple[str, str | None]:
    """Return the crontab without its managed block, and the block (``None`` when absent).

    Raises:
        _CorruptMarkersError: If the markers do not form one ordered pair.
    """
    lines = crontab.splitlines(keepends=True)
    bare = [line.rstrip("\r\n") for line in lines]
    markers = [(i, line) for i, line in enumerate(bare) if line.strip().startswith(MANAGED_MARKER)]
    if not markers:
        return crontab, None
    if [line for _, line in markers] != [_BEGIN, _END]:
        msg = f"ambiguous crontab markers: expected one {_BEGIN!r} followed by one {_END!r}"
        raise _CorruptMarkersError(msg)
    (start, _), (end, _) = markers
    if any(line != line.rstrip() for line in bare[start : end + 1]):
        msg = f"ambiguous managed block: trailing whitespace between {_BEGIN!r} and {_END!r}"
        raise _CorruptMarkersError(msg)
    block = "\n".join(bare[start : end + 1]) + "\n"
    return "".join(lines[:start] + lines[end + 1 :]), block


def _crontab_changed(first_read: str) -> ScheduleResult | None:
    """Return a refusal when the crontab differs from ``first_read``, else ``None``."""
    again, error = _read_crontab()
    if error is None and again == first_read:
        return None
    return ScheduleResult(False, error or "refusing to write: the crontab changed during the operation", _CRON_ARTIFACT)


def _apply_crontab(text: str, message: str) -> ScheduleResult:
    done = _run(["crontab", "-"], check=False, input_text=text)
    if done.returncode != 0:
        return ScheduleResult(False, f"crontab write failed: {_failure_detail(done)}", _CRON_ARTIFACT)
    return ScheduleResult(True, message, _CRON_ARTIFACT)


def _install_cron(binary: str, hour: int, minute: int, path_env: str, now: dt.datetime) -> ScheduleResult:
    log = _cron_log()
    rendered = render_cron_line(binary=binary, hour=hour, minute=minute, path_env=path_env, log_path=str(log))
    crontab, error = _read_crontab()
    if error is not None:
        return ScheduleResult(False, error, _CRON_ARTIFACT)
    try:
        rest, block = _split_block(crontab)
    except _CorruptMarkersError as exc:
        return ScheduleResult(False, f"refusing to install: {exc}", _CRON_ARTIFACT)
    previous = block.encode("utf-8") if block is not None and block != rendered else None
    if previous is not None and not _owned(previous):
        return _refusal(_CRON_ARTIFACT, "overwrite")
    log.parent.mkdir(parents=True, exist_ok=True)
    manifest = _manifest("linux", _CRON_ARTIFACT, rendered, binary, now)
    old_manifest = _read_manifest_bytes()
    _write_manifest(manifest, previous=previous)
    changed = _crontab_changed(crontab)  # right before the replacement, after the manifest publish
    if changed is not None:
        _restore_manifest(old_manifest)
        return changed
    if rest and not rest.endswith("\n"):
        rest += "\n"
    result = _apply_crontab(rest + rendered, f"installed crontab entry daily at {hour:02d}:{minute:02d}")
    if previous is not None and result.success:
        _write_manifest(manifest)
    return result


def _cron_time(block: str | None) -> str | None:
    for line in (block or "").splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[0].isdigit() and fields[1].isdigit():
            return f"{int(fields[1]):02d}:{int(fields[0]):02d}"
    return None


def _status_cron(last_maintain: str | None) -> ScheduleInfo:
    crontab, error = _read_crontab()
    if error is not None:
        raise OSError(error)
    _, block = _split_block(crontab)
    return _info(
        artifact=_CRON_ARTIFACT,
        current=block.encode("utf-8") if block is not None else None,
        loaded=block is not None,
        scheduled_time=_cron_time(block),
        last_maintain=last_maintain,
    )


def _uninstall_cron() -> ScheduleResult:
    crontab, error = _read_crontab()
    if error is not None:
        return ScheduleResult(False, error, _CRON_ARTIFACT)
    try:
        rest, block = _split_block(crontab)
    except _CorruptMarkersError as exc:
        return ScheduleResult(False, f"refusing to uninstall: {exc}", _CRON_ARTIFACT)
    if block is None:
        _manifest_path().unlink(missing_ok=True)
        return ScheduleResult(True, "no managed crontab block; nothing to remove", _CRON_ARTIFACT)
    if not _owned(block.encode("utf-8")):
        return _refusal(_CRON_ARTIFACT, "remove")
    changed = _crontab_changed(crontab)
    if changed is not None:
        return changed
    result = _apply_crontab(rest, "removed the managed crontab block")
    if result.success:
        _manifest_path().unlink(missing_ok=True)
    return result


# --- Public API --------------------------------------------------------------


def install(
    *, binary: str, hour: int, minute: int, path_env: str | None = None, now: dt.datetime | None = None
) -> ScheduleResult:
    """Install or re-install the daily schedule for ``binary`` at ``hour:minute``.

    Raises:
        UnsupportedPlatformError: On a platform other than macOS or Linux.
        LockBusyError: While another BIM command is changing the schedule.
        OSError: When writing the manifest or the artifact fails.
    """
    platform = _platform()
    env = path_env if path_env is not None else os.environ.get("PATH", "")
    stamp = now if now is not None else dt.datetime.now().astimezone()
    with acquire_lock(tx_state_dir() / "schedule.lock"):
        if platform == "darwin":
            return _install_launchd(binary, hour, minute, env, stamp)
        return _install_cron(binary, hour, minute, env, stamp)


def status(*, last_maintain: str | None = None) -> ScheduleInfo:
    """Report the schedule; ``last_maintain`` is passed through.

    Raises:
        UnsupportedPlatformError: On a platform other than macOS or Linux.
        OSError: When the artifact or scheduler cannot be read.
        ValueError: When the crontab has invalid managed markers.
    """
    if _platform() == "darwin":
        return _status_launchd(last_maintain)
    return _status_cron(last_maintain)


def uninstall() -> ScheduleResult:
    """Remove an owned, unmodified schedule artifact; refuse anything else.

    Raises:
        UnsupportedPlatformError: On a platform other than macOS or Linux.
        LockBusyError: While another BIM command is changing the schedule.
    """
    platform = _platform()
    with acquire_lock(tx_state_dir() / "schedule.lock"):
        if platform == "darwin":
            return _uninstall_launchd()
        return _uninstall_cron()
