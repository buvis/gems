from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from bim.cli import cli
from buvis.pybase.result import CommandResult
from click.testing import CliRunner


def _settings(tmp_path: Path) -> MagicMock:
    return MagicMock(
        path_zettelkasten=str(tmp_path),
        path_projects=str(tmp_path / "projects"),
        path_daily=str(tmp_path / "daily"),
        path_articles=str(tmp_path / "articles"),
        path_archive=str(tmp_path / "archive"),
    )


class TestImportExitCode:
    def test_exits_nonzero_when_result_fails(self, runner: CliRunner, tmp_path: Path) -> None:
        note = tmp_path / "note.md"
        note.write_text("# Test")

        with (
            patch("bim.note_write_cli.get_settings", return_value=_settings(tmp_path)),
            patch("bim.commands.import_note.import_note.CommandImportNote") as mock_cmd,
            patch("bim.dependencies.get_repo", return_value=MagicMock()),
            patch("bim.dependencies.get_formatter", return_value=MagicMock()),
        ):
            mock_cmd.return_value.execute.return_value = CommandResult(success=False, error="import failed")
            result = runner.invoke(cli, ["import", str(note), "--force"], catch_exceptions=False)

        assert result.exit_code != 0
        assert "import failed" in result.output

    def test_exits_zero_when_result_succeeds(self, runner: CliRunner, tmp_path: Path) -> None:
        note = tmp_path / "note.md"
        note.write_text("# Test")

        with (
            patch("bim.note_write_cli.get_settings", return_value=_settings(tmp_path)),
            patch("bim.commands.import_note.import_note.CommandImportNote") as mock_cmd,
            patch("bim.dependencies.get_repo", return_value=MagicMock()),
            patch("bim.dependencies.get_formatter", return_value=MagicMock()),
        ):
            mock_cmd.return_value.execute.return_value = CommandResult(success=True, output="imported note.md")
            result = runner.invoke(cli, ["import", str(note), "--force"], catch_exceptions=False)

        assert result.exit_code == 0

    def test_import_of_missing_path_exits_nonzero_without_flags(self, runner: CliRunner, tmp_path: Path) -> None:
        with patch("bim.note_write_cli.get_settings", return_value=_settings(tmp_path)):
            result = runner.invoke(cli, ["import", str(tmp_path / "missing.md")], catch_exceptions=False)

        assert result.exit_code == 1
        assert "doesn't exist" in " ".join(result.output.split())

    def test_import_of_note_without_id_exits_nonzero_without_flags(self, runner: CliRunner, tmp_path: Path) -> None:
        note = tmp_path / "note.md"
        note.write_text("# Test")

        with (
            patch("bim.note_write_cli.get_settings", return_value=_settings(tmp_path)),
            patch("bim.shared.import_helpers._load_note_for_import", return_value=MagicMock(id=None)),
        ):
            result = runner.invoke(cli, ["import", str(note)], catch_exceptions=False)

        assert result.exit_code == 1
        assert "has no ID, skipping" in " ".join(result.output.split())

    @pytest.mark.parametrize("name", ["a[/b].md", "[red]c.md"])
    def test_import_of_note_without_id_prints_a_bracketed_path_as_written(
        self, runner: CliRunner, tmp_path: Path, name: str
    ) -> None:
        note = tmp_path / name
        note.parent.mkdir(exist_ok=True)
        note.write_text("# Test")

        with (
            patch("bim.note_write_cli.get_settings", return_value=_settings(tmp_path)),
            patch("bim.shared.import_helpers._load_note_for_import", return_value=MagicMock(id=None)),
        ):
            result = runner.invoke(cli, ["import", str(note)], catch_exceptions=False)

        assert result.exit_code == 1
        assert "".join(f"Note at {note} has no ID, skipping".split()) in "".join(result.output.split())

    def test_declined_import_exits_zero_without_flags(
        self, runner: CliRunner, tmp_path: Path, minimal_zettel: str
    ) -> None:
        inbox = tmp_path / "inbox"
        inbox.mkdir()
        note = inbox / "note.md"
        note.write_text(minimal_zettel, encoding="utf-8")

        with (
            patch("bim.note_write_cli.get_settings", return_value=_settings(tmp_path)),
            patch("bim.shared.import_helpers.console.confirm", return_value=False),
        ):
            result = runner.invoke(cli, ["import", str(note)], catch_exceptions=False)

        assert result.exit_code == 0
        assert "Import cancelled by user" in " ".join(result.output.split())
        assert list(tmp_path.glob("*.md")) == []


