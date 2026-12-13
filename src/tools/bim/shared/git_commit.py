"""Exact-path git commits under an explicit identity, rollback helpers and lock-free reads.

Every call is ``git -C <root> -c core.fsmonitor=false <args>``. Writes (``add``,
``commit``, ``reset``, ``rm --cached``) take every path in one call through
``--pathspec-from-file=- --pathspec-file-nul``; reads (``ls-files``, ``status``)
pass argv pathspecs in chunks. Every pathspec carries the ``:(literal)`` magic,
so a title like ``What is [x]?`` never globs. No push, no ``git config`` writes,
no ``--no-verify``: repo hooks run, and a failing hook is a commit failure.
"""

from __future__ import annotations

import os
import re
import subprocess
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

GIT_TIMEOUT_SECONDS = 120
GIT_PATHSPEC_ENV = frozenset(
    {"GIT_LITERAL_PATHSPECS", "GIT_GLOB_PATHSPECS", "GIT_NOGLOB_PATHSPECS", "GIT_ICASE_PATHSPECS"}
)

# Variables that would point git at another repository than ``root``.
_REDIRECT_VARS = frozenset(
    {
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_COMMON_DIR",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_NAMESPACE",
    }
)
# Read-only subcommands: they run with GIT_OPTIONAL_LOCKS=0 so they never rewrite the index.
_READS = frozenset({"ls-files", "status", "rev-parse", "log"})
_READ_CHUNK = 200
_FROM_STDIN = ["--pathspec-from-file=-", "--pathspec-file-nul"]


@dataclass(frozen=True, slots=True)
class GitIdentity:
    name: str
    email: str


BIM_GIT_IDENTITY = GitIdentity(name="bim", email="bim@localhost")


class GitCommitError(RuntimeError):
    """A git subprocess failed, timed out, or git is missing."""


class IndexChangedError(GitCommitError):
    """Before ``commit_paths`` staged its paths, a path's index entry held a blob it did not expect."""


