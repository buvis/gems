from __future__ import annotations

import json
import os
import subprocess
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


_WORK_TARGETS = {
    "show": "bim.commands.show_note.show_note.CommandShowNote",
    "format": "bim.commands.format_note.format_note.CommandFormatNote",
}


def _invoke_with_zone(
    runner: CliRunner,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    zone: str | None,
    events: list[tuple[str, str]],
    subcommand: str = "show",
    config_zone: str | None = None,
) -> Result:
    """Run a cheap note subcommand with the zone from the env (``zone``) or a ``--config`` file.

    The patched command records the zone it saw when it ran.
    """
    for name in [name for name in os.environ if name.upper().startswith("BUVIS_BIM_")]:
        monkeypatch.delenv(name)
    if zone is not None:
        monkeypatch.setenv("BUVIS_BIM_ID_NAIVE_TIMEZONE", zone)
    options: list[str] = []
    if config_zone is not None:
        config = tmp_path / "buvis-bim.yaml"
        config.write_text(f"id_naive_timezone: {config_zone}\n", encoding="utf-8")
        options = ["--config", str(config)]
    note = tmp_path / "note.md"
    note.write_text("# Test")

    def run_work(*_args: object, **_kwargs: object) -> CommandResult:
        events.append(("work", get_naive_timezone().key))
        return CommandResult(success=True, output="# Note body")

    with (
        patch(_WORK_TARGETS[subcommand]) as mock_cmd,
        patch("bim.dependencies.get_repo", return_value=MagicMock()),
        patch("bim.dependencies.get_formatter", return_value=MagicMock()),
    ):
        mock_cmd.return_value.execute.side_effect = run_work
        return runner.invoke(cli, [*options, subcommand, str(note)])


def _spy_core_setter(
    monkeypatch: pytest.MonkeyPatch,
    events: list[tuple[str, str]],
    reject: str | None = None,
    error: Exception | None = None,
) -> None:
    """Record every core zone call; delegate to the real core unless the name is ``reject``.

    A rejected name raises ``error``, or the core's ValueError when ``error`` is None.
    """
    original = _core.set_naive_timezone

    def spy(name: str) -> None:
        events.append(("core", name))
        if name == reject:
            raise error if error is not None else ValueError(f"unknown timezone: {name}")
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


_FAKE_CORE_SITECUSTOMIZE = """\
import json, sys, types


def set_naive_timezone(name):
    print(json.dumps(["set", name]))


def refresh_cache(*args, **kwargs):
    print(json.dumps(["refresh", *args, *[list(item) for item in kwargs.items()]]))
    return ""


core = types.ModuleType("buvis.pybase.zettel._core")
core.set_naive_timezone = set_naive_timezone
core.refresh_cache = refresh_cache
sys.modules[core.__name__] = core
"""


