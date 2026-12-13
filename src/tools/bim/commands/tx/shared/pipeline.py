"""The ``bim tx ingest`` run: recovery, selection, moves, one transaction per source and the run journal."""

from __future__ import annotations

import copy
import hashlib
import secrets
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from bim.commands.tx.prompts import PromptTooLargeError, assemble_prompt, load_voice
from bim.commands.tx.shared.conflicts import TargetError
from bim.commands.tx.shared.format import sources
from bim.commands.tx.shared.ingest_steps import (
    SourceView,
    blocked_targets,
    move_writes,
    plan_source,
    prompt_inputs,
)
from bim.commands.tx.shared.journal import RUNS_DIR, RunJournal
from bim.commands.tx.shared.payload import IngestPayload
from bim.commands.tx.shared.render import IdAllocator, RenderError
from bim.commands.tx.shared.sources import Selection, read_source, scan_mirrors, select_sources
from bim.commands.tx.shared.staging import (
    ApplyError,
    RecordPendingError,
    RecordUpdate,
    RecoveryRequiredError,
    WriteSet,
    apply_and_commit,
    manifest_dir,
    read_snapshots,
    recover_interrupted,
)
from bim.commands.tx.shared.state import load_records
from bim.shared.git_commit import GitCommitError
from bim.shared.llm.base import BackendError, LLMRequest, require_strict_schema
from bim.shared.mirrors import MirrorCitationError, MirrorStatus, parse_citation

if TYPE_CHECKING:
    import datetime as dt
    from pathlib import Path

    from bim.commands.tx.ingest import IngestLimits
    from bim.commands.tx.shared.ingest_steps import SourcePlan, Writes
    from bim.commands.tx.shared.paths import TiromexPaths
    from bim.commands.tx.shared.sources import MirrorFile, Move
    from bim.commands.tx.shared.staging import NoteSnapshot
    from bim.shared.git_commit import GitIdentity
    from bim.shared.llm.base import Backend
    from bim.shared.mirrors import MirrorRoots

__all__ = ["IngestContext", "IngestRun", "run_ingest", "select_pending"]


@dataclass(slots=True)
class IngestContext:
    """Everything one ingest run reads and never changes."""

    paths: TiromexPaths
    mirrors: MirrorRoots
    backend: Backend
    identity: GitIdentity
    limits: IngestLimits
    top: Path
    now: dt.datetime


@dataclass(slots=True)
class IngestRun:
    """What one ingest run did."""

    journal: RunJournal
    commits: list[str]
    warnings: list[str]
    settling: list[str]


def select_pending(
    paths: TiromexPaths, mirrors: MirrorRoots, limits: IngestLimits, now: dt.datetime, *, only: MirrorFile | None
) -> Selection:
    """Classify the mirror files; ``only`` (explicit PATH) skips the settle window and the cap.

    Raises:
        StateError: The source state file cannot be read.
    """
    records = load_records(paths)
    snapshots, _ = read_snapshots(paths)
    cited = frozenset(citation for snap in snapshots.values() for citation in sources(snap.note.data))
    scan = scan_mirrors(mirrors)
    settle, cap = (0, len(scan.files)) if only else (limits.settle_minutes, limits.max_sources)
    selection = select_sources(
        scan, records, cited=cited, mirrors=mirrors, now=now, settle_minutes=settle, max_sources=cap
    )
    if only is None:
        return selection
    moves = [move for move in selection.moves if move.new.citation == only.citation]
    record = records.get(only.citation)
    unchanged = not moves and record is not None and record.sha256 == only.sha256
    pending = [] if moves or unchanged else [only]
    notice = [f"unchanged, nothing to ingest: {only.citation}"] if unchanged else []
    return Selection(
        pending=pending,
        deferred=[],
        settling=[],
        moves=moves,
        ambiguous=[],
        absent_roots=selection.absent_roots,
        warnings=[*selection.warnings, *notice],
    )


