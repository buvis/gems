"""The prune sweep of ``bim tx`` maintenance: candidates, outside references and the grouped prune commit.

``find_candidates`` is a pure predicate over the ``TxGraph``. ``external_inbound`` and
``ReferenceIndex`` scan the git work-tree for links to a candidate from outside the graph.
``prune`` rechecks every premise, then deletes the note and rewrites its referrers in one commit.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import subprocess
import uuid
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData

from bim.shared.git_commit import GitCommitError, _has_head, dirty_paths

from .format import MEMBERS_CLOSE, MEMBERS_OPEN, NoteKind, as_datetime, link_file, parents, parse_links, parse_note
from .graph import TxGraph
from .moc_sync import MocDrift, reconciled_text
from .render import RenderedNote
from .staging import ConcurrentChangeError, WriteSet, apply_and_commit, manifest_dir

if TYPE_CHECKING:
    from bim.shared.git_commit import GitIdentity

    from .paths import TiromexPaths
    from .staging import NoteSnapshot

__all__ = [
    "PruneCandidate",
    "PruneOutcome",
    "ReferenceIndex",
    "build_reference_index",
    "external_inbound",
    "find_candidates",
    "prune",
    "strip_target",
]

_LINK = re.compile(r"\[\[([^\[\]|\n]+)(?:\|[^\[\]\n]*)?\]\]")
_GIT_UNREADABLE = ".git (unreadable)"
_BARE_ID = re.compile(r"(?<!\[\[)(?<!\d)\d{14}(?!\d)(?!\]\])")


@dataclass(frozen=True, slots=True)
class PruneCandidate:
    """A concept note the sweep proposes to delete, with the reason it qualifies."""

    path: str
    reason: str


@dataclass(frozen=True, slots=True)
class PruneOutcome:
    """The result of one prune: the commit sha when pruned, else the reason it was skipped."""

    path: str
    sha: str | None
    skipped: str | None


def _idle_anchor(graph: TxGraph, path: str) -> dt.datetime | None:
    """Return the idle anchor of a fleeting, unlinked, uncorroborated concept; ``None`` for any other note."""
    meta = graph.concepts[path].note.data.metadata
    if meta.get("lifecycle") != "fleeting" or meta.get("assent") == "rejected" or meta.get("delivered-as"):
        return None
    if graph.outbound_count(path) > 0 or graph.inbound(path):
        return None
    if graph.corroborating_sources(path, include_own=False):
        return None
    return as_datetime(meta.get("updated")) or as_datetime(meta.get("date"))


def find_candidates(graph: TxGraph, *, window_days: int, now: dt.datetime) -> list[PruneCandidate]:
    """Return the fleeting, unlinked, uncorroborated concepts idle beyond the window, sorted by path."""
    window = dt.timedelta(days=window_days)
    found: list[PruneCandidate] = []
    for path in sorted(graph.concepts):
        anchor = _idle_anchor(graph, path)
        if anchor is None or now - anchor <= window:
            continue
        days = (now - anchor).days
        reason = f"fleeting, unlinked, uncorroborated, idle {days}d (window {window_days}d)"
        found.append(PruneCandidate(path=path, reason=reason))
    return found


def _target_keys(paths: TiromexPaths, target: str) -> set[str]:
    """Return the link targets that name ``target``: its note id, vault-relative and zettelkasten-relative form."""
    file = paths.vault_root / target
    return {
        file.stem,
        target.removesuffix(".md"),
        file.relative_to(paths.zettelkasten).as_posix().removesuffix(".md"),
    }


def _link_keys(text: str) -> set[str]:
    """Return every normalized wikilink target of the text."""
    return {match.split("#", 1)[0].removesuffix(".md") for match in _LINK.findall(text)}


def _relation_keys(text: str, metadata: dict[str, Any]) -> set[str]:
    """Return the relations of a graph note: its wikilink targets and doubt targets; a bare id is no relation."""
    keys = _link_keys(text)
    for doubt in metadata.get("doubts") or []:
        target = doubt.get("target") if isinstance(doubt, dict) else None
        to = target.get("to") if isinstance(target, dict) else None
        if isinstance(to, str):
            keys.add(to.removesuffix(".md"))
    return keys


def _reference_keys(text: str, rel: str) -> set[str]:
    """Return every normalized wikilink target of the text, plus its bare note ids unless it is a run note."""
    keys = _link_keys(text)
    try:
        kind = parse_note(text, rel).kind
    except ValueError:
        kind = None
    if kind is not NoteKind.RUN:
        keys |= set(_BARE_ID.findall(text))
    return keys


@dataclass(frozen=True, slots=True)
class ReferenceIndex:
    """One scan of the work-tree: per link key the files that hold it, plus the unreadable files."""

    paths: TiromexPaths
    referrers: dict[str, frozenset[str]]
    unreadable: frozenset[str]

    def external_inbound(self, target: str) -> list[str]:
        """Return the sorted files that reference ``target``; unreadable files always count."""
        found = set(self.unreadable)
        for key in _target_keys(self.paths, target):
            found |= self.referrers.get(key, frozenset())
        return sorted(found)


def _git(top: Path, *args: str) -> bytes | None:
    """Return the stdout of a git command run in ``top``, or ``None`` when it fails."""
    try:
        done = subprocess.run(["git", "-C", str(top), *args], capture_output=True, check=False)
    except OSError:
        return None
    return done.stdout if done.returncode == 0 else None


def _committed_texts(top: Path) -> list[tuple[str, str]]:
    """Return the ``(path, text)`` of every ``*.md`` blob in HEAD and in the index.

    A git read that fails, or a HEAD that is neither unborn nor a commit, adds a ``_GIT_UNREADABLE`` entry,
    so the caller fails closed. An unborn HEAD scans the index only.
    """
    found: list[tuple[str, str]] = []
    specs: list[tuple[str, tuple[str, ...]]] = [(":", ("ls-files", "-z"))]
    try:
        if _has_head(top):
            specs.insert(0, ("HEAD:", ("ls-tree", "-r", "-z", "--name-only", "HEAD")))
    except GitCommitError:
        found.append((_GIT_UNREADABLE, ""))
    for spec, listing in specs:
        names = _git(top, *listing)
        if names is None:
            found.append((_GIT_UNREADABLE, ""))
            continue
        for rel in names.decode(errors="surrogateescape").split("\0"):
            if not rel.endswith(".md"):
                continue
            blob = _git(top, "show", f"{spec}{rel}")
            if blob is None:
                found.append((_GIT_UNREADABLE, ""))
            else:
                found.append((rel, blob.decode(errors="replace")))
    return found


def build_reference_index(top: Path, paths: TiromexPaths, *, committed: bool = False) -> ReferenceIndex:
    """Scan every ``*.md`` file under ``top`` except ``.git`` and the folder's concept and index notes.

    With ``committed``, also scan the notes in HEAD and in the git index, so the index agrees with ``prune``.
    """
    top = top.resolve()
    skipped = {
        snapshot.file
        for snapshot in TxGraph.build(paths).all_notes.values()
        if snapshot.note.kind in (NoteKind.CONCEPT, NoteKind.INDEX)
    }
    referrers: dict[str, set[str]] = defaultdict(set)
    unreadable: set[str] = set()

    def _on_walk_error(exc: OSError) -> None:
        culprit = exc.filename or str(top)
        unreadable.add(culprit)

    scanned: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(top, onerror=_on_walk_error):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        scanned.extend(Path(dirpath, name) for name in filenames if name.endswith(".md"))

    for file in sorted(scanned):
        rel = file.relative_to(top).as_posix()
        try:
            target = file.resolve(strict=True)
            if not target.is_relative_to(top) or ".git" in target.relative_to(top).parts:
                unreadable.add(rel)
                continue
            if file in skipped or not target.is_file():
                continue
            text = target.read_text(encoding="utf-8")
        except (OSError, RuntimeError, UnicodeDecodeError):
            unreadable.add(rel)
            continue
        for key in _reference_keys(text, rel):
            referrers[key].add(rel)
    if committed:
        _add_committed_references(top, paths, referrers, unreadable)
    frozen = {key: frozenset(files) for key, files in referrers.items()}
    return ReferenceIndex(paths=paths, referrers=frozen, unreadable=frozenset(unreadable))


def _unchanged(top: Path, file: Path) -> bool:
    """Whether the working copy of ``file`` is present and has no uncommitted change; a failed git read is a change."""
    try:
        return file.exists() and not dirty_paths(top, [file])
    except GitCommitError:
        return False


def _committed_references(top: Path, paths: TiromexPaths) -> list[tuple[str, set[str]]]:
    """Return ``(path, link keys)`` of every ``*.md`` blob in HEAD and in the index; unreadable git yields its marker.

    A concept or index blob inside the tiromex folder whose working copy is unchanged is skipped: the graph
    already holds its relations. A dirty or deleted one counts with its committed relations. Every other
    blob, outside graph notes included, counts with its references.
    """
    folder = paths.folder.resolve()
    found: list[tuple[str, set[str]]] = []
    for rel, text in _committed_texts(top):
        if rel == _GIT_UNREADABLE:
            found.append((rel, set()))
            continue
        try:
            note = parse_note(text, rel)
        except ValueError:
            note = None
        file = top / rel
        if note is None or note.kind not in (NoteKind.CONCEPT, NoteKind.INDEX) or not file.is_relative_to(folder):
            found.append((rel, _reference_keys(text, rel)))
        elif not _unchanged(top, file):
            found.append((rel, _relation_keys(text, note.data.metadata)))
    return found


def _add_committed_references(
    top: Path, paths: TiromexPaths, referrers: dict[str, set[str]], unreadable: set[str]
) -> None:
    """Add the references of the counted notes in HEAD and the index to ``referrers``."""
    for rel, keys in _committed_references(top, paths):
        if rel == _GIT_UNREADABLE:
            unreadable.add(rel)
            continue
        for key in keys:
            referrers[key].add(rel)


def external_inbound(top: Path, paths: TiromexPaths, target: str) -> list[str]:
    """Rescan the work-tree and return the sorted files outside the graph that reference ``target``."""
    return build_reference_index(top, paths).external_inbound(target)


def _outside_references(top: Path, paths: TiromexPaths, target: str, graph: TxGraph) -> list[str]:
    """Return sorted files referencing ``target`` in the work-tree, HEAD or the index.

    A graph note is excluded only while its bytes match ``graph``, the graph the prune decision rests on.
    """
    top = top.resolve()
    keys = _target_keys(paths, target)
    found = {rel for rel, refs in _committed_references(top, paths) if rel == _GIT_UNREADABLE or keys & refs}
    found |= set(external_inbound(top, paths, target))
    found |= _changed_graph_referrers(top, paths, keys, graph)
    return sorted(found)


def _changed_graph_referrers(top: Path, paths: TiromexPaths, keys: set[str], graph: TxGraph) -> set[str]:
    """Return the folder's notes that changed or appeared since ``graph`` was built and hold one of ``keys``.

    The work-tree walk skips every graph note it builds itself, so this closes the gap between ``graph`` and that
    build. A note that cannot be read counts.
    """
    built = {snapshot.file: snapshot.raw for snapshot in graph.all_notes.values()}
    found: set[str] = set()
    for file in sorted(paths.folder.resolve().rglob("*.md")):
        rel = file.relative_to(top).as_posix()
        try:
            raw = file.read_bytes()
            if built.get(file) != raw and keys & _reference_keys(raw.decode("utf-8"), rel):
                found.add(rel)
        except (OSError, UnicodeDecodeError):
            found.add(rel)
    return found


def _targets(doubt: object, target: str) -> bool:
    return isinstance(doubt, dict) and isinstance(doubt.get("target"), dict) and doubt["target"].get("to") == target


def strip_target(note: NoteSnapshot, target: str) -> bytes | None:
    """Drop the ``target`` key of every doubt aimed at ``target``; ``None`` when the note does not round-trip."""
    data = note.note.data
    if RenderedNote(note.note.path, data).text().encode() != note.raw:
        return None
    doubts = [
        {key: value for key, value in doubt.items() if key != "target"} if _targets(doubt, target) else doubt
        for doubt in data.metadata.get("doubts") or []
    ]
    metadata = {**data.metadata, "doubts": doubts}
    stripped = ZettelData(metadata, dict(data.reference), list(data.sections))
    return RenderedNote(note.note.path, stripped).text().encode()


def _lists_target(text: str, target: str) -> bool:
    """Whether the members block links ``target``; without both markers, whether any link does (fail closed)."""
    _, opened, rest = text.partition(MEMBERS_OPEN)
    block, closed, _ = rest.partition(MEMBERS_CLOSE)
    well_formed = bool(opened and closed) and text.count(MEMBERS_OPEN) == 1 and text.count(MEMBERS_CLOSE) == 1
    region = block if well_formed else text
    return any(link_file(link.target) == target for link in parse_links(region))


def _referrers(graph: TxGraph, target: str) -> tuple[list[str], list[str]]:
    """Return the concepts whose doubts target ``target`` and the indexes whose members block lists it."""
    doubters = [
        path
        for path, snapshot in sorted(graph.concepts.items())
        if path != target and any(_targets(doubt, target) for doubt in snapshot.note.data.metadata.get("doubts") or [])
    ]
    indexes = [path for path, snapshot in sorted(graph.indexes.items()) if _lists_target(snapshot.raw.decode(), target)]
    return doubters, indexes


def _index_without(graph: TxGraph, moc_path: str, target: str) -> bytes | None:
    """Return the index text whose members block holds its desired members minus ``target``."""
    desired = tuple(
        sorted(
            path
            for path, snapshot in graph.concepts.items()
            if path != target and any(link_file(link.target) == moc_path for link in parents(snapshot.note.data))
        )
    )
    drift = MocDrift(moc_path=moc_path, desired=desired, added=(), removed=(target,))
    text = reconciled_text(graph.indexes[moc_path], drift, graph)
    return None if text is None else text.encode()


def _eligible(target: str, candidates: list[PruneCandidate]) -> str | None:
    """Return why the candidate no longer qualifies, or ``None`` when it still does."""
    if target not in {found.path for found in candidates}:
        return f"{target} is no longer a prune candidate"
    return None


def _recheck(
    top: Path, paths: TiromexPaths, target: str, graph: TxGraph, candidates: list[PruneCandidate]
) -> str | None:
    """Return why the candidate no longer qualifies, or ``None`` when it still does."""
    skip = _eligible(target, candidates)
    if skip is not None:
        return skip
    outside = _outside_references(top, paths, target, graph)
    return f"{target} is referenced by {', '.join(outside)}" if outside else None


def _plan(top: Path, paths: TiromexPaths, graph: TxGraph, target: str) -> WriteSet | str:
    """Return the grouped write set of the prune, or the reason it must be cancelled."""
    doubters, indexes = _referrers(graph, target)
    snapshots = {rel: graph.all_notes[rel] for rel in [target, *doubters, *indexes]}
    dirty = dirty_paths(top, [snapshot.file for snapshot in snapshots.values()])
    if dirty:
        return f"uncommitted changes in {', '.join(sorted(str(path) for path in dirty))}"
    write_set = WriteSet(top=top, paths=paths, writes={}, originals={})
    for rel in [*doubters, *indexes]:
        data = strip_target(snapshots[rel], target) if rel in doubters else _index_without(graph, rel, target)
        if data is None:
            return f"cannot rewrite {rel} without changing its other content"
        write_set.add(snapshots[rel].file, data, snapshots[rel].raw)
    write_set.add(snapshots[target].file, None, snapshots[target].raw)
    return write_set


def prune(
    top: Path,
    paths: TiromexPaths,
    candidate: PruneCandidate,
    *,
    window_days: int,
    now: dt.datetime,
    identity: GitIdentity,
) -> PruneOutcome:
    """Recheck the candidate, then delete it and rewrite its referrers in one commit; skip with a reason otherwise."""
    target = candidate.path
    graph = TxGraph.build(paths)
    skip = _recheck(top, paths, target, graph, find_candidates(graph, window_days=window_days, now=now))
    if skip is None:
        # The final outside scan runs after the final graph build, so a backlink written during any build is
        # seen, and it scans every graph note that changed since that build like an outside note.
        graph = TxGraph.build(paths)
        skip = _recheck(top, paths, target, graph, find_candidates(graph, window_days=window_days, now=now))
    planned = skip or _plan(top, paths, graph, target)
    if isinstance(planned, str):
        return PruneOutcome(path=target, sha=None, skipped=planned)
    tx_id = uuid.uuid4().hex
    try:
        sha = apply_and_commit(
            planned,
            subject=f"tx: prune {target}",
            tx_id=tx_id,
            identity=identity,
            manifest=manifest_dir(paths) / f"{tx_id}.json",
            paths=paths,
            record=None,
        )
    except ConcurrentChangeError as exc:
        return PruneOutcome(path=target, sha=None, skipped=str(exc))
    return PruneOutcome(path=target, sha=sha, skipped=None)
