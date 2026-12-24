"""The maintain sweep of ``bim tx``: lint, lifecycle and assent rounds, MOC sync and prune, one commit per step."""

from __future__ import annotations

import unicodedata
import uuid
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from bim.shared.git_commit import GitCommitError, dirty_paths

from .format import parse_note
from .graph import TxGraph
from .journal import RUNS_DIR, MaintainJournal
from .moc_sync import MocDrift, plan_moc_sync, reconciled_text
from .prune import _git as git_read, build_reference_index, find_candidates, prune
from .render import IdAllocator
from .rules import plan_assent, plan_lifecycle, set_front_matter_field
from .staging import ApplyError, RecoveryRequiredError, WriteSet, apply_and_commit, manifest_dir
from .state import write_last_maintain
from .validator import validate_tiromex

if TYPE_CHECKING:
    import datetime as dt
    from collections.abc import Callable

    from bim.shared.git_commit import GitIdentity

    from .format import TxNote
    from .paths import TiromexPaths
    from .prune import PruneCandidate
    from .rules import Transition
    from .validator import Diagnostic

__all__ = ["MAX_ROUNDS", "MaintainResult", "lint_line", "run_maintain"]

MAX_ROUNDS = 4


@dataclass(slots=True)
class MaintainResult:
    """What one maintain sweep found and did."""

    dry_run: bool
    lint: list[Diagnostic]
    transitions: list[Transition]
    moc_reconciled: list[str]
    moc_skipped: list[str]
    prune_candidates: list[PruneCandidate]
    pruned: list[str]
    prune_skipped: list[str]
    commits: list[str]
    journal: str | None
    warnings: list[str]


def lint_line(diagnostic: Diagnostic) -> str:
    """One lint finding as a report line."""
    return f"{diagnostic.path}: [{diagnostic.rule}] {diagnostic.message}"


@dataclass(slots=True)
class _Run:
    paths: TiromexPaths
    top: Path
    identity: GitIdentity
    now: dt.datetime
    result: MaintainResult

    def commit(self, file: Path, data: bytes, original: bytes | None, subject: str) -> None:
        """Write one file as its own transaction commit and record the sha."""
        write_set = WriteSet(top=self.top, paths=self.paths, writes={}, originals={})
        write_set.add(file, data, original)
        tx_id = uuid.uuid4().hex
        sha = apply_and_commit(
            write_set,
            subject=subject,
            tx_id=tx_id,
            identity=self.identity,
            manifest=manifest_dir(self.paths) / f"{tx_id}.json",
            paths=self.paths,
            record=None,
        )
        self.result.commits.append(sha)


def _skip(run: _Run, failed: set[str], transition: Transition, why: str) -> None:
    failed.add(transition.path)
    run.result.warnings.append(
        f"skipped {transition.path} {transition.field} {transition.old} to {transition.new}: {why}"
    )


def _step(run: _Run, graph: TxGraph, transition: Transition, failed: set[str]) -> None:
    """Apply (or, in a dry run, simulate on the in-memory graph) one transition."""
    snapshot = graph.concepts[transition.path]
    text = set_front_matter_field(snapshot.raw.decode("utf-8"), transition.field, transition.old, transition.new)
    if text is None:
        _skip(run, failed, transition, f"its {transition.field} line is missing or not a plain value")
        return
    if run.result.dry_run:
        note = snapshot.note
        data = replace(note.data, metadata={**note.data.metadata, transition.field: transition.new})
        updated = replace(snapshot, note=replace(note, data=data), raw=text.encode("utf-8"))
        graph.concepts[transition.path] = graph.all_notes[transition.path] = updated
    else:
        subject = f"tx maintain: {transition.path} {transition.field} {transition.old} to {transition.new}"
        try:
            run.commit(snapshot.file, text.encode("utf-8"), snapshot.raw, subject)
        except RecoveryRequiredError:
            raise
        except (ApplyError, GitCommitError) as exc:
            _skip(run, failed, transition, str(exc))
            return
    run.result.transitions.append(transition)


