"""Undo of migrate_ids.py (spike, PRD 00162).

migrate_ids.py loads this module by path and sets `_m` to itself before it runs this code, so every
write and rename goes through the globals of the migrate_ids module that loaded it.

Design: docs/dev/project-management/designs/00162-bim-migrate-ids-to-utc-v1-design.md
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import ModuleType

from migrate_ids_text import _unprotected, stem_pattern  # migrate_ids.py registers the text module

_m: ModuleType  # the loading migrate_ids module, set before this module runs

MAP_VERSION = _m.MAP_VERSION
TEMP_SUFFIX = _m.TEMP_SUFFIX
MigrationError = _m.MigrationError
UndoReport = _m.UndoReport
_Op = _m._Op
_execute = _m._execute
_read_inbox = _m._read_inbox
_read_notes = _m._read_notes
_reverse = _m._reverse
_rewriter = _m._rewriter
_sha = _m._sha

_HEX = re.compile(r"[0-9a-f]{64}")
_RUN_ID = re.compile(r"\d{8}T\d{6}Z")
_MAP_SCHEMA = {"version": (int,), "vault": (str,), "run_id": (str,), "naive_timezone": (str,), "files": (list,)}
_RECORD_SCHEMA = dict.fromkeys(("old_path", "new_path", "sha256_before", "sha256_after"), (str,)) | dict.fromkeys(
    ("temp_path", "old_id", "new_id", "old_date_line", "new_date_line"), (str, type(None))
)


def _typed(obj: object, schema: Mapping[str, tuple[type, ...]]) -> bool:
    return isinstance(obj, dict) and all(k in obj and isinstance(obj[k], t) for k, t in schema.items())


def _check_record(rec: object, vault: Path, map_file: Path) -> None:
    """Paths stay inside notes/ or inbox/; an inbox record keeps its path and has no temp."""
    ok = _typed(rec, _RECORD_SCHEMA) and all(_HEX.fullmatch(rec[k]) for k in ("sha256_before", "sha256_after"))
    homes = (vault / "notes", vault / "inbox")
    for key in ("old_path", "new_path", "temp_path"):
        value = rec[key] if ok else None
        if value is not None:
            pure = PurePosixPath(value)
            inside = any((vault / value).resolve().is_relative_to(home) for home in homes)
            ok = not pure.is_absolute() and ".." not in pure.parts and inside
    if ok and any((vault / rec[k]).resolve().is_relative_to(homes[1]) for k in ("old_path", "new_path")):
        ok = rec["temp_path"] is None and rec["old_path"] == rec["new_path"]
    if not ok:
        raise MigrationError(f"{map_file}: bad record {rec!r}")


def _load_map(vault: Path, map_file: Path) -> dict:
    try:
        data = json.loads(map_file.read_text("utf-8"))
    except (OSError, ValueError) as exc:
        raise MigrationError(f"{map_file}: cannot read the map: {exc}") from exc
    if not _typed(data, _MAP_SCHEMA) or data["version"] != MAP_VERSION or not _RUN_ID.fullmatch(data["run_id"]):
        raise MigrationError(f"{map_file}: not a version {MAP_VERSION} migration map")
    if data["vault"] != str(vault):
        raise MigrationError(f"{map_file}: the map is for vault {data['vault']}, not {vault}")
    for root in (vault / "notes", vault / "inbox"):
        if root.is_symlink():
            raise MigrationError(f"{root} is a symlink")
    for rec in data["files"]:
        _check_record(rec, vault, map_file)
        if rec["temp_path"] not in (None, f"{rec['old_path']}.{data['run_id']}{TEMP_SUFFIX}"):
            raise MigrationError(f"{map_file}: {rec['temp_path']} is not the apply temp of {rec['old_path']}")
    for key in ("old_path", "new_path"):
        if len({rec[key] for rec in data["files"]}) != len(data["files"]):
            raise MigrationError(f"{map_file}: two records share a {key}")
    return data


@dataclass(frozen=True)
class _Entry:
    """One map record with absolute paths."""

    old: Path
    new: Path
    temp: Path | None
    undo_temp: Path | None  # only a renamed file is staged there
    before: str
    after: str
    note: tuple[str, str | None, str] | None  # old_id, old_date_line, new_date_line


def _entry(vault: Path, run_id: str, rec: Mapping) -> _Entry:
    new, temp = vault / rec["new_path"], vault / rec["temp_path"] if rec["temp_path"] else None
    note = (rec["old_id"], rec["old_date_line"], rec["new_date_line"]) if rec["old_id"] is not None else None
    renamed = rec["old_path"] != rec["new_path"]
    undo_temp = new.with_name(f"{new.name}.undo-{run_id}{TEMP_SUFFIX}") if renamed else None
    return _Entry(vault / rec["old_path"], new, temp, undo_temp, rec["sha256_before"], rec["sha256_after"], note)


@dataclass(frozen=True)
class _State:
    kind: str  # "unchanged", "restore" (reverse the source), "temp" (source holds the old bytes), "skip"
    source: Path | None
    data: bytes | None  # bytes of the file where the entry sits now
    cleanup: tuple[Path, ...]  # tool temps to remove


def _read(path: Path | None) -> bytes | None:
    return path.read_bytes() if path is not None and path.is_file() else None


def _classify(e: _Entry, owner_before: str | None, moved_onto: bool) -> _State:
    """The first rule that holds, from the bytes on disk; moved_onto: another entry moves bytes equal to
    e.before onto e.old, so those bytes are that entry's and never prove e unchanged."""
    # apply never maps a symlink, so a symlink on any path of the entry was made after apply: not ours to touch
    if any(p is not None and p.is_symlink() for p in (e.old, e.new, e.temp, e.undo_temp)):
        return _State("skip", None, _read(e.new), ())
    old, new, undo, temp = _read(e.old), _read(e.new), _read(e.undo_temp), _read(e.temp)
    temp_done = (e.temp,) if temp is not None and _sha(temp) == e.before else ()
    if old is not None and _sha(old) == e.before and not moved_onto:
        undo_done = (e.undo_temp,) if undo is not None and _sha(undo) == e.after else ()
        return _State("unchanged", None, old, temp_done + undo_done)
    if new is not None and _sha(new) == e.after:
        return _State("restore", e.new, new, temp_done)
    if undo is not None and _sha(undo) == e.after:
        return _State("restore", e.undo_temp, undo, temp_done)
    if new is not None and _sha(new) != owner_before:
        return _State("skip", None, new, ())
    if temp_done:
        return _State("temp", e.temp, temp, temp_done)
    return _State("skip", None, None, ())


