"""The command that runs the web server."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from buvis.pybase.result import CommandResult

if TYPE_CHECKING:
    from waypoint.adapters.sandbox import Route
    from waypoint.params.serve import ServeParams

# The CLI compares the error with this text to print the install hint.
MISSING_EXTRA_ERROR = "waypoint-web extra is not installed"
WebServer = Callable[[str, int], None]


class CommandServe:
    """Run the web server until it stops. Refuse when a launcher could start it in the agent sandbox."""

    def __init__(self, params: ServeParams, route: Route, load_server: Callable[[], WebServer]) -> None:
        self.params = params
        self.route = route
        self.load_server = load_server

    def execute(self) -> CommandResult:
        host, port = self.params.host, self.params.port
        if self.route.kind == "through":
            return CommandResult(
                success=False,
                error="waypoint serve runs in the agent sandbox only. "
                f"Start it with: {self.route.launcher} waypoint serve",
            )
        if not host:
            return CommandResult(success=False, error="The host must not be empty.")
        if not 1 <= port <= 65535:
            return CommandResult(success=False, error="The port must be from 1 to 65535.")
        try:
            server = self.load_server()
        except ImportError:
            return CommandResult(success=False, error=MISSING_EXTRA_ERROR)
        try:
            server(host, port)
        except (OSError, UnicodeError, SystemExit):  # uvicorn exits when it cannot bind
            return CommandResult(success=False, error=f"The server did not start on {host}:{port}.")
        return CommandResult(success=True, output="waypoint serve stopped")
