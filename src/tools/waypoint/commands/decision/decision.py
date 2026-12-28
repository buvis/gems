"""One command class for each decision action."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from buvis.pybase.result import CommandResult

from waypoint.domain.decisions import DecisionError, require_wait_seconds

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from waypoint.adapters.gitrepo import Root
    from waypoint.adapters.store import DecisionStore
    from waypoint.params import (
        AppendParams,
        AskParams,
        DismissParams,
        PendingParams,
        ReadParams,
        ReplyParams,
        WaitParams,
    )


def _result_of(action: Callable[[], Any]) -> CommandResult:
    """Run the action and give its value, or the sentence of its refusal."""
    try:
        return CommandResult(success=True, metadata={"value": action()})
    except DecisionError as exc:
        return CommandResult(success=False, error=str(exc))


class CommandAsk:
    """Record a new decision request."""

    def __init__(self, params: AskParams, store: DecisionStore, find_root: Callable[[Path], Root]) -> None:
        self.params = params
        self.store = store
        self.find_root = find_root

    def execute(self) -> CommandResult:
        """Give the id and the state of the new request."""
        return _result_of(self._ask)

    def _ask(self) -> dict[str, str]:
        params = self.params
        project = None if params.folder is None else str(self.find_root(params.folder).path)
        request_id = self.store.ask(params.title, params.question, terminal=params.terminal, project=project)
        return {"id": request_id, "state": "pending"}


class CommandAppend:
    """Add a follow-up to a pending request."""

    def __init__(self, params: AppendParams, store: DecisionStore) -> None:
        self.params = params
        self.store = store

    def execute(self) -> CommandResult:
        """Give the request with the added text."""
        return _result_of(lambda: self.store.append(self.params.request_id, self.params.text).to_dict())


class CommandRead:
    """Read one request."""

    def __init__(self, params: ReadParams, store: DecisionStore) -> None:
        self.params = params
        self.store = store

    def execute(self) -> CommandResult:
        """Give the request."""
        return _result_of(lambda: self.store.read(self.params.request_id).to_dict())


class CommandWait:
    """Wait until a request is closed or the time is over."""

    def __init__(self, params: WaitParams, store: DecisionStore) -> None:
        self.params = params
        self.store = store

    def execute(self) -> CommandResult:
        """Give the closed request, or the pending one at the deadline."""
        return _result_of(self._wait)

    def _wait(self) -> dict[str, Any]:
        self.store.require_exists()
        deadline = time.monotonic() + require_wait_seconds(self.params.seconds)
        while True:
            request = self.store.read(self.params.request_id)
            if request.state != "pending" or time.monotonic() >= deadline:
                return request.to_dict()
            time.sleep(0.5)


class CommandPending:
    """List the pending requests."""

    def __init__(self, params: PendingParams, store: DecisionStore) -> None:
        self.params = params
        self.store = store

    def execute(self) -> CommandResult:
        """Give the pending requests, oldest first."""
        return _result_of(lambda: [request.to_dict() for request in self.store.pending()])


class CommandReply:
    """Answer a pending request."""

    def __init__(self, params: ReplyParams, store: DecisionStore) -> None:
        self.params = params
        self.store = store

    def execute(self) -> CommandResult:
        """Give the answered request."""
        params = self.params
        return _result_of(lambda: self.store.reply(params.request_id, params.revision, params.text).to_dict())


class CommandDismiss:
    """Dismiss a pending request."""

    def __init__(self, params: DismissParams, store: DecisionStore) -> None:
        self.params = params
        self.store = store

    def execute(self) -> CommandResult:
        """Give the dismissed request."""
        return _result_of(lambda: self.store.dismiss(self.params.request_id, self.params.revision).to_dict())