class TestCreateExitCode:
    def test_exits_nonzero_when_result_fails(self, runner: CliRunner, tmp_path: Path) -> None:
        with (
            patch("bim.note_write_cli.get_settings", return_value=_settings(tmp_path)),
            patch("bim.commands.create_note.create_note.CommandCreateNote") as mock_cmd,
            patch("bim.dependencies.get_repo", return_value=MagicMock()),
            patch("bim.dependencies.get_templates", return_value=MagicMock()),
            patch("bim.dependencies.get_hook_runner", return_value=MagicMock()),
        ):
            mock_cmd.return_value.execute.return_value = CommandResult(success=False, error="create failed")
            result = runner.invoke(
                cli,
                ["create", "--type", "note", "--title", "My Title"],
                catch_exceptions=False,
            )

        assert result.exit_code != 0
        assert "create failed" in result.output

    def test_exits_zero_when_result_succeeds(self, runner: CliRunner, tmp_path: Path) -> None:
        with (
            patch("bim.note_write_cli.get_settings", return_value=_settings(tmp_path)),
            patch("bim.commands.create_note.create_note.CommandCreateNote") as mock_cmd,
            patch("bim.dependencies.get_repo", return_value=MagicMock()),
            patch("bim.dependencies.get_templates", return_value=MagicMock()),
            patch("bim.dependencies.get_hook_runner", return_value=MagicMock()),
        ):
            mock_cmd.return_value.execute.return_value = CommandResult(success=True, output="Created note.md")
            result = runner.invoke(
                cli,
                ["create", "--type", "note", "--title", "My Title"],
                catch_exceptions=False,
            )

        assert result.exit_code == 0


class TestEditExitCode:
    def test_exits_nonzero_when_result_fails(self, runner: CliRunner, tmp_path: Path, minimal_zettel: str) -> None:
        note = tmp_path / "note.md"
        note.write_text(minimal_zettel)

        with (
            patch("bim.commands.edit_note.edit_note.CommandEditNote") as mock_cmd,
            patch("bim.dependencies.get_repo", return_value=MagicMock()),
        ):
            mock_cmd.return_value.execute.return_value = CommandResult(success=False, error="edit failed")
            result = runner.invoke(cli, ["edit", str(note), "--title", "New"], catch_exceptions=False)

        assert result.exit_code != 0
        assert "edit failed" in result.output

    def test_exits_zero_when_result_succeeds(self, runner: CliRunner, tmp_path: Path, minimal_zettel: str) -> None:
        note = tmp_path / "note.md"
        note.write_text(minimal_zettel)

        with (
            patch("bim.commands.edit_note.edit_note.CommandEditNote") as mock_cmd,
            patch("bim.dependencies.get_repo", return_value=MagicMock()),
        ):
            mock_cmd.return_value.execute.return_value = CommandResult(success=True, output="Updated note.md")
            result = runner.invoke(cli, ["edit", str(note), "--title", "New"], catch_exceptions=False)

        assert result.exit_code == 0


