"""Maintenance rules of ``bim tx``: lifecycle and assent planners over the derived graph."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .format import TxNote
    from .graph import TxGraph

CORROBORATION_THRESHOLD = 2


@dataclass(frozen=True, slots=True)
class Transition:
    """One proposed front matter change of one note."""

    path: str
    field: str  # "lifecycle" or "assent"
    old: str
    new: str
    reason: str


def plan_lifecycle(note: TxNote, graph: TxGraph) -> Transition | None:
    """Propose the next lifecycle step of ``note``, or None when it stays."""
    current = note.data.metadata.get("lifecycle")
    path = note.path
    if current == "fleeting" and graph.own_sources(path) and (graph.outbound_count(path) or graph.inbound(path)):
        return Transition(path, "lifecycle", "fleeting", "literature", "has a source and a relation")
    if current == "literature" and len(graph.corroborating_sources(path, include_own=True)) >= CORROBORATION_THRESHOLD:
        reason = f"corroborated by {CORROBORATION_THRESHOLD} or more distinct sources"
        return Transition(path, "lifecycle", "literature", "evergreen", reason)
    return None


def plan_assent(note: TxNote, graph: TxGraph) -> Transition | None:
    """Propose accepting a tentative ``note``, or None when it stays."""
    path = note.path
    if note.data.metadata.get("assent") != "tentative" or graph.open_disagreements(path):
        return None
    if len(graph.corroborating_sources(path, include_own=False)) < CORROBORATION_THRESHOLD:
        return None
    reason = f"supported by {CORROBORATION_THRESHOLD} or more distinct non-own sources, no open disagreement"
    return Transition(path, "assent", "tentative", "accepted", reason)


def set_front_matter_field(raw: str, field: str, old: str, new: str) -> str | None:
    """Replace the one front matter line ``<field>: <old>`` with ``<field>: <new>``.

    Returns None unless the front matter is closed and holds exactly one ``<field>:`` line
    whose value is ``old``, bare or quoted. Every other byte stays as it was.
    """
    lines = raw.split("\n")
    if lines[0].removesuffix("\r") != "---":
        return None
    end = next((i for i in range(1, len(lines)) if lines[i].removesuffix("\r") == "---"), None)
    if end is None:
        return None
    rows = [i for i in range(1, end) if lines[i].startswith(f"{field}:")]
    if len(rows) != 1:
        return None
    row = rows[0]
    content = lines[row].removesuffix("\r")
    if content not in {f"{field}: {old}", f'{field}: "{old}"', f"{field}: '{old}'"}:
        return None
    lines[row] = f"{field}: {new}" + lines[row][len(content) :]
    return "\n".join(lines)
