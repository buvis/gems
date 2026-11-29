"""Engram settings resolved through the buvis configuration stack."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated, Any, ClassVar

from buvis.pybase.configuration import ConfigResolver, ConfigSource, ConfigurationError, GlobalSettings
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_settings import SettingsConfigDict

from engram.client import FRAMING_OVERHEAD_TOKENS, EmbeddingEntry, EngramConfig, PackBudget

ENGRAM_FIELDS: tuple[str, ...] = ("embedding", "pinned_id", "code", "transcripts", "pack", "data_dir")
LEGACY_CONFIG_NAME: str = "config.toml"
DB_NAME: str = "engram.db"

DEFAULT_EMBEDDINGS: tuple[tuple[str, str], ...] = (
    ("Qwen/Qwen3-Embedding-0.6B-GGUF:Q8_0", "http://127.0.0.1:8081/v1"),
    ("nomic-ai/nomic-embed-text-v1.5-GGUF:Q8_0", "http://127.0.0.1:8082/v1"),
    ("CompendiumLabs/bge-m3-GGUF:Q8_0", "http://127.0.0.1:8083/v1"),
)

PositiveInt = Annotated[int, Field(gt=0)]


class EngramSettingsError(ValueError):
    """Settings could not be resolved (YAML syntax, unknown key, failed validation)."""


class LegacyConfigError(EngramSettingsError):
    """Only the standalone config.toml applies; message is exactly one line."""


class EmbeddingSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    endpoint: str

    @model_validator(mode="after")
    def _endpoint_is_loopback_with_port(self) -> EmbeddingSettings:
        EmbeddingEntry(id=self.id, endpoint=self.endpoint)
        return self


class CodeSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    exclude_globs: tuple[str, ...] = ()


class TranscriptSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    in_flight_seconds: PositiveInt = 600
    error_patterns: tuple[str, ...] | None = None

    @field_validator("in_flight_seconds", mode="before")
    @classmethod
    def _in_flight_seconds_is_int(cls, value: object) -> object:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("transcripts.in_flight_seconds must be a positive integer")
        return value

    @field_validator("error_patterns")
    @classmethod
    def _error_patterns_compile(cls, value: tuple[str, ...] | None) -> tuple[str, ...] | None:
        for pattern in value or ():
            try:
                re.compile(pattern)
            except re.error as exc:
                raise ValueError(f"invalid regex in transcripts.error_patterns: {pattern!r} ({exc})") from exc
        return value


class PackSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    hard_cap_tokens: PositiveInt = 4000
    similar_cap_tokens: PositiveInt = 1400
    reuse_cap_tokens: PositiveInt = 1000
    findings_cap_tokens: PositiveInt = 1000
    prose_cap_tokens: PositiveInt = 500

    @model_validator(mode="before")
    @classmethod
    def _caps_are_positive_integers(cls, data: Any) -> Any:
        if isinstance(data, dict):
            for name in cls.model_fields:
                value = data.get(name, 1)
                if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                    raise ValueError(f"pack.{name} must be a positive integer")
        return data

    @model_validator(mode="after")
    def _sections_fit_hard_cap(self) -> PackSettings:
        section_sum = (
            self.similar_cap_tokens
            + self.reuse_cap_tokens
            + self.findings_cap_tokens
            + self.prose_cap_tokens
            + FRAMING_OVERHEAD_TOKENS
        )
        if section_sum > self.hard_cap_tokens:
            raise ValueError(
                f"pack section caps plus framing overhead ({section_sum}) "
                f"exceed hard_cap_tokens ({self.hard_cap_tokens})"
            )
        return self

    def to_budget(self) -> PackBudget:
        return PackBudget(**self.model_dump())


class EngramSettings(GlobalSettings):
    config_include_cwd: ClassVar[bool] = False

    model_config = SettingsConfigDict(
        env_prefix="BUVIS_ENGRAM_",
        env_nested_delimiter="__",
        case_sensitive=False,
        frozen=True,
        extra="forbid",
    )

    embedding: tuple[EmbeddingSettings, ...] = Field(
        default_factory=lambda: tuple(EmbeddingSettings(id=i, endpoint=e) for i, e in DEFAULT_EMBEDDINGS),
    )
    pinned_id: str | None = None
    code: CodeSettings = CodeSettings()
    transcripts: TranscriptSettings = TranscriptSettings()
    pack: PackSettings = PackSettings()
    data_dir: Path = Field(default_factory=lambda: Path.home() / ".local" / "share" / "engram")

    @field_validator("pinned_id", mode="before")
    @classmethod
    def _empty_pinned_id_is_unset(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("data_dir")
    @classmethod
    def _expand_home(cls, value: Path) -> Path:
        # Path.home(), not expanduser(): expanduser reads $HOME.
        if value.parts and value.parts[0] == "~":
            return Path.home().joinpath(*value.parts[1:])
        return value

    @model_validator(mode="after")
    def _shortlist_is_valid(self) -> EngramSettings:
        if not self.embedding:
            raise ValueError("embedding must list at least one entry")
        if self.pinned_id is not None and self.pinned_id not in {e.id for e in self.embedding}:
            raise ValueError(f"pinned_id {self.pinned_id!r} is not in the embedding shortlist")
        return self

    @property
    def db_path(self) -> Path:
        return self.data_dir / DB_NAME

    @property
    def legacy_config_path(self) -> Path:
        return self.data_dir / LEGACY_CONFIG_NAME


def canonical_config_path() -> Path:
    """Return the shared Engram YAML path, computed per call."""
    return Path.home() / ".config" / "buvis" / "buvis-engram.yaml"


def resolve_settings(config_path: Path | None = None) -> tuple[EngramSettings, bool]:
    """Resolve settings; the bool is True when the old TOML is the only config.

    Raises:
        EngramSettingsError: The configuration is invalid; the message is one line.
    """
    resolver = ConfigResolver()
    try:
        settings = resolver.resolve(EngramSettings, config_path=config_path)
    except ConfigurationError as err:
        raise EngramSettingsError("; ".join(s.strip() for s in str(err).splitlines() if s.strip())) from err
    sources = resolver.sources
    legacy_only = settings.legacy_config_path.is_file() and not any(
        sources.get(name) is ConfigSource.YAML for name in ENGRAM_FIELDS
    )
    return settings, legacy_only


def load_settings(config_path: Path | None = None) -> EngramSettings:
    """Resolve settings; raise LegacyConfigError when only the old TOML applies."""
    settings, legacy_only = resolve_settings(config_path)
    if legacy_only:
        raise LegacyConfigError(
            f"legacy config {settings.legacy_config_path} found and no Engram YAML applies; "
            "run an engram operator command to print the YAML equivalent"
        )
    return settings


def load_config(settings: EngramSettings | None = None) -> EngramConfig:
    """Build the client EngramConfig from settings. Writes no file."""
    if settings is None:
        settings = load_settings()
    return EngramConfig(
        embeddings=[EmbeddingEntry(id=e.id, endpoint=e.endpoint) for e in settings.embedding],
        pinned_id=settings.pinned_id,
        config_path=canonical_config_path(),
        pack_budget=settings.pack.to_budget(),
        exclude_globs=settings.code.exclude_globs,
    )


def load_corpus_settings(settings: EngramSettings | None = None) -> tuple[tuple[str, ...], int]:
    """Return the code exclude globs and the transcript in-flight seconds."""
    if settings is None:
        settings = load_settings()
    return settings.code.exclude_globs, settings.transcripts.in_flight_seconds
