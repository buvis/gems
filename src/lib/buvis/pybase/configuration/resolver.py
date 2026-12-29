"""Resolve Buvis settings using the configuration loader and optional CLI overrides.

This module provides ConfigResolver for unified configuration loading with
precedence handling across multiple sources (CLI, ENV, YAML, defaults).

Example:
    Basic usage::

        from buvis.pybase.configuration import ConfigResolver, GlobalSettings

        resolver = ConfigResolver()
        settings = resolver.resolve(GlobalSettings)
        print(settings.debug)

    Error handling::

        from buvis.pybase.configuration import ConfigResolver, ConfigurationError
        import sys

        try:
            resolver = ConfigResolver()
            settings = resolver.resolve(GlobalSettings)
        except ConfigurationError as e:
            print(f"Config error: {e}")
            sys.exit(1)
"""

from __future__ import annotations

import copy
import logging
import os
import re
from enum import Enum
from pathlib import Path
from typing import Any, TypeVar

import yaml
from pydantic import BaseModel, ValidationError
from pydantic_settings import BaseSettings, SettingsError

from .exceptions import ConfigurationError, MissingEnvVarError
from .loader import ConfigurationLoader, _split_directive
from .registry import known_tool_names
from .validators import is_sensitive_field

__all__ = ["ConfigResolver", "ConfigSource"]


class ConfigSource(Enum):
    """Source from which a configuration value was obtained."""

    DEFAULT = "default"
    YAML = "yaml"
    ENV = "env"
    CLI = "cli"


logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseSettings)


def _extract_tool_name(env_prefix: str) -> str | None:
    """Extract tool name from env prefix like BUVIS_FOO_ -> foo."""
    match = re.match(r"^BUVIS_([A-Z][A-Z0-9_]*)_$", env_prefix)
    if not match:
        return None
    return match.group(1).lower()


def _env_set_fields(env_prefix: str) -> set[str]:
    """Top-level field names the environment sets for ``env_prefix``.

    Names match case-insensitively, as pydantic-settings reads them, and a
    nested variable (``BUVIS_ADAPTERS__JIRA__SERVER``) counts for its
    top-level field (``adapters``).
    """
    prefix = env_prefix.lower()
    return {name.lower()[len(prefix) :].split("__", 1)[0] for name in os.environ if name.lower().startswith(prefix)}


def _env_nested_paths(env_prefix: str, field: str) -> list[tuple[str, ...]]:
    """Lowercased key paths the environment sets below ``field``.

    Returns ``[]`` when a variable names the whole field: the environment then
    owns it. Paths come shortest first, so a deeper variable lands last.
    """
    whole = f"{env_prefix}{field}".lower()
    nested_prefix = f"{whole}__"
    paths = []
    for name in os.environ:
        lowered = name.lower()
        if lowered == whole:
            # The whole-field variable gives the environment ownership of this field.
            return []
        if lowered.startswith(nested_prefix):
            paths.append(tuple(lowered[len(nested_prefix) :].split("__")))
    return sorted(paths, key=lambda path: (len(path), path))


def _find_key(mapping: dict[str, Any], key: str) -> str | None:
    """The key of ``mapping`` equal to ``key`` ignoring case, if any."""
    return next((k for k in mapping if isinstance(k, str) and k.lower() == key), None)


def _overlay_env_leaves(
    yaml_value: dict[str, Any], env_value: dict[str, Any], paths: list[tuple[str, ...]]
) -> dict[str, Any] | None:
    """Lay each env-set leaf over a copy of ``yaml_value``.

    Keys match ignoring case; an existing YAML key keeps its spelling. Returns
    ``None`` when a path is missing from ``env_value``.
    """
    result = copy.deepcopy(yaml_value)
    for *head, last in paths:
        target, source = result, env_value
        for segment in head:
            source_key = _find_key(source, segment)
            if source_key is None or not isinstance(source[source_key], dict):
                return None
            key = _find_key(target, segment) or source_key
            if not isinstance(target.get(key), dict):
                target[key] = {}
            target, source = target[key], source[source_key]
        source_key = _find_key(source, last)
        if source_key is None:
            return None
        target[_find_key(target, last) or source_key] = copy.deepcopy(source[source_key])
    return result


