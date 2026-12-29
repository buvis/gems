"""Tests for Click integration with BUVIS configuration."""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

import click
import pytest
from buvis.pybase.configuration import buvis_options, get_settings
from buvis.pybase.configuration.click_integration import (
    _ConsoleWarningHandler,
    _install_console_warning_bridge,
)
from buvis.pybase.configuration.settings import GlobalSettings
from click.testing import CliRunner, Result
from pydantic import BaseModel
from rich.markup import escape


@pytest.fixture
def runner() -> CliRunner:
    """Create Click test runner."""
    return CliRunner()


@pytest.fixture
def custom_settings_cls() -> type[GlobalSettings]:
    class CustomSettings(GlobalSettings):
        custom_field: str = "default"

    return CustomSettings


class TestBuvisOptionsHelp:
    """Tests for --help output."""

    def test_debug_option_in_help(self, runner: CliRunner) -> None:
        """--debug/--no-debug appears in help."""

        @click.command()
        @buvis_options
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--help"])

        assert "--debug" in result.output
        assert "--no-debug" in result.output

    def test_log_level_option_in_help(self, runner: CliRunner) -> None:
        """--log-level appears in help with choices."""

        @click.command()
        @buvis_options
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--help"])

        assert "--log-level" in result.output
        assert "debug" in result.output.lower()

    def test_config_dir_option_in_help(self, runner: CliRunner) -> None:
        """--config-dir appears in help."""

        @click.command()
        @buvis_options
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--help"])

        assert "--config-dir" in result.output

    def test_config_option_in_help(self, runner: CliRunner) -> None:
        """--config appears in help."""

        @click.command()
        @buvis_options
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--help"])

        assert "--config" in result.output


class TestBuvisOptionsContextInjection:
    """Tests for settings injection into context."""

    def test_settings_injected_into_context(self, runner: CliRunner) -> None:
        """Settings object exists in ctx.obj['settings']."""
        captured_settings = []

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            captured_settings.append(ctx.obj.get("settings"))

        runner.invoke(cmd, [])

        assert len(captured_settings) == 1
        assert isinstance(captured_settings[0], GlobalSettings)

    def test_default_settings_values(self, runner: CliRunner) -> None:
        """Default settings have expected values."""
        captured_settings = []

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            captured_settings.append(ctx.obj["settings"])

        runner.invoke(cmd, [])

        settings = captured_settings[0]
        assert settings.debug is False
        assert settings.log_level == "INFO"


class TestBuvisOptionsCLIOverrides:
    """Tests for CLI option overrides."""

    def test_debug_flag_overrides_default(self, runner: CliRunner) -> None:
        """--debug sets debug=True."""
        captured_settings = []

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            captured_settings.append(ctx.obj["settings"])

        runner.invoke(cmd, ["--debug"])

        assert captured_settings[0].debug is True

    def test_no_debug_flag(self, runner: CliRunner) -> None:
        """--no-debug sets debug=False."""
        captured_settings = []

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            captured_settings.append(ctx.obj["settings"])

        runner.invoke(cmd, ["--no-debug"])

        assert captured_settings[0].debug is False

    def test_log_level_override(self, runner: CliRunner) -> None:
        """--log-level sets log_level."""
        captured_settings = []

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            captured_settings.append(ctx.obj["settings"])

        runner.invoke(cmd, ["--log-level", "DEBUG"])

        assert captured_settings[0].log_level == "DEBUG"

    def test_log_level_critical(self, runner: CliRunner) -> None:
        """--log-level CRITICAL is accepted."""
        captured_settings = []

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            captured_settings.append(ctx.obj["settings"])

        result = runner.invoke(cmd, ["--log-level", "CRITICAL"])

        assert result.exit_code == 0
        assert captured_settings[0].log_level == "CRITICAL"


