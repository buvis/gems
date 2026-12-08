"""Per-source planning for ``bim tx ingest``: prompt inputs, the target filter and the write plan.

Every function reads the note snapshots taken for one source; none writes a file.
"""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from typing import TYPE_CHECKING

from bim.commands.tx.shared.claims import collect_claims
from bim.commands.tx.shared.conflicts import TargetError, apply_links, handle_path, note_handle, resolve_target
from bim.commands.tx.shared.format import Assent, NoteKind, sources
from bim.commands.tx.shared.moc import fill_member_blocks, moc_key, resolve_mocs
from bim.commands.tx.shared.paths import iter_note_files, to_vault_rel
from bim.commands.tx.shared.payload import ConflictEntry
from bim.commands.tx.shared.render import RenderedNote, link_for, render_draft, render_edit, validate_final
from bim.commands.tx.shared.staging import ApplyError, confine_write
from bim.shared.git_commit import dirty_paths

if TYPE_CHECKING:
    from pathlib import Path

    from bim.commands.tx.shared.format import TxNote, WikiLink
    from bim.commands.tx.shared.moc import MocTarget
    from bim.commands.tx.shared.paths import TiromexPaths
    from bim.commands.tx.shared.payload import CorroborationEntry, IngestPayload
    from bim.commands.tx.shared.pipeline import IngestContext
    from bim.commands.tx.shared.render import IdAllocator
    from bim.commands.tx.shared.staging import NoteSnapshot

__all__ = ["SourcePlan", "SourceView", "blocked_targets", "move_writes", "plan_source", "prompt_inputs"]

SOURCE_LINE = "- source::"

Writes = dict[str, tuple[bytes, bytes | None]]  # vault-relative path -> (new bytes, planned-from bytes)


@dataclass(slots=True)
class SourceView:
    """What planning one source reads: the snapshots and the sets taken from them."""

    citation: str
    snapshots: dict[str, NoteSnapshot]
    provenance: set[str]
    blocked: dict[str, str]  # vault-relative path -> why no write may touch it


@dataclass(slots=True)
class SourcePlan:
    """The writes of one source and what its journal records."""

    writes: Writes
    hold_record: bool
    lines: list[str]
    created: list[str]
    edited: list[str]
    mocs: list[str]
    conflicts: list[str]
    corroborations: list[str]


def _concepts(snapshots: dict[str, NoteSnapshot]) -> dict[str, TxNote]:
    return {rel: snap.note for rel, snap in snapshots.items() if snap.note.kind is NoteKind.CONCEPT}


def _current(file: Path) -> bytes | None:
    try:
        return file.read_bytes()
    except OSError:
        return None


def _nfc(path: Path) -> str:
    return unicodedata.normalize("NFC", str(path))


def prompt_inputs(paths: TiromexPaths, snapshots: dict[str, NoteSnapshot], citation: str) -> tuple[set[str], str, str]:
    """Return ``(provenance, claim_set, own_notes)``; the prompt names notes by handle, never by path."""
    concepts = _concepts(snapshots)
    provenance = {rel for rel, note in concepts.items() if citation in sources(note.data)}
    others = [note for rel, note in concepts.items() if rel not in provenance]
    rows = [
        {"note": note_handle(paths, str(row["zettel"])), **{key: row[key] for key in row if key != "zettel"}}
        for row in collect_claims(others)
    ]
    own = [
        {
            "note": note_handle(paths, rel),
            "title": concepts[rel].data.metadata.get("title"),
            "concept-type": concepts[rel].data.metadata.get("concept-type"),
            "claims": concepts[rel].data.metadata.get("claims", []),
            "body": concepts[rel].body,
        }
        for rel in sorted(provenance)
    ]
    claim_set = json.dumps({"claims": rows}, ensure_ascii=False)
    return provenance, claim_set, json.dumps(own, ensure_ascii=False, default=str)


def blocked_targets(top: Path, paths: TiromexPaths, snapshots: dict[str, NoteSnapshot]) -> dict[str, str]:
    """Snapshot paths no write may touch: dirty in git, changed since the snapshot, or an unsafe index note."""
    dirty = {_nfc(path) for path in dirty_paths(top, [snap.file for snap in snapshots.values()])}
    blocked: dict[str, str] = {}
    for rel, snap in snapshots.items():
        if _nfc(snap.file.resolve()) in dirty:
            blocked[rel] = "modified, staged or untracked in git"
        elif _current(snap.file) != snap.raw:
            blocked[rel] = "changed by another writer"
        elif snap.note.kind is NoteKind.INDEX:
            try:
                confine_write(paths, snap.file)
            except ApplyError as exc:
                blocked[rel] = str(exc)
    return blocked