def _run(
    root: Path,
    args: list[str],
    *,
    extra_env: dict[str, str] | None = None,
    stdin: str | None = None,
    ok_codes: frozenset[int] = frozenset(),
) -> subprocess.CompletedProcess[str]:
    index = 0
    while args[index] == "-c":
        index += 2
    sub = args[index]
    # GIT_OPTIONAL_LOCKS is set below for reads only; a caller's value must not reach writes or hooks.
    excluded = _REDIRECT_VARS | GIT_PATHSPEC_ENV | {"GIT_OPTIONAL_LOCKS"}
    env = {key: value for key, value in os.environ.items() if key not in excluded}
    env["GIT_TERMINAL_PROMPT"] = "0"
    if sub in _READS:
        env["GIT_OPTIONAL_LOCKS"] = "0"
    env.update(extra_env or {})
    try:
        completed = subprocess.run(
            ["git", "-C", str(root), "-c", "core.fsmonitor=false", *args],
            input=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            # A commit runs repo hooks, which may take as long as they need.
            timeout=None if sub == "commit" else GIT_TIMEOUT_SECONDS,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise GitCommitError(f"git {sub} timed out after {GIT_TIMEOUT_SECONDS}s") from exc
    except FileNotFoundError as exc:
        raise GitCommitError("git is not installed") from exc
    if completed.returncode != 0 and completed.returncode not in ok_codes:
        raise GitCommitError(f"git {sub} failed: {completed.stderr.strip()}")
    return completed


def _nfc(path: Path) -> Path:
    return Path(unicodedata.normalize("NFC", str(path)))


def _pathspecs(paths: Sequence[Path]) -> list[str]:
    return [f":(literal){_nfc(path.resolve())}" for path in paths]


def _toplevel(root: Path) -> Path:
    return Path(_run(root, ["rev-parse", "--show-toplevel"]).stdout.strip()).resolve()


def work_tree_top(path: Path) -> Path | None:
    """The resolved top of the work tree holding ``path``; ``None`` when there is none or git fails."""
    try:
        return _toplevel(path)
    except GitCommitError:
        return None


def _read_paths(root: Path, args: list[str], paths: Sequence[Path], start: int) -> frozenset[Path]:
    """Run a read command per chunk of argv pathspecs; map each top-relative entry to an absolute path."""
    specs = _pathspecs(paths)
    names: list[str] = []
    for offset in range(0, len(specs), _READ_CHUNK):
        out = _run(root, [*args, "--", *specs[offset : offset + _READ_CHUNK]]).stdout
        names.extend(entry[start:] for entry in out.split("\0") if entry)
    if not names:
        return frozenset()
    top = _toplevel(root)
    return frozenset(_nfc(top / name) for name in names)


def tracked_paths(root: Path, paths: Sequence[Path]) -> frozenset[Path]:
    """The given paths that are in the index (committed or staged)."""
    return _read_paths(root, ["ls-files", "--full-name", "-z"], paths, 0)


def dirty_paths(root: Path, paths: Sequence[Path]) -> frozenset[Path]:
    """The given paths with any staged, modified, deleted or untracked change."""
    args = ["status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames"]
    return _read_paths(root, args, paths, 3)


def index_blobs(root: Path, paths: Sequence[Path]) -> dict[Path, str]:
    """Index blob id per path, keyed by resolved NFC path; paths not in the index are absent."""
    specs = _pathspecs(paths)
    entries: list[str] = []
    for offset in range(0, len(specs), _READ_CHUNK):
        args = ["ls-files", "-s", "-z", "--full-name", "--", *specs[offset : offset + _READ_CHUNK]]
        entries.extend(entry for entry in _run(root, args).stdout.split("\0") if entry)
    if not entries:
        return {}
    top = _toplevel(root)
    blobs: dict[Path, str] = {}
    for entry in entries:
        meta, name = entry.split("\t", 1)  # "<mode> <blob> <stage>\t<path>"
        blobs[_nfc(top / name)] = meta.split(" ")[1]
    return blobs


def _has_head(root: Path) -> bool:
    """Whether HEAD names a commit; False for an unborn HEAD (a branch that has no ref).

    Raises:
        GitCommitError: Git timed out, is missing, ``root`` is in no repository, git cannot
            read the branch ref, or HEAD names an object that is not a commit.
    """
    quiet = ["rev-parse", "--verify", "-q"]
    if _run(root, [*quiet, "HEAD^{commit}"], ok_codes=frozenset({1})).returncode == 0:
        return True
    try:
        _run(root, ["symbolic-ref", "-q", "HEAD"])
    except GitCommitError as exc:
        raise GitCommitError(f"cannot tell an unborn HEAD from a broken branch ref: {exc}") from exc
    if _run(root, [*quiet, "HEAD"], ok_codes=frozenset({1})).returncode == 0:
        raise GitCommitError("HEAD names an object that is not a commit")
    return False


def head_sha(root: Path) -> str:
    """The HEAD sha of the repository holding ``root``; "" when HEAD is unborn or ``root`` is no repository."""
    try:
        return _run(root, ["rev-parse", "--verify", "-q", "HEAD"]).stdout.strip()
    except GitCommitError:
        return ""


def _refuse_elsewhere(root: Path, grep: str, revision: str) -> None:
    """Raise when any ref or reflog holds a commit that ``grep`` matches; ``revision`` names the searched range."""
    hits = _run(root, ["log", "--format=%H", "-E", grep, "--all", "--reflog", "--"]).stdout.split()
    if hits:
        raise GitCommitError(
            f"commit {hits[0]} holds the transaction but is not in {revision}; check out a branch that contains it"
        )


def landed_commit(root: Path, since: str, needle: str, paths: Sequence[Path] = ()) -> str | None:
    """The newest commit in ``since..HEAD`` (all of HEAD when ``since`` is "") with a line equal to ``needle``.

    Returns None when there is no such commit, or when HEAD is unborn and ``since`` is "".

    Limit: "landed whole" is judged by the changed file names of the commit, not by its content.
    Two rare answers are wrong: another writer who commits one target with our exact bytes during
    the apply makes the commit look partial (recovery stops, nothing changes), and a work-tree write
    in the documented index window of ``commit_paths`` is accepted as landed (the same result as a
    run without a crash). A content check needs blob ids that follow git's clean filters.
    Decision 2026-12-10: keep the name check.

    Raises:
        GitCommitError: Git fails (the HEAD probe included), HEAD is unborn although ``since``
            names a commit, that commit did not change every one of ``paths``, or a commit
            outside the searched range carries ``needle`` (another branch, or only a reflog).
    """
    top = _toplevel(root)  # outside a work tree this raises
    grep = f"--grep=^{re.escape(needle)}$"
    if not _has_head(root):
        if since:
            raise GitCommitError(f"HEAD named commit {since} when the transaction began and names no commit now")
        _refuse_elsewhere(root, grep, "HEAD")
        return None
    revision = f"{since}..HEAD" if since else "HEAD"
    out = _run(root, ["log", "--format=%H", "-E", grep, revision, "--"]).stdout.split()
    if not out:
        _refuse_elsewhere(root, grep, revision)
        return None
    if not paths:
        return out[0]
    args = ["diff-tree", "--no-commit-id", "--name-only", "-r", "-z", "--root", out[0]]
    changed = {_nfc(top / name) for name in _run(root, args).stdout.split("\0") if name}
    missing = [str(path) for path in paths if _nfc(path.resolve()) not in changed]
    if missing:
        raise GitCommitError(f"commit {out[0]} holds only part of the transaction; it lacks: {', '.join(missing)}")
    return out[0]


def commit_paths(
    root: Path,
    paths: Sequence[Path],
    message: str,
    identity: GitIdentity,
    *,
    expected: Mapping[Path, frozenset[str | None]] | None = None,
) -> str:
    """Stage and commit exactly ``paths`` in one commit under ``identity``; return the new HEAD.

    ``expected`` maps each path to the index blob ids it may hold right before staging
    (None for no entry). Returns ``""`` when reading HEAD fails after a successful commit.

    Limit: git has no compare-and-stage command. Another writer's stage that lands between the ``expected``
    check above and the moment ``git commit`` takes the index lock is replaced by this commit. A work-tree
    write to one of ``paths`` in that window is committed with it. The replaced blob stays in the object store
    until git prunes it. The ``expected`` check compares blob ids only: a stage that changes nothing but the
    file mode is not seen, at any time, and is replaced too. Closing the window needs bim to write the index
    under git's lock file by hand, and a crash there leaves the repository locked. Decision 2026-12-09:
    document the window, do not close it.

    Raises:
        IndexChangedError: A path's index entry holds a blob outside ``expected``; nothing is staged.
    """
    if not paths:
        raise GitCommitError("commit requires at least one path")
    if expected is not None:
        missing = [path for path in paths if path not in expected]
        if missing:
            raise GitCommitError(f"no expected index entry for {missing[0]}")
        staged = index_blobs(root, paths)
        changed = [str(path) for path in paths if staged.get(_nfc(path.resolve())) not in expected[path]]
        if changed:
            raise IndexChangedError(f"index entries changed by another writer: {', '.join(changed)}")
    spec = "\0".join(_pathspecs(paths))
    _run(root, ["add", *_FROM_STDIN], stdin=spec)
    user = ["-c", f"user.name={identity.name}", "-c", f"user.email={identity.email}", "-c", "commit.gpgsign=false"]
    # GIT_AUTHOR_*/GIT_COMMITTER_* in the caller's env outrank -c user.*.
    names = {
        "GIT_AUTHOR_NAME": identity.name,
        "GIT_AUTHOR_EMAIL": identity.email,
        "GIT_COMMITTER_NAME": identity.name,
        "GIT_COMMITTER_EMAIL": identity.email,
    }
    _run(root, [*user, "commit", "--quiet", "-m", message, *_FROM_STDIN], extra_env=names, stdin=spec)
    try:
        return _run(root, ["rev-parse", "HEAD"]).stdout.strip()
    except GitCommitError:
        return ""


def unstage_paths(root: Path, paths: Sequence[Path]) -> None:
    """Drop ``paths`` from the index back to HEAD, or out of the index when there is no HEAD yet.

    Raises:
        GitCommitError: Git failed. When the HEAD probe fails, no index entry is changed.
    """
    if not paths:
        return
    reset = ["reset", "-q", *_FROM_STDIN]
    remove = ["rm", "--cached", "-q", "--ignore-unmatch", *_FROM_STDIN]
    _run(root, reset if _has_head(root) else remove, stdin="\0".join(_pathspecs(paths)))


__all__ = [
    "BIM_GIT_IDENTITY",
    "GIT_PATHSPEC_ENV",
    "GIT_TIMEOUT_SECONDS",
    "GitCommitError",
    "GitIdentity",
    "IndexChangedError",
    "commit_paths",
    "dirty_paths",
    "head_sha",
    "index_blobs",
    "landed_commit",
    "tracked_paths",
    "unstage_paths",
    "work_tree_top",
]
