from __future__ import annotations

import re
from importlib.metadata import version
from pathlib import Path

import click
import pytest
import waypoint
from buvis.pybase.manifest import ToolManifest
from waypoint.adapters.cli import cli


class TestCliScaffold:
    def test_help_exits_zero_and_shows_usage(self, runner):
        result = runner.invoke(cli, ["--help"])

        assert result.exit_code == 0, result.output
        assert "Usage:" in result.output
        assert "--version" in result.output
        assert re.search(r"^\s+Worktree plans and agent decisions\.?$", result.output, re.MULTILINE)

    def test_version_exits_zero_and_prints_the_installed_package_version(self, runner):
        result = runner.invoke(cli, ["--version"])

        assert result.exit_code == 0, result.output
        assert result.output.strip() == f"buvis-gems, version {version('buvis-gems')}"

    @pytest.mark.parametrize("option", ["--versions-of-nothing", "--no-such-thing", "--example", "-Z"])
    def test_unknown_option_is_rejected(self, runner, option):
        result = runner.invoke(cli, [option])

        assert result.exit_code == 2
        assert "No such option" in result.output
        assert option in result.output

    def test_help_names_no_example_command(self, runner):
        result = runner.invoke(cli, ["--help"])

        assert result.exit_code == 0, result.output
        assert not re.search(r"^\s+example\b", result.output, re.MULTILINE)

    def test_group_has_no_command_other_than_decision(self):
        assert isinstance(cli, click.Group)
        assert set(cli.commands) <= {"decision"}

    def test_example_command_is_rejected(self, runner):
        result = runner.invoke(cli, ["example"])

        assert result.exit_code == 2
        assert "No such command 'example'" in result.output
        assert "example" not in cli.commands


class TestManifest:
    def test_manifest_offers_cli_and_no_other_interface(self):
        manifest = ToolManifest.from_toml(Path(waypoint.__file__).parent / "manifest.toml")

        assert manifest.name == "waypoint"
        assert manifest.module_name == "waypoint"
        assert manifest.interfaces == {"cli": True, "rest": False, "tui": False, "web": False}

    def test_manifest_describes_the_tool_and_its_requirements(self):
        manifest = ToolManifest.from_toml(Path(waypoint.__file__).parent / "manifest.toml")

        assert manifest.display_name == "Waypoint"
        assert manifest.description == "Worktree plans and agent decisions"
        assert manifest.category == "productivity"
        assert manifest.requirements == {"python": ">=3.11", "extras": []}

    def test_manifest_lists_only_the_decision_command(self):
        manifest = ToolManifest.from_toml(Path(waypoint.__file__).parent / "manifest.toml")

        assert manifest.commands == {"decision": "Ask the person a question and get the reply"}
        assert set(cli.commands) <= set(manifest.commands)
