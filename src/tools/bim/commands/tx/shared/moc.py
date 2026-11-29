"""Index (MOC) notes for ``bim tx ingest``: name resolution and members blocks (PRD 00153)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData

from .format import INDEX_TYPE, MEMBERS_CLOSE, MEMBERS_OPEN, format_links, parse_links
from .render import RenderedNote

if TYPE_CHECKING:
    import datetime as dt

    from .format import TxNote, WikiLink
    from .paths import TiromexPaths
    from .render import IdAllocator
    from .staging import NoteSnapshot

__all__ = ["INDEX_TITLE_PREFIX", "MocTarget", "MocWrite", "fill_member_blocks", "moc_key", "resolve_mocs"]

INDEX_TITLE_PREFIX = "§ "


@dataclass(slots=True)
class MocTarget:
    """The index note a MOC name maps to; ``created`` is set for a new index note."""

    key: str
    path: str
    title: str
    created: dt.datetime | None


@dataclass(slots=True)
class MocWrite:
    """The full new text of one index note; ``new_text`` is None when its members block is malformed."""

    path: str
    new_text: str | None
    created: bool


def _bare_name(name: str) -> str:
    return name.strip().removeprefix("§").strip()


def moc_key(name: str) -> str:
    """Strip a leading ``§`` and surrounding whitespace, then casefold."""
    return _bare_name(name).casefold()


def resolve_mocs(
    names: list[str], index_notes: list[TxNote], *, paths: TiromexPaths, allocator: IdAllocator
) -> dict[str, MocTarget]:
    """Map each distinct MOC name, by ``moc_key``, to the first matching index note by path, else a new one."""
    existing: dict[str, TxNote] = {}
    for note in sorted(index_notes, key=lambda note: note.path):
        existing.setdefault(moc_key(str(note.data.metadata.get("title", ""))), note)
    folder_rel = paths.folder.relative_to(paths.vault_root).as_posix()
    targets: dict[str, MocTarget] = {}
    for name in names:
        key = moc_key(name)
        if key in targets:
            continue
        found = existing.get(key)
        if found is not None:
            targets[key] = MocTarget(key, found.path, str(found.data.metadata["title"]), None)
            continue
        note_id, created = allocator.next()
        targets[key] = MocTarget(key, f"{folder_rel}/{note_id}.md", INDEX_TITLE_PREFIX + _bare_name(name), created)
    return targets


def _member_lines(links: list[WikiLink], linked: set[str]) -> str:
    """Return one ``- [[target|title]]`` line per link whose target is not linked yet."""
    seen = set(linked)
    lines: list[str] = []
    for link in links:
        if link.target not in seen:
            seen.add(link.target)
            lines.append(f"- {format_links([link])}\n")
    return "".join(lines)


def _new_index(target: MocTarget, links: list[WikiLink]) -> str:
    metadata: dict[str, object] = {
        "id": PurePosixPath(target.path).stem,
        "title": target.title,
        "date": target.created,
        "tags": [],
        "type": INDEX_TYPE,
        "publish": False,
        "processed": False,
    }
    body = f"{MEMBERS_OPEN}\n{_member_lines(links, set())}{MEMBERS_CLOSE}"
    return RenderedNote(target.path, ZettelData(metadata, {}, [(f"# {target.title}", body)])).text()


def _edit_index(text: str, body: str, links: list[WikiLink]) -> str | None:
    """Add the unlinked members to the block in ``body``, a slice of ``text``; None for a malformed block."""
    start = text.index("\n---\n", 4) + 5  # the end of the front matter block parse_note matched
    end = start + len(body)
    opens, closes = body.count(MEMBERS_OPEN), body.count(MEMBERS_CLOSE)
    if (opens, closes) == (0, 0):
        lead = "" if body.endswith("\n\n") else "\n" if body.endswith("\n") else "\n\n"
        trail = "\n" if end < len(text) else ""
        block = f"{lead}{MEMBERS_OPEN}\n{_member_lines(links, set())}{MEMBERS_CLOSE}\n{trail}"
        return text[:end] + block + text[end:]
    if opens != 1 or closes != 1 or body.index(MEMBERS_OPEN) > body.index(MEMBERS_CLOSE):
        return None
    span_start = start + body.index(MEMBERS_OPEN) + len(MEMBERS_OPEN)
    span_end = start + body.index(MEMBERS_CLOSE)
    span = text[span_start:span_end]
    added = _member_lines(links, {link.target for link in parse_links(span)})
    if added and not span.endswith("\n"):
        added = "\n" + added
    return text[:span_end] + added + text[span_end:]


def fill_member_blocks(
    targets: dict[str, MocTarget], members: dict[str, list[WikiLink]], snapshots: dict[str, NoteSnapshot]
) -> list[MocWrite]:
    """Return one write per target: a full new index note, or the snapshot bytes with members added."""
    writes: list[MocWrite] = []
    for key, target in targets.items():
        links = members.get(key, [])
        if target.created is not None:
            writes.append(MocWrite(target.path, _new_index(target, links), True))
            continue
        snapshot = snapshots[target.path]
        text = _edit_index(snapshot.raw.decode("utf-8"), snapshot.note.body, links)
        writes.append(MocWrite(target.path, text, False))
    return writes
