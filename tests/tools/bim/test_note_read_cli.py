from __future__ import annotations

from pathlib import Path
from unittest.mock import ANY, MagicMock, patch

from bim.cli import cli
from bim.params.format_note import FormatNoteParams
from bim.params.query import QueryParams
from bim.params.show_note import ShowNoteParams
from bim.params.sync_note import SyncNoteParams
from bim.settings import BimSettings
from buvis.pybase.result import CommandResult


class TestShowCommand:
    def test_show_existing_file(self, runner, tmp_path):
        note = tmp_path / "note.md"
        note.write_text("# Test")

        with (
            patch("bim.commands.show_note.show_note.CommandShowNote") as mock_cmd,
            patch("bim.dependencies.get_repo") as mock_get_repo,
            patch("bim.dependencies.get_formatter") as mock_get_formatter,
        ):
            mock_get_repo.return_value = MagicMock()
            mock_get_formatter.return_value = MagicMock()
            instance = mock_cmd.return_value
            instance.execute.return_value = CommandResult(success=True)

            result = runner.invoke(cli, ["show", str(note)], catch_exceptions=False)

            assert result.exit_code == 0
            mock_cmd.assert_called_once_with(
                params=ShowNoteParams(paths=[note]),
                repo=ANY,
                formatter=ANY,
            )
            instance.execute.assert_called_once_with()

    def test_show_missing_file(self, runner):
        with (
            patch("bim.commands.show_note.show_note.CommandShowNote") as mock_cmd,
            patch("bim.dependencies.get_repo") as mock_get_repo,
            patch("bim.dependencies.get_formatter") as mock_get_formatter,
        ):
            mock_get_repo.return_value = MagicMock()
            mock_get_formatter.return_value = MagicMock()
            instance = mock_cmd.return_value
            instance.execute.return_value = CommandResult(
                success=False,
                error="Missing note",
                warnings=["Missing note"],
            )

            result = runner.invoke(cli, ["show", "/nonexistent.md"], catch_exceptions=False)
            assert result.exit_code == 1
            mock_cmd.assert_called_once_with(
                params=ShowNoteParams(paths=[Path("/nonexistent.md")]),
                repo=ANY,
                formatter=ANY,
            )
            instance.execute.assert_called_once_with()
            assert "Missing note" in result.output


class TestFormatCommand:
    def test_format_existing_file(self, runner, tmp_path):
        note = tmp_path / "note.md"
        note.write_text("# Test")
        output_path = tmp_path / "formatted.md"

        with (
            patch("bim.commands.format_note.format_note.CommandFormatNote") as mock_cmd,
            patch("bim.dependencies.get_repo") as mock_get_repo,
            patch("bim.dependencies.get_formatter") as mock_get_formatter,
        ):
            mock_get_repo.return_value = MagicMock()
            mock_get_formatter.return_value = MagicMock()
            instance = mock_cmd.return_value
            instance.execute.return_value = CommandResult(success=True)

            result = runner.invoke(
                cli,
                [
                    "format",
                    str(note),
                    "--highlight",
                    "--diff",
                    "--output",
                    str(output_path),
                ],
                catch_exceptions=False,
            )

            assert result.exit_code == 0
            mock_cmd.assert_called_once_with(
                params=FormatNoteParams(paths=[note], path_output=output_path, highlight=True, diff=True),
                repo=ANY,
                formatter=ANY,
            )
            instance.execute.assert_called_once_with()

    def test_format_multiple(self, runner, tmp_path):
        a = tmp_path / "a.md"
        b = tmp_path / "b.md"
        a.write_text("# A")
        b.write_text("# B")

        with (
            patch("bim.commands.format_note.format_note.CommandFormatNote") as mock_cmd,
            patch("bim.dependencies.get_repo") as mock_get_repo,
            patch("bim.dependencies.get_formatter") as mock_get_formatter,
        ):
            mock_get_repo.return_value = MagicMock()
            mock_get_formatter.return_value = MagicMock()
            instance = mock_cmd.return_value
            instance.execute.return_value = CommandResult(success=True)

            result = runner.invoke(
                cli,
                ["format", str(a), str(b)],
                catch_exceptions=False,
            )

            assert result.exit_code == 0
            mock_cmd.assert_called_once_with(
                params=FormatNoteParams(paths=[a, b], path_output=None),
                repo=ANY,
                formatter=ANY,
            )
            instance.execute.assert_called_once_with()


