"""Render payload drafts and edits into tiromex notes, validated before they are staged."""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData

from .format import FORBIDDEN_TAGS, WikiLink, format_links, h1_titles, parse_note, scalar_text, serialize
from .paths import iter_note_files
from .validator import validate_note

if TYPE_CHECKING:
    from .format import TxNote
    from .paths import TiromexPaths
    from .payload import NoteDraft, NoteEdit, PayloadClaim

__all__ = [
    "IdAllocator",
    "RenderError",
    "RenderedNote",
    "link_for",
    "render_draft",
    "render_edit",
    "validate_final",
]

_TIMESTAMP = "%Y%m%d%H%M%S"


class RenderError(ValueError):
    """A draft or edit cannot become a valid tiromex note; fails the source."""


@dataclass(slots=True)
class RenderedNote:
    """A rendered note: vault-relative path and its data (mutable until staged)."""

    path: str
    data: ZettelData

    def text(self) -> str:
        """Return the note text as ``bim format`` writes it, keeping each aware datetime's own offset.

        The formatter writes top-level datetimes in local time; tiromex ids and dates are UTC
        (PRD 00161), so each aware datetime line is written again with its own offset.
        """
        text = serialize(self.data)
        for key, value in self.data.metadata.items():
            if isinstance(value, dt.datetime) and value.tzinfo is not None:
                line = f"{key}: {value.replace(microsecond=0).isoformat()}".replace("\\", "\\\\")
                text = re.sub(rf"^{re.escape(key)}: .*$", line, text, count=1, flags=re.MULTILINE)
        return text


class IdAllocator:
    """Allocate UTC 14-digit note ids for one run (PRD 00161: ids are UTC).

    An id moves on one second while it was issued this run or a file ``<id>.md``
    exists anywhere under the tiromex folder. The folder is read once, at init.
    """

    def __init__(self, paths: TiromexPaths, start: dt.datetime) -> None:
        self._next = start.astimezone(dt.UTC).replace(microsecond=0)
        self._taken = {file.stem for file in iter_note_files(paths)}

    def next(self) -> tuple[str, dt.datetime]:
        """Return ``(id, created)``; ``created`` is UTC and ``id`` is its 14 digits."""
        created = self._next
        while (note_id := created.strftime(_TIMESTAMP)) in self._taken:
            created += dt.timedelta(seconds=1)
        self._taken.add(note_id)
        self._next = created
        return note_id, created


def link_for(note_path: str, title: str) -> WikiLink:
    """Return the wikilink to a vault-relative note path, dropping one ``.md`` suffix."""
    return WikiLink(target=note_path.removesuffix(".md"), title=title)


def _split_tags(tags: list[str]) -> tuple[list[str], list[str]]:
    """Return ``(kept, dropped)``: forbidden and colon-prefixed tags are dropped."""
    kept = [tag for tag in tags if tag not in FORBIDDEN_TAGS and ":" not in tag]
    return kept, [tag for tag in tags if tag not in kept]


def _claims(claims: list[PayloadClaim]) -> list[dict[str, str]]:
    return [claim.model_dump() for claim in claims]


def _body_under_title(title: str, body: str) -> str:
    """Drop a leading body H1 that repeats the title: the note's H1 is written here, from the title.

    Any other H1 stays, so validation still refuses it (``h1-exactly-one``).
    """
    first, _, rest = body.lstrip("\n").partition("\n")
    return rest.lstrip("\n") if h1_titles(first) == [title.strip()] else body


def validate_final(text: str, path: str, *, max_body_lines: int) -> None:
    """Parse and validate the final text of a new or edited note.

    Raises:
        RenderError: When the text cannot be parsed or breaks any per-note rule;
            the message names each rule.
    """
    try:
        note = parse_note(text, path)
    except ValueError as exc:
        raise RenderError(f"{path}: parse-error: {exc}") from exc
    found = validate_note(note, max_body_lines=max_body_lines)
    if found:
        raise RenderError(f"{path}: " + "; ".join(f"{item.rule}: {item.message}" for item in found))


def render_draft(
    draft: NoteDraft,
    *,
    paths: TiromexPaths,
    allocator: IdAllocator,
    citation: str,
    parents: list[WikiLink],
    max_body_lines: int,
    warnings: list[str],
) -> RenderedNote:
    """Render a draft as a new concept note in the tiromex folder.

    Dropped tags are reported by appending ``"dropped tag <tag> on <path>"`` to ``warnings``.

    Raises:
        RenderError: When the rendered note breaks a per-note validator rule.
    """
    note_id, created = allocator.next()
    path = f"{paths.folder.relative_to(paths.vault_root).as_posix()}/{note_id}.md"
    tags, dropped = _split_tags(draft.tags)
    warnings.extend(f"dropped tag {tag} on {path}" for tag in dropped)
    metadata: dict[str, object] = {
        "id": note_id,
        "title": draft.title,
        "date": created,
        "tags": tags,
        "type": draft.type,
        "publish": False,
        "processed": False,
        "concept-type": draft.concept_type.value,
        "assent": "tentative",
        "lifecycle": "fleeting",
    }
    if draft.claims:
        metadata["claims"] = _claims(draft.claims)
    if draft.doubts:
        metadata["doubts"] = [
            doubt.model_dump(mode="json", exclude=None if doubt.target else {"target"}) for doubt in draft.doubts
        ]
    reference = {"parent": format_links(parents), "source": citation}
    sections = [(f"# {draft.title}", _body_under_title(draft.title, draft.body))]
    rendered = RenderedNote(path, ZettelData(metadata, reference, sections))
    validate_final(rendered.text(), path, max_body_lines=max_body_lines)
    return rendered


def render_edit(
    edit: NoteEdit, existing: TxNote, *, now: dt.datetime, max_body_lines: int, referenced_claims: frozenset[str]
) -> RenderedNote:
    """Rewrite an existing note's title, concept-type, claims, tags and body.

    Every other metadata key and every reference key is kept; ``updated`` is set to
    ``now``, ``processed`` to false, and ``reviewed`` is dropped. Forbidden and
    colon-prefixed tags are dropped.

    Raises:
        RenderError: When the edit drops one of the note's claim ids in
            ``referenced_claims``, or the result breaks a per-note validator rule.
    """
    old = existing.data.metadata.get("claims")
    old_claims = old if isinstance(old, list) else []
    old_ids = {scalar_text(claim["id"]) for claim in old_claims if isinstance(claim, dict) and "id" in claim}
    lost = sorted((old_ids & referenced_claims) - {claim.id for claim in edit.claims})
    if lost:
        raise RenderError(f"{existing.path}: edit drops claim ids named by a doubt target: {', '.join(lost)}")
    metadata = {key: value for key, value in existing.data.metadata.items() if key not in ("reviewed", "claims")}
    metadata |= {
        "title": edit.title,
        "concept-type": edit.concept_type.value,
        "tags": _split_tags(edit.tags)[0],
        "processed": False,
        "updated": now,
    }
    if edit.claims:
        metadata["claims"] = _claims(edit.claims)
    sections = [(f"# {edit.title}", _body_under_title(edit.title, edit.body))]
    data = ZettelData(metadata, dict(existing.data.reference), sections)
    rendered = RenderedNote(existing.path, data)
    validate_final(rendered.text(), existing.path, max_body_lines=max_body_lines)
    return rendered
