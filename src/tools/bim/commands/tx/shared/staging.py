"""Staging for ``bim tx ingest``: note snapshots, write confinement, apply/commit, rollback and recovery.

Every write target passes ``confine_write``. ``apply_and_commit`` writes a crash journal
(the manifest) before it touches a target, so ``recover_interrupted`` can finish or undo an
apply that a crash or a signal cut short.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import unicodedata
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from buvis.pybase.filesystem import atomic_write_bytes, atomic_write_text

from bim.commands.tx.shared.format import parse_note
from bim.commands.tx.shared.paths import iter_note_files, to_vault_rel, tx_state_dir
from bim.commands.tx.shared.state import SourceRecord, StateError, move_record, save_record, vault_digest
from bim.shared.git_commit import (
    GitCommitError,
    IndexChangedError,
    commit_paths,
    dirty_paths,
    head_sha,
    index_blobs,
    landed_commit,
    unstage_paths,
)

if TYPE_CHECKING:
    from bim.commands.tx.shared.format import TxNote
    from bim.commands.tx.shared.paths import TiromexPaths
    from bim.shared.git_commit import GitIdentity

LEFT_IN_PLACE = "left in place, changed by another writer: {}"
KEPT_MOVED = "kept the moved-aside bytes of {} at {}, another writer created it again"
KEPT_CHANGED = "kept bytes another writer changed after the delete at {}"


class ApplyError(RuntimeError):
    """Apply or commit failed; this source's own writes were rolled back."""


class ConcurrentChangeError(ApplyError):
    """A target changed or became dirty between plan and apply/commit."""


class RecoveryRequiredError(ApplyError):
    """Unstage or rollback failed; the manifest is kept for the next run's ``recover_interrupted``."""


class RecordPendingError(RuntimeError):
    """The commit landed but the source record could not be stored; the manifest is kept."""

    def __init__(self, sha: str, reason: str) -> None:
        super().__init__(f"commit {sha} landed but its source record was not stored: {reason}")
        self.sha = sha


def confine_write(paths: TiromexPaths, path: Path) -> Path:
    """Return ``path`` when it is a safe write target under the tiromex folder.

    Raises:
        ApplyError: ``path`` is relative, holds a ``..`` part, lies outside ``paths.folder``
            without resolving, or a component from the folder down to it is a symlink.
    """
    if not path.is_absolute() or ".." in path.parts or not path.is_relative_to(paths.folder):
        raise ApplyError(f"refusing a write target outside {paths.folder}: {path}")
    chain = [paths.folder]
    for part in path.relative_to(paths.folder).parts:
        chain.append(chain[-1] / part)
    if any(link.is_symlink() for link in chain):
        raise ApplyError(f"refusing a write target through a symlink: {path}")
    return path


@dataclass(slots=True)
class WriteSet:
    """The planned writes of one transaction and the bytes the plan was built from."""

    top: Path
    paths: TiromexPaths
    writes: dict[Path, bytes | None]
    originals: dict[Path, bytes | None]

    def add(self, path: Path, data: bytes | None, original: bytes | None) -> None:
        """Record a write of ``data``, None to delete; ``original`` is the planned-from bytes, None for a new file.

        Raises:
            ApplyError: ``path`` fails ``confine_write``.
        """
        confine_write(self.paths, path)
        self.writes[path] = data
        self.originals[path] = original


@dataclass(frozen=True, slots=True)
class RecordUpdate:
    """The state change that completes a source once its commit landed."""

    citation: str
    sha256: str
    old_citation: str | None = None


@dataclass(frozen=True, slots=True)
class NoteSnapshot:
    """A note read once: the parse, the exact bytes and the absolute file."""

    note: TxNote
    raw: bytes
    file: Path


def read_snapshots(paths: TiromexPaths) -> tuple[dict[str, NoteSnapshot], list[str]]:
    """Read and parse every note file once, keyed by vault-relative path; skip unparseable ones with a warning."""
    snapshots: dict[str, NoteSnapshot] = {}
    warnings: list[str] = []
    for file in iter_note_files(paths):
        rel = to_vault_rel(paths, file)
        try:
            raw = file.read_bytes()
            note = parse_note(raw.decode("utf-8"), rel)
        except (OSError, ValueError) as exc:
            warnings.append(f"skipped unparseable note {rel}: {exc}")
            continue
        snapshots[rel] = NoteSnapshot(note=note, raw=raw, file=file)
    return snapshots, warnings


