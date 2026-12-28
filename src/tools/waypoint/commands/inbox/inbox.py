"""Commands that show the inbox and one decision of it."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from buvis.pybase.result import CommandResult

from waypoint.domain.decisions import DecisionError
from waypoint.domain.inbox import NO_PROJECT, InboxItem, ProjectRef, group_inbox

if TYPE_CHECKING:
    from collections.abc import Callable

    from waypoint.adapters.store import DecisionStore
    from waypoint.params import InboxParams, ReadParams


class CommandInbox:
    """List what needs the person, grouped by project."""

    def __init__(self, params: InboxParams, store: DecisionStore, describe: Callable[[Path], ProjectRef]) -> None:
        self.params = params
        self.store = store
        self.describe = describe

    def execute(self) -> CommandResult:
        """Give the number of items and the groups, the project with the oldest item first."""
        try:
            requests = self.store.pending()
        except DecisionError as exc:
            return CommandResult(success=False, error=str(exc))
        folders = {request.project for request in requests if request.project is not None}
        refs: dict[str | None, ProjectRef] = {None: NO_PROJECT}
        refs.update({folder: self.describe(Path(folder)) for folder in folders})
        items = [
            InboxItem(
                id=f"decision:{request.id}",
                kind="decision",
                title=request.title,
                created=request.created,
                project=refs[request.project].id,
                details={"id": request.id, "revision": request.revision},
            )
            for request in requests
        ]
        groups = group_inbox(items, {ref.id: ref for ref in refs.values()})
        value = {
            "count": len(items),
            "groups": [
                {"project": project.to_dict(), "items": [item.to_dict() for item in entries]}
                for project, entries in groups
            ],
        }
        return CommandResult(success=True, metadata={"value": value})


class CommandShowDecision:
    """Show one decision with the record of its project."""

    def __init__(self, params: ReadParams, store: DecisionStore, describe: Callable[[Path], ProjectRef]) -> None:
        self.params = params
        self.store = store
        self.describe = describe

    def execute(self) -> CommandResult:
        """Give the fields of the request, with the project record in place of the folder."""
        try:
            request = self.store.read(self.params.request_id)
        except DecisionError as exc:
            return CommandResult(success=False, error=str(exc))
        project = NO_PROJECT if request.project is None else self.describe(Path(request.project))
        return CommandResult(success=True, metadata={"value": {**request.to_dict(), "project": project.to_dict()}})
