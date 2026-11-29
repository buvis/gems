"""Read-only migration plan: legacy originals to mirror destinations, vault article links to citations.

``build_plan`` writes nothing. Its git calls are ``rev-parse``, ``ls-files``, ``status``,
``check-ignore`` and ``cat-file``, all with ``GIT_OPTIONAL_LOCKS=0``.
"""

from __future__ import annotations

import hashlib
import os
import re
import stat
import subprocess
import unicodedata
from dataclasses import dataclass
from enum import Enum
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING
from urllib.parse import unquote

from bim.shared.git_commit import (
    BIM_GIT_IDENTITY,
    GIT_PATHSPEC_ENV,
    GIT_TIMEOUT_SECONDS,
    GitCommitError,
    GitIdentity,
    dirty_paths,
    tracked_paths,
    work_tree_top,
)
from bim.shared.mirrors import MIRROR_PREFIX, MirrorCitation, MirrorRootError, MirrorRoots

if TYPE_CHECKING:
    from collections.abc import Sequence

ARTICLE_LINE = re.compile(r"^- article::[ \t]*(?P<value>.*?)[ \t]*$")
MARKDOWN_FILE_LINK = re.compile(r"\]\((?P<url>file://[^()]*)\)$")
FILE_SCHEME = "file://"
JUNK_NAME = re.compile(r"\.DS_Store|\._.*|\.bim-.*\.tmp")
NOT_REPOINTED = "a note that links to it was not repointed"
MAY_BE_UNMATCHED = "an unmatched link may point to it"
# Variables that would point git at another repository than the one under -C.
_REDIRECT_VARS = frozenset({"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY"})


@dataclass(frozen=True, slots=True)
class MigrateArticlesServices:
    legacy_root: Path  # expanded, not resolved
    zettelkasten: Path  # resolved
    archive: Path | None  # settings.path_archive, expanded and resolved; None when unset or absent on disk
    mirrors: MirrorRoots
    mirror_name: str
    identity: GitIdentity = BIM_GIT_IDENTITY
    archive_unreadable: bool = False  # True when path_archive is empty or is not a directory


class SourceState(str, Enum):
    COPY = "copy"  # destination absent
    ADOPT = "adopt"  # destination untracked or index-only with identical bytes: stage it, do not copy
    PRESENT = "present"  # destination tracked, clean, identical bytes: nothing to copy


@dataclass(frozen=True, slots=True)
class PlannedSource:
    source: Path
    destination: Path
    citation: MirrorCitation
    sha256: str
    state: SourceState


@dataclass(frozen=True, slots=True)
class LinkEdit:
    line: int  # 1-based
    old: str  # without EOL
    new: str  # without EOL
    source: Path


@dataclass(frozen=True, slots=True)
class PlannedNote:
    note: Path
    sha256: str
    edits: tuple[LinkEdit, ...]


@dataclass(frozen=True, slots=True)
class Skip:
    path: Path
    reason: str


@dataclass(frozen=True, slots=True)
class UnmatchedLink:
    note: Path
    line: int
    value: str
    reason: str


@dataclass(frozen=True, slots=True)
class KeptLink:
    source: Path
    note: Path
    line: int
    reason: str


@dataclass(frozen=True, slots=True)
class MigrationPlan:
    mirror_root: Path
    legacy_in_git: bool
    sources: tuple[PlannedSource, ...]
    notes: tuple[PlannedNote, ...]
    skipped: tuple[Skip, ...]
    unmatched: tuple[UnmatchedLink, ...]
    kept_links: tuple[KeptLink, ...]
    note_scan_incomplete: bool = False


class PremiseError(ValueError):
    """A layout the migration refuses; the whole run stops and nothing is written."""


def resolve_archive_root(path_archive: str | None) -> Path | None:
    """Return the resolved archive directory, or None when it is unset or not a directory."""
    archive = Path(path_archive).expanduser() if path_archive else None
    return archive.resolve() if archive is not None and archive.is_dir() else None


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def article_lines(text: str) -> list[tuple[int, str]]:
    """``(1-based line, value)`` for each ``- article::`` line in the backmatter."""
    lines = [line.removesuffix("\r") for line in text.split("\n")]
    start = 0
    if lines[0] == "---":
        close = next((index for index in range(1, len(lines)) if lines[index] == "---"), None)
        start = len(lines) if close is None else close + 1
    separators = [index for index in range(start, len(lines)) if lines[index] == "---"]
    if not separators:
        return []
    found = []
    for index in range(separators[-1] + 1, len(lines)):
        match = ARTICLE_LINE.match(lines[index])
        if match:
            found.append((index + 1, match["value"]))
    return found


