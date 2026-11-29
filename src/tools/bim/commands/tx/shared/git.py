"""The tx git gate and commit identity: ``bim tx ingest`` writes only inside a git work tree."""

from __future__ import annotations

from typing import TYPE_CHECKING

from bim.shared.git_commit import GitIdentity, work_tree_top

if TYPE_CHECKING:
    from pathlib import Path

    from bim.commands.tx.shared.paths import TiromexPaths
    from bim.commands.tx.shared.settings import TxSettings

GIT_REFUSAL = (
    "the vault is not inside a git work tree: bim tx ingest refuses to write there; "
    "run 'git init' in the vault root first"
)


class TxGitError(RuntimeError):
    """The vault is not inside a git work tree."""


def tx_identity(settings: TxSettings) -> GitIdentity:
    """The identity tx commits carry, from the tx settings."""
    return GitIdentity(name=settings.git_identity_name, email=settings.git_identity_email)


def require_work_tree(paths: TiromexPaths) -> Path:
    """Return the top of the work tree holding the vault root; raise TxGitError when there is none."""
    top = work_tree_top(paths.vault_root)
    if top is None:
        raise TxGitError(GIT_REFUSAL)
    return top


__all__ = ["GIT_REFUSAL", "TxGitError", "require_work_tree", "tx_identity"]
