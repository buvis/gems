"""The tx-run journal note: one per ingest run that handled a source (PRD 00153)."""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import TYPE_CHECKING

from .format import TX_RUN_TYPE

if TYPE_CHECKING:
    import datetime as dt

__all__ = ["RUNS_DIR", "MaintainJournal", "RunJournal"]

RUNS_DIR = "runs"


@dataclass(slots=True)
class RunJournal:
    """What one ingest run did; every list holds citations, note paths or index titles."""

    note_id: str
    created: dt.datetime
    path: str
    committed: list[str]
    failed: list[str]
    moved: list[str]
    deferred: list[str]
    ambiguous: list[str]
    skipped: list[str]
    notes_created: list[str]
    notes_edited: list[str]
    conflicts: list[str]
    corroborations: list[str]
    mocs: list[str]
    recovered: list[str]

    def has_work(self) -> bool:
        """True when committed, failed, moved, skipped or recovered is non-empty."""
        return any((self.committed, self.failed, self.moved, self.skipped, self.recovered))

    def text(self) -> str:
        """Return the tx-run note text: front matter, H1, ``run: ingest`` and one section per list."""
        title = f"Ingest run {self.created:%Y-%m-%d %H:%M}"
        lines = [
            "---",
            f"id: {self.note_id}",
            f"title: {title}",
            f"date: {self.created.isoformat()}",
            "tags: []",
            f"type: {TX_RUN_TYPE}",
            "publish: false",
            "processed: false",
            "---",
            "",
            f"# {title}",
            "",
            "run: ingest",
        ]
        for field in fields(self)[3:]:
            items = getattr(self, field.name)
            lines += ["", f"## {field.name.replace('_', ' ').capitalize()}", ""]
            lines += [f"- {item}" for item in items] or ["_none_"]
        return "\n".join(lines) + "\n"


@dataclass(slots=True)
class MaintainJournal:
    """What one maintain run did; every list holds note paths, findings or index titles."""

    note_id: str
    created: dt.datetime
    path: str
    lint: list[str]
    transitions: list[str]
    mocs: list[str]
    pruned: list[str]
    skipped: list[str]

    def text(self) -> str:
        """Return the tx-run note text: front matter, H1, ``run: maintain`` and one section per list."""
        title = f"Maintain run {self.created:%Y-%m-%d %H:%M}"
        lines = [
            "---",
            f"id: {self.note_id}",
            f"title: {title}",
            f"date: {self.created.isoformat()}",
            "tags: []",
            f"type: {TX_RUN_TYPE}",
            "publish: false",
            "processed: false",
            "---",
            "",
            f"# {title}",
            "",
            "run: maintain",
        ]
        for field in fields(self)[3:]:
            items = getattr(self, field.name)
            lines += ["", f"## {field.name.capitalize()}", ""]
            lines += [f"- {item}" for item in items] or ["_none_"]
        return "\n".join(lines) + "\n"
