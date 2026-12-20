"""Reconcile host-specific links declared in the host-links manifest."""

from __future__ import annotations

import importlib
import os
from pathlib import Path

from dot.hostlinks.manifest import SEED_MANIFEST_PATH, HostLink, read_manifest

_EXTENDED_PREFIX = "\\\\?\\"
_EXTENDED_UNC_PREFIX = "\\\\?\\UNC\\"


def _is_windows() -> bool:
    return os.name == "nt"


def _read_link(path: Path) -> str | None:
    """Read a link target minus any extended-length prefix; None if not a link."""
    try:
        value = os.readlink(path)
    except (OSError, ValueError):
        return None
    if value.startswith(_EXTENDED_UNC_PREFIX):
        return "\\\\" + value.removeprefix(_EXTENDED_UNC_PREFIX)
    return value.removeprefix(_EXTENDED_PREFIX)


def _create_junction(source: str, target: str) -> None:
    """Create a Windows directory junction at target pointing to source."""
    importlib.import_module("_winapi").CreateJunction(source, target)


def _create_link(source: Path, target: Path) -> str | None:
    """Create the link; return a problem text on failure, None on success."""
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if _is_windows() and source.is_dir():
            _create_junction(str(source), str(target))
        elif _is_windows():
            try:
                os.symlink(source, target)
            except OSError:
                return "symlink refused; enable Developer Mode"
        else:
            os.symlink(source, target, target_is_directory=source.is_dir())
    except OSError as exc:
        return str(exc)
    return None


def _check_existing_link(entry: HostLink, target: Path, source: Path, link: str) -> str | None:
    """Judge an existing link; return a problem text, None when it is fine."""
    if os.path.normpath(os.path.join(target.parent, link)) != os.path.normpath(source):
        return f"{entry.target}: links to {link}, expected {entry.source}; skipped"
    if source.exists():
        return None
    return f"{entry.target}: dangling link, no host file at {entry.source}"


def _check_preconditions(entry: HostLink, target: Path, source: Path, apply: bool) -> str | None:
    """Check a missing link can be created; return a problem text, None if so."""
    if target.exists():
        return f"{entry.target}: exists and is not a link; skipped"
    if not source.exists():
        return f"{entry.target}: no host file at {entry.source}"
    if not apply:
        return f"{entry.target}: link missing; run 'dot materialize'"
    return None


def _check_entry(root: Path, entry: HostLink, apply: bool) -> tuple[str | None, str | None]:
    """Evaluate one entry; return (change, problem)."""
    target, source = root / entry.target, root / entry.source
    link = _read_link(target)
    if link is not None:
        return None, _check_existing_link(entry, target, source, link)
    problem = _check_preconditions(entry, target, source, apply)
    if problem is not None:
        return None, problem
    error = _create_link(source, target)
    if error is not None:
        return None, f"{entry.target}: {error}"
    return f"linked {entry.target}", None


def _seed_source(root: Path, entry: HostLink, seed: str) -> str | None:
    target, source = root / entry.target, root / entry.source
    link = _read_link(target)
    if source.exists() or source.is_symlink() or (target.exists() and link is None):
        return None
    if link is not None and os.path.normpath(os.path.join(target.parent, link)) != os.path.normpath(source):
        return None
    try:
        content = (root / seed).read_bytes()
        source.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(source, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
    except FileExistsError:
        return None
    except OSError as exc:
        return f"{entry.source}: cannot seed from {seed}: {exc}"
    return None


def reconcile_links(root: Path, *, apply: bool) -> tuple[list[str], list[str]]:
    """Bring host links under root in line with the manifest.

    Never overwrites existing files. When apply is True, missing sources may be
    seeded and missing links are created. Returns (changes, problems).
    """
    root = Path(os.path.abspath(root))
    entries, errors = read_manifest(root)
    seed_entries, seed_errors = read_manifest(root, SEED_MANIFEST_PATH)
    seeds = {entry.target: entry.source for entry in seed_entries}
    changes: list[str] = []
    problems = [*errors, *seed_errors]
    for entry in entries:
        try:
            if apply and entry.source in seeds:
                seed_error = _seed_source(root, entry, seeds[entry.source])
                if seed_error:
                    problems.append(seed_error)
                    continue
            change, problem = _check_entry(root, entry, apply)
        except (OSError, ValueError) as exc:
            change, problem = None, f"{entry.target}: {exc}"
        if change:
            changes.append(change)
        if problem:
            problems.append(problem)
    return changes, problems