def manifest_dir(paths: TiromexPaths) -> Path:
    """The directory holding the vault's interrupted-apply manifests."""
    return tx_state_dir() / "staging" / vault_digest(paths)


def _read(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def _undo(path: Path, ours: bool, current: bytes | None, original: bytes | None) -> str | None:
    """Put ``original`` back when ``path`` holds our bytes; return a line when another writer changed it."""
    if ours:
        if original is None:
            path.unlink()
        else:
            atomic_write_bytes(path, original)
        return None
    if current == original:
        return None
    return LEFT_IN_PLACE.format(path)


def rollback(writes: dict[Path, bytes | None], originals: dict[Path, bytes | None]) -> list[str]:
    """Restore each target that still holds our bytes; name each one another writer changed."""
    lines: list[str] = []
    for path, data in writes.items():
        current = _read(path)
        line = _undo(path, current == data, current, originals[path])
        if line is not None:
            lines.append(line)
    return lines


def _restore_moved(target: Path, original: bytes | None, recovery: Path) -> str | None:
    """Link the moved-aside ``recovery`` back to an absent ``target`` when it holds ``original``.

    Returns None when restored, else a line naming ``recovery``, which keeps the bytes:
    another writer changed them or created ``target`` again.
    """
    if _read(recovery) != original:
        return KEPT_CHANGED.format(recovery)
    try:
        os.link(recovery, target)
    except FileExistsError:
        return KEPT_MOVED.format(target, recovery)
    recovery.unlink()
    return None


def _settle_moved(moved: dict[Path, bytes | None]) -> list[Path]:
    """Remove each moved-aside file of a landed commit that still holds its original; return the kept ones."""
    kept: list[Path] = []
    for recovery, original in moved.items():
        data = _read(recovery)
        if data is None:
            continue
        if data == original:
            recovery.unlink()
        else:
            kept.append(recovery)
    return kept


def _unstage_ours(top: Path, blobs: dict[Path, str | None]) -> None:
    """Unstage the targets whose index entry still holds the blob we wrote, or lacks the entry we deleted."""
    staged = index_blobs(top, list(blobs))
    ours = [path for path, blob in blobs.items() if staged.get(Path(unicodedata.normalize("NFC", str(path)))) == blob]
    unstage_paths(top, ours)


def _finish(paths: TiromexPaths, record: RecordUpdate | None, manifest: Path, sha: str) -> None:
    """Store the record of a landed commit, then drop its manifest; keep the manifest when the store fails."""
    if record is not None:
        stored = SourceRecord(sha256=record.sha256, ingested_at=datetime.now(UTC).isoformat(timespec="seconds"))
        try:
            if record.old_citation is None:
                save_record(paths, record.citation, stored)
            else:
                move_record(paths, record.old_citation, record.citation, stored)
        except (OSError, StateError) as exc:
            raise RecordPendingError(sha, str(exc)) from exc
    manifest.unlink()


def _check_plan(write_set: WriteSet, targets: list[Path]) -> None:
    dirty = dirty_paths(write_set.top, targets)
    changed = [target for target in targets if _read(target) != write_set.originals[target]]
    if dirty or changed:
        names = ", ".join(sorted({str(path) for path in [*dirty, *changed]}))
        raise ConcurrentChangeError(f"targets changed since the plan: {names}")


def _write_manifest(
    manifest: Path, write_set: WriteSet, paths: TiromexPaths, header: dict[str, object], recovery: dict[Path, Path]
) -> None:
    entries: list[dict[str, object]] = []
    for target, original in sorted(write_set.originals.items()):
        entry: dict[str, object] = {
            "path": to_vault_rel(paths, target),
            "original": None if original is None else base64.b64encode(original).decode("ascii"),
        }
        data = write_set.writes[target]
        if data is None:
            entry.update(
                {"sha256": None, "blob": None, "deleted": True, "recovery": to_vault_rel(paths, recovery[target])}
            )
        else:
            entry.update({"sha256": hashlib.sha256(data).hexdigest(), "blob": _blob_id(data)})
        entries.append(entry)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(manifest, json.dumps({**header, "paths": entries}, indent=2) + "\n")


def _begin(
    write_set: WriteSet, manifest: Path, header: dict[str, object]
) -> tuple[str, dict[Path, frozenset[str | None]], dict[Path, Path]]:
    """Read the index, check the plan, read HEAD, write the manifest; nothing to undo when this raises.

    Returns HEAD before the apply, per target the index blobs its commit accepts (the plan-time
    entry and our own blob) and per delete target the journaled path it is moved aside to.

    Raises:
        ConcurrentChangeError: A target changed since the plan.
        ApplyError: Git, a target read or the manifest write failed.
    """
    top, targets = write_set.top, sorted(write_set.writes)
    try:
        planned = index_blobs(top, targets)
        _check_plan(write_set, targets)
        head_before = head_sha(top)
    except GitCommitError as exc:
        raise ApplyError(f"cannot check the targets: {exc}") from exc
    except OSError as exc:
        raise ApplyError(f"cannot read the targets: {exc}") from exc
    expected = {
        target: frozenset(
            {
                planned.get(Path(unicodedata.normalize("NFC", str(target.resolve())))),
                None if data is None else _blob_id(data),
            }
        )
        for target, data in write_set.writes.items()
    }
    recovery = {
        target: target.with_name(f".{target.name}.{uuid.uuid4().hex}.recover")
        for target in targets
        if write_set.writes[target] is None
    }
    try:
        _write_manifest(manifest, write_set, write_set.paths, {**header, "head_before": head_before}, recovery)
    except OSError as exc:
        raise ApplyError(f"cannot write the manifest {manifest}: {exc}") from exc
    return head_before, expected, recovery


def _landed(top: Path, head_before: str, tx_id: str, manifest: Path, targets: list[Path]) -> str | None:
    try:
        return landed_commit(top, head_before, f"Tx-Id: {tx_id}", targets)
    except GitCommitError as exc:
        raise RecoveryRequiredError(f"cannot tell whether the commit landed, kept {manifest}: {exc}") from exc


def _unwind(write_set: WriteSet, manifest: Path, recovery: dict[Path, Path]) -> list[str]:
    """Unstage and roll back an apply whose commit did not land; drop the manifest only when both succeed."""
    try:
        blobs = {target: None if data is None else _blob_id(data) for target, data in write_set.writes.items()}
        _unstage_ours(write_set.top, blobs)
        moved = {target: path for target, path in recovery.items() if path.exists()}
        rest = {target: data for target, data in write_set.writes.items() if target not in moved}
        lines = rollback(rest, write_set.originals)
        for target, path in moved.items():
            line = _restore_moved(target, write_set.originals[target], path)
            if line is not None:
                lines.append(line)
                if _read(target) not in (None, write_set.originals[target]):
                    lines.append(LEFT_IN_PLACE.format(target))  # another writer's file stays at the target
    except (GitCommitError, OSError) as exc:
        raise RecoveryRequiredError(f"could not undo the apply, kept {manifest} for the next run: {exc}") from exc
    manifest.unlink()
    return lines


def _complete(
    moved: dict[Path, bytes | None], paths: TiromexPaths, record: RecordUpdate | None, manifest: Path, sha: str
) -> None:
    """Settle the ``moved`` files (path to original) of the landed commit ``sha``, then store its record.

    Raises:
        ConcurrentChangeError: Another writer changed a moved-aside file; it is kept and named.
        RecordPendingError: The record was not stored; the manifest is kept.
    """
    kept = _settle_moved(moved)
    _finish(paths, record, manifest, sha)
    if kept:
        raise ConcurrentChangeError(f"commit {sha} landed; " + "; ".join(KEPT_CHANGED.format(path) for path in kept))


def _delete_checked(target: Path, original: bytes | None, recovery: Path) -> None:
    """Delete ``target`` by moving it to its journaled ``recovery`` path, kept there until the transaction ends.

    Raises:
        ConcurrentChangeError: The moved bytes differ from ``original``; they go back to ``target``,
            or stay at ``recovery`` when a writer created ``target`` again.
    """
    try:
        os.replace(target, recovery)
    except FileNotFoundError:
        if original is None:
            return
        raise ConcurrentChangeError(f"target changed before the delete: {target}") from None
    if _read(recovery) == original:
        return
    try:
        os.link(recovery, target)
    except FileExistsError:
        raise ConcurrentChangeError(f"target changed before the delete, bytes kept at {recovery}") from None
    recovery.unlink()
    raise ConcurrentChangeError(f"target changed before the delete: {target}")


def _write_or_delete_targets(targets: list[Path], write_set: WriteSet, recovery: dict[Path, Path]) -> None:
    """Write each target's planned bytes, or move it to its ``recovery`` path when the plan holds ``None``."""
    for target in targets:
        data = write_set.writes[target]
        if data is None:
            if _read(target) != write_set.originals[target]:
                raise ConcurrentChangeError(f"target changed before the delete: {target}")
            _delete_checked(target, write_set.originals[target], recovery[target])
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_bytes(target, data)


def apply_and_commit(
    write_set: WriteSet,
    *,
    subject: str,
    tx_id: str,
    identity: GitIdentity,
    manifest: Path,
    paths: TiromexPaths,
    record: RecordUpdate | None,
) -> str:
    """Write, recheck, commit exactly the write set, then store the record; return the commit sha.

    Raises:
        ConcurrentChangeError: A target or its index entry changed between plan and apply or commit;
            our writes are undone and another writer's index entry is kept.
        ApplyError: Git, the manifest write, a target write or the commit failed; our writes are undone.
        RecoveryRequiredError: Undoing failed, or a commit with the transaction id holds only part
            of the transaction; the manifest is kept.
        RecordPendingError: The commit landed but the record was not stored; the manifest is kept.
    """
    top, targets = write_set.top, sorted(write_set.writes)
    stored_record = None if record is None else asdict(record)
    header: dict[str, object] = {"tx_id": tx_id, "subject": subject, "record": stored_record}
    head_before, expected, recovery = _begin(write_set, manifest, header)
    moved = {path: write_set.originals[target] for target, path in recovery.items()}
    must_land = [target for target in targets if write_set.writes[target] != write_set.originals[target]]
    try:
        _write_or_delete_targets(targets, write_set, recovery)
        changed = [str(target) for target in targets if _read(target) != write_set.writes[target]]
        if changed:
            raise ConcurrentChangeError(f"targets changed before the commit: {', '.join(changed)}")
        sha = commit_paths(top, targets, f"{subject}\n\nTx-Id: {tx_id}", identity, expected=expected)
    except BaseException as exc:
        landed = _landed(top, head_before, tx_id, manifest, must_land)
        if landed is not None:
            _complete(moved, paths, record, manifest, landed)
            if isinstance(exc, GitCommitError):
                return landed
            raise
        lines = _unwind(write_set, manifest, recovery)
        if isinstance(exc, (GitCommitError, ConcurrentChangeError, OSError)):
            concurrent = isinstance(exc, (ConcurrentChangeError, IndexChangedError))
            error = ConcurrentChangeError if concurrent else ApplyError
            raise error("; ".join([str(exc), *lines])) from exc
        raise
    _complete(moved, paths, record, manifest, sha)
    return sha


@dataclass(frozen=True, slots=True)
class _Journal:
    """A validated manifest: per target its original bytes, written sha256 and written blob id (None for a delete).

    ``recovery`` maps each delete target to the path it is moved aside to (absent in older manifests).
    """

    subject: str
    tx_id: str
    head_before: str
    record: RecordUpdate | None
    targets: dict[Path, tuple[bytes | None, str | None, str | None]]
    recovery: dict[Path, Path]


def _own_recovery(paths: TiromexPaths, target: Path, recovery: Path) -> Path:
    """Return ``recovery`` when it is a `.recover` file beside ``target``; a damaged manifest cannot name a note."""
    confine_write(paths, recovery)
    if recovery.parent != target.parent or recovery.suffix != ".recover":
        raise ApplyError(f"recovery path is not a .recover file beside its target: {recovery}")
    return recovery


def _load_manifest(paths: TiromexPaths, manifest: Path) -> _Journal:
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        targets = {
            confine_write(paths, paths.vault_root / entry["path"]): (
                None if entry["original"] is None else base64.b64decode(entry["original"], validate=True),
                None if entry["sha256"] is None else str(entry["sha256"]),
                None if entry["blob"] is None else str(entry["blob"]),
            )
            for entry in data["paths"]
        }
        recovery = {
            target: _own_recovery(paths, target, paths.vault_root / entry["recovery"])
            for entry in data["paths"]
            if entry.get("recovery") is not None
            for target in [confine_write(paths, paths.vault_root / entry["path"])]
        }
        record = None if data["record"] is None else RecordUpdate(**data["record"])
        head_before = str(data["head_before"])
        return _Journal(str(data["subject"]), str(data["tx_id"]), head_before, record, targets, recovery)
    except (ApplyError, OSError, ValueError, KeyError, TypeError) as exc:
        raise ApplyError(f"refusing interrupted-apply manifest {manifest}, kept for inspection: {exc}") from exc


def _undo_journal(top: Path, journal: _Journal) -> list[str]:
    """Unstage each target whose index entry holds our blob; restore each that still holds our bytes.

    A deleted target is ours while its file is absent; one whose moved-aside file exists goes back from it.
    """
    current = {target: _read(target) for target in journal.targets}
    ours = {
        target
        for target, (_, sha256, _) in journal.targets.items()
        if (None if (data := current[target]) is None else hashlib.sha256(data).hexdigest()) == sha256
    }
    _unstage_ours(top, {target: blob for target, (_, _, blob) in journal.targets.items()})
    lines: list[str] = []
    for target, (original, _, _) in journal.targets.items():
        recovery = journal.recovery.get(target)
        if recovery is not None and recovery.exists():
            kept = _restore_moved(target, original, recovery)
            lines.append(f"restored {target}" if kept is None else kept)
            continue
        line = _undo(target, target in ours, current[target], original)
        if target in ours:
            lines.append(f"restored {target}")
        elif line is not None:
            lines.append(line)
    return lines


def recover_interrupted(paths: TiromexPaths, top: Path) -> list[str]:
    """Finish or undo every apply a crash or signal left behind; return the journal lines.

    Raises:
        ApplyError: A manifest is unreadable or names a path ``confine_write`` refuses; it is kept.
        RecordPendingError: A landed commit's record could not be stored; its manifest is kept.
        RecoveryRequiredError: Git or the restore failed, or a commit with the transaction id holds
            only part of the transaction; the manifest is kept.
    """
    folder = manifest_dir(paths)
    if not folder.is_dir():
        return []
    lines: list[str] = []
    for manifest in sorted(folder.glob("*.json")):
        journal = _load_manifest(paths, manifest)
        lines.append(f"recovered interrupted apply: {journal.subject}")
        must_land = [
            target
            for target, (original, sha256, _) in journal.targets.items()
            if original is None or hashlib.sha256(original).hexdigest() != sha256
        ]
        kept: list[Path] = []
        try:
            landed = landed_commit(top, journal.head_before, f"Tx-Id: {journal.tx_id}", must_land)
            if landed is None:
                lines.extend(_undo_journal(top, journal))
            else:
                kept = _settle_moved({path: journal.targets[target][0] for target, path in journal.recovery.items()})
        except (GitCommitError, OSError) as exc:
            msg = f"recovery of {manifest} failed, manifest kept: {exc}"
            raise RecoveryRequiredError(msg) from exc
        if landed is not None:
            _finish(paths, journal.record, manifest, landed)
            lines.append(f"kept landed commit {landed}")
            lines.extend(KEPT_CHANGED.format(path) for path in kept)
            continue
        manifest.unlink()
    return lines


__all__ = [
    "ApplyError",
    "ConcurrentChangeError",
    "NoteSnapshot",
    "RecordPendingError",
    "RecordUpdate",
    "RecoveryRequiredError",
    "WriteSet",
    "apply_and_commit",
    "confine_write",
    "manifest_dir",
    "read_snapshots",
    "recover_interrupted",
    "rollback",
]
