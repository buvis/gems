"""Find the root of a project from a folder."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

__all__ = ["PROJECT_TREE", "Root", "project_root"]

PROJECT_TREE = "docs/dev/project-management"


@dataclass(frozen=True)
class Root:
    """The root of a project, and the rule that found it."""

    path: Path
    kind: Literal["git", "tree", "folder"]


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


def _git_top_level(folder: Path) -> Path | None:
    environment = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    # A Git hook or a bare dotfiles repository sets these, and Git then answers for another project.
    environment.pop("GIT_DIR", None)
    environment.pop("GIT_WORK_TREE", None)
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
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
    output = result.stdout.removesuffix(b"\n")
    if result.returncode != 0 or not output:
        return None
    return Path(os.path.realpath(os.fsdecode(output)))