class TestArchiveExitCode:
    def test_archive_of_note_already_in_the_archive_exits_nonzero_and_keeps_the_file(
        self, runner: CliRunner, tmp_path: Path, minimal_zettel: str
    ) -> None:
        archive = tmp_path / "archive"
        archive.mkdir()
        note = archive / "20261116120003.md"
        note.write_text(minimal_zettel, encoding="utf-8")
        original = note.read_bytes()

        with patch("bim.note_write_cli.get_settings", return_value=_settings(tmp_path)):
            result = runner.invoke(cli, ["archive", str(note)], catch_exceptions=False)

        assert result.exit_code == 1
        assert "is already in the archive" in " ".join(result.output.split())
        assert note.read_bytes() == original

    def test_exits_nonzero_when_result_fails(self, runner: CliRunner, tmp_path: Path, minimal_zettel: str) -> None:
        note = tmp_path / "note.md"
        note.write_text(minimal_zettel)

        with (
            patch("bim.note_write_cli.get_settings", return_value=_settings(tmp_path)),
            patch("bim.commands.archive_note.archive_note.CommandArchiveNote") as mock_cmd,
            patch("bim.dependencies.get_repo", return_value=MagicMock()),
        ):
            mock_cmd.return_value.execute.return_value = CommandResult(success=False, error="archive failed")
            result = runner.invoke(cli, ["archive", str(note)], catch_exceptions=False)

        assert result.exit_code != 0
        assert "archive failed" in result.output

    def test_exits_zero_when_result_succeeds(self, runner: CliRunner, tmp_path: Path, minimal_zettel: str) -> None:
        note = tmp_path / "note.md"
        note.write_text(minimal_zettel)

        with (
            patch("bim.note_write_cli.get_settings", return_value=_settings(tmp_path)),
            patch("bim.commands.archive_note.archive_note.CommandArchiveNote") as mock_cmd,
            patch("bim.dependencies.get_repo", return_value=MagicMock()),
        ):
            mock_cmd.return_value.execute.return_value = CommandResult(success=True, output="archived note.md")
            result = runner.invoke(cli, ["archive", str(note)], catch_exceptions=False)

        assert result.exit_code == 0


class TestDeleteExitCode:
    def test_exits_nonzero_when_result_fails(self, runner: CliRunner, tmp_path: Path) -> None:
        note = tmp_path / "note.md"
        note.write_text("# Test")

        with (
            patch("bim.commands.delete_note.delete_note.CommandDeleteNote") as mock_cmd,
            patch("bim.dependencies.get_repo", return_value=MagicMock()),
        ):
            mock_cmd.return_value.execute.return_value = CommandResult(success=False, error="delete failed")
            result = runner.invoke(cli, ["delete", str(note), "--force"], catch_exceptions=False)

        assert result.exit_code != 0
        assert "delete failed" in result.output

    def test_exits_zero_when_result_succeeds(self, runner: CliRunner, tmp_path: Path) -> None:
        note = tmp_path / "note.md"
        note.write_text("# Test")

        with (
            patch("bim.commands.delete_note.delete_note.CommandDeleteNote") as mock_cmd,
            patch("bim.dependencies.get_repo", return_value=MagicMock()),
        ):
            mock_cmd.return_value.execute.return_value = CommandResult(success=True, metadata={"deleted_count": 1})
            result = runner.invoke(cli, ["delete", str(note), "--force"], catch_exceptions=False)

        assert result.exit_code == 0

    def test_declined_prompt_exits_zero_and_keeps_the_note(
        self, runner: CliRunner, tmp_path: Path, minimal_zettel: str
    ) -> None:
        note = tmp_path / "note.md"
        note.write_text(minimal_zettel, encoding="utf-8")

        result = runner.invoke(cli, ["delete", str(note)], input="n\n", catch_exceptions=False)

        assert result.exit_code == 0
        assert "Permanently delete note.md?" in result.output
        assert note.read_text(encoding="utf-8") == minimal_zettel

    def test_only_the_confirmed_note_is_deleted(self, runner: CliRunner, tmp_path: Path, minimal_zettel: str) -> None:
        kept, deleted = tmp_path / "kept.md", tmp_path / "deleted.md"
        for note in (kept, deleted):
            note.write_text(minimal_zettel, encoding="utf-8")

        result = runner.invoke(cli, ["delete", str(kept), str(deleted)], input="n\ny\n", catch_exceptions=False)

        assert result.exit_code == 0
        assert kept.exists()
        assert not deleted.exists()

    @pytest.mark.parametrize(
        ("name", "shown"), [("a[red]b.md", "a[red]b.md"), ("a[bold]\x1b[2Kc.md", "a[bold]?[2Kc.md")]
    )
    def test_prompt_shows_the_file_name_as_written_without_escape_bytes(
        self, runner: CliRunner, tmp_path: Path, minimal_zettel: str, name: str, shown: str
    ) -> None:
        note = tmp_path / name
        note.write_text(minimal_zettel, encoding="utf-8")

        result = runner.invoke(cli, ["delete", str(note)], input="n\n", catch_exceptions=False)

        assert f"Permanently delete {shown}?" in result.output
        assert "\x1b" not in result.output
