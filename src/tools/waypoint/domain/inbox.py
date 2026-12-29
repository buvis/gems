"""Records of the inbox and their grouping by project."""

from __future__ import annotations

import hashlib
import os
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from pathlib import Path


@dataclass(frozen=True)
class ProjectRef:
    """The project that an inbox item belongs to."""

    id: str
    repository: str | None
    branch: str | None
    name: str | None

    def to_dict(self) -> dict[str, Any]:
        """Give the four fields in their order."""
        return asdict(self)


NO_PROJECT = ProjectRef(id="none", repository=None, branch=None, name=None)


@dataclass(frozen=True)
class InboxItem:
    """One entry of the inbox; ``details`` holds what the action of its kind needs."""

    id: str
    kind: str
    title: str
    created: int
    project: str
    details: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        """Give the fields in their order, with the details under the name of the kind."""
        return {
            "id": self.id,
            "kind": self.kind,
            "title": self.title,
            "created": self.created,
            "step": None,
            "project": self.project,
            self.kind: self.details,
        }


def project_id(path: Path) -> str:
    """Give the first 16 hex digits of the SHA-256 of the path."""
    return hashlib.sha256(os.fsencode(path)).hexdigest()[:16]


def group_inbox(
    items: Iterable[InboxItem], projects: Mapping[str, ProjectRef]
) -> list[tuple[ProjectRef, list[InboxItem]]]:
    """Group the items by project, oldest first, with the group without a project last.

    Args:
        items: The items in the order of the store, which items of equal times keep.
        projects: The record of each project id that an item names.

    Returns:
        Each project with its items; the project with the oldest item is first.
    """
    groups: dict[str, list[InboxItem]] = {}
    for item in sorted(items, key=lambda item: (item.project == NO_PROJECT.id, item.created)):
        groups.setdefault(item.project, []).append(item)
    return [(projects[key], entries) for key, entries in groups.items()]
