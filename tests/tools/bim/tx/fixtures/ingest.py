"""Git scratch-vault helpers for the ``bim tx`` ingest tests.

This module imports no pytest: ``tools/lib/qualify_bim_tx.py`` loads it by file path.
Every repository it makes lives under a directory the caller names (a pytest
``tmp_path`` or a runner's temp dir), never inside the checkout.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

OWNER_NAME = "Vault Owner"
OWNER_EMAIL = "owner@example.org"
TIROMEX_REL = "notes/tiromex"

# Variables that would point git at another repository or override the commit identity.
_DROPPED = frozenset(
    {
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_COMMON_DIR",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_NAMESPACE",
        "GIT_AUTHOR_NAME",
        "GIT_AUTHOR_EMAIL",
        "GIT_COMMITTER_NAME",
        "GIT_COMMITTER_EMAIL",
    }
)


def git_env(ceiling: Path) -> dict[str, str]:
    """Environment values that keep git off the host's config and off repos above ``ceiling``."""
    return {
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CEILING_DIRECTORIES": str(ceiling.resolve()),
    }


def git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run ``git -C root <args>`` for test setup; raise CalledProcessError on failure."""
    env = {key: value for key, value in os.environ.items() if key not in _DROPPED}
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8", check=True, env=env
    )


def head(root: Path) -> str:
    """Return the HEAD sha of the repository holding ``root``."""
    return git(root, "rev-parse", "HEAD").stdout.strip()


def commit_file(root: Path, rel: str, text: str, message: str) -> str:
    """Write ``root/rel``, commit only that file under the owner identity, return the new sha."""
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    spec = f":(literal){rel}"  # a name like ``[x].md`` must never glob onto ``x.md``
    git(root, "add", "--", spec)
    git(root, "-c", "commit.gpgsign=false", "commit", "-q", "-m", message, "--", spec)
    return head(root)


def init_repo(root: Path) -> Path:
    """``git init`` ``root`` with a local owner identity and no commit; return the resolved root."""
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "-q")
    git(root, "config", "user.name", OWNER_NAME)
    git(root, "config", "user.email", OWNER_EMAIL)
    return root.resolve()


def init_git_vault(root: Path, folder_rel: str = TIROMEX_REL) -> Path:
    """Make ``root`` a git repo whose tiromex folder is committed; return the resolved root.

    The folder gets a ``.gitkeep`` so git can track it; any notes already in it are
    committed too. Nothing outside the folder is staged.
    """
    top = init_repo(root)
    folder = top / folder_rel
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".gitkeep").touch()
    git(top, "add", "--", folder_rel)
    git(top, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "seed tiromex folder")
    return top
