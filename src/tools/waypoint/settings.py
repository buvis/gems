from __future__ import annotations

import os
import re
from pathlib import Path
from typing import ClassVar

from buvis.pybase.configuration import GlobalSettings
from pydantic import Field, ValidationInfo, field_validator
from pydantic_settings import SettingsConfigDict


def default_state_dir() -> Path:
    return Path(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")) / "waypoint"


def default_sandbox_launcher() -> Path:
    return Path(os.path.expanduser("~/bin/run-agent"))


class WaypointSettings(GlobalSettings):
    config_include_cwd: ClassVar[bool] = False

    model_config = SettingsConfigDict(
        env_prefix="BUVIS_WAYPOINT_",
        env_nested_delimiter="__",
        case_sensitive=False,
        frozen=True,
        extra="forbid",
    )

    state_dir: Path = Field(default_factory=default_state_dir, description="Folder for the tool's state files.")
    # Stays None when unset: the resolver dumps the environment instance and merges YAML over it, so a
    # filled default would come back as an explicit value and ignore a state_dir from YAML.
    decision_store: Path | None = Field(
        default=None, description="SQLite file of the decisions; <state_dir>/decisions.sqlite when unset."
    )
    serve_host: str = Field(default="127.0.0.1", description="Address that waypoint serve binds to.")
    serve_port: int = Field(default=8642, ge=1, le=65535, description="Port that waypoint serve listens on.")
    allowed_hosts: list[str] = Field(
        default_factory=list, description="Host names that reach the server, besides loopback."
    )
    sandbox_launcher: Path = Field(
        default_factory=default_sandbox_launcher, description="Program that starts a command in the agent sandbox."
    )

    @field_validator("state_dir", "decision_store", "sandbox_launcher")
    @classmethod
    def _require_absolute_path(cls, value: Path | None, info: ValidationInfo) -> Path | None:
        if value is None:
            return None
        expanded = Path(os.path.expanduser(value))
        if not expanded.is_absolute():
            raise ValueError(f"{info.field_name} must be an absolute path, got {str(value)!r}")
        return expanded

    @field_validator("decision_store")
    @classmethod
    def _keep_store_off_the_token_file(cls, value: Path | None, info: ValidationInfo) -> Path | None:
        # The token commands replace that file, and the decisions with it. A refused state_dir is not in the data.
        state_dir = info.data.get("state_dir")
        if value and state_dir:
            token_file = os.path.realpath(state_dir / "serve-token")
            # macOS and Windows ignore the case of a file name.
            if os.path.realpath(value).casefold() == token_file.casefold():
                raise ValueError(f"decision_store must not be the token file, got {str(value)!r}")
        return value

    @field_validator("serve_host")
    @classmethod
    def _require_serve_host(cls, value: str) -> str:
        # An empty host makes uvicorn bind each interface.
        if not value:
            raise ValueError("serve_host must not be empty")
        return value

    @field_validator("allowed_hosts")
    @classmethod
    def _require_plain_host_names(cls, value: list[str]) -> list[str]:
        for host in value:
            if not re.fullmatch(r"[A-Za-z0-9._-]+|\[[0-9A-Fa-f:.]+\]", host):
                raise ValueError(f"allowed_hosts takes host names without a port, scheme or wildcard, got {host!r}")
        return value

    @property
    def decision_store_path(self) -> Path:
        return self.decision_store or self.state_dir / "decisions.sqlite"
