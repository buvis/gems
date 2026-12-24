"""The derived read-only graph over the tiromex notes, built once per maintenance sweep."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .format import NoteKind, link_file, relations, sources
from .staging import read_snapshots

if TYPE_CHECKING:
    from .paths import TiromexPaths
    from .staging import NoteSnapshot


@dataclass(frozen=True, slots=True)
class InboundLink:
    """One relation link that points at a note."""

    source: str  # vault-relative path of the linking note
    rel: str  # a Relation value, or "parent"


@dataclass(slots=True)
class TxGraph:
    """Concepts, indexes and every parsed note of the tiromex folder, keyed by vault-relative path."""

    concepts: dict[str, NoteSnapshot]
    indexes: dict[str, NoteSnapshot]
    all_notes: dict[str, NoteSnapshot]
    unparsed: list[str]
    dirty: frozenset[str] = frozenset()  # vault-relative paths with uncommitted changes; never evidence
    prior_doubts: dict[str, list[object]] = field(default_factory=dict)  # doubts of dirty notes in HEAD, index
    doubts_unknown: bool = False  # git could not tell the prior doubts; every concept counts as disagreed

    @classmethod
    def build(cls, paths: TiromexPaths) -> TxGraph:
        """Read every note once and classify it by kind."""
        snapshots, warnings = read_snapshots(paths)
        return cls(
            concepts={p: s for p, s in snapshots.items() if s.note.kind is NoteKind.CONCEPT},
            indexes={p: s for p, s in snapshots.items() if s.note.kind is NoteKind.INDEX},
            all_notes=snapshots,
            unparsed=warnings,
        )

    def inbound(self, path: str) -> list[InboundLink]:
        """Return the relation links of any clean note whose target resolves to ``path``."""
        return [
            InboundLink(source=source, rel=rel)
            for source, snapshot in self.all_notes.items()
            if source not in self.dirty
            for rel, link in relations(snapshot.note.data)
            if link_file(link.target) == path
        ]

    def outbound_count(self, path: str) -> int:
        """Return the number of relation links of the concept."""
        return len(relations(self.concepts[path].note.data))

    def own_sources(self, path: str) -> set[str]:
        """Return the concept's ``source`` values."""
        return set(sources(self.concepts[path].note.data))

    def supporters(self, path: str) -> list[str]:
        """Return the clean concepts with a ``supports`` link to ``path``."""
        return [
            source
            for source, snapshot in self.concepts.items()
            if source not in self.dirty
            and any(rel == "supports" and link_file(link.target) == path for rel, link in relations(snapshot.note.data))
        ]

    def corroborating_sources(self, path: str, *, include_own: bool) -> set[str]:
        """Return the supporters' sources, with or without the concept's own sources."""
        own = self.own_sources(path)
        supporting = {value for supporter in self.supporters(path) for value in self.own_sources(supporter)}
        return own | supporting if include_own else supporting - own

    def open_disagreements(self, path: str) -> bool:
        """Return whether the concept holds a disagreement doubt or any concept's disagreement doubt targets it."""
        if self.doubts_unknown:
            return True
        held = [(source, snapshot.note.data.metadata.get("doubts") or []) for source, snapshot in self.concepts.items()]
        held += list(self.prior_doubts.items())
        for source, doubts in held:
            for doubt in doubts:
                if not isinstance(doubt, dict) or doubt.get("mode") != "disagreement":
                    continue
                target = doubt.get("target")
                if source == path or (isinstance(target, dict) and target.get("to") == path):
                    return True
        return False
