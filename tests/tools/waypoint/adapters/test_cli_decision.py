from __future__ import annotations

import re
from pathlib import Path

import waypoint
from buvis.pybase.manifest import ToolManifest
from waypoint.adapters.cli import cli


class TestCliScaffold:
    def test_help_exits_zero_and_shows_usage(self, runner):
        result = runner.invoke(cli, ["--help"])

        assert result.exit_code == 0, result.output
        assert "Usage:" in result.output
        assert "--version" in result.output

    def test_version_exits_zero_and_prints_a_version_number(self, runner):
        result = runner.invoke(cli, ["--version"])

        assert result.exit_code == 0, result.output
        assert re.search(r"\d+\.\d+", result.output)

    def test_unknown_option_is_rejected(self, runner):
        result = runner.invoke(cli, ["--versions-of-nothing"])

        assert result.exit_code == 2
        assert "--versions-of-nothing" in result.output

    def test_help_names_no_example_command(self, runner):
        result = runner.invoke(cli, ["--help"])

        assert result.exit_code == 0, result.output
        assert not re.search(r"^\s+example\b", result.output, re.MULTILINE)

    def test_example_command_is_rejected(self, runner):
        result = runner.invoke(cli, ["example"])

        assert result.exit_code == 2
        assert "No such command" in result.output


class TestManifest:
    def test_manifest_offers_cli_and_no_other_interface(self):
        manifest = ToolManifest.from_toml(Path(waypoint.__file__).parent / "manifest.toml")

        assert manifest.name == "waypoint"
        assert manifest.module_name == "waypoint"
        assert manifest.interfaces == {"cli": True, "rest": False, "tui": False, "web": False}

    def test_manifest_lists_only_the_decision_command(self):
        manifest = ToolManifest.from_toml(Path(waypoint.__file__).parent / "manifest.toml")

        assert manifest.commands == {"decision": "Ask the person a question and get the reply"}
