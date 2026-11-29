"""Migrate bim zettel ids from local wall-clock time to UTC (spike, PRD 00162).

Design: docs/dev/project-management/designs/00162-bim-migrate-ids-to-utc-v1-design.md
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from buvis.pybase.filesystem import atomic_write_bytes

DEFAULT_ZONE = "Europe/Prague"
SUFFIX_SECONDS = range(60, 100)  # 60..99 inclusive
MAP_VERSION = 1
TEMP_SUFFIX = ".migrating"  # temp file name: f"{path.name}.{run_id}{TEMP_SUFFIX}"

REASON_AMBIGUOUS = "ambiguous local time (DST fold)"
REASON_NONEXISTENT = "nonexistent local time (DST gap)"
REASON_DATE_ONLY = "date has no time"
REASON_UNPARSEABLE = "date cannot be parsed"
REASON_BAD_ID_TIME = "old id is not a valid time"
REASON_NO_SUFFIX = "no free collision suffix 60-99"
REASON_NOT_UTF8 = "frontmatter is not UTF-8"
REASON_SYMLINK = "file is a symlink"
REASON_STEM_SHARED = "old stem shared with another file"
REASON_TYPE_UNKNOWN = "type is a block scalar or empty"

# the pure text helpers live in migrate_ids_text.py; load it by path
_text_spec = importlib.util.spec_from_file_location("migrate_ids_text", Path(__file__).with_name("migrate_ids_text.py"))
_text = importlib.util.module_from_spec(_text_spec)
sys.modules["migrate_ids_text"] = _text
_text_spec.loader.exec_module(_text)
from migrate_ids_text import (  # the text module is registered above
    DATE_LINE,
    FRONTMATTER,
    ID_LINE,
    TYPE_BLOCK,
    TYPE_DOCUMENT,
    _hits,
    _link_targets,
    leftover_pattern,
    rewrite_references,
    stem_pattern,
)

_EXCLUDED_DIRS = {".obsidian", ".trash"}


@dataclass(frozen=True)
class NoteChange:
    path: Path  # absolute old path
    new_path: Path  # absolute; equals path when the stem does not start with the old id or the id is unchanged
    old_id: str
    new_id: str  # equals old_id for an "already on UTC" note
    old_date_line: str | None  # decoded line without line ending; None when the note had no date line
    new_date_line: str
    date_changed: bool


@dataclass(frozen=True)
class Skip:
    path: Path
    reason: str  # one REASON_* constant


@dataclass(frozen=True)
class Plan:
    vault: Path  # resolved
    naive_timezone: str
    changes: tuple[NoteChange, ...]  # notes whose id, file name or date line change, sorted by (old_id, path)
    skips: tuple[Skip, ...]
    already_utc: tuple[Path, ...]  # new_id == old_id (date line may still change)
    local_digit_mismatch: tuple[Path, ...]  # old id (12 digits padded "00") != wall-clock digits of the resolved date
    kept_attachments: tuple[Path, ...]  # non-.md files under notes/ whose stem starts with a migrating old id
    reference_count: int  # references the apply will rewrite
    hashes: Mapping[Path, str]  # sha256 hex of every .md under notes/ and inbox/ as read by the plan


class MigrationError(Exception):
    """Any premise or apply failure; the message names the file."""

    def __init__(self, message: str, map_file: Path | None = None) -> None:
        super().__init__(message)
        self.map_file = map_file  # set for every error raised after apply step 4


@dataclass(frozen=True)
class ApplyResult:
    map_file: Path
    outside_references: tuple[Path, ...]  # .md files outside notes/ and inbox/ that link an old stem; not rewritten


@dataclass(frozen=True)
class UndoReport:
    restored: tuple[Path, ...]
    unchanged: tuple[Path, ...]
    skipped: tuple[Path, ...]  # changed since apply; left untouched


@dataclass(frozen=True)
class _Note:
    """A note whose date resolved; the plan maps it or keeps its id."""

    path: Path
    old_id: str
    aware: datetime
    date_changed: bool
    old_line: str | None
    new_line: str

    @property
    def base(self) -> str:
        return self.aware.astimezone(UTC).strftime("%Y%m%d%H%M%S")

    @property
    def rest(self) -> str | None:
        """Stem tail after the old id when the stem starts with the id as a token, else None."""
        rest = self.path.stem.removeprefix(self.old_id)
        return rest if self.path.stem.startswith(self.old_id) and not rest[:1].isdigit() else None


# --- time zone resolution ------------------------------------------------------
def localize(naive: datetime, zone: ZoneInfo) -> datetime | str:
    a = naive.replace(tzinfo=zone, fold=0)
    b = naive.replace(tzinfo=zone, fold=1)
    if a.utcoffset() == b.utcoffset():
        return a
    if a.astimezone(UTC).astimezone(zone).replace(tzinfo=None) != naive:
        return REASON_NONEXISTENT
    return REASON_AMBIGUOUS


def resolve_date(value: str, zone: ZoneInfo) -> tuple[datetime, bool] | str:
    """Return (aware date, date_changed) or a REASON_* string."""
    if not re.search(r"\d[T ]\d", value):
        try:
            date.fromisoformat(value)
        except ValueError:
            return REASON_UNPARSEABLE
        return REASON_DATE_ONLY
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return REASON_UNPARSEABLE
    try:
        if parsed.tzinfo is not None:
            parsed.astimezone(UTC)
            return parsed, False
        aware = localize(parsed, zone)
        if isinstance(aware, str):
            return aware
        aware.astimezone(UTC)
    except OverflowError:
        return REASON_UNPARSEABLE
    return aware, True


def _from_date_line(m: re.Match[bytes], zone: ZoneInfo) -> tuple[datetime, bool, str | None, str] | str:
    resolved = resolve_date(m.group(2).decode(), zone)
    if isinstance(resolved, str):
        return resolved
    aware, changed = resolved
    line = m.group(0).decode().removesuffix("\r")
    if not changed:
        return aware, False, line, line
    offset = aware.replace(microsecond=0).isoformat()[19:].encode()
    new = m.string[m.start() : m.end(2)] + offset + m.string[m.end(2) : m.end()]
    return aware, True, line, new.decode().removesuffix("\r")


def _from_old_id(old_id: str, zone: ZoneInfo) -> tuple[datetime, bool, str | None, str] | str:
    try:
        naive = datetime.strptime(old_id.ljust(14, "0"), "%Y%m%d%H%M%S")
    except ValueError:
        return REASON_BAD_ID_TIME
    aware = localize(naive, zone)
    return aware if isinstance(aware, str) else (aware, True, None, "date: " + aware.isoformat())


def _resolve_note(path: Path, data: bytes, fm: re.Match[bytes], old_id: str, zone: ZoneInfo) -> _Note | Skip | None:
    """None for a document zettel; a Skip when the note keeps its id; else the resolved note."""
    span = fm.start(), fm.end()
    if TYPE_BLOCK.search(data, *span):
        return Skip(path, REASON_TYPE_UNKNOWN)
    if TYPE_DOCUMENT.search(data, *span):
        return None
    try:
        data[span[0] : span[1]].decode()
    except UnicodeDecodeError:
        return Skip(path, REASON_NOT_UTF8)
    date_m = DATE_LINE.search(data, *span)
    resolved = _from_date_line(date_m, zone) if date_m else _from_old_id(old_id, zone)
    return Skip(path, resolved) if isinstance(resolved, str) else _Note(path, old_id, *resolved)


# --- planning --------------------------------------------------------------------
def _read_notes(notes_dir: Path) -> tuple[dict[Path, bytes], list[Skip]]:
    files: dict[Path, bytes] = {}
    skips: list[Skip] = []
    for path in sorted(notes_dir.rglob("*.md")):
        if path.is_symlink():
            skips.append(Skip(path, REASON_SYMLINK))
        elif path.is_file():
            files[path] = path.read_bytes()
    return files, skips


def _read_inbox(vault: Path) -> dict[Path, bytes]:
    """Every .md under inbox/, at any depth, symlinks skipped; a missing inbox/ reads as no files."""
    inbox = vault / "inbox"
    if inbox.is_symlink():
        raise MigrationError(f"{inbox} is a symlink")
    return _read_notes(inbox)[0] if inbox.is_dir() else {}


def _select(files: Mapping[Path, bytes], zone: ZoneInfo, skips: list[Skip]) -> tuple[list[_Note], set[str]]:
    """Resolve every note; return the resolved notes and the ids that are kept."""
    notes: list[_Note] = []
    taken: set[str] = set()
    for path, data in files.items():
        fm = FRONTMATTER.match(data)
        id_m = ID_LINE.search(data, fm.start(), fm.end()) if fm else None
        if fm is None or id_m is None:
            continue
        old_id = id_m.group(2).decode()
        result = _resolve_note(path, data, fm, old_id, zone)
        if isinstance(result, _Note):
            notes.append(result)
            continue
        taken.add(old_id)
        if result is not None:
            skips.append(result)
    return notes, taken


def _free_id(note: _Note, ids: set[str], stems: set[str]) -> str | None:
    rest = note.rest
    for candidate in [note.base, *(note.base[:12] + f"{s:02d}" for s in SUFFIX_SECONDS)]:
        if candidate in ids or (rest is not None and (candidate + rest).casefold() in stems):
            continue
        return candidate
    return None


def _assign_ids(moving: list[_Note], taken: set[str], occupied: set[str]) -> tuple[dict[Path, str], list[_Note]]:
    """Pick new ids in order; a note with no free id keeps its id and stem, then the loop reruns."""
    kept: list[_Note] = []
    while True:
        ids = taken | {n.old_id for n in kept}
        stems = occupied | {n.path.stem.casefold() for n in kept}
        kept_paths = {n.path for n in kept}
        chosen: dict[Path, str] = {}
        new_kept: list[_Note] = []
        for note in moving:
            if note.path in kept_paths:
                continue
            new_id = _free_id(note, ids, stems)
            if new_id is None:
                new_kept.append(note)
                continue
            chosen[note.path] = new_id
            ids.add(new_id)
            if note.rest is not None:
                stems.add((new_id + note.rest).casefold())
        if not new_kept:
            return chosen, kept
        kept += new_kept


def _change(note: _Note, new_id: str) -> NoteChange:
    rest = note.rest
    new_path = note.path.with_name(new_id + rest + note.path.suffix) if rest is not None else note.path
    return NoteChange(note.path, new_path, note.old_id, new_id, note.old_line, note.new_line, note.date_changed)


def _vault_entries(vault: Path) -> list[Path]:
    return [p for p in vault.rglob("*") if not _EXCLUDED_DIRS & set(p.relative_to(vault).parts)]


def _reference_count(files: Mapping[Path, bytes], changes: list[NoteChange]) -> int:
    stem_map = {c.path.stem: c.new_path.stem for c in changes if c.new_path != c.path}
    if not stem_map:
        return 0
    pattern = stem_pattern(stem_map)
    return sum(rewrite_references(data, pattern, stem_map)[1] for data in files.values())


def plan_migration(vault: Path, naive_timezone: str = DEFAULT_ZONE) -> Plan:
    vault = vault.resolve()
    notes_dir = vault / "notes"
    if notes_dir.is_symlink() or not notes_dir.is_dir():
        raise MigrationError(f"{notes_dir} is not a directory")
    files, skips = _read_notes(notes_dir)
    inbox = _read_inbox(vault)  # inbox files are never notes: links only
    notes, taken = _select(files, ZoneInfo(naive_timezone), skips)
    entries = _vault_entries(vault)
    md_stems = Counter(p.stem.casefold() for p in entries if p.suffix == ".md" and (p.is_symlink() or p.is_file()))
    moving: list[_Note] = []
    already: list[_Note] = []
    for note in notes:
        if note.base == note.old_id:
            already.append(note)
        elif note.rest is not None and md_stems[note.path.stem.casefold()] > 1:
            skips.append(Skip(note.path, REASON_STEM_SHARED))
        else:
            moving.append(note)
            continue
        taken.add(note.old_id)
    renaming = {n.path for n in moving if n.rest is not None}
    occupied = {p.stem.casefold() for p in entries if p not in renaming}
    occupied |= _link_targets([*files.values(), *inbox.values()]) - {p.stem.casefold() for p in renaming}
    new_ids, kept = _assign_ids(sorted(moving, key=lambda n: (n.old_id, n.path)), taken, occupied)
    skips += [Skip(n.path, REASON_NO_SUFFIX) for n in kept]
    changes = [_change(n, n.old_id) for n in already if n.date_changed]
    changes += [_change(n, new_ids[n.path]) for n in moving if n.path in new_ids]
    changes.sort(key=lambda c: (c.old_id, c.path))
    migrating = tuple(c.old_id for c in changes if c.new_id != c.old_id)
    return Plan(
        vault=vault,
        naive_timezone=naive_timezone,
        changes=tuple(changes),
        skips=tuple(sorted(skips, key=lambda s: s.path)),
        already_utc=tuple(n.path for n in already),
        local_digit_mismatch=tuple(
            n.path for n in notes if n.old_id.ljust(14, "0") != n.aware.strftime("%Y%m%d%H%M%S")
        ),
        kept_attachments=tuple(
            p
            for p in sorted(entries)
            if p.is_relative_to(notes_dir) and p.suffix != ".md" and p.is_file() and p.stem.startswith(migrating)
        ),
        reference_count=_reference_count(files | inbox, changes),
        hashes={path: hashlib.sha256(data).hexdigest() for path, data in (files | inbox).items()},
    )


# --- shared by apply and undo ----------------------------------------------------
def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _rewriter(stem_map: Mapping[str, str]) -> Callable[[bytes], bytes]:
    if not stem_map:
        return lambda data: data
    pattern = stem_pattern(stem_map)
    return lambda data: rewrite_references(data, pattern, stem_map)[0]


def _edit_note(data: bytes, to_id: str, from_line: str | None, to_line: str | None) -> bytes:
    """Set the frontmatter id to to_id and turn date line from_line into to_line (None: no date line)."""
    span = FRONTMATTER.match(data).span()
    if from_line is None and to_line is not None:  # insert after the id line, with its line ending
        id_m = ID_LINE.search(data, *span)
        at = id_m.end() + 1
        eol = b"\r\n" if id_m.group(0).endswith(b"\r") else b"\n"
        data = data[:at] + to_line.encode() + eol + data[at:]
    elif from_line is not None and from_line != to_line:
        start = DATE_LINE.search(data, *span).start()
        end = start + len(from_line.encode())
        if to_line is None:  # drop the line with its line ending
            end = data.index(b"\n", end) + 1
        data = data[:start] + (to_line or "").encode() + data[end:]
    id_m = ID_LINE.search(data, *FRONTMATTER.match(data).span())
    return data[: id_m.start(2)] + to_id.encode() + data[id_m.end(2) :]


def _reverse(data: bytes, inverse: Callable[[bytes], bytes], note: tuple[str, str | None, str] | None) -> bytes:
    """Inverse reference rewrite, then the inverse note edits; note = (old_id, old_date_line, new_date_line)."""
    data = inverse(data)
    return _edit_note(data, note[0], note[2], note[1]) if note else data


@dataclass(frozen=True)
class _Op:
    """Phase A moves stage[0] to stage[1]; phase B writes data to dest, then removes the paths in remove."""

    dest: Path
    data: bytes
    renamed: bool  # dest is not the path the file had when the run started
    stage: tuple[Path, Path] | None = None
    remove: tuple[Path, ...] = ()


def _execute(ops: list[_Op], map_file: Path | None, remove: Iterable[Path] = ()) -> None:
    """Stage every moved source to its temp, then write every dest; an OSError becomes MigrationError."""
    vacated: set[Path] = set()
    current: Path | None = None
    try:
        for op in ops:
            if op.stage:
                source, current = op.stage
                if current.exists():
                    raise MigrationError(f"{current}: temp file exists", map_file)
                os.rename(source, current)
                vacated.add(source)
        for op in ops:
            current = op.dest
            if op.renamed and op.dest.exists() and op.dest not in vacated:
                raise MigrationError(f"{op.dest}: target exists", map_file)
            atomic_write_bytes(op.dest, op.data)
            for current in op.remove:
                current.unlink()
        for current in remove:
            current.unlink()
    except OSError as exc:
        raise MigrationError(f"{current}: {exc}", map_file) from exc


# --- apply -------------------------------------------------------------------------
@dataclass(frozen=True)
class _Kept:
    """A file the apply rewrites or renames."""

    path: Path
    new_path: Path
    change: NoteChange | None
    before: bytes
    after: bytes


def _prepare(plan: Plan, stem_map: Mapping[str, str]) -> list[_Kept]:
    """After bytes of every changed file; refuses a linked notes or inbox root, drift since the plan, and
    an old stem left in the after bytes of any note or inbox file."""
    notes = plan.vault / "notes"
    if notes.is_symlink() or not notes.is_dir():
        raise MigrationError(f"{notes} is not a directory")
    files = _read_notes(notes)[0] | _read_inbox(plan.vault)
    hashes = {path: _sha(data) for path, data in files.items()}
    drift = sorted(p for p in hashes.keys() | plan.hashes.keys() if hashes.get(p) != plan.hashes.get(p))
    if drift:
        raise MigrationError("changed since the plan: " + ", ".join(str(p) for p in drift))
    changes = {c.path: c for c in plan.changes}
    rewrite = _rewriter(stem_map)
    kept, afters = [], {}
    for path, before in files.items():
        c = changes.get(path)
        after = rewrite(_edit_note(before, c.new_id, c.old_date_line, c.new_date_line) if c else before)
        afters[path] = after
        new_path = c.new_path if c else path
        if after != before or new_path != path:
            kept.append(_Kept(path, new_path, c, before, after))
    _refuse_leftovers(afters, set(stem_map) - set(stem_map.values()), None)
    return kept


def _refuse_leftovers(files: Mapping[Path, bytes], stems: set[str], map_file: Path | None) -> None:
    hits = _hits(files, leftover_pattern(stems)) if stems else []
    if hits:
        raise MigrationError("links to an old id left in: " + ", ".join(str(p) for p in hits), map_file)


def _check_reversible(kept: list[_Kept], stem_map: Mapping[str, str]) -> None:
    inverse = _rewriter({new: old for old, new in stem_map.items()})
    for k in kept:
        c = k.change
        if _reverse(k.after, inverse, (c.old_id, c.old_date_line, c.new_date_line) if c else None) != k.before:
            raise MigrationError(f"{k.path}: the rewrite cannot be undone (does it link a new id already?)")


def _outside_references(vault: Path, stems: list[str]) -> list[Path]:
    """.md files outside notes/ and inbox/ that link an old stem; read only."""
    if not stems:
        return []
    homes = (vault / "notes", vault / "inbox")
    md = [p for p in sorted(_vault_entries(vault)) if p.suffix == ".md" and p.is_file()]
    outside = [p for p in md if not any(p.is_relative_to(home) for home in homes)]
    return _hits({p: p.read_bytes() for p in outside}, stem_pattern(stems))


def _apply_temp(path: Path, run_id: str) -> Path:
    return path.with_name(f"{path.name}.{run_id}{TEMP_SUFFIX}")


def _write_map(plan: Plan, map_file: Path, kept: list[_Kept]) -> Path:
    def rel(path: Path) -> str:
        return path.relative_to(plan.vault).as_posix()

    files = []
    for k in kept:
        c = k.change
        note = (c.old_id, c.new_id, c.old_date_line, c.new_date_line) if c else (None,) * 4
        temp = rel(_apply_temp(k.path, map_file.stem)) if k.path != k.new_path else None
        entry = {"old_path": rel(k.path), "new_path": rel(k.new_path), "sha256_before": _sha(k.before)}
        entry |= {"sha256_after": _sha(k.after), "temp_path": temp}
        files.append(entry | dict(zip(("old_id", "new_id", "old_date_line", "new_date_line"), note, strict=True)))
    data = {"version": MAP_VERSION, "vault": str(plan.vault), "run_id": map_file.stem}
    data |= {"naive_timezone": plan.naive_timezone, "files": files}
    map_file.parent.mkdir(parents=True, exist_ok=True)
    if map_file.exists():
        raise MigrationError(f"{map_file}: map file exists")
    atomic_write_bytes(map_file, (json.dumps(data, indent=2, sort_keys=True) + "\n").encode())
    return map_file


def apply_migration(plan: Plan, map_dir: Path, *, now: datetime | None = None) -> ApplyResult:
    map_dir = map_dir.resolve()
    if map_dir.is_relative_to(plan.vault):
        raise MigrationError(f"map dir {map_dir} is inside the vault {plan.vault}")
    stem_map = {c.path.stem: c.new_path.stem for c in plan.changes if c.new_path != c.path}
    leftover = set(stem_map) - set(stem_map.values())
    map_file = None
    try:
        kept = _prepare(plan, stem_map)
        _check_reversible(kept, stem_map)
        outside = _outside_references(plan.vault, list(stem_map))
        for path in outside:
            print(f"warning: {path} links an old id; it is not rewritten", file=sys.stderr)
        run_id = (now or datetime.now(UTC)).strftime("%Y%m%dT%H%M%SZ")
        for k in kept:
            if k.path != k.new_path and _apply_temp(k.path, run_id).exists():
                raise MigrationError(f"{_apply_temp(k.path, run_id)}: temp file exists")
        map_file = _write_map(plan, map_dir / f"{run_id}.json", kept)
        ops = []
        for k in kept:
            temp = _apply_temp(k.path, run_id) if k.path != k.new_path else None
            ops.append(_Op(k.new_path, k.after, temp is not None, temp and (k.path, temp), (temp,) if temp else ()))
        _execute(ops, map_file)
        _refuse_leftovers(_read_notes(plan.vault / "notes")[0] | _read_inbox(plan.vault), leftover, map_file)
    except OSError as exc:
        raise MigrationError(f"{exc.filename}: {exc}", map_file) from exc
    return ApplyResult(map_file, tuple(outside))


# --- undo ------------------------------------------------------------------------
# the undo lives in migrate_ids_undo.py; load it by path, bound to this module
_undo_spec = importlib.util.spec_from_file_location(f"{__name__}_undo", Path(__file__).with_name("migrate_ids_undo.py"))
_undo = importlib.util.module_from_spec(_undo_spec)
_undo._m = sys.modules[__name__]
sys.modules[_undo_spec.name] = _undo
_undo_spec.loader.exec_module(_undo)
undo_migration = _undo.undo_migration


# --- command line ------------------------------------------------------------------
def default_map_dir() -> Path:
    """$XDG_STATE_HOME/bim/migrate-ids, or ~/.local/state/bim/migrate-ids when it is unset or empty."""
    state = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(state) / "bim" / "migrate-ids"


BACKUP_LINE = "Back up the vault and close Obsidian before --apply."
CACHE_LINE = "Reminder: delete ~/.cache/buvis/zettel_cache.bin"


def _run_mode(args: argparse.Namespace) -> None:
    """Undo, apply, or print the dry-run table and counts; raises MigrationError."""
    if args.undo:
        report = undo_migration(args.vault, args.undo)
        print(f"restored: {len(report.restored)}, unchanged: {len(report.unchanged)}, skipped: {len(report.skipped)}")
        print(*(f"skipped, changed since apply: {path}" for path in report.skipped), CACHE_LINE, sep="\n")
        return
    try:
        ZoneInfo(args.naive_timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise MigrationError(f"unknown time zone: {args.naive_timezone}") from exc
    plan = plan_migration(args.vault, args.naive_timezone)
    if args.apply:
        print(BACKUP_LINE)  # apply_migration prints the outside_references warnings itself
        print(f"map file: {apply_migration(plan, default_map_dir()).map_file}\n{CACHE_LINE}")
        return
    for c in plan.changes:
        old, new = c.path.relative_to(plan.vault), c.new_path.relative_to(plan.vault)
        print(f"{old} -> {new}  {c.old_id} -> {c.new_id}  date changed: {'yes' if c.date_changed else 'no'}")
    print(f"notes to migrate: {sum(c.new_id != c.old_id for c in plan.changes)}")
    print(f"notes already on UTC: {len(plan.already_utc)}")
    for reason, n in sorted(Counter(s.reason for s in plan.skips).items()):
        print(f"skipped, {reason}: {n}")
    print(f"old id differs from the local digits of date: {len(plan.local_digit_mismatch)}")
    print(f"references to rewrite: {plan.reference_count}")
    print(f"id-named attachments that keep their names: {len(plan.kept_attachments)}")
    print(BACKUP_LINE)


def main(argv: list[str] | None = None) -> int:
    """Dry run by default; --apply migrates, --undo MAPFILE rolls an apply back."""
    parser = argparse.ArgumentParser(description="Migrate bim zettel ids from local time to UTC.")
    parser.add_argument("--vault", required=True, type=Path)
    parser.add_argument("--naive-timezone", default=DEFAULT_ZONE, help="zone of naive dates and ids")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="rename and rewrite the notes, write a map file")
    mode.add_argument("--undo", type=Path, metavar="MAPFILE", help="roll back the apply that wrote MAPFILE")
    args = parser.parse_args(argv)
    try:
        _run_mode(args)
    except MigrationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        if exc.map_file is not None:
            print(f"map file: {exc.map_file}; roll back with --undo {exc.map_file}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