def _format_validation_errors(error: ValidationError, sources: dict[tuple[str, ...], list[Path]] | None = None) -> str:
    """Format Pydantic validation errors into user-friendly message.

    Masks error details for sensitive fields (password, token, etc.)
    to prevent secret leakage in error messages.

    Args:
        error: Pydantic ValidationError to format.

    Returns:
        Formatted error message with field paths and descriptions.
    """
    lines = []
    for err in error.errors():
        field_path = ".".join(str(loc) for loc in err["loc"])
        if is_sensitive_field(field_path):
            msg = "invalid value (hidden)"
        else:
            msg = err["msg"]
        field = tuple(str(loc) for loc in err["loc"])
        source = None
        while field and source is None:
            source = (sources or {}).get(field)
            field = field[:-1]
        location = f" ({', '.join(map(str, source))})" if source else ""
        lines.append(f"  {field_path}{location}: {msg}")
    return "Configuration validation failed:\n" + "\n".join(lines)


def _warn_unknown_shared_keys(
    layer: dict[str, Any],
    path: Path,
    own_fields: set[str],
    tool_names: frozenset[str],
) -> None:
    """Warn on a shared config.yaml/buvis.yaml key this tool does not read.

    Shared files are merged flat, so a tool reads only top-level keys that are
    its own fields or deferred keys. A ``<tool>:`` section is never projected
    onto that tool: it warns as ignored. Any other key warns as unknown, which
    catches a typo and also another tool's key written flat (a tool's values
    belong in its own ``buvis-<tool>.yaml``).
    """
    for key in layer:
        base = _split_directive(key)[0]
        if base in own_fields:
            continue
        if base in tool_names:
            logger.warning(
                "%s: '%s:' section is ignored - shared files are read flat; move its keys to buvis-%s.yaml",
                path,
                base,
                base,
            )
        else:
            logger.warning(
                "%s: unknown configuration key '%s' - not a setting of this tool; "
                "if another tool owns it, move it to that tool's buvis-<tool>.yaml",
                path,
                base,
            )


def _record_yaml_sources(
    layer: dict[str, Any],
    path: Path,
    sources: dict[tuple[str, ...], list[Path]],
    prefix: tuple[str, ...] = (),
) -> None:
    """Retain the source of nested values when a later layer merges siblings."""
    for key, value in layer.items():
        base, directive = _split_directive(key) if isinstance(key, str) else (str(key), "")
        field = (*prefix, base)
        if directive:
            # A list error may originate in any contributing layer.
            sources[field] = list(dict.fromkeys([*sources.get(field, []), path]))
            continue
        if isinstance(value, dict):
            _record_yaml_sources(value, path, sources, field)
        else:
            # A replacement also discards provenance of any former children.
            for previous in list(sources):
                if previous[: len(field)] == field:
                    del sources[previous]
        sources[field] = [path]


def _layer_label(path: Path, config_dir: str | None, config_path: Path | None) -> str:
    """Name the configuration layer a loaded file belongs to."""
    if config_path is not None:
        return "explicit"
    parent = os.path.abspath(path.parent)
    override = config_dir if config_dir is not None else os.environ.get("BUVIS_CONFIG_DIR")
    layers = (("override", override), ("local", "~/.local/.config/buvis"), ("shared", "~/.config/buvis"))
    for label, directory in layers:
        if directory and parent == os.path.abspath(os.path.expanduser(directory)):
            return label
    return "cwd"


