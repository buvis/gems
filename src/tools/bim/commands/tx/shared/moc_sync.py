"""MOC sync: index notes' members blocks follow the concepts' ``parent`` links."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .format import MEMBERS_CLOSE, MEMBERS_OPEN, WikiLink, format_links, link_file, parents, parse_links

if TYPE_CHECKING:
    from .graph import TxGraph
    from .staging import NoteSnapshot


@dataclass(frozen=True, slots=True)
class MocDrift:
    """An index whose members block differs from the concepts that name it as parent."""

    moc_path: str
    desired: tuple[str, ...]  # sorted member note paths
    added: tuple[str, ...]
    removed: tuple[str, ...]


def _member_span(text: str) -> tuple[int, int] | None:
    """Return the bounds of the text between the markers, or ``None`` for a missing or malformed block."""
    if text.count(MEMBERS_OPEN) != 1 or text.count(MEMBERS_CLOSE) != 1:
        return None
    start = text.index(MEMBERS_OPEN) + len(MEMBERS_OPEN)
    end = text.index(MEMBERS_CLOSE)
    return (start, end) if start <= end else None


def plan_moc_sync(graph: TxGraph) -> list[MocDrift]:
    """Return one drift per index whose members block differs from its concepts, sorted by index path."""
    drifts: list[MocDrift] = []
    for moc_path in sorted(graph.indexes):
        text = graph.indexes[moc_path].raw.decode("utf-8")
        span = _member_span(text)
        if span is None:
            continue
        desired = {
            path
            for path, snapshot in graph.concepts.items()
            if any(link_file(link.target) == moc_path for link in parents(snapshot.note.data))
        }
        current = {link_file(link.target) for link in parse_links(text[span[0] : span[1]])}
        if desired != current:
            drifts.append(
                MocDrift(
                    moc_path=moc_path,
                    desired=tuple(sorted(desired)),
                    added=tuple(sorted(desired - current)),
                    removed=tuple(sorted(current - desired)),
                )
            )
    return drifts


def reconciled_text(snapshot: NoteSnapshot, drift: MocDrift, graph: TxGraph) -> str | None:
    """Return the note text with its members block holding ``drift.desired``; ``None`` for a bad block."""
    text = snapshot.raw.decode("utf-8")
    span = _member_span(text)
    if span is None:
        return None
    links = [
        WikiLink(
            path.removesuffix(".md"),
            str(graph.concepts[path].note.data.metadata.get("title") or path.removesuffix(".md").rsplit("/", 1)[-1]),
        )
        for path in drift.desired
    ]
    rows = "".join(f"- {format_links([link])}\n" for link in links)
    return text[: span[0]] + "\n" + rows + text[span[1] :]
