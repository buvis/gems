"""Engram settings resolved through the buvis configuration stack."""

from __future__ import annotations

import re
from contextvars import ContextVar
from pathlib import Path
from typing import Annotated, Any, ClassVar

import tomllib
import yaml
from buvis.pybase.configuration import ConfigResolver, ConfigSource, ConfigurationError, GlobalSettings
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from pydantic_settings import SettingsConfigDict

from engram.client import FRAMING_OVERHEAD_TOKENS, EmbeddingEntry, EngramConfig, PackBudget

ENGRAM_FIELDS: tuple[str, ...] = ("embedding", "pinned_id", "code", "transcripts", "pack", "data_dir")
LEGACY_CONFIG_NAME: str = "config.toml"
LEGACY_TABLES: tuple[str, ...] = ("embedding", "pinned", "code", "transcripts", "pack")
DB_NAME: str = "engram.db"

DEFAULT_EMBEDDINGS: tuple[tuple[str, str], ...] = (
    ("Qwen/Qwen3-Embedding-0.6B-GGUF:Q8_0", "http://127.0.0.1:8081/v1"),
    ("nomic-ai/nomic-embed-text-v1.5-GGUF:Q8_0", "http://127.0.0.1:8082/v1"),
    ("CompendiumLabs/bge-m3-GGUF:Q8_0", "http://127.0.0.1:8083/v1"),
)

PositiveInt = Annotated[int, Field(gt=0)]

# The resolver validates an env-only instance before it merges YAML, so resolve_settings
# defers the pin check and runs it on the merged result (env pin, YAML shortlist).
_defer_pin_check: ContextVar[bool] = ContextVar("_defer_pin_check", default=False)


def _pin_error(pinned_id: str | None, embedding: tuple[EmbeddingSettings, ...]) -> str | None:
    if pinned_id is None or pinned_id in {e.id for e in embedding}:
        return None
    return f"pinned_id {pinned_id!r} is not in the embedding shortlist"


def _require_positive_int(value: object, label: str) -> None:
    # Strict like the standalone TOML reader: bool, str and float are rejected, not coerced.
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{label} must be a positive integer")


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
        _require_positive_int(value, "transcripts.in_flight_seconds")
        return value

    @field_validator("error_patterns")
    @classmethod
    def _error_patterns_compile(cls, value: tuple[str, ...] | None) -> tuple[str, ...] | None:
        for pattern in value or ():
            try:
                re.compile(pattern)
            except (re.error, OverflowError) as exc:  # OverflowError: a repeat count such as a{10**20}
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
                if name in data:
                    _require_positive_int(data[name], f"pack.{name}")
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
        if not value.is_absolute():
            # A relative or empty value would put the store in the current directory.
            raise ValueError("data_dir must be an absolute path")
        return value

    @model_validator(mode="after")
    def _shortlist_is_valid(self) -> EngramSettings:
        if not self.embedding:
            raise ValueError("embedding must list at least one entry")
        error = None if _defer_pin_check.get() else _pin_error(self.pinned_id, self.embedding)
        if error:
            raise ValueError(error)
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
    token = _defer_pin_check.set(True)
    try:
        settings = resolver.resolve(EngramSettings, config_path=config_path)
    except ConfigurationError as err:
        lines = [s.strip() for s in str(err).splitlines() if s.strip()]
        if len(lines) > 1 and lines[0] == "Configuration validation failed:":
            lines = lines[1:]
        raise EngramSettingsError("; ".join(lines)) from err
    finally:
        _defer_pin_check.reset(token)
    pin_error = _pin_error(settings.pinned_id, settings.embedding)
    if pin_error:
        raise EngramSettingsError(pin_error)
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


def _invalid_legacy(path: Path, reason: object) -> EngramSettingsError:
    return EngramSettingsError(f"{path}: invalid legacy config: {' '.join(str(reason).splitlines())}")


def _legacy_mapping(path: Path, raw: dict[str, Any]) -> dict[str, Any]:
    pinned = raw.get("pinned", {})
    if not isinstance(pinned, dict):
        raise _invalid_legacy(path, "pinned must be a table")
    extra = [f"pinned.{key}" for key in pinned if key != "id"]
    if extra:
        raise _invalid_legacy(path, f"unknown key {', '.join(extra)}")
    data: dict[str, Any] = {}
    if "embedding" in raw:
        data["embedding"] = raw["embedding"]
    if pinned.get("id", "") != "":
        data["pinned_id"] = pinned["id"]
    for key in ("code", "transcripts", "pack"):
        if key in raw:
            data[key] = raw[key]
    if not data:
        raise EngramSettingsError(f"{path}: no Engram setting to carry over into ~/.config/buvis/buvis-engram.yaml")
    try:
        EngramSettings.model_validate(data)
    except ValidationError as err:
        raise _invalid_legacy(
            path, "; ".join(f"{'.'.join(map(str, e['loc'])) or 'config'}: {e['msg']}" for e in err.errors())
        ) from err
    return data


def _escape_dollar_brace(value: Any) -> Any:
    if isinstance(value, str):
        return value.replace("${", "$${")
    if isinstance(value, list):
        return [_escape_dollar_brace(item) for item in value]
    if isinstance(value, dict):
        return {key: _escape_dollar_brace(item) for key, item in value.items()}
    return value


def legacy_yaml(path: Path) -> str:
    """Parse the standalone TOML at path and return the equivalent buvis-engram.yaml text.

    Unknown top-level keys are named in one leading comment line. Never writes a file.

    Raises:
        EngramSettingsError: The TOML is unreadable, wrong-shaped or maps to nothing; one line.
    """
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, OSError, UnicodeDecodeError) as err:
        raise _invalid_legacy(path, err) from err
    data = _legacy_mapping(path, raw)
    # unicode_escape keeps a quoted TOML key with a newline inside the comment line.
    unknown = [key.encode("unicode_escape").decode("ascii") for key in raw if key not in LEGACY_TABLES]
    comment = f"# not carried over (unknown to engram): {', '.join(unknown)}\n" if unknown else ""
    return comment.replace("${", "$${") + yaml.safe_dump(
        _escape_dollar_brace(data), sort_keys=False, allow_unicode=True
    )


def legacy_preview(config_path: Path | None = None) -> tuple[Path, str] | None:
    """Return the legacy TOML path and its YAML equivalent when it is the only config, else None."""
    settings, legacy_only = resolve_settings(config_path)
    if not legacy_only:
        return None
    return settings.legacy_config_path, legacy_yaml(settings.legacy_config_path)
