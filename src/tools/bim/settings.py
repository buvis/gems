from __future__ import annotations

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from buvis.pybase.configuration import GlobalSettings
from pydantic import Field, ValidationInfo, field_validator, model_validator
from pydantic_settings import SettingsConfigDict

from bim.commands.doc.shared.llm import resolve_doc_route
from bim.commands.doc.shared.settings_models import DocSettings
from bim.commands.tx.shared.settings import TxSettings
from bim.shared.llm import LLMBackendSettings
from bim.shared.mirrors import DEFAULT_ARTICLES_ROOT, check_root_name, check_root_path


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
    tiromex_folder: str = "tiromex"
    tx: TxSettings = Field(default_factory=TxSettings)
    llm: dict[str, LLMBackendSettings] = Field(default_factory=dict)
    mirrors: dict[str, str | None] = Field(default_factory=dict)
    mirror_articles_root: str = DEFAULT_ARTICLES_ROOT
    id_naive_timezone: str = "Europe/Prague"

    @field_validator("mirrors")
    @classmethod
    def _mirrors_valid(cls, value: dict[str, str | None]) -> dict[str, str | None]:
        for name, path in value.items():
            check_root_name(name)
            check_root_path(name, path)
        return value

    @field_validator("mirror_articles_root")
    @classmethod
    def _articles_root_name_valid(cls, value: str) -> str:
        # Not checked against mirrors: a host without the mirror still runs bim.
        return check_root_name(value)

    @model_validator(mode="after")
    def _doc_backends_exist(self) -> BimSettings:
        # LLMConfigError is a ValueError, so pydantic reports it as a
        # ValidationError at config load.
        if self.doc is not None:
            resolve_doc_route(self.doc.classifier, self.llm)
        return self

    @field_validator("id_naive_timezone")
    @classmethod
    def _check_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            raise ValueError(f"unknown timezone: {value}") from None
        return value

    @field_validator("path_zettelkasten", "path_archive", "path_projects", "path_daily", "path_articles")
    @classmethod
    def _reject_empty_path(cls, value: str, info: ValidationInfo) -> str:
        if value.strip() == "":
            msg = f"must not be empty; give a directory, or unset BUVIS_BIM_{str(info.field_name).upper()}"
            raise ValueError(msg)
        return value