def _skip(view: SourceView, plan: SourcePlan, path: str) -> bool:
    """Journal and report a write to a blocked path."""
    why = view.blocked.get(path)
    if why is not None:
        plan.lines.append(f"skipped changed file: {path} ({why})")
    return why is not None


def _render_new(
    ctx: IngestContext, view: SourceView, payload: IngestPayload, allocator: IdAllocator, warnings: list[str]
) -> tuple[list[RenderedNote], dict[str, MocTarget], dict[str, list[WikiLink]]]:
    names = [name for draft in payload.notes for name in draft.mocs]
    index_notes = [snap.note for snap in view.snapshots.values() if snap.note.kind is NoteKind.INDEX]
    targets = resolve_mocs(names, index_notes, paths=ctx.paths, allocator=allocator)
    new: list[RenderedNote] = []
    members: dict[str, list[WikiLink]] = {}
    for draft in payload.notes:
        keys = list(dict.fromkeys(moc_key(name) for name in draft.mocs))
        note = render_draft(
            draft,
            paths=ctx.paths,
            allocator=allocator,
            citation=view.citation,
            parents=[link_for(targets[key].path, targets[key].title) for key in keys],
            max_body_lines=ctx.limits.max_body_lines,
            warnings=warnings,
        )
        new.append(note)
        for key in keys:
            members.setdefault(key, []).append(link_for(note.path, draft.title))
    return new, targets, members


def _referenced(paths: TiromexPaths, view: SourceView, payload: IngestPayload) -> set[tuple[str, str]]:
    """``(note path, claim id)`` pairs a doubt or conflict names, in the vault and in this payload."""
    pairs: set[tuple[str, str]] = set()
    for snap in view.snapshots.values():
        doubts = snap.note.data.metadata.get("doubts")
        for doubt in doubts if isinstance(doubts, list) else []:
            target = doubt.get("target") if isinstance(doubt, dict) else None
            if isinstance(target, dict) and target.get("claim") is not None:
                pairs.add((str(target.get("to")), str(target["claim"])))
    named = [(doubt.target.to, doubt.target.claim) for draft in payload.notes for doubt in draft.doubts if doubt.target]
    named += [(row.target.to, row.target.claim) for row in payload.conflicts]
    pairs |= {(handle_path(paths, to), claim) for to, claim in named if claim is not None}
    return pairs


def _add_edit(plan: SourcePlan, view: SourceView, path: str, text: str) -> None:
    plan.writes[path] = (text.encode("utf-8"), view.snapshots[path].raw)
    plan.edited.append(path)


def _plan_edits(
    ctx: IngestContext, view: SourceView, payload: IngestPayload, concepts: dict[str, TxNote], plan: SourcePlan
) -> None:
    """Render each edit of this source's own notes; a blocked one is dropped and holds the record."""
    referenced = _referenced(ctx.paths, view, payload)
    for item in payload.edits:
        to = handle_path(ctx.paths, item.target)
        if to not in view.provenance:
            raise TargetError(f"edit target {item.target!r} is not a note of this source")
        if _skip(view, plan, to):
            plan.hold_record = True
            plan.lines.append(f"record held, own-note edit skipped: {to}")
            continue
        existing = resolve_target(ctx.paths, item.target, concepts)
        claims = frozenset(claim for path, claim in referenced if path == to)
        rendered = render_edit(
            item, existing, now=ctx.now, max_body_lines=ctx.limits.max_body_lines, referenced_claims=claims
        )
        _add_edit(plan, view, to, rendered.text())


def _plan_mocs(
    ctx: IngestContext,
    view: SourceView,
    targets: dict[str, MocTarget],
    members: dict[str, list[WikiLink]],
    plan: SourcePlan,
) -> None:
    titles = {target.path: target.title for target in targets.values()}
    for write in fill_member_blocks(targets, members, view.snapshots):
        if not write.created and _skip(view, plan, write.path):
            continue
        if write.new_text is None:
            plan.lines.append(f"skipped malformed members block: {write.path}")
            continue
        validate_final(write.new_text, write.path, max_body_lines=ctx.limits.max_body_lines)
        data = write.new_text.encode("utf-8")
        original = None if write.created else view.snapshots[write.path].raw
        if data != original:
            plan.writes[write.path] = (data, original)
            plan.mocs.append(titles[write.path])


