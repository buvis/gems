"""Find the root of a project from a folder, and describe the project."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from waypoint.domain.inbox import ProjectRef, project_id
from waypoint.domain.plan import plan_path

__all__ = ["PROJECT_TREE", "PlanRef", "Root", "describe", "locate", "project_root"]

PROJECT_TREE = "docs/dev/project-management"


@dataclass(frozen=True)
class Root:
    """The root of a project, and the rule that found it."""

    path: Path
    kind: Literal["git", "tree", "folder"]


@dataclass(frozen=True)
class PlanRef:
    """The plan location for one checkout or project tree."""

    root: Path
    branch: str | None
    git: bool
    file: Path


def project_root(folder: Path) -> Root:
    """Give the Git top level, else the nearest folder with a project tree, else the folder itself."""
    real = Path(os.path.realpath(folder))
    top_level = _git_top_level(real)
    if top_level is not None:
        return Root(path=top_level, kind="git")
    for candidate in (real, *real.parents):
        # Path.is_dir raises on a folder without search permission before Python 3.14.
        if os.path.isdir(candidate / PROJECT_TREE):
            return Root(path=candidate, kind="tree")
    return Root(path=real, kind="folder")


def locate(folder: Path) -> PlanRef | None:
    """Locate the project's plan even when the file does not exist yet."""
    if not os.path.isdir(folder):
        raise ValueError(f"plan: not a directory: {folder}")
    root = project_root(folder)
    if root.kind == "folder":
        return None
    git = root.kind == "git"
    branch = None
    if git:
        output = _git(root.path, "branch", "--show-current")
        if output is None:
            raise ValueError(f"Cannot read the current branch in {root.path}")
        branch = os.fsdecode(output) or None
    return PlanRef(root=root.path, branch=branch, git=git, file=Path(plan_path(str(root.path), branch)))


def describe(root: Path) -> ProjectRef:
    """Give the project of a root, with its main repository and its branch when Git knows them.

    Args:
        root: The real path that ``project_root`` gave; it is not resolved again.

    Returns:
        The project. When the root is not the top level of a checkout, the repository is the name of the folder,
        and the branch is None.
    """
    name = root.name or str(root)
    answer = _git(root, "rev-parse", "--is-inside-work-tree", "--show-cdup", "--git-common-dir")
    # The second line, the way up to the top level, is empty only at the top level itself.
    if answer is None or not answer.startswith(b"true\n\n"):
        return ProjectRef(id=project_id(root), repository=name, branch=None, name=name)
    common = Path(os.path.realpath(root / os.fsdecode(answer.removeprefix(b"true\n\n"))))
    head = _git(root, "symbolic-ref", "--quiet", "HEAD")
    return ProjectRef(
        id=project_id(root),
        repository=_repository_name(root, name, common),
        branch=None if head is None else os.fsdecode(head).removeprefix("refs/heads/"),
        name=name,
    )


def _repository_name(root: Path, name: str, common: Path) -> str:
    if common.name == ".git":
        return common.parent.name
    git_folder = _git(root, "rev-parse", "--git-dir")
    # A submodule or a separate Git folder: the root is the main checkout itself.
    if git_folder is not None and Path(os.path.realpath(root / os.fsdecode(git_folder))) == common:
        return name
    return common.name.removesuffix(".git")


def _git_top_level(folder: Path) -> Path | None:
    output = _git(folder, "rev-parse", "--show-toplevel")
    return Path(os.path.realpath(os.fsdecode(output))) if output else None


def _git(folder: Path, *arguments: str) -> bytes | None:
    environment = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    # A Git hook or a bare dotfiles repository sets these, and Git then answers for another project.
    environment.pop("GIT_DIR", None)
    environment.pop("GIT_WORK_TREE", None)
    try:
        result = subprocess.run(
            ["git", *arguments],
            cwd=folder,
            env=environment,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    # Only one line end: the name of a folder can end in a line feed.
    return result.stdout.removesuffix(b"\n") if result.returncode == 0 else None
