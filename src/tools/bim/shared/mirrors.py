"""Resolve ``mirror:<root>/<path>`` citations against per-host mirror roots.

A mirror root is a named directory (for example a git checkout of article
copies). The shared config may declare a root name without a path; each host
sets the path it has. Stdlib only: no console output and no process exit.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

MIRROR_PREFIX = "mirror:"
DEFAULT_ARTICLES_ROOT = "git"
LOCAL_CONFIG_HINT = "~/.local/.config/buvis/buvis-bim.yaml"
EXPORTER_OWNED_FOLDERS: frozenset[str] = frozenset({"clippings", "pocket", "readwise", "readwise-unofficial"})
# A trailing '-' is the loader's remove directive, so a name must not end with it.
ROOT_NAME_PATTERN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9_-]*[A-Za-z0-9_])?")


class MirrorStatus(str, Enum):
    """State of a cited file on this host."""

    FOUND = "found"
    MISSING = "missing"
    NOT_ON_HOST = "not-on-host"


class MirrorCitationError(ValueError):
    """Bad citation syntax, or a citation that escapes its root."""


class MirrorRootError(ValueError):
    """Root not on this host, or a forbidden or escaping write."""


@dataclass(frozen=True, slots=True)
class MirrorCitation:
    """A file cited relative to a named mirror root."""

    root: str
    rel: PurePosixPath

    def __str__(self) -> str:
        return f"{MIRROR_PREFIX}{self.root}/{self.rel.as_posix()}"


@dataclass(frozen=True, slots=True)
class MirrorResolution:
    """Outcome of resolving a citation; ``path`` is None for NOT_ON_HOST."""

    citation: MirrorCitation
    status: MirrorStatus
    path: Path | None


def check_root_name(name: str) -> str:
    """Return ``name`` when it is a valid mirror root name.

    Raises:
        ValueError: The name does not match ROOT_NAME_PATTERN.
    """
    if not ROOT_NAME_PATTERN.fullmatch(name):
        msg = (
            f"mirror root name {name!r} must start with a letter or digit, "
            "hold only letters, digits, '-' or '_', and not end with '-'"
        )
        raise ValueError(msg)
    return name


def check_root_path(name: str, value: str | None) -> str | None:
    """Return ``value`` when it is null or an absolute or ``~`` path.

    Raises:
        ValueError: The value is blank or relative.
    """
    if value is None:
        return None
    if not value.strip():
        msg = f"mirrors.{name} must be a path or null"
        raise ValueError(msg)
    msg = f"mirrors.{name} must be an absolute path or start with ~: {value!r}"
    try:
        expanded = Path(value).expanduser()
    except RuntimeError as exc:  # unknown user in ~name
        raise ValueError(msg) from exc
    if not expanded.is_absolute():
        raise ValueError(msg)
    return value


def parse_citation(value: str) -> MirrorCitation:
    """Parse ``mirror:<root>/<relative path>``.

    Raises:
        MirrorCitationError: The value is not a valid citation.
    """
    root, _, path = value.removeprefix(MIRROR_PREFIX).partition("/")
    rel = PurePosixPath(path)
    if (
        not value.startswith(MIRROR_PREFIX)
        or not ROOT_NAME_PATTERN.fullmatch(root)
        or not path
        or "\x00" in path
        or rel.is_absolute()
        or ".." in rel.parts
        or not rel.parts
    ):
        msg = f"{value!r} must be mirror:<root>/<relative path> without '..'"
        raise MirrorCitationError(msg)
    return MirrorCitation(root, rel)


def build_mirror_roots(mirrors: Mapping[str, str | None]) -> MirrorRoots:
    """Build roots from the ``mirrors`` setting; expands ``~`` without I/O."""
    roots: dict[str, Path | None] = {}
    for name, value in mirrors.items():
        try:
            roots[name] = None if value is None else Path(value).expanduser()
        except RuntimeError:  # unknown user in ~name: not on this host
            roots[name] = None
    return MirrorRoots(roots)


class MirrorRoots:
    """Named mirror roots; a root counts only when its directory exists now."""

    def __init__(self, roots: Mapping[str, Path | None]) -> None:
        self._roots = dict(roots)

    def names(self) -> tuple[str, ...]:
        """Return every configured root name, sorted."""
        return tuple(sorted(self._roots))

    def root_path(self, name: str) -> Path | None:
        """Return the root path when it is a directory now, else None."""
        path = self._roots.get(name)
        if path is None:
            return None
        try:
            return path if path.is_dir() else None
        except OSError:
            return None

    def require_root(self, name: str) -> Path:
        """Return the root path.

        Raises:
            MirrorRootError: The root is not on this host.
        """
        path = self.root_path(name)
        if path is None:
            msg = f"mirror root {name!r} is not on this host; set mirrors.{name} in {LOCAL_CONFIG_HINT}"
            raise MirrorRootError(msg)
        return path

    def resolve(self, citation: MirrorCitation) -> MirrorResolution:
        """Locate a cited file.

        Raises:
            MirrorCitationError: The citation resolves outside its root.
        """
        root = self.root_path(citation.root)
        if root is None:
            return MirrorResolution(citation, MirrorStatus.NOT_ON_HOST, None)
        candidate = root / citation.rel
        try:
            inside = candidate.resolve().is_relative_to(root.resolve())
        except (OSError, RuntimeError):
            inside = False
        if not inside:
            msg = f"{citation} escapes mirror root {citation.root!r}"
            raise MirrorCitationError(msg)
        status = MirrorStatus.FOUND if candidate.is_file() else MirrorStatus.MISSING
        return MirrorResolution(citation, status, candidate)

    def write_target(self, name: str, rel: PurePosixPath) -> Path:
        """Return the path bim may write ``rel`` to under root ``name``.

        Raises:
            MirrorRootError: The root is not on this host, or the path is
                absolute, holds '..', escapes the root or lands in an
                exporter-owned folder.
        """
        root = self.require_root(name)
        if not rel.parts or rel.is_absolute() or ".." in rel.parts:
            msg = f"{rel.as_posix()!r} must be a relative path without '..'"
            raise MirrorRootError(msg)
        if rel.parts and rel.parts[0] in EXPORTER_OWNED_FOLDERS:
            msg = f"{rel.as_posix()} is in exporter-owned folder {rel.parts[0]!r}; bim never writes there"
            raise MirrorRootError(msg)
        real_root = root.resolve()
        target = (root / rel).resolve()
        if not target.is_relative_to(real_root):
            msg = f"{rel.as_posix()} escapes mirror root {name!r}"
            raise MirrorRootError(msg)
        # Catches a symlink into an exporter folder and case variants such as Readwise/.
        first = target.relative_to(real_root).parts[:1]
        if first and first[0].casefold() in EXPORTER_OWNED_FOLDERS:
            msg = f"{rel.as_posix()} is in exporter-owned folder {first[0]!r}; bim never writes there"
            raise MirrorRootError(msg)
        return root / rel
