from __future__ import annotations

import os
import sys
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

from bim.cli import SKILL_PATH, cli
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel import _core
from buvis.pybase.zettel.naive_timezone import get_naive_timezone, set_naive_timezone

if TYPE_CHECKING:
    from pathlib import Path

    import pytest
    from click.testing import CliRunner, Result


def _invoke_show_with_zone(
    runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, zone: str, events: list[tuple[str, str]]
) -> Result:
    """Run ``bim show`` with the zone env override; the patched command records the zone it saw."""
    for name in [name for name in os.environ if name.upper().startswith("BUVIS_BIM_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("BUVIS_BIM_ID_NAIVE_TIMEZONE", zone)
    note = tmp_path / "note.md"
    note.write_text("# Test")

    def run_show(*_args: object, **_kwargs: object) -> CommandResult:
        events.append(("work", get_naive_timezone().key))
        return CommandResult(success=True, output="# Note body")

    with (
        patch("bim.commands.show_note.show_note.CommandShowNote") as mock_cmd,
        patch("bim.dependencies.get_repo", return_value=MagicMock()),
        patch("bim.dependencies.get_formatter", return_value=MagicMock()),
    ):
        mock_cmd.return_value.execute.side_effect = run_show
        return runner.invoke(cli, ["show", str(note)])


def _spy_core_setter(monkeypatch: pytest.MonkeyPatch, events: list[tuple[str, str]], reject: str | None = None) -> None:
    """Record every core zone call; delegate to the real core unless the name is ``reject``."""
    original = _core.set_naive_timezone

    def spy(name: str) -> None:
        events.append(("core", name))
        if name == reject:
            raise ValueError(f"unknown timezone: {name}")
        original(name)

    monkeypatch.setattr(_core, "set_naive_timezone", spy)


def _refresh_child_script(directory: str) -> str:
    from bim.shared import query_presentation

    with patch("bim.shared.query_presentation.subprocess.Popen") as popen:
        query_presentation._start_cache_refresh(directory)
    argv = popen.call_args.args[0]
    assert argv[:2] == [sys.executable, "-c"]
    compile(argv[2], "<refresh-child>", "exec")
    return argv[2]


def _work_events(events: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return [event for event in events if event[0] == "work"]


def _flat(output: str) -> str:
    return " ".join(output.split())


class TestBimSkill:
    def test_skill_prints_bundled_skill_file_verbatim(self, runner) -> None:
        result = runner.invoke(cli, ["--skill"])
        assert result.exit_code == 0
        assert result.output == SKILL_PATH.read_text(encoding="utf-8")
        assert result.output.startswith("---\nname: bim\n")

    def test_skill_forbids_reading_notes_without_approval(self, runner) -> None:
        result = runner.invoke(cli, ["--skill"])
        assert "must not reach your session without\nthe user's explicit approval" in result.output
        assert "Read freely" not in result.output

    def test_help_points_agents_at_skill_flag(self, runner) -> None:
        result = runner.invoke(cli, ["--help"])
        assert result.exit_code == 0
        assert "bim --skill" in result.output


class TestBimCliHelp:
    def test_help(self, runner) -> None:
        result = runner.invoke(cli, ["--help"])
        assert result.exit_code == 0
        assert "CLI to BUVIS InfoMesh" in result.output

    def test_import_help(self, runner) -> None:
        result = runner.invoke(cli, ["import", "--help"])
        assert result.exit_code == 0
        assert "Import a note" in result.output

    def test_format_help(self, runner) -> None:
        result = runner.invoke(cli, ["format", "--help"])
        assert result.exit_code == 0
        assert "Format a note" in result.output

    def test_sync_help(self, runner) -> None:
        result = runner.invoke(cli, ["sync", "--help"])
        assert result.exit_code == 0
        assert "Synchronize note" in result.output

    def test_create_help(self, runner) -> None:
        result = runner.invoke(cli, ["create", "--help"])
        assert result.exit_code == 0
        assert "Create a new zettel" in result.output

    def test_query_help(self, runner) -> None:
        result = runner.invoke(cli, ["query", "--help"])
        assert result.exit_code == 0
        assert "Query zettels" in result.output

    def test_edit_help(self, runner) -> None:
        result = runner.invoke(cli, ["edit", "--help"])
        assert result.exit_code == 0
        assert "Edit zettel metadata" in result.output

    def test_archive_help(self, runner) -> None:
        result = runner.invoke(cli, ["archive", "--help"])
        assert result.exit_code == 0
        assert "Archive zettel" in result.output

    def test_show_help(self, runner) -> None:
        result = runner.invoke(cli, ["show", "--help"])
        assert result.exit_code == 0
        assert "Display zettel content" in result.output

    def test_delete_help(self, runner) -> None:
        result = runner.invoke(cli, ["delete", "--help"])
        assert result.exit_code == 0
        assert "Permanently delete" in result.output

    def test_serve_help(self, runner) -> None:
        result = runner.invoke(cli, ["serve", "--help"])
        assert result.exit_code == 0
        assert "Start web dashboard" in result.output

    def test_help_lists_all_subcommands(self, runner) -> None:
        result = runner.invoke(cli, ["--help"])
        assert result.exit_code == 0
        for cmd in ("import", "format", "sync", "create", "query", "edit", "archive", "show", "delete", "serve"):
            assert cmd in result.output


class TestBimNaiveTimezone:
    def test_unknown_zone_name_is_refused(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        for bad in ("Mars/Base", "Europe"):
            events: list[tuple[str, str]] = []
            result = _invoke_show_with_zone(runner, tmp_path, monkeypatch, bad, events)
            assert result.exit_code != 0
            assert bad in _flat(result.output)
            assert _work_events(events) == []
        assert "Mars/Base" not in _flat(result.output)

        events = []
        result = _invoke_show_with_zone(runner, tmp_path, monkeypatch, "America/Chicago", events)
        assert result.exit_code == 0, result.output
        assert events == [("work", "America/Chicago")]

    def test_id_naive_timezone_setting_reaches_core(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        events: list[tuple[str, str]] = []
        _spy_core_setter(monkeypatch, events)
        for zone in ("America/Chicago", "Australia/Sydney"):
            events.clear()
            result = _invoke_show_with_zone(runner, tmp_path, monkeypatch, zone, events)
            assert result.exit_code == 0, result.output
            assert ("core", zone) in events
            assert events.index(("core", zone)) < events.index(("work", zone))
            assert _work_events(events) == [("work", zone)]

        set_naive_timezone("America/Chicago")
        script = _refresh_child_script("/some/dir")
        assert "set_naive_timezone('America/Chicago')" in script
        assert script.index("set_naive_timezone('America/Chicago')") < script.index("refresh_cache(")
        assert "refresh_cache('/some/dir'" in script

        set_naive_timezone("Europe/Prague")
        script = _refresh_child_script("/other/dir")
        assert "set_naive_timezone('Europe/Prague')" in script
        assert script.index("set_naive_timezone('Europe/Prague')") < script.index("refresh_cache(")
        assert "America/Chicago" not in script
        assert "refresh_cache('/other/dir'" in script

    def test_core_zone_rejection_reports_startup_error(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        events: list[tuple[str, str]] = []
        _spy_core_setter(monkeypatch, events, reject="Asia/Tokyo")

        result = _invoke_show_with_zone(runner, tmp_path, monkeypatch, "Asia/Tokyo", events)

        assert result.exit_code != 0
        assert "unknown timezone: Asia/Tokyo" in _flat(result.output)
        assert ("core", "Asia/Tokyo") in events
        assert _work_events(events) == []

        events.clear()
        result = _invoke_show_with_zone(runner, tmp_path, monkeypatch, "Asia/Seoul", events)
        assert result.exit_code == 0, result.output
        assert events.index(("core", "Asia/Seoul")) < events.index(("work", "Asia/Seoul"))
        assert _work_events(events) == [("work", "Asia/Seoul")]
