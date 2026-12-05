from __future__ import annotations

from buvis.pybase.configuration import GlobalSettings
from pydantic import ValidationInfo, field_validator
from pydantic_settings import SettingsConfigDict

from bim.commands.doc.shared.settings_models import DocSettings


class BimSettings(GlobalSettings):
    model_config = SettingsConfigDict(
        env_prefix="BUVIS_BIM_",
        env_nested_delimiter="__",
        case_sensitive=False,
        frozen=True,
        extra="forbid",
    )

    path_zettelkasten: str = "~/bim/notes/"
    path_archive: str = "~/Documents/reference/40-archives/"
    path_projects: str = "~/Documents/reference/10-projects/"
    path_daily: str = "~/bim/notes/calendar/daily/"
    path_articles: str = "~/Documents/reference/40-archives/articles/"
    doc: DocSettings | None = None

    @field_validator("path_zettelkasten", "path_archive", "path_projects", "path_daily", "path_articles")
    @classmethod
    def _reject_empty_path(cls, value: str, info: ValidationInfo) -> str:
        if value.strip() == "":
            msg = f"must not be empty; give a directory, or unset BUVIS_BIM_{str(info.field_name).upper()}"
            raise ValueError(msg)
        return value