class ConfigResolver:
    """Unified configuration loader with precedence handling.

    Orchestrates config loading from multiple sources:

    - YAML files (via ConfigurationLoader discovery)
    - Environment variables (via Pydantic, BUVIS_* prefix)
    - CLI overrides (passed to resolve())

    Precedence (highest to lowest):

    1. CLI overrides
    2. Environment variables (BUVIS_* prefix)
    3. YAML config files
    4. Model defaults

    Example:
        Basic usage::

            resolver = ConfigResolver()
            settings = resolver.resolve(GlobalSettings)

        With CLI overrides from Click::

            @click.command()
            @click.option('--debug', is_flag=True)
            def main(debug):
                resolver = ConfigResolver()
                settings = resolver.resolve(
                    GlobalSettings,
                    cli_overrides={"debug": debug} if debug else None,
                )

        Custom config directory::

            settings = resolver.resolve(GlobalSettings, config_dir="/etc/buvis")

    Note:
        Settings are immutable after resolve(). Instances are frozen. The tool
        name is inferred from ``settings_class.model_config['env_prefix']``
        following the pattern ``BUVIS_{TOOL}_`` -> ``"tool"``; you no longer
        pass ``tool_name`` manually.
    """

    def __init__(self) -> None:
        """Create a resolver."""
        self.loader = ConfigurationLoader()
        self._sources: dict[str, ConfigSource] = {}
        self._yaml_sources: dict[tuple[str, ...], list[Path]] = {}
        self._own_fields: set[str] = set()
        self._files_read: list[tuple[Path, str]] = []
        logger.debug("ConfigResolver initialized")

    def _load_yaml(
        self,
        tool_name: str | None,
        config_dir: str | None,
        config_path: Path | None,
        *,
        include_cwd: bool = False,
        known_keys: set[str] | None = None,
    ) -> dict[str, Any]:
        """Load YAML config from explicit path or discovered files."""
        if config_dir is not None:
            logger.debug("Using config_dir override: %s", config_dir)
        self._yaml_sources.clear()
        self._files_read.clear()
        discovered_files = (
            [config_path]
            if config_path is not None
            else self.loader.find_config_files_ranked(tool_name, config_dir=config_dir, include_cwd=include_cwd)
        )
        merged: dict[str, Any] = {}
        tool_names = known_tool_names()
        for path in discovered_files:
            try:
                layer = self.loader.load_yaml(path)
                if path.name in {"config.yaml", "buvis.yaml"}:
                    _warn_unknown_shared_keys(layer, path, self._own_fields, tool_names)
                elif known_keys is not None:
                    unknown = [key for key in layer if _split_directive(key)[0] not in known_keys]
                    if unknown:
                        raise ConfigurationError(f"unknown configuration key(s): {', '.join(sorted(unknown))}")
                merged = self.loader.merge_configs(merged, layer)
            except yaml.YAMLError as exc:
                mark = getattr(exc, "problem_mark", None)
                location = f"{path}:{mark.line + 1}" if mark else str(path)
                problem = getattr(exc, "problem", None) or str(exc)
                raise ConfigurationError(f"YAML syntax error in {location}: {problem}") from exc
            except (MissingEnvVarError, ConfigurationError) as exc:
                if str(exc).startswith(f"{path}:"):
                    raise
                raise ConfigurationError(f"{path}: {exc}") from exc
            except (OSError, UnicodeError) as exc:
                raise ConfigurationError(f"{path}: cannot read config: {exc}") from exc
            _record_yaml_sources(layer, path, self._yaml_sources)
            self._files_read.append((path, _layer_label(path, config_dir, config_path)))
        return merged

    @staticmethod
    def _merge_overrides(
        settings_class: type[T],
        base_settings: T,
        yaml_config: dict[str, Any],
        cli_overrides: dict[str, Any] | None,
    ) -> T:
        """Merge YAML and CLI overrides onto base settings.

        A YAML value applies unless the environment sets that field. The test is
        whether the variable is set, not whether its value differs from the
        default, so ``<PREFIX>AUTO_UPDATE=true`` beats YAML ``auto_update: false``.
        When the environment sets a field only through nested variables, each
        env-set leaf is laid over the YAML mapping and the YAML siblings stay.

        The final merged model is built with ``BaseModel.__init__``. Settings
        subclasses with a custom ``__init__``, ``model_post_init`` state, or
        ``exclude=True`` fields are unsupported on this path.
        """
        env_prefix = settings_class.model_config.get("env_prefix", "BUVIS_")
        env_fields = _env_set_fields(env_prefix)
        base = base_settings.model_dump()
        merged: dict[str, Any] = {}
        for key, value in yaml_config.items():
            if key not in settings_class.model_fields:
                continue
            if key not in env_fields:
                merged[key] = value
                continue
            paths = _env_nested_paths(env_prefix, key)
            if paths and isinstance(value, dict) and isinstance(base[key], dict):
                overlaid = _overlay_env_leaves(value, base[key], paths)
                if overlaid is not None:
                    merged[key] = overlaid
                else:
                    # Names only: the variable values may hold secrets.
                    logger.warning(
                        "environment sets keys of %r that the settings model lacks; YAML values for it ignored", key
                    )
        if cli_overrides:
            for key, value in cli_overrides.items():
                if value is not None:
                    merged[key] = value
        if not merged:
            return base_settings
        # BaseSettings.model_validate reads the environment again and merges it
        # under the data, which brings back a lowercased twin of a YAML key
        # (`eur` beside `EUR`). `base` already holds every source, so validate
        # through the plain model initializer, which reads no source.
        # BaseModel.__init__ validates by alias, so key the data by alias.
        by_alias = {name: field.alias or name for name, field in settings_class.model_fields.items()}
        final = settings_class.__new__(settings_class)
        BaseModel.__init__(final, **{by_alias.get(k, k): v for k, v in (base | merged).items()})
        return final

    def _track_sources(
        self,
        settings_class: type[T],
        env_prefix: str,
        yaml_config: dict[str, Any],
        cli_overrides: dict[str, Any] | None,
    ) -> None:
        """Record which source provided each field value."""
        env_keys = _env_set_fields(env_prefix)
        self._sources.clear()
        for field in settings_class.model_fields:
            if cli_overrides and cli_overrides.get(field) is not None:
                self._sources[field] = ConfigSource.CLI
            elif field in env_keys:
                self._sources[field] = ConfigSource.ENV
            elif field in yaml_config:
                self._sources[field] = ConfigSource.YAML
            else:
                self._sources[field] = ConfigSource.DEFAULT

    def resolve(
        self,
        settings_class: type[T],
        config_dir: str | None = None,
        config_path: Path | None = None,
        cli_overrides: dict[str, Any] | None = None,
    ) -> T:
        """Instantiate a settings class with precedence: CLI > ENV > YAML > Defaults."""
        env_prefix = settings_class.model_config.get("env_prefix", "BUVIS_")
        tool_name = _extract_tool_name(env_prefix)

        self._own_fields = set(settings_class.model_fields) | set(getattr(settings_class, "config_deferred_keys", ()))
        known_keys = None
        if tool_name is not None and settings_class.model_config.get("extra") == "forbid":
            # Some tools validate their plan separately from runtime settings.
            # The tool owns that key set; the library must not import its schema.
            known_keys = self._own_fields
        yaml_config = self._load_yaml(
            tool_name,
            config_dir,
            config_path,
            include_cwd=getattr(settings_class, "config_include_cwd", False),
            known_keys=known_keys,
        )
        # Keys only: --debug now prints debug records, and values may hold secrets.
        logger.debug("Loaded YAML config keys: %s", sorted(yaml_config))

        try:
            base_settings = settings_class()
        except ValidationError as exc:
            raise ConfigurationError(_format_validation_errors(exc)) from exc
        except SettingsError as exc:
            raise ConfigurationError(str(exc)) from exc

        try:
            final_settings = self._merge_overrides(settings_class, base_settings, yaml_config, cli_overrides)
            self._track_sources(settings_class, env_prefix, yaml_config, cli_overrides)
            self._log_sources()
            return final_settings
        except ValidationError as e:
            raise ConfigurationError(_format_validation_errors(e, self._yaml_sources)) from e

    def _log_sources(self) -> None:
        """Log config field sources. Sensitive fields use INFO, others DEBUG.

        Never logs actual values - only field names and source types.
        """
        for field, source in self._sources.items():
            if is_sensitive_field(field):
                logger.info("Security config '%s' loaded from %s", field, source.value)
            else:
                logger.debug("Config '%s' from %s", field, source.value)

    @property
    def sources(self) -> dict[str, ConfigSource]:
        """Get copy of source tracking dict."""
        return self._sources.copy()

    @property
    def files_read(self) -> list[tuple[Path, str]]:
        """Copy of the YAML files the last resolve() loaded, lowest precedence first, with layer labels."""
        return self._files_read.copy()
