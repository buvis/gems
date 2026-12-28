"""Parameters of the serve command."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ServeParams:
    """Address that the web server listens on."""

    host: str
    port: int