@dataclass(slots=True)
class _Runner:
    """The run state that transactions share: the id allocator, the journal bytes and the stop flag."""

    ctx: IngestContext
    run: IngestRun
    allocator: IdAllocator
    run_id: str
    journal_raw: bytes | None = None
    transactions: int = 0
    stopped: bool = False
    journal_pending: bool = False
    voice: str = ""
    seen_warnings: set[str] = field(default_factory=set)

    def warn(self, items: list[str]) -> None:
        for item in items:
            if item not in self.seen_warnings:
                self.seen_warnings.add(item)
                self.run.warnings.append(item)

    def apply(self, writes: Writes, subject: str, record: RecordUpdate | None) -> None:
        """Commit ``writes`` plus the journal as one transaction."""
        paths = self.ctx.paths
        write_set = WriteSet(top=self.ctx.top, paths=paths, writes={}, originals={})
        for rel, (data, original) in writes.items():
            write_set.add(paths.vault_root / rel, data, original)
        journal = self.run.journal.text().encode("utf-8")
        write_set.add(paths.vault_root / self.run.journal.path, journal, self.journal_raw)
        self.transactions += 1
        tx_id = f"{self.run_id}-{self.transactions}"
        sha = apply_and_commit(
            write_set,
            subject=subject,
            tx_id=tx_id,
            identity=self.ctx.identity,
            manifest=manifest_dir(paths) / f"{tx_id}.json",
            paths=paths,
            record=record,
        )
        self.run.commits.append(sha)
        self.journal_raw = journal
        self.journal_pending = False

    def transact(
        self, saved: RunJournal, label: str, writes: Writes, subject: str, record: RecordUpdate | None
    ) -> None:
        """Run one transaction; ``saved`` is the journal before this transaction's entries."""
        try:
            self.apply(writes, subject, record)
        except RecordPendingError as exc:
            self.run.commits.append(exc.sha)
            self.stop(label, exc)
        except RecoveryRequiredError as exc:
            self.run.journal = saved
            self.stop(label, exc)
        except ApplyError as exc:
            self.run.journal = saved
            self.fail(label, str(exc))

    def stop(self, label: str, exc: Exception) -> None:
        self.run.journal.failed.append(f"{label}: {exc}")
        self.stopped = True

    def fail(self, label: str, reason: str) -> None:
        """Journal a failure and commit the journal at once, so a later interrupt cannot lose it."""
        self.run.journal.failed.append(f"{label}: {reason}")
        self.commit_journal()

    def commit_journal(self) -> None:
        subject = f"tx ingest: run journal {self.run.journal.note_id}"
        try:
            self.apply({}, subject, None)
        except RecoveryRequiredError as exc:
            self.run.warnings.append(f"run journal not committed: {exc}")
            self.stopped = True
        except ApplyError as exc:
            self.run.warnings.append(f"run journal not committed: {exc}")
            self.journal_pending = True
        else:
            self.journal_pending = False

    def retry_journal(self) -> None:
        """Commit a failure entry whose journal commit failed, before the next transaction adds its own."""
        if self.journal_pending:
            self.commit_journal()


def _start(ctx: IngestContext, selection: Selection, recovered: list[str]) -> _Runner:
    allocator = IdAllocator(ctx.paths, ctx.now)
    note_id, created = allocator.next()
    folder_rel = ctx.paths.folder.relative_to(ctx.paths.vault_root).as_posix()
    journal = RunJournal(
        note_id=note_id,
        created=created,
        path=f"{folder_rel}/{RUNS_DIR}/{note_id}.md",
        committed=[],
        failed=[],
        moved=[],
        deferred=[file.citation for file in selection.deferred],
        ambiguous=list(selection.ambiguous),
        skipped=[],
        notes_created=[],
        notes_edited=[],
        conflicts=[],
        corroborations=[],
        mocs=[],
        recovered=recovered,
    )
    run = IngestRun(journal=journal, commits=[], warnings=[], settling=list(selection.settling))
    runner = _Runner(ctx=ctx, run=run, allocator=allocator, run_id=f"{note_id}{secrets.token_hex(4)}")
    runner.warn([*selection.warnings, *(f"mirror root not on this host: {name}" for name in selection.absent_roots)])
    return runner


def _move_still_valid(mirrors: MirrorRoots, move: Move) -> bool:
    """The old citation is still missing, the new file is unchanged and no other file gained its hash."""
    try:
        missing = mirrors.resolve(parse_citation(move.old)).status is MirrorStatus.MISSING
        same = hashlib.sha256(read_source(move.new.path)).hexdigest() == move.new.sha256
    except (MirrorCitationError, OSError):
        return False
    peers = [file for file in scan_mirrors(mirrors).files if file.sha256 == move.new.sha256]
    return missing and same and [file.citation for file in peers] == [move.new.citation]