def link_target(value: str) -> Path | None:
    """The decoded file path of a ``[text](file://...)`` or bare ``file://`` value, else None."""
    match = MARKDOWN_FILE_LINK.search(value)
    url = match["url"] if match else value
    if not url.startswith(FILE_SCHEME) or url == FILE_SCHEME:
        return None
    return Path(unquote(url.removeprefix(FILE_SCHEME)))


def rewrite_lines(data: bytes, edits: Sequence[LinkEdit]) -> bytes:
    """Replace each edited line, keeping its EOL and every other byte.

    Raises:
        ValueError: An edit names a line that does not hold its ``old`` text.
    """
    lines = data.split(b"\n")
    for edit in edits:
        index = edit.line - 1
        line = lines[index] if 0 <= index < len(lines) else None
        if line is None or line.removesuffix(b"\r") != edit.old.encode("utf-8", "surrogateescape"):
            raise ValueError(f"line {edit.line} does not hold the planned text")
        lines[index] = edit.new.encode("utf-8") + (b"\r" if line.endswith(b"\r") else b"")
    return b"\n".join(lines)


def path_key(path: Path) -> Path:
    """The form the git_commit read helpers return: resolved and NFC-normalized."""
    return Path(unicodedata.normalize("NFC", str(path.resolve())))


