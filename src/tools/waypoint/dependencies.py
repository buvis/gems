"""Composition root of the waypoint tool."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from waypoint.adapters.gitrepo import PlanRef, Root
    from waypoint.adapters.sandbox import Route
    from waypoint.adapters.store import DecisionStore
    from waypoint.adapters.token_file import TokenFile
    from waypoint.domain.inbox import ProjectRef
    from waypoint.domain.plan import Verdict
    from waypoint.settings import WaypointSettings


def get_decision_store(settings: WaypointSettings) -> DecisionStore:
    from waypoint.adapters.store import DecisionStore

    return DecisionStore(settings.decision_store_path)


def get_project_root() -> Callable[[Path], Root]:
    """Give the function that finds the project root of a folder."""
    from waypoint.adapters.gitrepo import project_root

    return project_root


def get_plan_locator() -> Callable[[Path], PlanRef | None]:
    from waypoint.adapters.gitrepo import locate

    return locate


def get_plan_reader() -> Callable[[Path], tuple[str | None, str | None]]:
    from waypoint.adapters.planfile import read_plan

    return read_plan


def get_plan_writer() -> Callable[[Path, str, str | None], str]:
    from waypoint.adapters.planfile import write_plan

    return write_plan


def get_plan_freshness() -> Callable[[PlanRef], dict[str, object] | None]:
    from waypoint.adapters.gitrepo import freshness

    return freshness


def get_runner_guard() -> Callable[[Path], str | None]:
    from waypoint.adapters.runner_guard import owning_group

    return owning_group


def get_check_runner(route: Route) -> Callable[[Path, str], Verdict]:
    """Give the function that runs one wait check by the sandbox rule of ``route``."""
    from waypoint.adapters.checks import run_check

    return lambda root, command: run_check(root, command, route)


def get_project_describer() -> Callable[[Path], ProjectRef]:
    """Give the function that describes the project of a folder."""
    from waypoint.adapters.gitrepo import describe

    return describe


def get_sandbox_route(settings: WaypointSettings) -> Route:
    """Say where this process runs. Neither the setting nor ``HOME`` can switch the sandbox rule off."""
    from waypoint.adapters.sandbox import account_home, route

    home = account_home()
    configured = route(home, settings.sandbox_launcher)
    return route(home, home / "bin/run-agent") if configured.kind == "none" else configured


def get_token_file(settings: WaypointSettings) -> TokenFile:
    from waypoint.adapters.token_file import TokenFile

    return TokenFile(settings.state_dir / "serve-token")


def get_web_server(settings: WaypointSettings) -> Callable[[str, int], None]:
    """Give the function that serves the web app on a host and port. Needs the ``waypoint-web`` extra."""
    import uvicorn

    from waypoint.adapters.web._auth import AppState
    from waypoint.adapters.web._protocol import BoundedProtocol
    from waypoint.adapters.web.app import create_app

    def serve(host: str, port: int) -> None:
        # uvicorn reads FORWARDED_ALLOW_IPS and WEB_CONCURRENCY when these two arguments are missing.
        uvicorn.run(
            create_app(AppState(settings, get_token_file(settings))),
            host=host,
            port=port,
            log_level="info",
            proxy_headers=True,
            forwarded_allow_ips="127.0.0.1",
            ws="none",
            http=BoundedProtocol,
            workers=1,
            timeout_graceful_shutdown=3,
        )

    return serve
