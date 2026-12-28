from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import ClassVar

import pytest
from buvis.pybase.configuration import ConfigurationError
from buvis.pybase.configuration.resolver import (
    ConfigResolver,
    _extract_tool_name,
)
from buvis.pybase.configuration.settings import GlobalSettings
from pydantic import BaseModel, Field, ValidationError
from pydantic_settings import SettingsConfigDict


class TestExtractToolName:
    def test_global_settings_prefix_returns_none(self) -> None:
        assert _extract_tool_name("BUVIS_") is None

    def test_photo_prefix_returns_photo(self) -> None:
        assert _extract_tool_name("BUVIS_PHOTO_") == "photo"

    def test_hcm_tools_prefix_returns_hcm_tools(self) -> None:
        assert _extract_tool_name("BUVIS_HCM_TOOLS_") == "hcm_tools"

    def test_empty_string_returns_none(self) -> None:
        assert _extract_tool_name("") is None

    def test_invalid_pattern_returns_none(self) -> None:
        assert _extract_tool_name("INVALID_PREFIX_") is None


class TestConfigResolverResolve:
    def test_resolve_applies_cli_overrides(self) -> None:
        """CLI overrides are applied to settings."""
        overrides = {"debug": True, "log_level": "DEBUG"}
        resolver = ConfigResolver()

        settings = resolver.resolve(GlobalSettings, cli_overrides=overrides)

        assert settings.debug is True
        assert settings.log_level == "DEBUG"

    def test_resolve_sets_config_dir_env(self, monkeypatch) -> None:
        """config_dir is set during resolve but restored afterward."""
        monkeypatch.delenv("BUVIS_CONFIG_DIR", raising=False)

        resolver = ConfigResolver()
        config_dir = "/tmp/buvis"
        resolver.resolve(GlobalSettings, config_dir=config_dir)

        # Env var should be removed after resolve (wasn't set before)
        assert "BUVIS_CONFIG_DIR" not in os.environ

    def test_resolve_restores_original_config_dir(self, monkeypatch) -> None:
        """config_dir restores original env var value after resolve."""
        monkeypatch.setenv("BUVIS_CONFIG_DIR", "/original/path")

        resolver = ConfigResolver()
        resolver.resolve(GlobalSettings, config_dir="/tmp/override")

        assert os.environ["BUVIS_CONFIG_DIR"] == "/original/path"

    def test_resolve_without_config_dir_leaves_env_unchanged(self, monkeypatch) -> None:
        """resolve() without config_dir doesn't modify env var."""
        monkeypatch.setenv("BUVIS_CONFIG_DIR", "/existing")

        resolver = ConfigResolver()
        resolver.resolve(GlobalSettings)

        assert os.environ["BUVIS_CONFIG_DIR"] == "/existing"


class _CwdOptInSettings(GlobalSettings):
    config_include_cwd: ClassVar[bool] = True


