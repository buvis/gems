"""Note handles, target checks, and the conflict and corroboration links of one payload (PRD 00153)."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

from .format import Assent, Relation, TxNote, WikiLink, format_links, parse_links, parse_note, scalar_text
from .paths import confine
from .payload import ConflictEntry, ConflictShape
from .render import link_for
from .staging import ApplyError, confine_write

if TYPE_CHECKING:
    import datetime as dt

    from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData

    from .paths import TiromexPaths
    from .payload import CorroborationEntry, IngestPayload
    from .render import RenderedNote

__all__ = [
    "LinkPlan",
    "TargetError",
    "apply_links",
    "handle_path",
    "note_handle",
    "require_claim",
    "resolve_target",
]

DEFAULT_RATIONALE = "aporia: both sides defensible"


class TargetError(ValueError):
    """A backend-named target is outside tiromex, a symlink, missing, or not a concept note."""


@dataclass(slots=True)
class LinkPlan:
    """The conflict-side edits of existing notes and the journal lines of one payload."""

    edits: dict[str, ZettelData]
    lines: list[str]


def _folder_rel(paths: TiromexPaths) -> str:
    return paths.folder.relative_to(paths.vault_root).as_posix()


def note_handle(paths: TiromexPaths, vault_rel: str) -> str:
    """Return the prompt-facing name of a note: its path under the tiromex folder, without ``.md``.

    Raises:
        ValueError: When ``vault_rel`` is not under the tiromex folder.
    """
    return PurePosixPath(vault_rel).relative_to(_folder_rel(paths)).as_posix().removesuffix(".md")


def handle_path(paths: TiromexPaths, handle: str) -> str:
    """Return the vault-relative path of a note handle; the inverse of ``note_handle``.

    Raises:
        TargetError: When the handle is empty, absolute, holds ``..`` or NUL, or ends in ``.md``.
    """
    rel = PurePosixPath(handle)
    if not handle or rel.is_absolute() or ".." in rel.parts or "\x00" in handle or handle.endswith(".md"):
        raise TargetError(f"unsafe note handle: {handle!r}")
    return f"{_folder_rel(paths)}/{handle}.md"


def resolve_target(paths: TiromexPaths, handle: str, concepts: dict[str, TxNote]) -> TxNote:
    """Return the concept note a handle names.

    Raises:
        TargetError: When the path leaves the tiromex folder, runs through a symlink, or is
            not one of ``concepts``.
    """
    to = handle_path(paths, handle)
    try:
        confine(paths, to)
        confine_write(paths, paths.vault_root / to)
    except (ValueError, ApplyError) as exc:
        raise TargetError(f"target {handle!r}: {exc}") from exc
    if to not in concepts:
        raise TargetError(f"target {handle!r} is not a concept note: {to}")
    return concepts[to]


def require_claim(note: TxNote, claim: str | None, *, what: str) -> None:
    """Pass ``None`` or a claim id the note carries.

    Raises:
        TargetError: When ``claim`` is not one of the note's claim ids.
    """
    if claim is None:
        return
    claims = note.data.metadata.get("claims")
    items = claims if isinstance(claims, list) else []
    ids = {scalar_text(item["id"]) for item in items if isinstance(item, dict) and "id" in item}
    if claim not in ids:
        raise TargetError(f"{what}: claim {claim!r} is not on {note.path}")


def _title(data: ZettelData) -> str:
    return scalar_text(data.metadata["title"])


def _add_link(data: ZettelData, relation: Relation, link: WikiLink) -> None:
    """Merge ``link`` into the relation's reference value unless its target is already linked."""
    links = parse_links(data.reference.get(relation.value))
    if link.target not in {known.target for known in links}:
        data.reference[relation.value] = format_links([*links, link])


def _doubt(claim: str | None, rationale: str, to: str, target_claim: str | None) -> dict[str, object]:
    return {"mode": "disagreement", "claim": claim, "rationale": rationale, "target": {"to": to, "claim": target_claim}}


