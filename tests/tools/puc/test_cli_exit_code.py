from __future__ import annotations

from unittest.mock import MagicMock, patch

from buvis.pybase.result import CommandResult
from puc.cli import cli


class TestStripExitCode:
    @patch("puc.commands.strip.strip.CommandStrip")
    def test_exits_nonzero_when_result_fails(self, mock_cmd_cls: MagicMock, runner, tmp_path) -> None:
        photo = tmp_path / "test.jpg"
        photo.write_bytes(b"\xff\xd8\xff")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=False, error="exiftool missing")
        result = runner.invoke(cli, ["strip", str(photo)])
        assert result.exit_code != 0
        assert "exiftool missing" in result.output

    @patch("puc.commands.strip.strip.CommandStrip")
    def test_exits_zero_when_result_succeeds(self, mock_cmd_cls: MagicMock, runner, tmp_path) -> None:
        photo = tmp_path / "test.jpg"
        photo.write_bytes(b"\xff\xd8\xff")
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=True, output="Stripped 1 file")
        result = runner.invoke(cli, ["strip", str(photo)])
        assert result.exit_code == 0

    @patch("puc.commands.strip.strip.CommandStrip")
    def test_strip_missing_file_reaches_the_command(self, mock_cmd_cls: MagicMock, runner, tmp_path) -> None:
        photo = tmp_path / "test.jpg"
        photo.write_bytes(b"\xff\xd8\xff")
        missing = tmp_path / "nosuch.jpg"
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=True, output="Stripped 1 file")
        result = runner.invoke(cli, ["strip", str(photo), str(missing)])
        assert result.exit_code == 0
        assert mock_cmd_cls.call_args.kwargs["files"] == (str(photo), str(missing))

    @patch("puc.commands.strip.strip.CommandStrip")
    def test_strip_unreadable_file_reaches_the_command(self, mock_cmd_cls: MagicMock, runner, tmp_path) -> None:
        photo = tmp_path / "test.jpg"
        photo.write_bytes(b"\xff\xd8\xff")
        unreadable = tmp_path / "locked.jpg"
        unreadable.write_bytes(b"\xff\xd8\xff")
        unreadable.chmod(0)
        mock_cmd_cls.return_value.execute.return_value = CommandResult(success=True, output="Stripped 1 file")
        result = runner.invoke(cli, ["strip", str(photo), str(unreadable)])
        assert result.exit_code == 0
        assert mock_cmd_cls.call_args.kwargs["files"] == (str(photo), str(unreadable))
