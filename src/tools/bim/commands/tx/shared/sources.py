"""Mirror scan, the one pending predicate and explicit PATH lookup for ``bim tx``."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from stat import S_ISREG
from typing import TYPE_CHECKING

from bim.shared.mirrors import (
    LOCAL_CONFIG_HINT,
    MirrorCitation,
    MirrorCitationError,
    MirrorStatus,
    parse_citation,
)

if TYPE_CHECKING:
    import datetime as dt

    from bim.commands.tx.shared.state import SourceRecord
    from bim.shared.mirrors import MirrorRoots

SOURCE_SUFFIX = ".md"
MAX_SOURCE_BYTES = 1_048_576  # larger files are skipped with a warning, never read whole


class SourcePathError(ValueError):
    """Explicit PATH is missing, not a regular file, or under no registered present root."""


@dataclass(frozen=True, slots=True)
class MirrorFile:
    """One source file in a mirror root."""

    root: str
    rel: PurePosixPath
    path: Path  # root path / rel (unresolved)
    sha256: str
    mtime: float  # st_mtime

    @property
    def citation(self) -> str:
        """Return ``mirror:<root>/<rel>``."""
        return str(MirrorCitation(self.root, self.rel))


@dataclass(frozen=True, slots=True)
class Move:
    """A recorded source found again, by hash, at a new path."""

    old: str  # citation of the gone record
    new: MirrorFile


@dataclass(frozen=True, slots=True)
class Selection:
    """What one run does with every scanned file."""

    pending: list[MirrorFile]  # taken this run, <= max_sources, sorted (root, rel)
    deferred: list[MirrorFile]  # pending beyond the cap
    settling: list[str]  # citations inside the settle window
    moves: list[Move]  # all detected moves (not capped)
    ambiguous: list[str]  # citations skipped as ambiguous move candidates
    absent_roots: list[str]  # configured roots not on this host
    warnings: list[str]  # scan warnings (oversize, unreadable), carried from the scan


@dataclass(frozen=True, slots=True)
class Scan:
    """Every source file found in the present mirror roots."""

    files: list[MirrorFile]
    absent_roots: list[str]
    warnings: list[str]  # "skipped <path>: larger than 1048576 bytes" / "unreadable: <err>"


def read_source(path: Path) -> bytes:
    """Read a source, at most ``MAX_SOURCE_BYTES + 1`` bytes, so a file that grew is never read whole."""
    with path.open("rb") as handle:
        return handle.read(MAX_SOURCE_BYTES + 1)


def _scan_root(name: str, root: Path, files: list[MirrorFile], warnings: list[str]) -> None:
    resolved_root = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [entry for entry in dirnames if not entry.startswith(".")]
        for filename in filenames:
            if filename.startswith(".") or not filename.endswith(SOURCE_SUFFIX):
                continue
            rel = PurePosixPath((Path(dirpath) / filename).relative_to(root).as_posix())
            path = root / rel
            try:
                if not path.is_file() or not path.resolve().is_relative_to(resolved_root):
                    continue
                stat = path.stat()
                if stat.st_size > MAX_SOURCE_BYTES:
                    warnings.append(f"skipped {path}: larger than {MAX_SOURCE_BYTES} bytes")
                    continue
                data = read_source(path)
                if len(data) > MAX_SOURCE_BYTES:
                    warnings.append(f"skipped {path}: larger than {MAX_SOURCE_BYTES} bytes")
                    continue
                files.append(MirrorFile(name, rel, path, hashlib.sha256(data).hexdigest(), stat.st_mtime))
            except (OSError, RuntimeError) as exc:  # RuntimeError: a symlink loop on Python 3.11/3.12
                warnings.append(f"unreadable: {exc}")


def scan_mirrors(mirrors: MirrorRoots) -> Scan:
    """Walk every present root in ``mirrors.names()`` order.

    Takes regular ``*.md`` files whose rel path has no part starting with "." and
    whose resolved path stays under the resolved root, sorted by (root, rel). A file
    over MAX_SOURCE_BYTES or an unreadable file is skipped with a warning.
    """
    # ponytail: hashes every file each run; cache by (size, mtime_ns) in state if mirrors grow large.
    files: list[MirrorFile] = []
    absent: list[str] = []
    warnings: list[str] = []
    for name in mirrors.names():
        root = mirrors.root_path(name)
        if root is None:
            absent.append(name)
            continue
        _scan_root(name, root, files, warnings)
    files.sort(key=lambda file: (file.root, file.rel.as_posix()))
    return Scan(files=files, absent_roots=absent, warnings=warnings)


def _is_missing(mirrors: MirrorRoots, citation: str) -> bool:
    """Return whether ``citation`` names a missing file in a present root."""
    try:
        return mirrors.resolve(parse_citation(citation)).status is MirrorStatus.MISSING
    except MirrorCitationError:
        return False


def _move_candidates(
    file: MirrorFile, scan: Scan, records: dict[str, SourceRecord], mirrors: MirrorRoots
) -> tuple[list[str], int]:
    """Return the missing same-hash record citations and the count of scanned same-hash files."""
    candidates = [old for old, rec in records.items() if rec.sha256 == file.sha256 and _is_missing(mirrors, old)]
    return candidates, sum(1 for other in scan.files if other.sha256 == file.sha256)


def select_sources(
    scan: Scan,
    records: dict[str, SourceRecord],
    *,
    cited: frozenset[str],
    mirrors: MirrorRoots,
    now: dt.datetime,
    settle_minutes: int,
    max_sources: int,
) -> Selection:
    """Classify every scanned file; the one pending predicate, shared by ingest and status.

    ``cited`` holds every ``source::`` citation of a parseable tiromex note. Settling wins;
    a changed recorded hash or an unrecorded cited file is pending; an unrecorded, uncited
    file is a move (one missing same-hash record, no peer), ambiguous, or pending. Pending
    is cut at ``max_sources`` (the rest is deferred); moves are not capped.
    """
    pending: list[MirrorFile] = []
    settling: list[str] = []
    moves: list[Move] = []
    ambiguous: list[str] = []
    for file in scan.files:
        citation = file.citation
        if now.timestamp() - file.mtime < settle_minutes * 60:
            settling.append(citation)
            continue
        record = records.get(citation)
        if record is not None:
            if record.sha256 != file.sha256:
                pending.append(file)
            continue
        if citation in cited:
            pending.append(file)
            continue
        candidates, peers = _move_candidates(file, scan, records, mirrors)
        if len(candidates) == 1 and peers == 1:
            moves.append(Move(old=candidates[0], new=file))
        elif candidates:
            ambiguous.append(citation)
        else:
            pending.append(file)
    return Selection(
        pending=pending[:max_sources],
        deferred=pending[max_sources:],
        settling=settling,
        moves=moves,
        ambiguous=ambiguous,
        absent_roots=list(scan.absent_roots),
        warnings=list(scan.warnings),
    )


def file_for_path(mirrors: MirrorRoots, path: Path) -> MirrorFile:
    """Map an explicit PATH to its mirror file, in place, no copy.

    The root whose resolved path contains the resolved file wins; ties take the
    longest root path.

    Raises:
        SourcePathError: The path is missing or not a regular file, is under
            no present root, is larger than :data:`MAX_SOURCE_BYTES`, or cannot be read.
    """
    try:
        present = S_ISREG(path.stat().st_mode)
    except (FileNotFoundError, NotADirectoryError, ValueError):
        present = False
    except OSError as exc:
        msg = f"source unreadable: {path}: {exc}"
        raise SourcePathError(msg) from exc
    if not present:
        msg = f"source not found: {path}"
        raise SourcePathError(msg)
    resolved = path.resolve()
    best: tuple[str, Path, Path] | None = None
    for name in mirrors.names():
        root = mirrors.root_path(name)
        if root is None:
            continue
        resolved_root = root.resolve()
        if resolved.is_relative_to(resolved_root) and (best is None or len(resolved_root.parts) > len(best[2].parts)):
            best = (name, root, resolved_root)
    if best is None:
        msg = (
            f"{path} is under no mirror root on this host; register its parent directory "
            f"under mirrors in {LOCAL_CONFIG_HINT} first"
        )
        raise SourcePathError(msg)
    name, root, resolved_root = best
    rel = PurePosixPath(resolved.relative_to(resolved_root).as_posix())
    target = root / rel
    try:
        stat = target.stat()
        if stat.st_size > MAX_SOURCE_BYTES:
            msg = f"source too large: {path} is larger than {MAX_SOURCE_BYTES} bytes"
            raise SourcePathError(msg)
        data = read_source(target)
        if len(data) > MAX_SOURCE_BYTES:
            msg = f"source too large: {path} is larger than {MAX_SOURCE_BYTES} bytes"
            raise SourcePathError(msg)
        digest = hashlib.sha256(data).hexdigest()
    except OSError as exc:
        msg = f"source unreadable: {path}: {exc}"
        raise SourcePathError(msg) from exc
    return MirrorFile(name, rel, target, digest, stat.st_mtime)