def _link_lines(
    ctx: IngestContext, view: SourceView, payload: IngestPayload, new: list[RenderedNote], plan: SourcePlan
) -> None:
    """Journal the conflicts and corroborations that landed on the new notes."""
    concepts = _concepts(view.snapshots)
    rows: list[ConflictEntry | CorroborationEntry] = [*payload.conflicts, *payload.corroborations]
    for row in rows:
        to = handle_path(ctx.paths, row.target.to)
        if to in view.provenance:
            continue
        line = f"{new[row.new_note].path} -> {to}"
        if not isinstance(row, ConflictEntry):
            plan.corroborations.append(line)
        elif concepts[to].data.metadata.get("assent") != Assent.REJECTED.value:
            plan.conflicts.append(f"{row.shape.value}: {line}")


def plan_source(
    ctx: IngestContext, view: SourceView, payload: IngestPayload, allocator: IdAllocator, warnings: list[str]
) -> SourcePlan:
    """Plan one source's writes; no write touches a blocked path.

    Raises:
        RenderError: A note or an index note would be invalid.
        TargetError: A backend-named target or claim id is bad.
    """
    plan = SourcePlan(
        writes={}, hold_record=False, lines=[], created=[], edited=[], mocs=[], conflicts=[], corroborations=[]
    )
    new, targets, members = _render_new(ctx, view, payload, allocator, warnings)
    concepts = _concepts(view.snapshots)
    links = apply_links(payload, new, paths=ctx.paths, concepts=concepts, provenance=view.provenance, now=ctx.now)
    plan.lines.extend(links.lines)
    _link_lines(ctx, view, payload, new, plan)
    for note in new:
        text = note.text()
        validate_final(text, note.path, max_body_lines=ctx.limits.max_body_lines)
        plan.writes[note.path] = (text.encode("utf-8"), None)
        plan.created.append(note.path)
    for path, data in links.edits.items():
        if not _skip(view, plan, path):
            text = RenderedNote(path, data).text()
            validate_final(text, path, max_body_lines=ctx.limits.max_body_lines)
            _add_edit(plan, view, path, text)
    _plan_edits(ctx, view, payload, concepts, plan)
    _plan_mocs(ctx, view, targets, members, plan)
    return plan


def _with_source(raw: bytes, value: str) -> bytes:
    """Return ``raw`` with the value of its last ``- source::`` line replaced, nothing else changed."""
    lines = raw.decode("utf-8").split("\n")
    index = max(number for number, line in enumerate(lines) if line.startswith(SOURCE_LINE))
    lines[index] = f"{SOURCE_LINE} {value}"
    return "\n".join(lines).encode("utf-8")


def move_writes(
    top: Path, paths: TiromexPaths, snapshots: dict[str, NoteSnapshot], old: str, new: str
) -> tuple[Writes, str | None]:
    """Rewrite ``old`` to ``new`` in every citing note; return ``({}, why)`` when the move must not run."""
    for file in iter_note_files(paths):
        rel = to_vault_rel(paths, file)
        if rel in snapshots:
            continue
        current = _current(file)
        if current is None:
            return {}, f"{rel}: unreadable note may cite it"
        if old.encode("utf-8") in current:
            return {}, f"{rel}: unparseable note cites it"
    for rel, snap in snapshots.items():
        lines = [line for line in snap.raw.decode("utf-8").split("\n") if line.startswith(SOURCE_LINE)]
        if len(lines) > 1 and any(old in line for line in lines):
            return {}, f"{rel}: cites it on one of several {SOURCE_LINE} lines"
    citing = {rel: snap for rel, snap in snapshots.items() if old in sources(snap.note.data)}
    blocked = blocked_targets(top, paths, citing)
    if blocked:
        rel, why = min(blocked.items())
        return {}, f"{rel}: {why}"
    writes: Writes = {}
    for rel, snap in citing.items():
        value = ", ".join(new if item == old else item for item in sources(snap.note.data))
        writes[rel] = (_with_source(snap.raw, value), snap.raw)
    return writes, None
