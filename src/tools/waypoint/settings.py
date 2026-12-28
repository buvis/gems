from __future__ import annotations

import os
from pathlib import Path
from typing import ClassVar

from buvis.pybase.configuration import GlobalSettings
from pydantic import Field, ValidationInfo, field_validator
from pydantic_settings import SettingsConfigDict


def default_state_dir() -> Path:
    return Path(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")) / "waypoint"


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

    @field_validator("state_dir", "decision_store")
    @classmethod
    def _require_absolute_path(cls, value: Path | None, info: ValidationInfo) -> Path | None:
        if value is None:
            return None
        expanded = Path(os.path.expanduser(value))
        if not expanded.is_absolute():
            raise ValueError(f"{info.field_name} must be an absolute path, got {str(value)!r}")
        return expanded

    @property
    def decision_store_path(self) -> Path:
        return self.decision_store or self.state_dir / "decisions.sqlite"