class TestSyncCommand:
    def test_sync_existing_file(self, runner, tmp_path):
        note = tmp_path / "note.md"
        note.write_text("# Test")

        with (
            patch("bim.note_read_cli.get_settings") as mock_settings,
            patch("bim.commands.sync_note.sync_note.CommandSyncNote") as mock_cmd,
            patch("bim.dependencies.get_repo") as mock_get_repo,
            patch("bim.dependencies.get_formatter") as mock_get_formatter,
        ):
            mock_settings.return_value = MagicMock(adapters={"jira": {"host": "jira.example"}})
            mock_get_repo.return_value = MagicMock()
            mock_get_formatter.return_value = MagicMock()
            instance = mock_cmd.return_value
            instance.execute.return_value = CommandResult(success=True, output="Synced")

            result = runner.invoke(
                cli,
                ["sync", str(note), "-t", "jira"],
                catch_exceptions=False,
            )

            assert result.exit_code == 0
            mock_cmd.assert_called_once_with(
                params=SyncNoteParams(paths=[note], target_system="jira"),
                jira_adapter_config={"host": "jira.example"},
                repo=ANY,
                formatter=ANY,
            )
            instance.execute.assert_called_once_with()


class TestQueryCommand:
    def test_missing_notes_directory_is_a_console_failure_not_a_traceback(self, runner, tmp_path):
        missing = tmp_path / "no-notes"
        with patch("bim.note_read_cli.get_settings") as mock_settings:
            mock_settings.return_value = MagicMock(path_zettelkasten=str(missing), path_archive=str(tmp_path))
            result = runner.invoke(cli, ["query", "-q", "{}"])

        assert result.exit_code == 1
        assert isinstance(result.exception, SystemExit)
        assert "Not a directory" in result.output
        assert "path_zettelkasten" in result.output

    def test_unknown_query_name_is_a_console_failure_not_a_traceback(self, runner, tmp_path):
        with patch("bim.note_read_cli.get_settings") as mock_settings:
            mock_settings.return_value = MagicMock(path_zettelkasten=str(tmp_path), path_archive=str(tmp_path))
            result = runner.invoke(cli, ["query", "-Q", "no-such-query-xyz"])

        assert result.exit_code == 1
        assert isinstance(result.exception, SystemExit)
        assert "no-such-query-xyz" in result.output
        assert "not found" in result.output

    def test_query_with_file(self, runner, tmp_path):
        query_file = tmp_path / "query.yml"
        query_file.write_text("sort: title\n")
        archive_dir = tmp_path / "archive"

        with (
            patch("bim.note_read_cli.get_settings") as mock_settings,
            patch("bim.dependencies.resolve_query_file") as mock_resolve,
            patch("bim.dependencies.parse_query_file") as mock_parse,
            patch("bim.dependencies.get_repo") as mock_get_repo,
            patch("bim.dependencies.get_evaluator") as mock_get_evaluator,
            patch("bim.commands.query.query.CommandQuery") as mock_cmd,
            patch("bim.shared.query_presentation.present_query_result") as mock_present,
        ):
            mock_settings.return_value = MagicMock(
                spec=BimSettings,
                path_zettelkasten=str(tmp_path),
                path_archive=str(archive_dir),
            )
            spec = MagicMock()
            spec.source.extensions = [".md"]
            mock_resolve.return_value = query_file
            mock_parse.return_value = spec
            repo = MagicMock()
            evaluator = MagicMock()
            mock_get_repo.return_value = repo
            mock_get_evaluator.return_value = evaluator
            instance = mock_cmd.return_value
            rows = [{"title": "Note"}]
            columns = ["title"]
            instance.execute.return_value = CommandResult(
                success=True,
                metadata={
                    "rows": rows,
                    "columns": columns,
                    "count": len(rows),
                    "directory": str(tmp_path),
                    "spec": spec,
                },
            )

            result = runner.invoke(
                cli,
                ["query", "--query-file", str(query_file)],
                catch_exceptions=False,
            )

            assert result.exit_code == 0
            mock_resolve.assert_called_once_with(str(query_file), bundled_dir=ANY)
            mock_parse.assert_called_once_with(str(query_file))
            mock_get_repo.assert_called_once_with(extensions=spec.source.extensions)
            mock_get_evaluator.assert_called_once_with()
            mock_cmd.assert_called_once_with(
                params=QueryParams(
                    spec=spec,
                    default_directory=str(tmp_path.resolve()),
                ),
                repo=repo,
                evaluator=evaluator,
            )
            instance.execute.assert_called_once_with()
            mock_present.assert_called_once_with(
                rows,
                columns,
                spec,
                tui=False,
                edit=False,
                archive_directory=str(archive_dir.resolve()),
                directory=str(tmp_path),
                repo=repo,
                evaluator=evaluator,
                bim_settings=mock_settings.return_value,
            )
            assert isinstance(mock_present.call_args.kwargs["bim_settings"], BimSettings)

    def test_query_with_inline(self, runner, tmp_path):
        archive_dir = tmp_path / "archive"

        with (
            patch("bim.note_read_cli.get_settings") as mock_settings,
            patch("bim.dependencies.parse_query_string") as mock_parse,
            patch("bim.dependencies.get_repo") as mock_get_repo,
            patch("bim.dependencies.get_evaluator") as mock_get_evaluator,
            patch("bim.commands.query.query.CommandQuery") as mock_cmd,
            patch("bim.shared.query_presentation.present_query_result") as mock_present,
        ):
            mock_settings.return_value = MagicMock(
                spec=BimSettings,
                path_zettelkasten=str(tmp_path),
                path_archive=str(archive_dir),
            )
            spec = MagicMock()
            spec.source.extensions = [".md"]
            mock_parse.return_value = spec
            repo = MagicMock()
            evaluator = MagicMock()
            mock_get_repo.return_value = repo
            mock_get_evaluator.return_value = evaluator
            instance = mock_cmd.return_value
            rows = [{"title": "Note"}]
            columns = ["title"]
            instance.execute.return_value = CommandResult(
                success=True,
                metadata={
                    "rows": rows,
                    "columns": columns,
                    "count": len(rows),
                    "directory": str(tmp_path),
                    "spec": spec,
                },
            )

            result = runner.invoke(
                cli,
                ["query", "--query", "sort: title"],
                catch_exceptions=False,
            )

            assert result.exit_code == 0
            mock_parse.assert_called_once_with("sort: title")
            mock_get_repo.assert_called_once_with(extensions=spec.source.extensions)
            mock_get_evaluator.assert_called_once_with()
            mock_cmd.assert_called_once_with(
                params=QueryParams(
                    spec=spec,
                    default_directory=str(tmp_path.resolve()),
                ),
                repo=repo,
                evaluator=evaluator,
            )
            instance.execute.assert_called_once_with()
            mock_present.assert_called_once_with(
                rows,
                columns,
                spec,
                tui=False,
                edit=False,
                archive_directory=str(archive_dir.resolve()),
                directory=str(tmp_path),
                repo=repo,
                evaluator=evaluator,
                bim_settings=mock_settings.return_value,
            )
            assert isinstance(mock_present.call_args.kwargs["bim_settings"], BimSettings)