def _linked(targets: Mapping[str, int], blobs: Iterable[bytes | None]) -> set[int]:
    """Indices of the targets whose stem a blob links, in unprotected spans."""
    if not targets:
        return set()
    pattern = stem_pattern(targets)
    return {
        targets[m.group(2).decode()]
        for data in blobs
        if data
        for a, b in _unprotected(data)
        for m in pattern.finditer(data, a, b)
    }


def _settle(entries: list[_Entry], states: list[_State], unmapped: list[bytes]) -> tuple[list[int], dict[int, bytes]]:
    """Skip fixpoint; returns the entries to restore and their old bytes. unmapped: the notes and inbox
    files no entry names."""
    skipped = {i for i, s in enumerate(states) if s.kind == "skip"}
    while True:
        live = [i for i, e in enumerate(entries) if i not in skipped and e.old != e.new]
        inverse = _rewriter({entries[i].new.stem: entries[i].old.stem for i in live})
        restoring = [i for i, s in enumerate(states) if s.kind in ("restore", "temp") and i not in skipped]
        out = {
            i: states[i].data if states[i].kind == "temp" else _reverse(states[i].data, inverse, entries[i].note)
            for i in restoring
        }
        add = {i for i in restoring if _sha(out[i]) != entries[i].before}
        targets = {entries[i].new.stem: i for i in restoring if i in live}
        # only skipped and unmapped files keep their after-state links; unchanged files still link old stems
        blobs = [s.data for i, s in enumerate(states) if i in skipped] + unmapped
        add |= _linked(targets, blobs)
        staged = {entries[i].new for i in targets.values() if states[i].source == entries[i].new}
        add |= {i for i in targets.values() if entries[i].old.exists() and entries[i].old not in staged}
        if not add:
            return restoring, out
        skipped |= add


def _undo_op(e: _Entry, s: _State, data: bytes) -> _Op:
    stage = (e.new, e.undo_temp) if s.source == e.new and e.old != e.new else None
    via_undo_temp = stage is not None or s.source == e.undo_temp
    return _Op(e.old, data, e.old != e.new, stage, ((e.undo_temp,) if via_undo_temp else ()) + s.cleanup)


def undo_migration(vault: Path, map_file: Path) -> UndoReport:
    vault = vault.resolve()
    data = _load_map(vault, map_file)
    entries = [_entry(vault, data["run_id"], rec) for rec in data["files"]]
    owners = {e.old: e.before for e in entries}
    moved_in = {(e.new, e.after) for e in entries if e.old != e.new}
    mapped = {p for e in entries for p in (e.old, e.new)}
    try:
        states = [_classify(e, owners.get(e.new), (e.old, e.before) in moved_in) for e in entries]
        live = _read_notes(vault / "notes")[0] | _read_inbox(vault)
        unmapped = [d for p, d in live.items() if p not in mapped]
    except OSError as exc:
        raise MigrationError(f"{exc.filename}: {exc}") from exc
    restoring, out = _settle(entries, states, unmapped)
    unchanged = [i for i, s in enumerate(states) if s.kind == "unchanged"]
    ops = [_undo_op(entries[i], states[i], out[i]) for i in restoring]
    _execute(ops, map_file, [p for i in unchanged for p in states[i].cleanup])
    return UndoReport(
        restored=tuple(entries[i].old for i in restoring),
        unchanged=tuple(entries[i].old for i in unchanged),
        skipped=tuple(e.new for i, e in enumerate(entries) if i not in restoring and i not in unchanged),
    )
