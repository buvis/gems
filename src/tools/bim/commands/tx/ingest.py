"""``bim tx ingest``: turn changed mirror sources into tiromex notes, one git commit per source."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import TYPE_CHECKING

from buvis.pybase.result import CommandResult

from bim.commands.tx.shared.git import TxGitError, require_work_tree
from bim.commands.tx.shared.lock import LockBusyError, lock_path, tx_lock
from bim.commands.tx.shared.pipeline import IngestContext, IngestRun, run_ingest, select_pending
from bim.commands.tx.shared.sources import SourcePathError, file_for_path
from bim.commands.tx.shared.staging import ApplyError, RecordPendingError
from bim.commands.tx.shared.state import StateError
from bim.shared.git_commit import GitCommitError

if TYPE_CHECKING:
    from pathlib import Path

    from bim.commands.tx.shared.paths import TiromexPaths
    from bim.commands.tx.shared.sources import MirrorFile, Selection
    from bim.shared.git_commit import GitIdentity
    from bim.shared.llm.base import Backend
    from bim.shared.mirrors import MirrorRoots

__all__ = ["CommandTxIngest", "IngestLimits"]

NOTHING = "nothing to ingest"


@dataclass(frozen=True, slots=True)
class IngestLimits:
    """The per-run bounds of an ingest."""

    max_sources: int
    timeout_seconds: int
    max_body_lines: int
    settle_minutes: int


def _dry_run_lines(selection: Selection) -> list[str]:
    return [
        *(f"would ingest: {file.citation}" for file in selection.pending),
        *(f"move: {move.old} -> {move.new.citation}" for move in selection.moves),
        *(f"settling: {citation}" for citation in selection.settling),
        *(f"deferred: {file.citation}" for file in selection.deferred),
        *(f"ambiguous: {citation}" for citation in selection.ambiguous),
    ]


def _report(run: IngestRun) -> CommandResult:
    journal = run.journal
    sections = {
        "committed": journal.committed,
        "failed": journal.failed,
        "moved": journal.moved,
        "deferred": journal.deferred,
        "settling": run.settling,
        "ambiguous": journal.ambiguous,
    }
    lines = [f"{name}: {item}" for name, items in sections.items() for item in items]
    failed = len(journal.failed)
    metadata: dict[str, object] = {name: list(items) for name, items in sections.items()}
    metadata |= {"journal": journal.path if run.commits else None, "commits": list(run.commits)}
    return CommandResult(
        success=failed == 0,
        output="\n".join(lines) or NOTHING,
        error=f"{failed} source(s) failed" if failed else None,
        warnings=list(run.warnings),
        metadata=metadata,
    )


class CommandTxIngest:
    """Ingest pending mirror sources into the tiromex folder under the vault lock."""

    def __init__(
        self,
        paths: TiromexPaths,
        mirrors: MirrorRoots,
        *,
        backend: Backend | None,
        identity: GitIdentity,
        limits: IngestLimits,
        path: Path | None = None,
        dry_run: bool = False,
        now: dt.datetime | None = None,
    ) -> None:
        self._paths = paths
        self._mirrors = mirrors
        self._backend = backend
        self._identity = identity
        self._limits = limits
        self._path = path
        self._dry_run = dry_run
        self._now = now

    def execute(self) -> CommandResult:
        """Run the ingest (or its dry run); expected failures come back as a failed result."""
        try:
            top = require_work_tree(self._paths)
            only = None if self._path is None else file_for_path(self._mirrors, self._path)
        except (TxGitError, SourcePathError) as exc:
            return CommandResult(success=False, error=str(exc))
        now = self._now or dt.datetime.now(dt.UTC)
        if self._dry_run:
            return self._selection_only(now, only)
        return self._run(top, now, only)

    def _selection_only(self, now: dt.datetime, only: MirrorFile | None) -> CommandResult:
        try:
            selection = select_pending(self._paths, self._mirrors, self._limits, now, only=only)
        except StateError as exc:
            return CommandResult(success=False, error=str(exc))
        lines = _dry_run_lines(selection)
        return CommandResult(success=True, output="\n".join(lines) or NOTHING, warnings=list(selection.warnings))

    def _run(self, top: Path, now: dt.datetime, only: MirrorFile | None) -> CommandResult:
        if self._backend is None:
            return CommandResult(success=False, error="ingest needs an LLM backend; only a dry run works without one")
        ctx = IngestContext(self._paths, self._mirrors, self._backend, self._identity, self._limits, top, now)
        try:
            with tx_lock(self._paths):
                run = run_ingest(ctx, only=only)
        except LockBusyError:
            warning = f"another bim tx run holds the lock: {lock_path(self._paths)}"
            return CommandResult(success=True, output="nothing done", warnings=[warning])
        except GitCommitError as exc:
            return CommandResult(success=False, error=f"git failed: {exc}")
        except (StateError, ApplyError, RecordPendingError) as exc:
            return CommandResult(success=False, error=str(exc))
        except OSError as exc:
            return CommandResult(success=False, error=f"filesystem error: {exc}")
        return _report(run)