def _run_refresh_child(tmp_path: Path, directory: str) -> list[tuple[object, ...]]:
    """Run the refresh child's ``python -c`` script against a fake core; return the core calls in order."""
    with patch("bim.shared.query_presentation.get_cache_path", return_value="/tmp/cache.bin"):
        script = _refresh_child_script(directory)
    fake_dir = tmp_path / "fake-core"
    fake_dir.mkdir(exist_ok=True)
    (fake_dir / "sitecustomize.py").write_text(_FAKE_CORE_SITECUSTOMIZE, encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(fake_dir)}
    child = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True, check=False)
    assert child.returncode == 0, child.stderr
    return [tuple(json.loads(line)) for line in child.stdout.splitlines() if line.strip()]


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

    def test_skill_requires_source_link_in_backmatter(self, runner) -> None:
        result = runner.invoke(cli, ["--skill"])
        assert result.exit_code == 0
        text = " ".join(result.output.split())
        assert "Every note made from source material links its original in the backmatter" in text
        assert "`web::` for a web page, `teams::` for a Teams message, `article::` for an archived article" in text
        assert "ask the user for it before you create the note" in text
        assert "`resources/<category>/` folder and link it from the backmatter" in text

    def test_skill_forbids_sources_section_in_body(self, runner) -> None:
        result = runner.invoke(cli, ["--skill"])
        assert result.exit_code == 0
        text = " ".join(result.output.split())
        assert "Never add a `Sources`, `References` or `Links` section to the body" in text
        assert 'use an inline Markdown link when the reader should go there now ("go to")' in text
        assert 'a footnote (`[^1]`) when it is further reading ("see more")' in text
        assert "not only in the body" not in text

    def test_skill_teaches_backmatter_option(self, runner) -> None:
        result = runner.invoke(cli, ["--skill"])
        assert result.exit_code == 0
        text = " ".join(result.output.split())
        assert "`--backmatter key=value` (repeatable) writes `- key:: value` after a `---` rule on any template" in text
        assert "`--backmatter web=https://...` for a web page" in text
        assert "`--backmatter teams=https://...` for a Teams message" in text
        assert "The value is written as given." in text
        assert "Never hand-write the rule into `--body-file`" in text
        assert "A key the template does not ask for fails with `template '<name>' has no question '<key>'`." in text
        assert "bim edit PATH --backmatter web=https://example.com/post" in text
        assert "`--backmatter key=value` sets a backmatter field and replaces its values." in text
        assert "Backmatter: on `note`, end the `--body-file` with a line `---`" not in text
        assert "other templates have no `web` answer" not in text

    def test_skill_teaches_backmatter_add_and_del(self, runner) -> None:
        result = runner.invoke(cli, ["--skill"])
        assert result.exit_code == 0
        text = " ".join(result.output.split())
        assert "`--backmatter-add key=value` adds a value that the field does not hold yet" in text
        assert "`--backmatter-del key` removes the field" in text
        assert "Use one kind of change per call" in text

    def test_skill_says_format_without_output_changes_nothing(self, runner) -> None:
        result = runner.invoke(cli, ["--skill"])
        assert result.exit_code == 0
        text = " ".join(result.output.split())
        assert "`bim format PATH -o PATH`" in text
        assert "`bim format PATH` alone only prints the formatted note and changes nothing" in text
        assert (
            "With two or more notes (several paths, or a query that matches more than one) "
            "`bim format` rewrites every note in place and ignores `-o`"
        ) in text
        assert "run `bim format PATH` to normalise" not in text

    def test_skill_teaches_section_option_and_resources(self, runner) -> None:
        result = runner.invoke(cli, ["--skill"])
        assert result.exit_code == 0
        text = " ".join(result.output.split())
        assert "`--section NAME=FILE` (repeatable) replaces the template text of the section" in text
        assert "The JSON reports the folder path as `resources`." in text
        assert "Add `extends: <name>` to keep the bundled template" in text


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
            result = _invoke_with_zone(runner, tmp_path, monkeypatch, bad, events)
            assert result.exit_code != 0
            assert bad in _flat(result.output)
            assert _work_events(events) == []
        assert "Mars/Base" not in _flat(result.output)

        events = []
        result = _invoke_with_zone(runner, tmp_path, monkeypatch, "America/Chicago", events)
        assert result.exit_code == 0, result.output
        assert events == [("work", "America/Chicago")]

    def test_id_naive_timezone_setting_reaches_core(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        events: list[tuple[str, str]] = []
        _spy_core_setter(monkeypatch, events)
        runs = (
            ("show", "America/Chicago"),
            ("show", "Australia/Sydney"),
            ("format", "America/Chicago"),
            ("format", "Pacific/Auckland"),
        )
        for subcommand, zone in runs:
            events.clear()
            result = _invoke_with_zone(runner, tmp_path, monkeypatch, zone, events, subcommand)
            assert result.exit_code == 0, f"{subcommand}: {result.output}"
            assert ("core", zone) in events, subcommand
            assert events.index(("core", zone)) < events.index(("work", zone)), subcommand
            assert _work_events(events) == [("work", zone)], subcommand

        set_naive_timezone("America/Chicago")
        assert _run_refresh_child(tmp_path, "/some/dir") == [
            ("set", "America/Chicago"),
            ("refresh", "/some/dir", "/tmp/cache.bin"),
        ]
        set_naive_timezone("Europe/Prague")
        assert _run_refresh_child(tmp_path, "/other/dir") == [
            ("set", "Europe/Prague"),
            ("refresh", "/other/dir", "/tmp/cache.bin"),
        ]

    def test_id_naive_timezone_from_config_file_reaches_core(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        events: list[tuple[str, str]] = []
        _spy_core_setter(monkeypatch, events)

        result = _invoke_with_zone(runner, tmp_path, monkeypatch, None, events, config_zone="Asia/Tokyo")

        assert result.exit_code == 0, result.output
        assert ("core", "Asia/Tokyo") in events
        assert events.index(("core", "Asia/Tokyo")) < events.index(("work", "Asia/Tokyo"))
        assert _work_events(events) == [("work", "Asia/Tokyo")]

    def test_stale_core_reports_rebuild_error_without_traceback(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        events: list[tuple[str, str]] = []
        stale = RuntimeError("buvis.pybase.zettel._core is stale: rebuild it (no set_naive_timezone)")
        _spy_core_setter(monkeypatch, events, reject="Asia/Tokyo", error=stale)

        result = _invoke_with_zone(runner, tmp_path, monkeypatch, "Asia/Tokyo", events)

        output = _flat(result.output)
        assert result.exit_code != 0
        assert not isinstance(result.exception, RuntimeError), "the stale-core error escaped the console"
        assert "rebuild" in output
        assert "unknown timezone" not in output
        assert "Traceback" not in output
        assert ("core", "Asia/Tokyo") in events
        assert _work_events(events) == []

    def test_core_zone_rejection_reports_startup_error(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        events: list[tuple[str, str]] = []
        _spy_core_setter(monkeypatch, events, reject="Asia/Tokyo")

        result = _invoke_with_zone(runner, tmp_path, monkeypatch, "Asia/Tokyo", events)

        assert result.exit_code != 0
        assert "unknown timezone: Asia/Tokyo" in _flat(result.output)
        assert ("core", "Asia/Tokyo") in events
        assert _work_events(events) == []

        events.clear()
        result = _invoke_with_zone(runner, tmp_path, monkeypatch, "Asia/Seoul", events)
        assert result.exit_code == 0, result.output
        assert events.index(("core", "Asia/Seoul")) < events.index(("work", "Asia/Seoul"))
        assert _work_events(events) == [("work", "Asia/Seoul")]
