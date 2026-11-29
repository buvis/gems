"""Copy legacy article originals into a mirror root, repoint vault links, then remove safe originals.

Phase 1 copies and makes one mirror commit, phase 2 rewrites only planned backmatter lines and makes
one vault commit, phase 3 removes the originals that nothing still needs. A failed phase rolls back
only the paths this run created or changed.
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from buvis.pybase.filesystem import atomic_write_bytes
from buvis.pybase.result import CommandResult

from bim.commands.migrate_articles.plan import (
    NOT_REPOINTED,
    MigrateArticlesServices,
    MigrationPlan,
    PlannedSource,
    Skip,
    SourceState,
    build_plan,
    path_key,
    rewrite_lines,
    sha256_hex,
)
from bim.shared.article_archive import write_exclusive
from bim.shared.git_commit import GitCommitError, commit_paths, dirty_paths, unstage_paths

if TYPE_CHECKING:
    from pathlib import Path

    from bim.commands.migrate_articles.plan import LinkEdit

IN_GIT = "legacy archive is inside a git work tree; remove the originals with git rm"
UNREADABLE = "archive is not readable"
UNREADABLE_WARNING = "archive is not readable; every original is kept"
INCOMPLETE_SCAN = "note scan is incomplete"
SOURCE_CHANGED = "source changed since the plan"


@dataclass
class _Outcome:
    """What the run did, or in a dry run what it would do."""

    skipped: list[Skip]
    moved: list[PlannedSource] = field(default_factory=list)
    already: list[PlannedSource] = field(default_factory=list)
    repointed: list[tuple[Path, LinkEdit]] = field(default_factory=list)
    removed: list[Path] = field(default_factory=list)
    kept: dict[Path, str] = field(default_factory=dict)
    not_repointed: set[Path] = field(default_factory=set)
    mirror_commit: str | None = None
    vault_commit: str | None = None


def _source_bytes(planned: PlannedSource, legacy: Path) -> bytes | None:
    """The source bytes when it is still the planned regular file under the legacy root, else None."""
    source = planned.source
    try:
        if source.is_symlink() or not source.is_file() or not source.resolve().is_relative_to(legacy.resolve()):
            return None
        data = source.read_bytes()
    except OSError:
        return None
    return data if sha256_hex(data) == planned.sha256 else None


def _holds(path: Path, digest: str) -> bool:
    try:
        return not path.is_symlink() and path.is_file() and sha256_hex(path.read_bytes()) == digest
    except OSError:
        return False


def _make_parents(directory: Path, made: list[Path]) -> None:
    """Create the missing folders above a destination, recording each one this run made."""
    missing = []
    while not directory.exists():
        missing.append(directory)
        directory = directory.parent
    for folder in reversed(missing):
        folder.mkdir()
        made.append(folder)


def _discard(created: list[Path], made: list[Path]) -> None:
    for path in created:
        path.unlink(missing_ok=True)
    for folder in reversed(made):
        with contextlib.suppress(OSError):  # not empty: something else lives there now
            folder.rmdir()


def _keep_reasons(services: MigrateArticlesServices, plan: MigrationPlan) -> dict[Path, str]:
    """Reasons known at plan time to keep an original."""
    if plan.legacy_in_git:
        return dict.fromkeys((planned.source for planned in plan.sources), IN_GIT)
    if services.archive_unreadable:
        return dict.fromkeys((planned.source for planned in plan.sources), UNREADABLE)
    if plan.note_scan_incomplete:
        return dict.fromkeys((planned.source for planned in plan.sources), INCOMPLETE_SCAN)
    reasons: dict[Path, str] = {}
    for link in plan.kept_links:
        reasons.setdefault(link.source, link.reason)
    return reasons


def _placed(items: list[PlannedSource]) -> list[dict[str, str]]:
    return [{"source": str(p.source), "destination": str(p.destination), "citation": str(p.citation)} for p in items]


class CommandMigrateArticles:
    def __init__(self, services: MigrateArticlesServices, *, dry_run: bool = False) -> None:
        self._services = services
        self._dry_run = dry_run

    def execute(self) -> CommandResult:
        try:
            plan = build_plan(self._services)
            outcome = self._preview(plan) if self._dry_run else self._migrate(plan)
        except Exception as exc:
            return CommandResult(success=False, error=str(exc))
        if isinstance(outcome, str):
            return CommandResult(success=False, error=outcome)
        return self._report(plan, outcome)

    def _preview(self, plan: MigrationPlan) -> _Outcome:
        outcome = _Outcome(skipped=list(plan.skipped))
        reasons = _keep_reasons(self._services, plan)
        for planned in plan.sources:
            (outcome.moved if planned.state is SourceState.COPY else outcome.already).append(planned)
            if planned.source in reasons:
                outcome.kept[planned.source] = reasons[planned.source]
            else:
                outcome.removed.append(planned.source)
        outcome.repointed = [(note.note, edit) for note in plan.notes for edit in note.edits]
        return outcome

    def _migrate(self, plan: MigrationPlan) -> _Outcome | str:
        outcome = _Outcome(skipped=list(plan.skipped))
        error = self._copy_phase(plan, outcome)
        if error is None:
            error = self._note_phase(plan, outcome)
        if error is not None:
            return error
        self._remove_phase(plan, outcome)
        return outcome

    def _stage(self, planned: PlannedSource, created: list[Path], made: list[Path]) -> str | None:
        """Copy one COPY source or recheck one ADOPT destination; return the skip reason."""
        data = _source_bytes(planned, self._services.legacy_root)
        destination = planned.destination
        if data is None:
            return SOURCE_CHANGED
        if planned.state is SourceState.ADOPT:
            if _holds(destination, planned.sha256):
                return None
            return f"destination exists with different content: {destination}"
        try:
            _make_parents(destination.parent, made)
            write_exclusive(destination, data)
        except FileExistsError:
            return f"destination appeared since the plan: {destination}"
        except OSError as exc:
            return f"copy failed: {exc}"
        created.append(destination)
        return None

    def _copy_phase(self, plan: MigrationPlan, outcome: _Outcome) -> str | None:
        services = self._services
        created: list[Path] = []
        made: list[Path] = []
        staged: list[PlannedSource] = []
        committing = False
        try:
            for planned in plan.sources:
                if planned.state is SourceState.PRESENT:
                    continue
                reason = self._stage(planned, created, made)
                if reason is None:
                    staged.append(planned)
                else:
                    outcome.skipped.append(Skip(planned.source, reason))
            if staged:
                message = f"bim: migrate {len(staged)} article originals into mirror:{services.mirror_name}"
                committing = True
                outcome.mirror_commit = commit_paths(
                    plan.mirror_root, [planned.destination for planned in staged], message, services.identity
                )
        except BaseException as exc:
            if committing:
                with contextlib.suppress(GitCommitError):  # the commit error below is the one to report
                    unstage_paths(plan.mirror_root, [planned.destination for planned in staged])
            _discard(created, made)
            if committing and isinstance(exc, GitCommitError):
                return f"mirror commit failed: {exc}; the copies were removed and every original is untouched"
            raise
        done = {planned.source for planned in staged}
        for planned in plan.sources:
            if planned.state is SourceState.PRESENT or planned.source in done:
                (outcome.moved if planned.state is SourceState.COPY else outcome.already).append(planned)
        return None

    def _skip_note(self, outcome: _Outcome, note: Path, reason: str, edits: tuple[LinkEdit, ...]) -> None:
        outcome.skipped.append(Skip(note, reason))
        outcome.not_repointed.update(edit.source for edit in edits)

    def _checked_notes(self, plan: MigrationPlan, outcome: _Outcome) -> list[tuple[Path, bytes, tuple[LinkEdit, ...]]]:
        """Clean notes still holding their planned bytes, with the edits whose source reached the mirror."""
        ready = {planned.source for planned in [*outcome.moved, *outcome.already]}
        checked = []
        for note in plan.notes:
            edits = tuple(edit for edit in note.edits if edit.source in ready)
            if not edits:
                continue
            try:
                data = None if note.note.is_symlink() else note.note.read_bytes()
            except OSError:
                data = None
            if data is None or sha256_hex(data) != note.sha256:
                self._skip_note(outcome, note.note, "note changed since the plan", edits)
            else:
                checked.append((note.note, data, edits))
        dirty = dirty_paths(self._services.zettelkasten, [path for path, _data, _edits in checked])
        for path, _data, edits in checked:
            if path_key(path) in dirty:
                self._skip_note(outcome, path, "note has uncommitted changes", edits)
        return [item for item in checked if path_key(item[0]) not in dirty]

    def _note_phase(self, plan: MigrationPlan, outcome: _Outcome) -> str | None:
        services = self._services
        written: list[tuple[Path, bytes, tuple[LinkEdit, ...]]] = []
        committing = False
        try:
            for path, data, edits in self._checked_notes(plan, outcome):
                try:
                    atomic_write_bytes(path, rewrite_lines(data, edits))
                except OSError as exc:
                    self._skip_note(outcome, path, f"cannot write note: {exc}", edits)
                    continue
                written.append((path, data, edits))
            if written:
                message = f"bim: repoint article links in {len(written)} notes to mirror:{services.mirror_name}"
                committing = True
                outcome.vault_commit = commit_paths(
                    services.zettelkasten, [path for path, _data, _edits in written], message, services.identity
                )
        except BaseException as exc:
            if committing:
                with contextlib.suppress(GitCommitError):  # the commit error below is the one to report
                    unstage_paths(services.zettelkasten, [path for path, _data, _edits in written])
            for path, data, _edits in written:
                atomic_write_bytes(path, data)
            if committing and isinstance(exc, GitCommitError):
                return (
                    f"vault commit failed: {exc}; the notes were restored, mirror commit {outcome.mirror_commit} "
                    "stays and every original is kept; run again to finish"
                )
            raise
        outcome.repointed = [(path, edit) for path, _data, edits in written for edit in edits]
        return None

    def _removal_block(self, planned: PlannedSource, reasons: dict[Path, str], outcome: _Outcome) -> str | None:
        """Why this original must stay, or None when it is safe to remove."""
        if planned.source in reasons:
            return reasons[planned.source]
        if planned.source in outcome.not_repointed:
            return NOT_REPOINTED
        if _source_bytes(planned, self._services.legacy_root) is None:
            return SOURCE_CHANGED
        if not _holds(planned.destination, planned.sha256):
            return f"destination changed since the plan: {planned.destination}"
        return None

    def _remove_phase(self, plan: MigrationPlan, outcome: _Outcome) -> None:
        reasons = _keep_reasons(self._services, plan)
        ready = {planned.source for planned in [*outcome.moved, *outcome.already]}
        for planned in plan.sources:
            if planned.source not in ready:
                continue
            reason = self._removal_block(planned, reasons, outcome)
            if reason is None:
                try:
                    planned.source.unlink()
                except OSError as exc:
                    reason = f"could not remove: {exc}"
            if reason is None:
                outcome.removed.append(planned.source)
            else:
                outcome.kept[planned.source] = reason

    def _info(self, plan: MigrationPlan, outcome: _Outcome) -> list[str]:
        dry = self._dry_run
        citations = {planned.source: planned.citation for planned in plan.sources}
        info = [f"{'would copy' if dry else 'copied'} {p.source} -> {p.citation}" for p in outcome.moved]
        info += [
            f"{'would repoint' if dry else 'repointed'} {note}:{edit.line} -> {citations[edit.source]}"
            for note, edit in outcome.repointed
        ]
        info += [f"{'would remove' if dry else 'removed'} {source}" for source in outcome.removed]
        info += [f"kept {source}: {reason}" for source, reason in outcome.kept.items()]
        return info

    def _warnings(self, plan: MigrationPlan, outcome: _Outcome) -> list[str]:
        warnings = [UNREADABLE_WARNING] if self._services.archive_unreadable else []
        if plan.note_scan_incomplete:
            warnings.append(f"{INCOMPLETE_SCAN}; every original is kept")
        warnings += [f"skipped {skip.path}: {skip.reason}" for skip in outcome.skipped]
        warnings += [f"unmatched article link {u.note}:{u.line}: {u.value} ({u.reason})" for u in plan.unmatched]
        return warnings

    def _metadata(self, plan: MigrationPlan, outcome: _Outcome) -> dict[str, Any]:
        return {
            "dry_run": self._dry_run,
            "mirror_root": self._services.mirror_name,
            "legacy_root": str(self._services.legacy_root),
            "moved": _placed(outcome.moved),
            "already": _placed(outcome.already),
            "repointed": [
                {"note": str(note), "line": edit.line, "old": edit.old, "new": edit.new}
                for note, edit in outcome.repointed
            ],
            "removed": [str(source) for source in outcome.removed],
            "kept": [{"source": str(source), "reason": reason} for source, reason in outcome.kept.items()],
            "skipped": [{"path": str(skip.path), "reason": skip.reason} for skip in outcome.skipped],
            "unmatched": [
                {"note": str(u.note), "line": u.line, "value": u.value, "reason": u.reason} for u in plan.unmatched
            ],
            "mirror_commit": outcome.mirror_commit,
            "vault_commit": outcome.vault_commit,
        }

    def _report(self, plan: MigrationPlan, outcome: _Outcome) -> CommandResult:
        m, a, r = len(outcome.moved), len(outcome.already), len(outcome.repointed)
        n = len({note for note, _edit in outcome.repointed})
        s, u = len(outcome.skipped), len(plan.unmatched)
        if self._dry_run:
            output = (
                f"dry-run: {m} original(s) would move, {a} already in the mirror, "
                f"{r} link(s) in {n} note(s) would change, {s} skipped, {u} unmatched"
            )
        else:
            output = (
                f"moved {m} original(s), {a} already in the mirror, repointed {r} link(s) in {n} note(s), "
                f"removed {len(outcome.removed)} original(s), {s} skipped, {u} unmatched"
            )
        return CommandResult(
            success=True,
            output=output,
            info=self._info(plan, outcome),
            warnings=self._warnings(plan, outcome),
            metadata=self._metadata(plan, outcome),
        )
