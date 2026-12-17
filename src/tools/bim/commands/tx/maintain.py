"""``bim tx maintain``: the maintain sweep under the vault lock, after recovering interrupted applies."""

from __future__ import annotations

import datetime as dt
from dataclasses import asdict
from typing import TYPE_CHECKING

from buvis.pybase.result import CommandResult

from bim.commands.tx.shared.git import TxGitError, require_work_tree
from bim.commands.tx.shared.lock import LockBusyError, lock_path, tx_lock
from bim.commands.tx.shared.staging import ApplyError, RecordPendingError, manifest_dir, recover_interrupted
from bim.commands.tx.shared.state import StateError
from bim.commands.tx.shared.sweep import lint_line, run_maintain
from bim.shared.git_commit import GitCommitError

if TYPE_CHECKING:
    from pathlib import Path

    from bim.commands.tx.shared.paths import TiromexPaths
    from bim.commands.tx.shared.sweep import MaintainResult
    from bim.shared.git_commit import GitIdentity

__all__ = ["CommandTxMaintain"]


def _report(result: MaintainResult, recovered: list[str]) -> CommandResult:
    lines = [
        f"lint: {len(result.lint)}",
        *(f"transition: {t.path} {t.field} {t.old} -> {t.new}" for t in result.transitions),
        *(f"moc: {path}" for path in result.moc_reconciled),
        *(f"candidate: {c.path}: {c.reason}" for c in result.prune_candidates),
        *(f"pruned: {path}" for path in result.pruned),
        *(f"skipped: {text}" for text in [*result.moc_skipped, *result.prune_skipped]),
    ]
    metadata: dict[str, object] = {
        "dry_run": result.dry_run,
        "lint": [asdict(diagnostic) for diagnostic in result.lint],
        "transitions": [asdict(transition) for transition in result.transitions],
        "moc_reconciled": list(result.moc_reconciled),
        "prune_candidates": [asdict(candidate) for candidate in result.prune_candidates],
        "pruned": list(result.pruned),
        "commits": list(result.commits),
        "journal": result.journal,
    }
    warnings = [*recovered, *(lint_line(diagnostic) for diagnostic in result.lint), *result.warnings]
    return CommandResult(success=True, output="\n".join(lines), warnings=warnings, metadata=metadata)


class CommandTxMaintain:
    """Run the maintain sweep (or its dry run) on the tiromex folder under the vault lock."""

    def __init__(
        self,
        paths: TiromexPaths,
        *,
        identity: GitIdentity,
        max_body_lines: int,
        prune_window_days: int,
        pruning_enabled: bool,
        dry_run: bool = False,
        now: dt.datetime | None = None,
    ) -> None:
        self._paths = paths
        self._identity = identity
        self._max_body_lines = max_body_lines
        self._prune_window_days = prune_window_days
        self._pruning_enabled = pruning_enabled
        self._dry_run = dry_run
        self._now = now

    def execute(self) -> CommandResult:
        """Run the sweep; expected failures come back as a failed result."""
        try:
            top = require_work_tree(self._paths)
        except TxGitError as exc:
            return CommandResult(success=False, error=str(exc))
        try:
            with tx_lock(self._paths):
                recovered = self._recover(top)
                result = run_maintain(
                    self._paths,
                    top,
                    identity=self._identity,
                    now=self._now or dt.datetime.now(dt.UTC),
                    max_body_lines=self._max_body_lines,
                    prune_window_days=self._prune_window_days,
                    pruning_enabled=self._pruning_enabled,
                    dry_run=self._dry_run,
                )
        except LockBusyError:
            warning = f"another bim tx run holds the lock: {lock_path(self._paths)}"
            return CommandResult(success=True, output="nothing done", warnings=[warning])
        except GitCommitError as exc:
            return CommandResult(success=False, error=f"git failed: {exc}")
        except (StateError, ApplyError, RecordPendingError) as exc:
            return CommandResult(success=False, error=str(exc))
        except OSError as exc:
            return CommandResult(success=False, error=f"filesystem error: {exc}")
        return _report(result, recovered)

    def _recover(self, top: Path) -> list[str]:
        """Recover interrupted applies; a dry run only counts the pending manifests."""
        if not self._dry_run:
            return recover_interrupted(self._paths, top)
        pending = len(list(manifest_dir(self._paths).glob("*.json")))
        return [f"{pending} interrupted apply(ies) pending"] if pending else []