class TestWorkingDirectoryLayer:
    """The working directory is a config layer only for a settings class that opts in."""

    @pytest.fixture
    def cwd_config(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        home = tmp_path / "home"
        work = tmp_path / "work"
        home.mkdir()
        work.mkdir()
        for name in [name for name in os.environ if name.upper().startswith("BUVIS_")]:
            monkeypatch.delenv(name)
        monkeypatch.setenv("HOME", str(home))
        monkeypatch.chdir(work)
        (work / "config.yaml").write_text("debug: true\n", encoding="utf-8")

    @pytest.mark.usefixtures("cwd_config")
    def test_resolver_ignores_a_config_file_in_the_working_directory(self) -> None:
        assert ConfigResolver().resolve(GlobalSettings).debug is False

    @pytest.mark.usefixtures("cwd_config")
    def test_settings_class_opts_in_to_the_working_directory_layer(self) -> None:
        assert ConfigResolver().resolve(_CwdOptInSettings).debug is True


class TestConfigResolverPrecedence:
    """Tests for CLI > ENV > YAML > Defaults precedence."""

    def test_cli_wins_when_all_sources_set(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """CLI overrides take precedence over ENV and YAML."""
        config = tmp_path / "config.yaml"
        config.write_text("debug: false\nlog_level: WARNING\n")
        monkeypatch.setenv("BUVIS_DEBUG", "false")
        monkeypatch.setenv("BUVIS_LOG_LEVEL", "ERROR")

        resolver = ConfigResolver()
        settings = resolver.resolve(
            GlobalSettings,
            config_path=config,
            cli_overrides={"debug": True, "log_level": "DEBUG"},
        )

        assert settings.debug is True
        assert settings.log_level == "DEBUG"

    def test_env_wins_when_no_cli(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """ENV overrides YAML when no CLI provided."""
        config = tmp_path / "config.yaml"
        config.write_text("debug: false\nlog_level: WARNING\n")
        monkeypatch.setenv("BUVIS_DEBUG", "true")
        monkeypatch.setenv("BUVIS_LOG_LEVEL", "ERROR")

        resolver = ConfigResolver()
        settings = resolver.resolve(GlobalSettings, config_path=config)

        assert settings.debug is True
        assert settings.log_level == "ERROR"

    def test_yaml_wins_when_no_cli_or_env(self, tmp_path: Path) -> None:
        """YAML overrides defaults when no CLI or ENV."""
        config = tmp_path / "config.yaml"
        config.write_text("debug: true\nlog_level: WARNING\n")

        resolver = ConfigResolver()
        settings = resolver.resolve(GlobalSettings, config_path=config)

        assert settings.debug is True
        assert settings.log_level == "WARNING"

    def test_default_used_when_only_default(self) -> None:
        """Defaults used when no other sources set values."""
        resolver = ConfigResolver()

        settings = resolver.resolve(GlobalSettings)

        assert settings.debug is False
        assert settings.log_level == "INFO"

    def test_cli_none_falls_through(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """CLI=None falls through to ENV value."""
        config = tmp_path / "config.yaml"
        config.write_text("debug: false\n")
        monkeypatch.setenv("BUVIS_DEBUG", "true")

        resolver = ConfigResolver()
        settings = resolver.resolve(
            GlobalSettings,
            config_path=config,
            cli_overrides={"debug": None},
        )

        # None in CLI means "not provided", so ENV wins
        assert settings.debug is True


class _FooSettings(GlobalSettings):
    model_config = SettingsConfigDict(
        env_prefix="BUVIS_FOO_",
        env_nested_delimiter="__",
        case_sensitive=False,
        frozen=True,
        extra="forbid",
    )


_ADAPTERS_YAML = "adapters: {jira: {server: https://yaml.example, token: T}, other: {k: v}}\n"


class TestNestedEnvOverlay:
    """A nested env variable overrides only the key it names."""

    @pytest.fixture(autouse=True)
    def _isolate(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        for name in list(os.environ):
            if name.upper().startswith("BUVIS_"):
                monkeypatch.delenv(name)
        monkeypatch.setenv("HOME", str(tmp_path / "home"))
        monkeypatch.chdir(tmp_path)

    def test_nested_env_for_one_adapter_key_keeps_yaml_siblings(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        config = tmp_path / "config.yaml"
        config.write_text(_ADAPTERS_YAML)
        monkeypatch.setenv("BUVIS_FOO_ADAPTERS__JIRA__SERVER", "http://127.0.0.1:2")

        settings = ConfigResolver().resolve(_FooSettings, config_path=config)

        assert settings.adapters == {"jira": {"server": "http://127.0.0.1:2", "token": "T"}, "other": {"k": "v"}}

    def test_nested_env_keeps_numeric_yaml_key_beside_matched_key(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        config = tmp_path / "config.yaml"
        config.write_text("adapters: {jira: {ports: {8080: keep, Primary: old}}}\n")
        monkeypatch.setenv("BUVIS_FOO_ADAPTERS__JIRA__PORTS__PRIMARY", "new")

        settings = ConfigResolver().resolve(_FooSettings, config_path=config)

        assert settings.adapters["jira"]["ports"] == {8080: "keep", "Primary": "new"}

    def test_whole_field_env_still_replaces_the_yaml_value(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        config = tmp_path / "config.yaml"
        config.write_text(_ADAPTERS_YAML)
        monkeypatch.setenv("BUVIS_FOO_ADAPTERS", '{"jira": {"server": "x"}}')

        settings = ConfigResolver().resolve(_FooSettings, config_path=config)

        assert settings.adapters == {"jira": {"server": "x"}}

    def test_nested_env_mapping_replaces_only_the_named_adapter(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        config = tmp_path / "config.yaml"
        config.write_text(_ADAPTERS_YAML)
        monkeypatch.setenv("BUVIS_FOO_ADAPTERS__JIRA", '{"server": "x"}')

        settings = ConfigResolver().resolve(_FooSettings, config_path=config)

        assert settings.adapters == {"jira": {"server": "x"}, "other": {"k": "v"}}

    def test_missing_path_in_parsed_env_keeps_the_env_field(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        class Connection(BaseModel):
            server: str = "default"
            port: int = 80

        class Settings(_FooSettings):
            connection: Connection = Connection()

        config = tmp_path / "config.yaml"
        config.write_text("connection: {server: yaml, port: 8080}\n")
        monkeypatch.setenv("BUVIS_FOO_CONNECTION__SERVER", "env")
        # Pydantic drops this unknown key from the parsed Connection.
        monkeypatch.setenv("BUVIS_FOO_CONNECTION__UNKNOWN", "ignored")

        settings = ConfigResolver().resolve(Settings, config_path=config)

        assert settings.connection == Connection(server="env", port=80)

    def test_unmatched_nested_env_warns_with_the_field_name_and_no_values(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        class Connection(BaseModel):
            server: str = "default"
            port: int = 80

        class Settings(_FooSettings):
            connection: Connection = Connection()

        config = tmp_path / "config.yaml"
        config.write_text("connection: {server: yaml, port: 8080}\n")
        monkeypatch.setenv("BUVIS_FOO_CONNECTION__SERVER", "env")
        monkeypatch.setenv("BUVIS_FOO_CONNECTION__UNKNOWN", "secret-value")

        with caplog.at_level(logging.WARNING):
            ConfigResolver().resolve(Settings, config_path=config)

        warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
        assert any("connection" in message for message in warnings)
        assert not any("secret-value" in message for message in warnings)

    def test_yaml_override_on_a_field_with_an_alias_builds_the_model(self, tmp_path: Path) -> None:
        class Connection(BaseModel):
            server: str = "default"
            port: int = 80

        class Settings(_FooSettings):
            connection: Connection = Field(default=Connection(), alias="Conn")

        config = tmp_path / "config.yaml"
        config.write_text("connection: {server: yaml, port: 8080}\n")

        settings = ConfigResolver().resolve(Settings, config_path=config)

        assert settings.connection == Connection(server="yaml", port=8080)

    def test_nested_env_replaces_a_scalar_yaml_segment_with_a_mapping(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        config = tmp_path / "config.yaml"
        config.write_text("adapters: {jira: disabled, other: {k: v}}\n")
        monkeypatch.setenv("BUVIS_FOO_ADAPTERS__JIRA__SERVER", "env")

        settings = ConfigResolver().resolve(_FooSettings, config_path=config)

        assert settings.adapters == {"jira": {"server": "env"}, "other": {"k": "v"}}

    def test_whole_field_env_replaces_yaml_even_with_a_nested_variable(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        config = tmp_path / "config.yaml"
        config.write_text(_ADAPTERS_YAML)
        monkeypatch.setenv("BUVIS_FOO_ADAPTERS__JIRA__SERVER", "nested")
        monkeypatch.setenv("BUVIS_FOO_ADAPTERS", '{"jira": {"token": "whole"}}')

        settings = ConfigResolver().resolve(_FooSettings, config_path=config)

        assert settings.adapters == {"jira": {"server": "nested", "token": "whole"}}

    def test_cli_mapping_replaces_the_field_even_with_a_nested_env_variable(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        config = tmp_path / "config.yaml"
        config.write_text(_ADAPTERS_YAML)
        monkeypatch.setenv("BUVIS_FOO_ADAPTERS__JIRA__SERVER", "env")
        cli = {"other": {"k": "cli"}}

        settings = ConfigResolver().resolve(_FooSettings, config_path=config, cli_overrides={"adapters": cli})

        assert settings.adapters == cli


class TestValidationErrorHandling:
    """Tests for validation error handling in ConfigResolver."""

    def test_invalid_log_level_raises_config_error(self, tmp_path: Path) -> None:
        """Invalid log_level raises ConfigurationError with field path."""
        config = tmp_path / "config.yaml"
        config.write_text("log_level: INVALID\n")

        resolver = ConfigResolver()

        with pytest.raises(ConfigurationError) as exc_info:
            resolver.resolve(GlobalSettings, config_path=config)

        assert "log_level" in str(exc_info.value)

    def test_invalid_debug_type_raises_config_error(self, tmp_path: Path) -> None:
        """Invalid debug type raises ConfigurationError."""
        config = tmp_path / "config.yaml"
        config.write_text("debug: not_a_bool\n")

        resolver = ConfigResolver()

        with pytest.raises(ConfigurationError) as exc_info:
            resolver.resolve(GlobalSettings, config_path=config)

        assert "debug" in str(exc_info.value)

    def test_error_message_is_user_friendly(self, tmp_path: Path) -> None:
        """Error message contains 'Configuration validation failed'."""
        config = tmp_path / "config.yaml"
        config.write_text("log_level: INVALID\n")

        resolver = ConfigResolver()

        with pytest.raises(ConfigurationError) as exc_info:
            resolver.resolve(GlobalSettings, config_path=config)

        assert "Configuration validation failed" in str(exc_info.value)


class TestSecretMaskingInErrors:
    """Tests for secret masking in validation error messages."""

    def test_sensitive_field_error_masked(self) -> None:
        """Error on sensitive field shows 'invalid value (hidden)'."""
        from buvis.pybase.configuration.resolver import _format_validation_errors
        from pydantic import ValidationError
        from pydantic_settings import BaseSettings, SettingsConfigDict

        class TestSettings(BaseSettings):
            model_config = SettingsConfigDict(env_prefix="TEST_")
            api_key: int  # Will fail with string

        try:
            TestSettings(api_key="not_an_int")
        except ValidationError as e:
            result = _format_validation_errors(e)

        assert "api_key: invalid value (hidden)" in result
        assert "not_an_int" not in result

    def test_nested_sensitive_field_masked(self) -> None:
        """Error on nested sensitive field is masked."""
        from buvis.pybase.configuration.resolver import _format_validation_errors
        from pydantic import BaseModel, ValidationError
        from pydantic_settings import BaseSettings, SettingsConfigDict

        class DbConfig(BaseModel):
            password: int  # Will fail with string

        class TestSettings(BaseSettings):
            model_config = SettingsConfigDict(env_prefix="TEST_")
            database: DbConfig

        try:
            TestSettings(database={"password": "secret_value"})
        except ValidationError as e:
            result = _format_validation_errors(e)

        assert "invalid value (hidden)" in result
        assert "secret_value" not in result

    def test_non_sensitive_field_shows_message(self) -> None:
        """Error on non-sensitive field shows actual error message."""
        from buvis.pybase.configuration.resolver import _format_validation_errors
        from pydantic import ValidationError
        from pydantic_settings import BaseSettings, SettingsConfigDict

        class TestSettings(BaseSettings):
            model_config = SettingsConfigDict(env_prefix="TEST_")
            count: int

        try:
            TestSettings(count="not_a_number")
        except ValidationError as e:
            result = _format_validation_errors(e)

        assert "count:" in result
        assert "invalid value (hidden)" not in result


class TestSecurityConstraints:
    """Tests for security constraints in ConfigResolver."""

    def test_settings_immutable_after_resolve(self) -> None:
        """Settings are frozen and cannot be modified."""
        resolver = ConfigResolver()
        settings = resolver.resolve(GlobalSettings)

        with pytest.raises(ValidationError, match="frozen_instance"):
            settings.debug = True

    def test_settings_merged_from_yaml_are_frozen(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("BUVIS_FOO_DEBUG", raising=False)
        config = tmp_path / "config.yaml"
        config.write_text("debug: true\n")

        settings = ConfigResolver().resolve(_FooSettings, config_path=config)

        assert settings.debug is True
        with pytest.raises(ValidationError, match="frozen_instance"):
            settings.debug = False

    def test_fail_fast_validates_at_resolve(self, tmp_path: Path) -> None:
        """Validation happens at resolve(), not at field access."""
        config = tmp_path / "config.yaml"
        config.write_text("log_level: INVALID\n")

        resolver = ConfigResolver()

        # Error raised at resolve(), not when accessing log_level
        with pytest.raises(ConfigurationError):
            resolver.resolve(GlobalSettings, config_path=config)


class TestConfigSource:
    """Tests for ConfigSource enum."""

    def test_enum_values(self) -> None:
        """ConfigSource has correct string values."""
        from buvis.pybase.configuration import ConfigSource

        assert ConfigSource.DEFAULT.value == "default"
        assert ConfigSource.YAML.value == "yaml"
        assert ConfigSource.ENV.value == "env"
        assert ConfigSource.CLI.value == "cli"

    def test_enum_membership(self) -> None:
        """ConfigSource has exactly 4 members."""
        from buvis.pybase.configuration import ConfigSource

        assert len(ConfigSource) == 4


class TestConfigResolverSourceTracking:
    """Tests for source tracking in ConfigResolver."""

    def test_sources_populated_after_resolve(self) -> None:
        """sources dict populated for each field after resolve()."""
        resolver = ConfigResolver()
        resolver.resolve(GlobalSettings)

        assert "debug" in resolver.sources
        assert "log_level" in resolver.sources

    def test_cli_source_tracked(self) -> None:
        """CLI overrides tracked as ConfigSource.CLI."""
        from buvis.pybase.configuration import ConfigSource

        resolver = ConfigResolver()
        resolver.resolve(GlobalSettings, cli_overrides={"debug": True})

        assert resolver.sources["debug"] == ConfigSource.CLI

    def test_env_source_tracked(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """ENV values tracked as ConfigSource.ENV."""
        from buvis.pybase.configuration import ConfigSource

        monkeypatch.setenv("BUVIS_DEBUG", "true")

        resolver = ConfigResolver()
        resolver.resolve(GlobalSettings)

        assert resolver.sources["debug"] == ConfigSource.ENV

    def test_yaml_source_tracked(self, tmp_path: Path) -> None:
        """YAML values tracked as ConfigSource.YAML."""
        from buvis.pybase.configuration import ConfigSource

        config = tmp_path / "config.yaml"
        config.write_text("debug: true\n")

        resolver = ConfigResolver()
        resolver.resolve(GlobalSettings, config_path=config)

        assert resolver.sources["debug"] == ConfigSource.YAML

    def test_default_source_tracked(self) -> None:
        """Default values tracked as ConfigSource.DEFAULT."""
        from buvis.pybase.configuration import ConfigSource

        resolver = ConfigResolver()
        resolver.resolve(GlobalSettings)

        assert resolver.sources["debug"] == ConfigSource.DEFAULT
        assert resolver.sources["log_level"] == ConfigSource.DEFAULT

    def test_mixed_sources(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Different fields can have different sources."""
        from buvis.pybase.configuration import ConfigSource

        config = tmp_path / "config.yaml"
        config.write_text("log_level: WARNING\n")
        monkeypatch.setenv("BUVIS_DEBUG", "true")

        resolver = ConfigResolver()
        resolver.resolve(GlobalSettings, config_path=config)

        # debug from ENV, log_level from YAML
        assert resolver.sources["debug"] == ConfigSource.ENV
        assert resolver.sources["log_level"] == ConfigSource.YAML


class TestConfigResolverLogging:
    """Tests for DEBUG logging in ConfigResolver."""

    def test_log_sources_called(self, caplog: pytest.LogCaptureFixture) -> None:
        """DEBUG log entries created for each field."""
        import logging

        resolver = ConfigResolver()

        with caplog.at_level(logging.DEBUG):
            resolver.resolve(GlobalSettings)

        # Check field names logged
        assert "debug" in caplog.text
        assert "log_level" in caplog.text

    def test_source_tracking_logs_no_values(self, caplog: pytest.LogCaptureFixture) -> None:
        """Source tracking log messages contain field names but no values."""
        import logging

        resolver = ConfigResolver()

        with caplog.at_level(logging.DEBUG):
            resolver.resolve(GlobalSettings, cli_overrides={"debug": True})

        # Source tracking logs field name and source, not value
        source_logs = [r for r in caplog.records if "from cli" in r.message]
        assert len(source_logs) == 1
        assert "debug" in source_logs[0].message
        assert "True" not in source_logs[0].message


class TestConfigResolverSourcesProperty:
    """Tests for sources property."""

    def test_sources_returns_copy(self) -> None:
        """sources property returns defensive copy."""
        from buvis.pybase.configuration import ConfigSource

        resolver = ConfigResolver()
        resolver.resolve(GlobalSettings)

        sources_copy = resolver.sources
        sources_copy["debug"] = ConfigSource.CLI  # Modify copy

        # Original unchanged
        assert resolver.sources["debug"] == ConfigSource.DEFAULT

    def test_sources_empty_before_resolve(self) -> None:
        """sources is empty before resolve() called."""
        resolver = ConfigResolver()

        assert resolver.sources == {}


def _write_config(directory: Path, text: str = "debug: false\n", name: str = "config.yaml") -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(text, encoding="utf-8")
    return path


class TestConfigResolverFilesRead:
    """files_read reports each YAML file the last resolve() loaded, with its layer."""

    @pytest.fixture(autouse=True)
    def _isolate(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        for name in list(os.environ):
            if name.upper().startswith("BUVIS_"):
                monkeypatch.delenv(name)
        monkeypatch.setenv("HOME", str(tmp_path / "home"))
        monkeypatch.chdir(tmp_path)

    def test_files_read_lists_each_loaded_file_with_its_layer_lowest_first(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        home = tmp_path / "home"
        local = _write_config(home / ".local" / ".config" / "buvis")
        shared = _write_config(home / ".config" / "buvis")
        shared_second = _write_config(home / ".config" / "buvis", name="buvis.yaml")
        _write_config(home / ".config" / "buvis", name="config.yaml.bak")
        resolver = ConfigResolver()

        resolver.resolve(GlobalSettings)

        expected = [(shared, "shared"), (shared_second, "shared"), (local, "local")]
        assert resolver.files_read == expected

        override = _write_config(tmp_path / "override")
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(override.parent))
        resolver.resolve(GlobalSettings)

        assert resolver.files_read == [*expected, (override, "override")]

    def test_files_read_labels_config_dir_as_override_and_a_lookalike_cwd_as_cwd(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        env_dir = _write_config(tmp_path / "from-env").parent
        chosen = _write_config(tmp_path / "override")
        work = _write_config(tmp_path / "override-work")
        monkeypatch.chdir(work.parent)
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(env_dir))
        resolver = ConfigResolver()

        resolver.resolve(_CwdOptInSettings, config_dir=str(chosen.parent))

        labels = dict(resolver.files_read)
        assert labels[chosen] == "override"
        assert labels[work] == "cwd"
        assert env_dir / "config.yaml" not in labels

    def test_files_read_labels_a_relative_config_dir_as_override(self, tmp_path: Path) -> None:
        chosen = _write_config(tmp_path / "conf")
        resolver = ConfigResolver()

        resolver.resolve(GlobalSettings, config_dir="conf")

        assert [(path.resolve(), label) for path, label in resolver.files_read] == [(chosen.resolve(), "override")]

    def test_files_read_labels_an_explicit_config_file(self, tmp_path: Path) -> None:
        shared = _write_config(tmp_path / "home" / ".config" / "buvis")
        elsewhere = _write_config(tmp_path / "elsewhere", name="mine.yaml")
        resolver = ConfigResolver()

        resolver.resolve(GlobalSettings, config_path=elsewhere)
        assert resolver.files_read == [(elsewhere, "explicit")]

        resolver.resolve(GlobalSettings, config_path=shared)
        assert resolver.files_read == [(shared, "explicit")]

    def test_files_read_is_an_empty_copy_until_a_file_is_loaded(self, tmp_path: Path) -> None:
        resolver = ConfigResolver()
        assert resolver.files_read == []

        config = _write_config(tmp_path / "home" / ".config" / "buvis")
        resolver.resolve(GlobalSettings)
        resolver.files_read.clear()
        assert resolver.files_read == [(config, "shared")]

        config.unlink()
        resolver.resolve(GlobalSettings)
        assert resolver.files_read == []

    def test_files_read_keeps_the_files_loaded_before_a_failed_resolve(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        shared = _write_config(home / ".config" / "buvis")
        _write_config(home / ".local" / ".config" / "buvis", "debug: [unclosed\n")
        resolver = ConfigResolver()

        with pytest.raises(ConfigurationError):
            resolver.resolve(GlobalSettings)

        assert resolver.files_read == [(shared, "shared")]