def _move(runner: _Runner, move: Move) -> None:
    ctx, journal = runner.ctx, runner.run.journal
    old, new = move.old, move.new.citation
    if not _move_still_valid(ctx.mirrors, move):
        journal.skipped.append(f"skipped move: {old} (changed)")
        return
    snapshots, warnings = read_snapshots(ctx.paths)
    runner.warn(warnings)
    try:
        writes, why = move_writes(ctx.top, ctx.paths, snapshots, old, new)
    except GitCommitError as exc:
        journal.skipped.append(f"skipped move: {old} (git failed: {exc})")
        return
    if why is not None:
        journal.skipped.append(f"skipped move: {old} ({why})")
        return
    runner.retry_journal()
    if runner.stopped:
        return
    saved = copy.deepcopy(journal)
    journal.moved.append(f"{old} -> {new}")
    record = RecordUpdate(new, move.new.sha256, old)
    runner.transact(saved, f"move {old} -> {new}", writes, f"tx ingest: move {old} -> {new}", record)


def _commit_source(runner: _Runner, file: MirrorFile, plan: SourcePlan) -> None:
    runner.retry_journal()
    if runner.stopped:
        return
    journal = runner.run.journal
    saved = copy.deepcopy(journal)
    journal.committed.append(file.citation)
    journal.notes_created.extend(plan.created)
    journal.notes_edited.extend(plan.edited)
    journal.mocs.extend(plan.mocs)
    journal.conflicts.extend(plan.conflicts)
    journal.corroborations.extend(plan.corroborations)
    journal.skipped.extend(plan.lines)
    record = None if plan.hold_record else RecordUpdate(file.citation, file.sha256)
    runner.transact(saved, file.citation, plan.writes, f"tx ingest: {file.citation}", record)


def _ask_backend(runner: _Runner, file: MirrorFile) -> tuple[IngestPayload, dict[str, NoteSnapshot], set[str]] | str:
    """Read the source, build its prompt and call the backend; return the reply or the failure reason.

    Any exception from the backend call other than BackendError propagates untouched.
    """
    ctx, citation = runner.ctx, file.citation
    try:
        raw = read_source(file.path)
    except OSError as exc:
        return f"unreadable: {exc}"
    if hashlib.sha256(raw).hexdigest() != file.sha256:
        return "changed during the run"
    try:
        source_text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        return f"unreadable: {exc}"
    snapshots, warnings = read_snapshots(ctx.paths)
    runner.warn(warnings)
    provenance, claim_set, own_notes = prompt_inputs(ctx.paths, snapshots, citation)
    try:
        prompt = assemble_prompt(
            source_text=source_text,
            citation=citation,
            claim_set=claim_set,
            own_notes=own_notes,
            voice=runner.voice,
            max_body_lines=ctx.limits.max_body_lines,
        )
        payload = ctx.backend.complete(LLMRequest(prompt=prompt), IngestPayload, timeout=ctx.limits.timeout_seconds)
    except PromptTooLargeError as exc:
        return str(exc)
    except BackendError as exc:
        return f"backend failed ({exc.reason.value}): {exc.detail}"
    return payload, snapshots, provenance


def _ingest_one(runner: _Runner, file: MirrorFile) -> None:
    """Ingest one source in its own transaction; a failure is journaled and committed at once."""
    ctx, citation = runner.ctx, file.citation
    reply = _ask_backend(runner, file)
    if isinstance(reply, str):
        runner.fail(citation, reply)
        return
    payload, snapshots, provenance = reply
    try:
        view = SourceView(citation, snapshots, provenance, blocked_targets(ctx.top, ctx.paths, snapshots))
        plan = plan_source(ctx, view, payload, runner.allocator, runner.run.warnings)
    except (RenderError, TargetError, GitCommitError) as exc:
        runner.fail(citation, str(exc))
        return
    _commit_source(runner, file, plan)


def run_ingest(ctx: IngestContext, *, only: MirrorFile | None) -> IngestRun:
    """Recover, select, run the moves, then each pending source; the caller holds ``tx_lock``.

    Raises:
        ApplyError: A leftover manifest cannot be recovered; no source runs.
        RecordPendingError: A recovered commit's record cannot be stored; no source runs.
        StateError: The source state file cannot be read.
    """
    require_strict_schema(IngestPayload)
    recovered = recover_interrupted(ctx.paths, ctx.top)
    selection = select_pending(ctx.paths, ctx.mirrors, ctx.limits, ctx.now, only=only)
    runner = _start(ctx, selection, recovered)
    for move in selection.moves:
        if runner.stopped:
            break
        _move(runner, move)
    if selection.pending and not runner.stopped:
        runner.voice, notice = load_voice(ctx.paths)
        runner.warn([notice] if notice else [])
    for file in selection.pending:
        if runner.stopped:
            break
        _ingest_one(runner, file)
    journal = runner.run.journal
    if not runner.stopped and journal.has_work() and journal.text().encode("utf-8") != runner.journal_raw:
        runner.commit_journal()
    return runner.run