def _prior_doubts(top: Path, paths: TiromexPaths) -> dict[str, list[object]] | None:
    """The doubts each tracked dirty note of the folder holds in the index and in HEAD; None when git cannot tell.

    An absent version (a deletion staged in the index, a note new since HEAD) adds no doubt; a version
    that should exist but cannot be read or parsed makes the doubts unknown.
    """
    status = git_read(top, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=no")
    if status is None:
        return None
    folder, root = paths.folder.resolve(), paths.vault_root.resolve()
    found: dict[str, list[object]] = {}
    for entry in status.decode(errors="replace").split("\0"):
        code, rel = entry[:2], entry[3:]
        if not rel.endswith(".md") or not (top / rel).resolve().is_relative_to(folder):
            continue
        path = (top / rel).resolve().relative_to(root).as_posix()
        specs = ([] if code[0] == "D" else [f":{rel}"]) + ([] if code[0] == "A" else [f"HEAD:{rel}"])
        for spec in specs:
            blob = git_read(top, "show", spec)
            if blob is None:
                return None
            try:
                data = parse_note(blob.decode(errors="replace"), path).data
            except ValueError:
                return None
            found.setdefault(path, []).extend(data.metadata.get("doubts") or [])
    return found


def _converge(
    run: _Run, graph: TxGraph, planner: Callable[[TxNote, TxGraph], Transition | None], failed: set[str]
) -> TxGraph:
    """Plan and apply rounds of ``planner`` until it plans nothing; return the current graph."""
    for _ in range(MAX_ROUNDS):
        all_files = {path: snapshot.file for path, snapshot in graph.all_notes.items()}
        dirty = dirty_paths(run.top, list(all_files.values()))
        graph.dirty = frozenset(
            path for path, file in all_files.items() if Path(unicodedata.normalize("NFC", str(file.resolve()))) in dirty
        )
        prior = _prior_doubts(run.top, run.paths)
        graph.prior_doubts = prior or {}
        graph.doubts_unknown = prior is None
        proposed = [planner(graph.concepts[path].note, graph) for path in sorted(graph.concepts) if path not in failed]
        planned = [transition for transition in proposed if transition is not None]
        if not planned:
            break
        for transition in planned:
            if transition.path in graph.dirty:
                _skip(run, failed, transition, "uncommitted changes")
                continue
            _step(run, graph, transition, failed)
        if not run.result.dry_run:
            graph = TxGraph.build(run.paths)
    return graph


def _sync_mocs(run: _Run, graph: TxGraph) -> None:
    """Reconcile each drifted index in its own commit; skip bad blocks and indexes with uncommitted changes."""
    result = run.result
    drifts = {drift.moc_path: drift for drift in plan_moc_sync(graph)}
    for path in sorted(graph.indexes):
        snapshot = graph.indexes[path]
        text = reconciled_text(snapshot, drifts.get(path, MocDrift(path, (), (), ())), graph)
        if text is None:
            result.moc_skipped.append(f"{path}: missing or malformed members block")
            continue
        if path not in drifts:
            continue
        if dirty_paths(run.top, [snapshot.file]):
            result.moc_skipped.append(f"{path}: uncommitted changes")
            continue
        if not result.dry_run:
            subject = f"tx maintain: reconcile index {PurePosixPath(path).stem}"
            try:
                run.commit(snapshot.file, text.encode("utf-8"), snapshot.raw, subject)
            except RecoveryRequiredError:
                raise
            except (ApplyError, GitCommitError) as exc:
                result.moc_skipped.append(f"{path}: {exc}")
                continue
        result.moc_reconciled.append(path)


def _prune(run: _Run, graph: TxGraph, *, window_days: int, enabled: bool) -> None:
    """Report the candidates nothing outside the graph links; prune each when enabled and not a dry run."""
    result = run.result
    index = build_reference_index(run.top, run.paths, committed=True)
    found = find_candidates(replace(graph, dirty=frozenset()), window_days=window_days, now=run.now)
    result.prune_candidates = [candidate for candidate in found if not index.external_inbound(candidate.path)]
    if not enabled or result.dry_run:
        return
    for candidate in result.prune_candidates:
        try:
            outcome = prune(run.top, run.paths, candidate, window_days=window_days, now=run.now, identity=run.identity)
        except RecoveryRequiredError:
            raise
        except (ApplyError, GitCommitError) as exc:
            result.prune_skipped.append(f"{candidate.path}: {exc}")
            continue
        if outcome.sha is not None:
            result.pruned.append(outcome.path)
            result.commits.append(outcome.sha)
        elif outcome.skipped is not None:
            result.prune_skipped.append(outcome.skipped)


def _write_journal(run: _Run) -> None:
    """Commit one maintain journal note under ``<folder>/runs/``."""
    result, paths = run.result, run.paths
    note_id, created = IdAllocator(paths, run.now).next()
    path = f"{paths.folder.relative_to(paths.vault_root).as_posix()}/{RUNS_DIR}/{note_id}.md"
    journal = MaintainJournal(
        note_id=note_id,
        created=created,
        path=path,
        lint=[lint_line(diagnostic) for diagnostic in result.lint],
        transitions=[f"{t.path} {t.field} {t.old} -> {t.new}" for t in result.transitions],
        mocs=list(result.moc_reconciled),
        pruned=list(result.pruned),
        skipped=[*result.moc_skipped, *result.prune_skipped, *result.warnings],
    )
    run.commit(paths.vault_root / path, journal.text().encode("utf-8"), None, f"tx maintain: run journal {note_id}")
    result.journal = path


def run_maintain(
    paths: TiromexPaths,
    top: Path,
    *,
    identity: GitIdentity,
    now: dt.datetime,
    max_body_lines: int,
    prune_window_days: int,
    pruning_enabled: bool,
    dry_run: bool,
) -> MaintainResult:
    """Lint, run the lifecycle and assent rounds, sync the indexes and prune; journal and stamp unless a dry run."""
    lint = validate_tiromex(paths, max_body_lines=max_body_lines)
    result = MaintainResult(dry_run, lint, [], [], [], [], [], [], [], None, [])
    run = _Run(paths=paths, top=top, identity=identity, now=now, result=result)
    failed: set[str] = set()
    graph = TxGraph.build(paths)
    graph = _converge(run, graph, plan_lifecycle, failed)
    graph = _converge(run, graph, plan_assent, failed)
    _sync_mocs(run, graph)
    graph = graph if dry_run else TxGraph.build(paths)
    _prune(run, graph, window_days=prune_window_days, enabled=pruning_enabled)
    graph = graph if dry_run else TxGraph.build(paths)
    graph = _converge(run, graph, plan_assent, failed)
    if dry_run:
        return result
    if result.commits:
        _write_journal(run)
    write_last_maintain(now)
    return result