def _resolve_draft_doubts(
    payload: IngestPayload, new: list[RenderedNote], *, paths: TiromexPaths, concepts: dict[str, TxNote]
) -> None:
    """Check each draft doubt target and store its vault-relative path on the rendered note."""
    for draft, rendered in zip(payload.notes, new, strict=True):
        stored = rendered.data.metadata.get("doubts", [])
        for doubt, entry in zip(draft.doubts, stored, strict=True):
            if doubt.target is None:
                continue
            target = resolve_target(paths, doubt.target.to, concepts)
            require_claim(target, doubt.target.claim, what="doubt target")
            entry["target"]["to"] = target.path


def _apply_conflict(row: ConflictEntry, note: RenderedNote, target: TxNote, plan: LinkPlan, now: dt.datetime) -> None:
    to = target.path
    target_link = link_for(to, _title(target.data))
    if row.shape is ConflictShape.REFINE:
        _add_link(note.data, Relation.NARROWER_THAN, target_link)
        return
    if to not in plan.edits:
        plan.edits[to] = copy.deepcopy(target.data)
    edited = plan.edits[to]
    if row.shape is ConflictShape.SUPERSEDE:
        _add_link(note.data, Relation.SUPERSEDES, target_link)
        edited.metadata["assent"] = Assent.REJECTED.value
        return
    rationale = row.rationale or DEFAULT_RATIONALE
    _add_link(note.data, Relation.CONTRADICTS, target_link)
    _add_link(edited, Relation.CONTRADICTS, link_for(note.path, _title(note.data)))
    new_doubt = _doubt(row.new_claim, rationale, to, row.target.claim)
    note.data.metadata["doubts"] = [*note.data.metadata.get("doubts", []), new_doubt]
    old_doubt = _doubt(row.target.claim, rationale, note.path, row.new_claim)
    edited.metadata["doubts"] = [*edited.metadata.get("doubts", []), old_doubt]
    edited.metadata.pop("reviewed", None)
    edited.metadata |= {"updated": now, "processed": False}


def apply_links(
    payload: IngestPayload,
    new: list[RenderedNote],
    *,
    paths: TiromexPaths,
    concepts: dict[str, TxNote],
    provenance: set[str],
    now: dt.datetime,
) -> LinkPlan:
    """Link the new notes to the existing notes the conflicts and corroborations name, in payload order.

    Links and doubts land on the rendered new notes in place; edits of existing notes land in
    the returned plan. A row whose target is in ``provenance``, or a conflict whose target is
    already rejected, is dropped with a journal line.

    Raises:
        TargetError: When a target or a claim id it names is bad; this fails the source.
    """
    _resolve_draft_doubts(payload, new, paths=paths, concepts=concepts)
    plan = LinkPlan(edits={}, lines=[])
    rows: list[ConflictEntry | CorroborationEntry] = [*payload.conflicts, *payload.corroborations]
    for row in rows:
        note = new[row.new_note]
        to = handle_path(paths, row.target.to)
        if to in provenance:
            plan.lines.append(f"same-source match ignored: {note.path} -> {to}")
            continue
        target = resolve_target(paths, row.target.to, concepts)
        if not isinstance(row, ConflictEntry):
            require_claim(target, row.target.claim, what="corroboration target")
            _add_link(note.data, Relation.SUPPORTS, link_for(to, _title(target.data)))
            continue
        require_claim(parse_note(note.text(), note.path), row.new_claim, what="new claim")
        require_claim(target, row.target.claim, what="conflict target")
        if target.data.metadata.get("assent") == Assent.REJECTED.value:
            tail = "target already rejected; dropped, corroborates the existing rejection"
            plan.lines.append(f"conflict {note.path} -> {to}: {tail}")
            continue
        _apply_conflict(row, note, target, plan, now)
    return plan
