from __future__ import annotations

import click
from buvis.pybase.configuration import buvis_options

from waypoint.settings import WaypointSettings


@click.group(help="Worktree plans and agent decisions")
@buvis_options(settings_class=WaypointSettings)
@click.pass_context
def cli(ctx: click.Context) -> None:
    pass


if __name__ == "__main__":
    cli()