class TestLogSettingsTakeEffect:
    """--debug and log_level change what the logging module prints, for one command."""

    @staticmethod
    def _invoke(runner: CliRunner, args: list[str]) -> Result:
        @click.command()
        @buvis_options
        def cmd() -> None:
            probe = logging.getLogger("probe.tool")
            probe.debug("debug-probe-7c1e")
            probe.info("info-probe-7c1e")

        return runner.invoke(cmd, args)

    def test_no_log_output_unless_asked(self, runner: CliRunner) -> None:
        assert "debug-probe-7c1e" in self._invoke(runner, ["--debug"]).stderr
        result = self._invoke(runner, [])

        assert result.exit_code == 0
        assert "probe-7c1e" not in result.output

    @pytest.mark.parametrize("args", [["--debug"], ["--log-level", "debug"]])
    def test_debug_records_print_on_stderr_not_stdout(self, runner: CliRunner, args: list[str]) -> None:
        result = self._invoke(runner, args)

        assert result.exit_code == 0
        assert "probe.tool: debug-probe-7c1e" in result.stderr
        assert "probe-7c1e" not in result.stdout

    def test_log_level_from_a_config_file_sets_the_threshold(self, runner: CliRunner, tmp_path: Path) -> None:
        (tmp_path / "config.yaml").write_text("log_level: info\n")

        result = self._invoke(runner, ["--config-dir", str(tmp_path)])

        assert "info-probe-7c1e" in result.stderr
        assert "debug-probe-7c1e" not in result.stderr

    def test_root_logger_is_restored_after_the_command(self, runner: CliRunner) -> None:
        root = logging.getLogger()
        before = (root.level, list(root.handlers))

        result = self._invoke(runner, ["--debug"])
        assert "debug-probe-7c1e" in result.stderr

        assert (root.level, list(root.handlers)) == before

    def test_config_warning_is_not_printed_twice_under_debug(self, runner: CliRunner) -> None:
        @click.command()
        @buvis_options
        def cmd() -> None:
            logging.getLogger("probe.tool").debug("debug-probe-7c1e")
            logging.getLogger("buvis.pybase.configuration.loader").warning("twice-probe-4d2a")

        result = runner.invoke(cmd, ["--debug"])

        assert "debug-probe-7c1e" in result.stderr
        assert result.stderr.count("twice-probe-4d2a") == 1

    def test_debug_record_with_a_long_path_is_not_hard_wrapped(self, runner: CliRunner) -> None:
        path = "/tmp/" + 285 * "a" + "/bad.yaml/"
        assert len(path) == 300

        @click.command()
        @buvis_options
        def cmd() -> None:
            logging.getLogger("probe.tool").debug("template %s", path)

        result = runner.invoke(cmd, ["--debug"])

        assert result.exit_code == 0
        assert f"DEBUG    probe.tool: template {path}" in result.stderr.splitlines()
        assert path not in result.stdout

    @staticmethod
    def _isolate_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        for name in list(os.environ):
            if name.upper().startswith("BUVIS_"):
                monkeypatch.delenv(name)
        monkeypatch.setenv("BUVIS_DEV_MODE", "1")
        home = tmp_path / "home"
        home.mkdir()
        monkeypatch.setenv("HOME", str(home))
        monkeypatch.chdir(tmp_path)
        return home

    @staticmethod
    def _config_records(stderr: str) -> list[str]:
        return [line for line in stderr.splitlines() if "config file read" in line]

    def test_isolated_config_keeps_the_auto_update_guard(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Without the guard these tests query PyPI and can upgrade the dev venv."""
        self._isolate_config(tmp_path, monkeypatch)

        with patch("buvis.pybase.updater.detect_installer", side_effect=RuntimeError) as detect_installer:
            result = self._invoke(runner, ["--debug"])

        assert result.exit_code == 0
        detect_installer.assert_not_called()

    @pytest.mark.parametrize("flags", [["--debug"], ["--log-level", "debug"]])
    def test_debug_names_each_config_file_and_its_layer_on_stderr(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flags: list[str]
    ) -> None:
        home = self._isolate_config(tmp_path, monkeypatch)
        shared = home / ".config" / "buvis" / "config.yaml"
        shared.parent.mkdir(parents=True)
        shared.write_text("debug: false\n")
        override = tmp_path / "override" / "config.yaml"
        override.parent.mkdir()
        override.write_text("debug: false\n")

        result = self._invoke(runner, [*flags, "--config-dir", str(override.parent)])

        assert result.exit_code == 0
        prefix = "DEBUG    buvis.pybase.configuration.click_integration: config file read:"
        assert self._config_records(result.stderr) == [
            f"{prefix} {shared} (layer: shared)",
            f"{prefix} {override} (layer: override)",
        ]
        assert "config file read" not in result.stdout

    def test_debug_says_when_no_config_file_was_read(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self._isolate_config(tmp_path, monkeypatch)

        result = self._invoke(runner, ["--debug"])

        assert result.exit_code == 0
        assert self._config_records(result.stderr) == [
            "DEBUG    buvis.pybase.configuration.click_integration: no config file read"
        ]
        assert "config file read" not in result.stdout

    @pytest.mark.parametrize("flags", [[], ["--log-level", "info"]])
    @pytest.mark.parametrize("has_file", [True, False])
    def test_config_file_records_are_silent_without_debug(
        self,
        runner: CliRunner,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        has_file: bool,
        flags: list[str],
    ) -> None:
        self._isolate_config(tmp_path, monkeypatch)
        if has_file:
            (tmp_path / "config.yaml").write_text("debug: false\n")

        result = self._invoke(runner, [*flags, "--config-dir", str(tmp_path)])

        assert result.exit_code == 0
        assert "config file read" not in result.stdout + result.stderr

    def test_config_file_records_hold_no_config_values(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self._isolate_config(tmp_path, monkeypatch)
        (tmp_path / "config.yaml").write_text("adapters: {jira: {token: s3cret-7c1e}}\n")

        result = self._invoke(runner, ["--debug", "--config-dir", str(tmp_path)])

        assert result.exit_code == 0
        assert len(self._config_records(result.stderr)) == 1
        assert "s3cret-7c1e" not in result.stdout + result.stderr


class TestBuvisOptionsParameterized:
    """Tests for decorator invocation styles and custom settings."""

    def test_bare_decorator_works(self, runner: CliRunner) -> None:
        """@buvis_options without parentheses uses GlobalSettings."""
        captured = []

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            captured.append((ctx.obj["settings"], ctx.obj[GlobalSettings]))

        runner.invoke(cmd, [])

        settings, cached = captured[0]
        assert isinstance(settings, GlobalSettings)
        assert settings is cached

    def test_empty_parens_works(self, runner: CliRunner) -> None:
        """@buvis_options() without args still uses GlobalSettings."""
        captured = []

        @click.command()
        @buvis_options()
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            captured.append((ctx.obj["settings"], get_settings(ctx)))

        runner.invoke(cmd, [])

        settings, resolved = captured[0]
        assert isinstance(settings, GlobalSettings)
        assert settings is resolved

    def test_custom_settings_class(self, runner: CliRunner, custom_settings_cls: type[GlobalSettings]) -> None:
        """Custom settings class is used and includes custom_field."""
        captured = []

        @click.command()
        @buvis_options(settings_class=custom_settings_cls)
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            captured.append(ctx.obj[custom_settings_cls])

        runner.invoke(cmd, [])

        settings = captured[0]
        assert isinstance(settings, custom_settings_cls)
        assert settings.custom_field == "default"

    def test_settings_cached_by_class(self, runner: CliRunner, custom_settings_cls: type[GlobalSettings]) -> None:
        """Settings instance is stored by class key in ctx.obj."""
        captured = []

        @click.command()
        @buvis_options(settings_class=custom_settings_cls)
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            captured.append(ctx.obj[custom_settings_cls])

        runner.invoke(cmd, [])

        assert len(captured) == 1
        assert isinstance(captured[0], custom_settings_cls)

    def test_global_settings_backward_compat(self, runner: CliRunner) -> None:
        """Legacy ctx.obj['settings'] remains for GlobalSettings."""
        captured = []

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            captured.append((ctx.obj[GlobalSettings], ctx.obj["settings"]))

        runner.invoke(cmd, [])

        by_class, legacy = captured[0]
        assert isinstance(legacy, GlobalSettings)
        assert legacy is by_class

    def test_non_global_settings_no_legacy_key(
        self, runner: CliRunner, custom_settings_cls: type[GlobalSettings]
    ) -> None:
        """When using custom settings, ctx.obj['settings'] is not set."""
        captured = []

        @click.command()
        @buvis_options(settings_class=custom_settings_cls)
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            captured.append(ctx.obj[custom_settings_cls])
            captured.append("settings" in ctx.obj)

        runner.invoke(cmd, [])

        settings, legacy_present = captured
        assert isinstance(settings, custom_settings_cls)
        assert legacy_present is False


class TestBuvisOptionsConfigFile:
    """Tests for config file loading."""

    def test_config_file_loaded(self, runner: CliRunner, tmp_path: Path) -> None:
        """--config loads YAML file."""
        config = tmp_path / "config.yaml"
        config.write_text("debug: true\n")
        captured_settings = []

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            captured_settings.append(ctx.obj["settings"])

        runner.invoke(cmd, ["--config", str(config)])

        assert captured_settings[0].debug is True

    def test_cli_overrides_config_file(self, runner: CliRunner, tmp_path: Path) -> None:
        """CLI options override config file values."""
        config = tmp_path / "config.yaml"
        config.write_text("debug: true\nlog_level: ERROR\n")
        captured_settings = []

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            captured_settings.append(ctx.obj["settings"])

        runner.invoke(cmd, ["--config", str(config), "--no-debug"])

        assert captured_settings[0].debug is False
        assert captured_settings[0].log_level == "ERROR"


class TestGetSettings:
    """Tests for get_settings helper function."""

    def test_returns_settings_from_context(self, runner: CliRunner) -> None:
        """get_settings returns settings from ctx.obj."""
        captured = []

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            settings = get_settings(ctx)
            captured.append(settings)

        runner.invoke(cmd, [])

        assert len(captured) == 1
        assert isinstance(captured[0], GlobalSettings)

    def test_returns_same_object_as_context(self, runner: CliRunner) -> None:
        """get_settings returns identical object to ctx.obj['settings']."""
        captured = []

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            captured.append((ctx.obj["settings"], get_settings(ctx)))

        runner.invoke(cmd, [])

        assert captured[0][0] is captured[0][1]

    def test_raises_when_ctx_obj_none(self) -> None:
        """RuntimeError raised when ctx.obj is None."""
        from unittest.mock import MagicMock

        ctx = MagicMock(spec=click.Context)
        ctx.obj = None

        with pytest.raises(RuntimeError, match="buvis_options decorator not applied"):
            get_settings(ctx)

    def test_raises_when_settings_key_missing(self) -> None:
        """RuntimeError raised when 'settings' key missing."""
        from unittest.mock import MagicMock

        ctx = MagicMock(spec=click.Context)
        ctx.obj = {}

        with pytest.raises(RuntimeError, match="buvis_options decorator not applied"):
            get_settings(ctx)

    def test_raises_when_ctx_obj_has_other_keys(self) -> None:
        """RuntimeError raised when ctx.obj has other keys but not 'settings'."""
        from unittest.mock import MagicMock

        ctx = MagicMock(spec=click.Context)
        ctx.obj = {"other": "value"}

        with pytest.raises(RuntimeError, match="buvis_options decorator not applied"):
            get_settings(ctx)

    def test_returns_custom_settings_class(self, custom_settings_cls: type[GlobalSettings]) -> None:
        """get_settings returns requested custom settings instance."""
        from unittest.mock import MagicMock

        ctx = MagicMock(spec=click.Context)
        settings = custom_settings_cls()
        ctx.obj = {custom_settings_cls: settings}

        resolved = get_settings(ctx, custom_settings_cls)

        assert resolved is settings

    def test_raises_when_settings_class_not_in_context(self, custom_settings_cls: type[GlobalSettings]) -> None:
        """RuntimeError raised when requested class is missing in ctx.obj."""
        from unittest.mock import MagicMock

        ctx = MagicMock(spec=click.Context)
        ctx.obj = {GlobalSettings: GlobalSettings()}

        with pytest.raises(RuntimeError, match=custom_settings_cls.__name__):
            get_settings(ctx, custom_settings_cls)

    def test_error_message_includes_class_name(self, custom_settings_cls: type[GlobalSettings]) -> None:
        """Error message includes class name and decorator hint."""
        from unittest.mock import MagicMock

        ctx = MagicMock(spec=click.Context)
        ctx.obj = {}

        with pytest.raises(RuntimeError) as excinfo:
            get_settings(ctx, custom_settings_cls)

        message = str(excinfo.value)
        assert custom_settings_cls.__name__ in message
        assert f"@buvis_options(settings_class={custom_settings_cls.__name__})" in message


class TestClickIntegration:
    """Integration tests for Click group/subcommand settings inheritance."""

    def test_settings_inherited_in_subcommand(self, runner: CliRunner) -> None:
        """Settings from parent @buvis_options are accessible in subcommands."""

        @click.group()
        @buvis_options
        @click.pass_context
        def cli(ctx: click.Context) -> None:
            pass

        @cli.command()
        @click.pass_context
        def process(ctx: click.Context) -> None:
            s = get_settings(ctx)
            click.echo(f"debug={s.debug}")

        result = runner.invoke(cli, ["--debug", "process"])

        assert "debug=True" in result.output
        assert result.exit_code == 0

    def test_get_settings_returns_same_object_in_group_and_subcommand(self, runner: CliRunner) -> None:
        """get_settings returns identical object in group and subcommand (PRD #6)."""
        results: list[int] = []

        @click.group()
        @buvis_options
        @click.pass_context
        def cli(ctx: click.Context) -> None:
            results.append(id(get_settings(ctx)))

        @cli.command()
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            results.append(id(get_settings(ctx)))

        runner.invoke(cli, ["cmd"])

        assert len(results) == 2
        assert results[0] == results[1]  # Same object

    def test_settings_accessible_in_multiple_levels(self, runner: CliRunner) -> None:
        """Settings accessible at group and command level."""
        captured: list[str] = []

        @click.group()
        @buvis_options
        @click.pass_context
        def cli(ctx: click.Context) -> None:
            s = get_settings(ctx)
            captured.append(f"group={s.log_level}")

        @cli.command()
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            s = get_settings(ctx)
            captured.append(f"cmd={s.log_level}")

        runner.invoke(cli, ["--log-level", "DEBUG", "cmd"])

        assert "group=DEBUG" in captured
        assert "cmd=DEBUG" in captured

    def test_multiple_subcommands_share_settings(self, runner: CliRunner) -> None:
        """Multiple subcommands in same invocation share settings object."""
        captured_ids: list[int] = []

        @click.group(chain=True)
        @buvis_options
        @click.pass_context
        def cli(ctx: click.Context) -> None:
            pass

        @cli.command()
        @click.pass_context
        def cmd1(ctx: click.Context) -> None:
            captured_ids.append(id(get_settings(ctx)))

        @cli.command()
        @click.pass_context
        def cmd2(ctx: click.Context) -> None:
            captured_ids.append(id(get_settings(ctx)))

        runner.invoke(cli, ["cmd1", "cmd2"])

        assert len(captured_ids) == 2
        assert captured_ids[0] == captured_ids[1]


class TestConfigCreate:
    """Tests for --config-create option."""

    def test_config_create_in_help(self, runner: CliRunner) -> None:
        @click.command()
        @buvis_options
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--help"])
        assert "--config-create" in result.output
        assert "Generate YAML config template" in result.output

    def test_config_create_writes_file(self, runner: CliRunner, tmp_path: Path) -> None:
        output = tmp_path / "config.yaml"

        @click.command()
        @buvis_options
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--config-create", str(output)])
        assert result.exit_code == 0
        assert output.exists()
        assert "Config written to" in result.output

    def test_config_create_command_not_executed(self, runner: CliRunner, tmp_path: Path) -> None:
        output = tmp_path / "config.yaml"
        executed = []

        @click.command()
        @buvis_options
        def cmd() -> None:
            executed.append(True)

        result = runner.invoke(cmd, ["--config-create", str(output)])
        assert result.exit_code == 0
        assert len(executed) == 0  # Command body never runs

    def test_config_create_existing_file_error(self, runner: CliRunner, tmp_path: Path) -> None:
        existing = tmp_path / "config.yaml"
        existing.write_text("old")

        @click.command()
        @buvis_options
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--config-create", str(existing)])
        assert result.exit_code != 0
        assert "already exists" in result.output

    def test_config_create_uses_command_name(self, runner: CliRunner, tmp_path: Path) -> None:
        output = tmp_path / "config.yaml"

        @click.command(name="mycommand")
        @buvis_options
        def cmd() -> None:
            pass

        runner.invoke(cmd, ["--config-create", str(output)])
        content = output.read_text()
        assert "Configuration for mycommand" in content

    def test_config_create_with_custom_settings_class(self, runner: CliRunner, tmp_path: Path) -> None:
        class CustomAppSettings(BaseModel):
            custom_value: str = "test"
            api_key: str | None = None

        output = tmp_path / "config.yaml"

        @click.command()
        @buvis_options(settings_class=CustomAppSettings)
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--config-create", str(output)])
        assert result.exit_code == 0
        assert output.exists()
        assert "custom_value:" in output.read_text()


class TestFeedbackOption:
    """Tests for --feedback flag."""

    def test_feedback_option_in_help(self, runner: CliRunner) -> None:
        """--feedback appears in help output."""

        @click.command()
        @buvis_options
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--help"])

        assert "--feedback" in result.output

    @patch("buvis.pybase.configuration.click_integration.webbrowser.open", return_value=True)
    def test_feedback_opens_browser(self, mock_open: MagicMock, runner: CliRunner) -> None:
        """--feedback calls webbrowser.open with feedback URL."""

        @click.command()
        @buvis_options
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--feedback"])

        mock_open.assert_called_once()
        url = mock_open.call_args[0][0]
        assert "feedback.buvis.net" in url
        assert result.exit_code == 0

    @patch("buvis.pybase.configuration.click_integration.webbrowser.open", return_value=True)
    def test_feedback_url_contains_params(self, mock_open: MagicMock, runner: CliRunner) -> None:
        """Feedback URL contains project, tool, version, os, python params."""

        @click.command(name="mytool")
        @buvis_options
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--feedback"])

        url = mock_open.call_args[0][0]
        parsed = urlparse(url)
        params = parse_qs(parsed.query)
        assert params["project"] == ["buvis-gems"]
        assert params["tool"] == ["mytool"]
        assert "version" in params
        assert "os" in params
        assert "python" in params
        assert result.exit_code == 0

    @patch("buvis.pybase.configuration.click_integration.webbrowser.open", return_value=True)
    def test_feedback_command_not_executed(self, mock_open: MagicMock, runner: CliRunner) -> None:
        """Command body does not run when --feedback is passed."""
        executed = []

        @click.command()
        @buvis_options
        def cmd() -> None:
            executed.append(True)

        result = runner.invoke(cmd, ["--feedback"])

        assert len(executed) == 0
        assert result.exit_code == 0

    @patch("buvis.pybase.configuration.click_integration.webbrowser.open", return_value=False)
    def test_feedback_fallback_on_browser_failure(self, mock_open: MagicMock, runner: CliRunner) -> None:
        """URL is printed when browser fails to open."""

        @click.command()
        @buvis_options
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--feedback"])

        assert "Open this URL to submit feedback" in result.output
        assert "feedback.buvis.net" in result.output
        assert result.exit_code == 0


class TestAutoUpdateHook:
    """Tests for the parse_args-level auto-update hook installed by buvis_options."""

    @pytest.fixture(autouse=True)
    def no_ambient_auto_update(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A shell that exports BUVIS_AUTO_UPDATE=false must not decide these tests.

        Every test in this class patches the updater, so nothing real runs.
        """
        monkeypatch.delenv("BUVIS_AUTO_UPDATE", raising=False)

    @patch("buvis.pybase.updater.check_and_update", side_effect=RuntimeError("update failed"))
    def test_update_error_does_not_crash_cli(self, mock_update: MagicMock, runner: CliRunner) -> None:
        """CLI command executes normally even when check_and_update raises."""
        executed = []

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            executed.append(True)

        result = runner.invoke(cmd, [])

        assert mock_update.called
        assert len(executed) == 1
        assert result.exit_code == 0

    @patch("buvis.pybase.updater.check_and_update", side_effect=SystemExit(1))
    def test_update_system_exit_escapes_suppression_and_skips_command(
        self, mock_update: MagicMock, runner: CliRunner
    ) -> None:
        """A SystemExit from check_and_update is not swallowed by contextlib.suppress(Exception):
        the CLI exits with that status and the command body never runs."""
        executed = []

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            executed.append(True)

        result = runner.invoke(cmd, [])

        assert mock_update.called
        assert result.exit_code == 1
        assert executed == []

    @patch("buvis.pybase.updater.check_and_update")
    def test_check_runs_for_plain_invocation(self, mock_update: MagicMock, runner: CliRunner) -> None:
        """check_and_update fires for a normal command invocation."""

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            pass

        runner.invoke(cmd, [])

        mock_update.assert_called_once()

    @patch("buvis.pybase.updater.check_and_update")
    def test_check_runs_for_version_flag(self, mock_update: MagicMock, runner: CliRunner) -> None:
        """check_and_update fires before the --version eager callback exits."""
        executed = []

        @click.command()
        @buvis_options
        def cmd() -> None:
            executed.append(True)

        result = runner.invoke(cmd, ["--version"])

        mock_update.assert_called_once()
        assert "buvis-gems, version" in result.output
        assert len(executed) == 0
        assert result.exit_code == 0

    @patch("buvis.pybase.updater.check_and_update")
    def test_check_runs_for_help_flag(self, mock_update: MagicMock, runner: CliRunner) -> None:
        """check_and_update fires before the --help eager callback exits."""
        executed = []

        @click.command()
        @buvis_options
        def cmd() -> None:
            executed.append(True)

        result = runner.invoke(cmd, ["--help"])

        mock_update.assert_called_once()
        assert "Usage:" in result.output
        assert len(executed) == 0
        assert result.exit_code == 0

    @patch("buvis.pybase.updater.check_and_update")
    def test_check_runs_for_group_no_args(self, mock_update: MagicMock, runner: CliRunner) -> None:
        """check_and_update fires when a group is invoked without a subcommand (help fallback)."""

        @click.group()
        @buvis_options
        def cli() -> None:
            pass

        @cli.command()
        def sub() -> None:
            pass

        runner.invoke(cli, [])

        mock_update.assert_called_once()

    @patch("buvis.pybase.updater.check_and_update")
    def test_check_runs_once_for_group_and_subcommand(self, mock_update: MagicMock, runner: CliRunner) -> None:
        """check_and_update fires exactly once when a subcommand is invoked on a buvis group."""

        @click.group()
        @buvis_options
        def cli() -> None:
            pass

        @cli.command()
        def sub() -> None:
            pass

        result = runner.invoke(cli, ["sub"])

        assert result.exit_code == 0
        mock_update.assert_called_once()

    @patch("buvis.pybase.updater.check_and_update")
    def test_check_skipped_for_non_buvis_command(self, mock_update: MagicMock, runner: CliRunner) -> None:
        """Third-party commands without buvis_options are not affected by the patch."""

        @click.command()
        def cmd() -> None:
            pass

        runner.invoke(cmd, [])

        mock_update.assert_not_called()


class TestUpdateFlag:
    """Tests for the user-initiated --update flag."""

    def test_update_option_in_help(self, runner: CliRunner) -> None:
        @click.command()
        @buvis_options
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--help"])

        assert "--update" in result.output

    @patch("buvis.pybase.updater.force_update", return_value=0)
    @patch("buvis.pybase.updater.check_and_update")
    def test_update_flag_triggers_force_update(
        self, mock_passive: MagicMock, mock_force: MagicMock, runner: CliRunner
    ) -> None:
        executed: list[bool] = []

        @click.command()
        @buvis_options
        def cmd() -> None:
            executed.append(True)

        result = runner.invoke(cmd, ["--update"])

        mock_force.assert_called_once()
        assert isinstance(mock_force.call_args.args[0], GlobalSettings)
        assert result.exit_code == 0
        assert executed == []  # command body short-circuited

    @patch("buvis.pybase.updater.force_update", return_value=1)
    @patch("buvis.pybase.updater.check_and_update")
    def test_update_flag_propagates_nonzero_exit_code(
        self, mock_passive: MagicMock, mock_force: MagicMock, runner: CliRunner
    ) -> None:
        @click.command()
        @buvis_options
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--update"])

        mock_force.assert_called_once()
        assert result.exit_code == 1

    @patch("buvis.pybase.updater.force_update", return_value=0)
    @patch("buvis.pybase.updater.check_and_update")
    def test_update_flag_skips_passive_check(
        self, mock_passive: MagicMock, mock_force: MagicMock, runner: CliRunner
    ) -> None:
        """When --update is in argv, the passive auto-update check must not fire."""

        @click.command()
        @buvis_options
        def cmd() -> None:
            pass

        runner.invoke(cmd, ["--update"])

        mock_force.assert_called_once()
        mock_passive.assert_not_called()

    @patch("buvis.pybase.updater.force_update", return_value=0)
    @patch("buvis.pybase.updater.check_and_update")
    def test_update_flag_skips_passive_check_on_group(
        self, mock_passive: MagicMock, mock_force: MagicMock, runner: CliRunner
    ) -> None:
        @click.group()
        @buvis_options
        def cli() -> None:
            pass

        @cli.command()
        def sub() -> None:
            pass

        runner.invoke(cli, ["--update", "sub"])

        mock_force.assert_called_once()
        mock_passive.assert_not_called()

    @patch("buvis.pybase.updater.force_update", return_value=0)
    @patch("buvis.pybase.updater.check_and_update")
    def test_update_flag_works_after_subcommand(
        self, mock_passive: MagicMock, mock_force: MagicMock, runner: CliRunner
    ) -> None:
        """PRD: `dot status --update` must trigger update and not execute status."""
        executed: list[str] = []

        @click.group()
        @buvis_options
        def cli() -> None:
            pass

        @cli.command()
        def sub() -> None:
            executed.append("ran")

        result = runner.invoke(cli, ["sub", "--update"])

        mock_force.assert_called_once()
        mock_passive.assert_not_called()
        assert executed == []
        assert result.exit_code == 0

    @patch("buvis.pybase.updater.force_update", return_value=1)
    @patch("buvis.pybase.updater.check_and_update")
    def test_update_flag_after_subcommand_propagates_exit_code(
        self, mock_passive: MagicMock, mock_force: MagicMock, runner: CliRunner
    ) -> None:
        @click.group()
        @buvis_options
        def cli() -> None:
            pass

        @cli.command()
        def sub() -> None:
            pass

        result = runner.invoke(cli, ["sub", "--update"])

        mock_force.assert_called_once()
        assert result.exit_code == 1

    @patch("buvis.pybase.updater.force_update")
    @patch("buvis.pybase.updater.check_and_update")
    def test_double_dash_treats_update_as_positional(
        self, mock_passive: MagicMock, mock_force: MagicMock, runner: CliRunner
    ) -> None:
        """`tool sub -- --update` passes `--update` as positional; no update flow."""

        @click.group()
        @buvis_options
        def cli() -> None:
            pass

        @cli.command()
        @click.argument("args", nargs=-1)
        def sub(args: tuple[str, ...]) -> None:
            click.echo("|".join(args))

        result = runner.invoke(cli, ["sub", "--", "--update"])

        mock_force.assert_not_called()
        assert result.exit_code == 0
        assert "--update" in result.output

    @patch("buvis.pybase.updater.force_update")
    @patch("buvis.pybase.updater.check_and_update")
    def test_resilient_parsing_does_not_trigger_update(self, mock_passive: MagicMock, mock_force: MagicMock) -> None:
        """During resilient parsing (e.g. shell completion) no update side effects run."""

        @click.group()
        @buvis_options
        def cli() -> None:
            pass

        @cli.command()
        def sub() -> None:
            pass

        ctx = click.Context(cli, resilient_parsing=True)
        cli.parse_args(ctx, ["--update"])

        mock_force.assert_not_called()
        mock_passive.assert_not_called()

    @patch("buvis.pybase.updater.force_update", return_value=0)
    @patch("buvis.pybase.updater.check_and_update")
    def test_help_takes_precedence_over_update(
        self, mock_passive: MagicMock, mock_force: MagicMock, runner: CliRunner
    ) -> None:
        """`tool --help --update` shows help; update does not fire."""

        @click.group()
        @buvis_options
        def cli() -> None:
            pass

        @cli.command()
        def sub() -> None:
            pass

        result = runner.invoke(cli, ["--help", "--update"])

        mock_force.assert_not_called()
        assert "Usage:" in result.output
        assert result.exit_code == 0

    @patch("buvis.pybase.updater.force_update", return_value=0)
    @patch("buvis.pybase.updater.check_and_update")
    def test_version_takes_precedence_over_update(
        self, mock_passive: MagicMock, mock_force: MagicMock, runner: CliRunner
    ) -> None:
        """`tool --version --update` shows version; update does not fire."""

        @click.group()
        @buvis_options
        def cli() -> None:
            pass

        @cli.command()
        def sub() -> None:
            pass

        result = runner.invoke(cli, ["--version", "--update"])

        mock_force.assert_not_called()
        assert "buvis-gems, version" in result.output
        assert result.exit_code == 0

    @patch("buvis.pybase.updater.force_update", return_value=0)
    @patch("buvis.pybase.updater.check_and_update")
    def test_update_uses_custom_settings_class(
        self,
        mock_passive: MagicMock,
        mock_force: MagicMock,
        runner: CliRunner,
        custom_settings_cls: type[GlobalSettings],
    ) -> None:
        """`buvis_options(settings_class=CustomSettings)` routes --update through the custom class."""

        @click.command()
        @buvis_options(settings_class=custom_settings_cls)
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--update"])

        mock_force.assert_called_once()
        assert isinstance(mock_force.call_args.args[0], custom_settings_cls)
        assert result.exit_code == 0

    @patch("buvis.pybase.updater.force_update", return_value=0)
    @patch("buvis.pybase.updater.check_and_update")
    def test_update_with_malformed_settings_exits_cleanly(
        self, mock_passive: MagicMock, mock_force: MagicMock, runner: CliRunner
    ) -> None:
        """If settings instantiation raises, user sees a clean error; force_update not invoked."""

        class BrokenSettings(GlobalSettings):
            def __init__(self, **kw: object) -> None:
                raise ValueError("broken config")

        @click.command()
        @buvis_options(settings_class=BrokenSettings)
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--update"])

        mock_force.assert_not_called()
        assert "Configuration error" in result.output or "Configuration error" in (result.stderr or "")
        assert result.exit_code == 1

    @patch("buvis.pybase.updater.force_update")
    @patch("buvis.pybase.updater.check_and_update")
    def test_no_update_flag_still_runs_passive_check(
        self, mock_passive: MagicMock, mock_force: MagicMock, runner: CliRunner, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Baseline: without --update, the passive check still fires and force_update does not."""
        monkeypatch.delenv("BUVIS_AUTO_UPDATE", raising=False)

        @click.command()
        @buvis_options
        def cmd() -> None:
            pass

        runner.invoke(cmd, [])

        mock_force.assert_not_called()
        mock_passive.assert_called_once()


class TestBuvisOptionsConfigSelectionPublished:
    """buvis_options publishes the raw --config / --config-dir selection on ctx.obj (PRD 00084)."""

    def test_config_and_config_dir_none_when_absent(self, runner: CliRunner) -> None:
        """Both keys exist and are None when neither flag is given."""
        captured: list[dict[str, object]] = []

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            captured.append(dict(ctx.obj))

        result = runner.invoke(cmd, [])

        assert result.exit_code == 0
        assert captured[0]["config_dir"] is None
        assert captured[0]["config_path"] is None

    def test_config_path_published_from_flag(self, runner: CliRunner, tmp_path: Path) -> None:
        """--config FILE is published verbatim (resolved) on ctx.obj['config_path']."""
        cfg_file = tmp_path / "custom.yaml"
        cfg_file.write_text("debug: true\n")
        captured: list[dict[str, object]] = []

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            captured.append(dict(ctx.obj))

        result = runner.invoke(cmd, ["--config", str(cfg_file)])

        assert result.exit_code == 0
        # click.Path(resolve_path=True) resolves the value before the wrapper sees it.
        assert captured[0]["config_path"] == str(cfg_file.resolve())
        assert captured[0]["config_dir"] is None

    def test_config_dir_published_from_flag(self, runner: CliRunner, tmp_path: Path) -> None:
        """--config-dir DIR is published on ctx.obj['config_dir']."""
        captured: list[dict[str, object]] = []

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            captured.append(dict(ctx.obj))

        result = runner.invoke(cmd, ["--config-dir", str(tmp_path)])

        assert result.exit_code == 0
        assert captured[0]["config_dir"] == str(tmp_path.resolve())
        assert captured[0]["config_path"] is None

    def test_settings_entries_still_present(self, runner: CliRunner) -> None:
        """Publishing the selection is additive — the settings entries are untouched."""
        captured: list[dict[str, object]] = []

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            captured.append(dict(ctx.obj))

        result = runner.invoke(cmd, [])

        assert result.exit_code == 0
        assert isinstance(captured[0]["settings"], GlobalSettings)


class TestAutoUpdateHonoursResolvedSettings:
    """The auto-update check must honour the resolved settings' auto_update field,
    including a value that only comes from a YAML config file (not the environment)."""

    @patch("buvis.pybase.updater.check_and_update")
    def test_yaml_auto_update_false_skips_check(
        self, mock_update: MagicMock, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """auto_update: false in a YAML config file suppresses the check, with no env var set."""
        monkeypatch.delenv("BUVIS_AUTO_UPDATE", raising=False)
        config = tmp_path / "config.yaml"
        config.write_text("auto_update: false\n")

        @click.command()
        @buvis_options
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--config", str(config)])

        assert result.exit_code == 0
        mock_update.assert_not_called()

    @patch("buvis.pybase.updater.check_and_update")
    def test_yaml_auto_update_true_runs_check(
        self, mock_update: MagicMock, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """auto_update: true in a YAML config file still lets the check run."""
        monkeypatch.delenv("BUVIS_AUTO_UPDATE", raising=False)
        config = tmp_path / "config.yaml"
        config.write_text("auto_update: true\n")

        @click.command()
        @buvis_options
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--config", str(config)])

        assert result.exit_code == 0
        mock_update.assert_called_once()

    @patch("buvis.pybase.updater.check_and_update")
    def test_env_auto_update_false_skips_check_without_yaml(
        self, mock_update: MagicMock, runner: CliRunner, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Baseline regression: BUVIS_AUTO_UPDATE=false alone (no YAML file) still suppresses the check."""
        monkeypatch.setenv("BUVIS_AUTO_UPDATE", "false")

        @click.command()
        @buvis_options
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, [])

        assert result.exit_code == 0
        mock_update.assert_not_called()

    @patch("buvis.pybase.updater.check_and_update")
    def test_env_false_overrides_yaml_true(
        self, mock_update: MagicMock, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """BUVIS_AUTO_UPDATE=false still wins over a YAML file setting auto_update: true."""
        monkeypatch.setenv("BUVIS_AUTO_UPDATE", "false")
        config = tmp_path / "config.yaml"
        config.write_text("auto_update: true\n")

        @click.command()
        @buvis_options
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--config", str(config)])

        assert result.exit_code == 0
        mock_update.assert_not_called()

    @patch("buvis.pybase.updater.check_and_update")
    def test_config_resolution_failure_skips_check(
        self, mock_update: MagicMock, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When ConfigResolver.resolve raises ConfigurationError, the config error is reported
        (non-zero exit) and the update check never runs."""
        monkeypatch.delenv("BUVIS_AUTO_UPDATE", raising=False)
        config = tmp_path / "config.yaml"
        config.write_text("log_level: BOGUS\n")

        @click.command()
        @buvis_options
        def cmd() -> None:
            pass

        result = runner.invoke(cmd, ["--config", str(config)])

        assert result.exit_code == 1
        mock_update.assert_not_called()


class TestConsoleWarningBridge:
    """Tests for the console-warning bridge on the configuration logger."""

    def test_retired_twin_warning_renders_with_console_marker(self, runner: CliRunner, tmp_path: Path) -> None:
        """A retired *.local.yaml twin produces exactly one console-styled ⚠ warning line,
        not a bare logging-style line."""
        (tmp_path / "config.yaml").write_text("debug: true\n")
        (tmp_path / "config.local.yaml").write_text("debug: false\n")

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            pass

        result = runner.invoke(cmd, ["--config-dir", str(tmp_path)])

        marked = re.findall(r"⚠.*?Retired config file.*?is ignored; move its values to", result.output, re.DOTALL)
        assert len(marked) == 1
        assert result.output.count("Retired config file") == 1

    def test_retired_twin_warning_deduped_across_two_invocations(self, runner: CliRunner, tmp_path: Path) -> None:
        """Invoking the same command twice with the same twin fixture still only warns once
        in total across both invocations (per-process dedupe)."""
        (tmp_path / "config.yaml").write_text("debug: true\n")
        (tmp_path / "config.local.yaml").write_text("debug: false\n")

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            pass

        first = runner.invoke(cmd, ["--config-dir", str(tmp_path)])
        second = runner.invoke(cmd, ["--config-dir", str(tmp_path)])

        combined_output = first.output + second.output
        marked = re.findall(r"⚠.*?Retired config file.*?is ignored; move its values to", combined_output, re.DOTALL)
        assert len(marked) == 1

    def test_console_warning_handler_dedupes_repeated_real_logger_warning(self) -> None:
        """A message logged twice through the real configuration logger (not through
        a @cache-memoized warn function) is still deduped to one console line by the
        handler's own `_seen` tracking."""
        from buvis.pybase.adapters import console as console_module

        logger = logging.getLogger("buvis.pybase.configuration")
        for preexisting in [h for h in logger.handlers if isinstance(h, _ConsoleWarningHandler)]:
            logger.removeHandler(preexisting)

        try:
            _install_console_warning_bridge()
            with patch.object(console_module.err_console, "print") as mock_print:
                logger.warning("Skipping unsafe config path: %s", "/tmp/sentinel-path")
                logger.warning("Skipping unsafe config path: %s", "/tmp/sentinel-path")

            assert mock_print.call_count == 1
        finally:
            for installed in [h for h in logger.handlers if isinstance(h, _ConsoleWarningHandler)]:
                logger.removeHandler(installed)

    def test_retired_twin_warning_marked_with_debug_flag(self, runner: CliRunner, tmp_path: Path) -> None:
        """--debug does not bypass the console marker: still exactly one ⚠ line, no duplicate."""
        (tmp_path / "config.yaml").write_text("debug: true\n")
        (tmp_path / "config.local.yaml").write_text("debug: false\n")

        @click.command()
        @buvis_options
        @click.pass_context
        def cmd(ctx: click.Context) -> None:
            pass

        result = runner.invoke(cmd, ["--config-dir", str(tmp_path), "--debug"])

        marked = re.findall(r"⚠.*?Retired config file.*?is ignored; move its values to", result.output, re.DOTALL)
        assert len(marked) == 1
        assert result.output.count("Retired config file") == 1

    def test_handler_emit_dedupes_identical_message_but_not_distinct_ones(self) -> None:
        """_ConsoleWarningHandler.emit renders a new message once through the console
        adapter's stderr Rich console, escaped via rich.markup.escape and printed with
        soft_wrap=True (so a long single-line message is never wrapped), and does not
        suppress a distinct message text."""
        from buvis.pybase.adapters import console as console_module

        handler = _ConsoleWarningHandler()
        duplicate_a = logging.LogRecord("test.logger", logging.WARNING, __file__, 1, "dup [msg]", None, None)
        duplicate_b = logging.LogRecord("test.logger", logging.WARNING, __file__, 2, "dup [msg]", None, None)
        distinct = logging.LogRecord("test.logger", logging.WARNING, __file__, 3, "other [msg]", None, None)

        # patch.object on the live Console instance avoids unittest.mock.patch()'s dotted-string
        # resolution: "buvis.pybase.adapters.console.console" is importable both as the
        # ConsoleAdapter singleton attribute and as the console.py submodule itself, and
        # mock.patch()'s resolve_name prefers the (attribute-less) submodule.
        with patch.object(console_module.err_console, "print") as mock_print:
            handler.emit(duplicate_a)
            handler.emit(duplicate_b)
            handler.emit(distinct)

        assert mock_print.call_count == 2
        rendered = [call.args[0] for call in mock_print.call_args_list]
        assert rendered[0] == console_module.format_warning(escape("dup [msg]"))
        assert rendered[1] == console_module.format_warning(escape("other [msg]"))
        assert all(call.kwargs.get("soft_wrap") is True for call in mock_print.call_args_list)

    def test_warning_bridge_replaces_escape_bytes_before_printing(self) -> None:
        """Control characters are replaced before the dedupe check, so two messages
        that print the same line are printed once."""
        from buvis.pybase.adapters import console as console_module

        handler = _ConsoleWarningHandler()

        def record(msg: str, *args: object) -> logging.LogRecord:
            return logging.LogRecord("test.logger", logging.WARNING, __file__, 1, msg, args, None)

        with patch.object(console_module.err_console, "print") as mock_print:
            handler.emit(record("key '\x1b[2K\x1b[1ATRUDY-KEY'"))
            handler.emit(record("key '\x07[2K\x9b[1ATRUDY-KEY'"))
            handler.emit(record("path %s", "/tmp/\x1b[31mOTHER"))

        rendered = [call.args[0] for call in mock_print.call_args_list]
        assert all("\x1b" not in line for line in rendered)
        assert rendered == [
            console_module.format_warning(escape("key '?[2K?[1ATRUDY-KEY'")),
            console_module.format_warning(escape("path /tmp/?[31mOTHER")),
        ]

    def test_install_console_warning_bridge_is_idempotent(self) -> None:
        """Calling the installer twice attaches exactly one handler and leaves propagate True."""
        logger = logging.getLogger("buvis.pybase.configuration")
        original_handlers = list(logger.handlers)
        for preexisting in [h for h in logger.handlers if isinstance(h, _ConsoleWarningHandler)]:
            logger.removeHandler(preexisting)

        try:
            _install_console_warning_bridge()
            _install_console_warning_bridge()

            handlers = [h for h in logger.handlers if isinstance(h, _ConsoleWarningHandler)]
            assert len(handlers) == 1
            assert logger.propagate is True
        finally:
            logger.handlers = original_handlers