def _git(root: Path, args: list[str], stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    excluded = _REDIRECT_VARS | GIT_PATHSPEC_ENV
    env = {key: value for key, value in os.environ.items() if key not in excluded}
    env["GIT_OPTIONAL_LOCKS"] = "0"
    return subprocess.run(
        ["git", "-C", str(root), *args],
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="surrogateescape",
        env=env,
        timeout=GIT_TIMEOUT_SECONDS,
        check=False,
    )


def _ignored(root: Path, paths: Sequence[Path]) -> frozenset[Path]:
    if not paths:
        return frozenset()
    stdin = "".join(f"{path.resolve()}\0" for path in paths)
    completed = _git(root, ["check-ignore", "-z", "--stdin"], stdin)
    if completed.returncode not in (0, 1):
        raise GitCommitError(f"git check-ignore failed: {completed.stderr.strip()}")
    return frozenset(path_key(root / name) for name in completed.stdout.split("\0") if name)


def _in_head(root: Path, path: Path) -> bool:
    rel = path.resolve().relative_to(root.resolve()).as_posix()
    return _git(root, ["cat-file", "-e", f"HEAD:./{rel}"]).returncode == 0


def _inside(inner: Path, outer: Path) -> bool:
    return inner.resolve().is_relative_to(outer.resolve())


def _check_premises(services: MigrateArticlesServices) -> Path:
    legacy, name, vault = services.legacy_root, services.mirror_name, services.zettelkasten
    if not legacy.is_dir():
        raise PremiseError(f"legacy article archive not found: {legacy}")
    try:
        root = services.mirrors.require_root(name)
    except MirrorRootError as exc:
        raise PremiseError(str(exc)) from exc
    mirror_top = work_tree_top(root)
    if mirror_top is None:
        raise PremiseError(f"mirror root {name!r} is not a git work tree: {root}")
    vault_top = work_tree_top(vault)
    if vault_top is None:
        raise PremiseError(f"vault is not a git work tree: {vault}")
    if mirror_top == vault_top:
        raise PremiseError(f"mirror root {name!r} and the vault share one git repository; not supported")
    if _inside(legacy, root):
        raise PremiseError(f"legacy article archive {legacy} is inside mirror root {name!r}")
    if _inside(root, legacy):
        raise PremiseError(f"mirror root {name!r} is inside legacy article archive {legacy}")
    if _inside(vault, legacy):
        raise PremiseError(f"vault {vault} is inside legacy article archive {legacy}")
    return root


def _entry_skip(path: Path) -> str | None:
    """Skip reason for a legacy entry; "" for a directory to traverse; None for a regular file."""
    if path.is_symlink():
        return "symbolic link; not moved"
    if path.is_dir() and path.name.startswith("."):
        return "hidden directory; not moved"
    if JUNK_NAME.fullmatch(path.name):
        return "hidden file; not moved"
    if path.is_dir():
        return ""
    if not path.is_file():
        return "not a regular file"
    return None


_Candidate = tuple[Path, Path, MirrorCitation, str]  # source, destination, citation, sha256


def _candidates(services: MigrateArticlesServices) -> tuple[list[_Candidate], list[Skip]]:
    """Regular originals with their destination, citation and hash, plus the entries skipped on the way."""
    legacy = services.legacy_root
    found: list[_Candidate] = []
    skips: list[Skip] = []
    for path in sorted(legacy.rglob("*")):
        if any(part.startswith(".") for part in path.relative_to(legacy).parts[:-1]):
            continue  # inside a hidden directory, which is skipped as one entry
        reason = _entry_skip(path)
        if reason is not None:
            if reason:
                skips.append(Skip(path, reason))
            continue
        rel = PurePosixPath("articles", *path.relative_to(legacy).parts)
        try:
            data = path.read_bytes()
        except OSError as exc:
            skips.append(Skip(path, f"cannot read: {exc}"))
            continue
        try:
            destination = services.mirrors.write_target(services.mirror_name, rel)
        except MirrorRootError as exc:
            skips.append(Skip(path, str(exc)))
            continue
        found.append((path, destination, MirrorCitation(services.mirror_name, rel), sha256_hex(data)))
    return found, skips


def _destination_state(
    root: Path, destination: Path, digest: str, tracked: frozenset[Path], dirty: frozenset[Path]
) -> SourceState | str:
    """The state of an existing destination, or the skip reason."""
    try:
        matches = (
            not destination.is_symlink() and destination.is_file() and sha256_hex(destination.read_bytes()) == digest
        )
    except OSError as exc:
        return f"cannot read destination: {destination}: {exc}"
    if not matches:
        return f"destination exists with different content: {destination}"
    if path_key(destination) not in tracked or not _in_head(root, destination):
        return SourceState.ADOPT
    if path_key(destination) in dirty:
        return f"destination has uncommitted changes: {destination}"
    return SourceState.PRESENT


def _plan_sources(services: MigrateArticlesServices, root: Path) -> tuple[list[PlannedSource], list[Skip]]:
    found, skips = _candidates(services)
    ignored = _ignored(root, [destination for _source, destination, _citation, _digest in found])
    existing = [destination for _s, destination, _c, _h in found if destination.exists() or destination.is_symlink()]
    tracked, dirty = tracked_paths(root, existing), dirty_paths(root, existing)
    existing_set = set(existing)
    sources: list[PlannedSource] = []
    for source, destination, citation, digest in found:
        if path_key(destination) in ignored:
            state: SourceState | str = "destination is ignored by git"
        elif destination in existing_set:
            state = _destination_state(root, destination, digest, tracked, dirty)
        else:
            state = SourceState.COPY
        if isinstance(state, SourceState):
            sources.append(PlannedSource(source, destination, citation, digest, state))
        else:
            skips.append(Skip(source, state))
    return sources, skips


def _resolved_target(value: str) -> Path | None:
    target = link_target(value)
    return None if target is None else target.expanduser().resolve()


def _linked_sources(text: str, by_target: dict[Path, PlannedSource]) -> list[tuple[int, PlannedSource]]:
    """``(line, planned source)`` for each backmatter link that points at a planned source."""
    linked = []
    for line, value in article_lines(text):
        target = None if value.startswith(MIRROR_PREFIX) else _resolved_target(value)
        if target is not None and target in by_target:
            linked.append((line, by_target[target]))
    return linked


def _note_edits(
    note: Path, text: str, by_target: dict[Path, PlannedSource], blocked: frozenset[Path]
) -> tuple[list[LinkEdit], list[UnmatchedLink]]:
    lines = text.split("\n")
    edits: list[LinkEdit] = []
    unmatched: list[UnmatchedLink] = []
    for line, value in article_lines(text):
        if value.startswith(MIRROR_PREFIX):
            continue
        target = _resolved_target(value)
        if target is None:
            unmatched.append(UnmatchedLink(note, line, value, "not a file:// link"))
        elif target in by_target:
            source = by_target[target]
            old = lines[line - 1].removesuffix("\r")
            edits.append(LinkEdit(line, old, f"- article:: {source.citation}", source.source))
        elif target not in blocked:
            unmatched.append(UnmatchedLink(note, line, value, "no original at this path in the legacy archive"))
    return edits, unmatched


def _linking_notes(root: Path, failures: list[Skip], *, exclude: Path | None = None) -> list[tuple[Path, bytes]]:
    """Read visible Markdown notes and record gaps that make removal unsafe."""
    if exclude is not None and root.is_relative_to(exclude):
        return []

    def on_error(exc: OSError) -> None:
        failures.append(Skip(Path(exc.filename) if exc.filename else root, f"cannot scan notes: {exc}"))

    found = []
    for directory, dirs, files in os.walk(root, onerror=on_error):
        parent = Path(directory)
        dirs[:] = sorted(name for name in dirs if not name.startswith(".") and parent / name != exclude)
        for name in sorted(files):
            path = parent / name
            if name.startswith(".") or not path.match("*.md"):
                continue
            try:
                if stat.S_ISREG(path.stat().st_mode):
                    data = path.read_bytes()
                    if b"article::" in data:
                        found.append((path, data))
            except OSError as exc:
                failures.append(Skip(path, f"cannot read note: {exc}"))
    return sorted(found)


def _note_skip(path: Path, data: bytes, tracked: frozenset[Path], dirty: frozenset[Path]) -> str | None:
    if path.is_symlink():
        return "symbolic link; not edited"
    if path_key(path) not in tracked:
        return "note is not tracked"
    if path_key(path) in dirty:
        return "note has uncommitted changes"
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        return f"cannot read note: {exc}"
    return None


@dataclass(frozen=True, slots=True)
class _NoteScan:
    notes: tuple[PlannedNote, ...]
    skipped: tuple[Skip, ...]
    unmatched: tuple[UnmatchedLink, ...]
    kept_links: tuple[KeptLink, ...]


def _plan_notes(
    vault: Path, by_target: dict[Path, PlannedSource], blocked: frozenset[Path], failures: list[Skip]
) -> _NoteScan:
    found = _linking_notes(vault, failures)
    regular = [path for path, _data in found if not path.is_symlink()]
    tracked, dirty = tracked_paths(vault, regular), dirty_paths(vault, regular)
    notes: list[PlannedNote] = []
    skips: list[Skip] = []
    unmatched: list[UnmatchedLink] = []
    kept: list[KeptLink] = []
    for path, data in found:
        reason = _note_skip(path, data, tracked, dirty)
        if reason is not None:
            skips.append(Skip(path, reason))
            linked = _linked_sources(data.decode("utf-8", "surrogateescape"), by_target)
            kept.extend(KeptLink(source.source, path, line, NOT_REPOINTED) for line, source in linked)
            continue
        edits, missing = _note_edits(path, data.decode("utf-8"), by_target, blocked)
        unmatched.extend(missing)
        if edits:
            notes.append(PlannedNote(path, sha256_hex(data), tuple(edits)))
    return _NoteScan(tuple(notes), tuple(skips), tuple(unmatched), tuple(kept))


def _archive_kept(
    services: MigrateArticlesServices, by_target: dict[Path, PlannedSource], failures: list[Skip]
) -> list[KeptLink]:
    """Links from archived notes (never edited) to planned sources."""
    if services.archive is None:
        return []
    legacy = services.legacy_root.resolve()
    kept = []
    for path, data in _linking_notes(services.archive, failures, exclude=legacy):
        for line, source in _linked_sources(data.decode("utf-8", "surrogateescape"), by_target):
            kept.append(KeptLink(source.source, path, line, f"linked from an archived note: {path}:{line}"))
    return kept


def _unmatched_kept(
    legacy: Path, sources: Sequence[PlannedSource], unmatched: Sequence[UnmatchedLink]
) -> list[KeptLink]:
    """Keep a source whose path below the legacy root ends an unmatched link (it may be the same file)."""
    kept = []
    for link in unmatched:
        target = link_target(link.value)
        if target is None:
            continue
        for source in sources:
            if target.as_posix().endswith("/" + source.source.relative_to(legacy).as_posix()):
                kept.append(KeptLink(source.source, link.note, link.line, MAY_BE_UNMATCHED))
    return kept


def build_plan(services: MigrateArticlesServices) -> MigrationPlan:
    """Check the premises and plan every copy, link edit and skip without writing anything.

    Raises:
        PremiseError: The layout is refused; nothing may be written.
        GitCommitError: A git read failed.
    """
    root = _check_premises(services)
    legacy_in_git = work_tree_top(services.legacy_root) is not None
    sources, skips = _plan_sources(services, root)
    by_target = {source.source.resolve(): source for source in sources}
    blocked = frozenset(skip.path.resolve() for skip in skips)
    failures: list[Skip] = []
    scan = _plan_notes(services.zettelkasten, by_target, blocked, failures)
    kept = [*scan.kept_links, *_archive_kept(services, by_target, failures)]
    kept.extend(_unmatched_kept(services.legacy_root, sources, scan.unmatched))
    return MigrationPlan(
        mirror_root=root,
        legacy_in_git=legacy_in_git,
        sources=tuple(sources),
        notes=scan.notes,
        skipped=(*skips, *scan.skipped, *failures),
        unmatched=scan.unmatched,
        kept_links=tuple(kept),
        note_scan_incomplete=bool(failures),
    )
