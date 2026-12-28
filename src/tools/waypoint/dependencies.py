"""Composition root of the waypoint tool."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from waypoint.adapters.gitrepo import Root
    from waypoint.adapters.store import DecisionStore
    from waypoint.adapters.token_file import TokenFile
    from waypoint.settings import WaypointSettings


def get_decision_store(settings: WaypointSettings) -> DecisionStore:
    from waypoint.adapters.store import DecisionStore

    return DecisionStore(settings.decision_store_path)


def get_project_root() -> Callable[[Path], Root]:
    """Give the function that finds the project root of a folder."""
    from waypoint.adapters.gitrepo import project_root

    return project_root


def get_token_file(settings: WaypointSettings) -> TokenFile:
    from waypoint.adapters.token_file import TokenFile

    return TokenFile(settings.state_dir / "serve-token")
