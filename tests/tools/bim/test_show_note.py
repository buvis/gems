from __future__ import annotations

from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from bim.commands.show_note.show_note import CommandShowNote
from bim.dependencies import get_formatter
from bim.params.show_note import ShowNoteParams
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)
from buvis.pybase.zettel.naive_timezone import set_naive_timezone

from tests.tools.bim.date_range_cases import DATE_RANGE_THREE_ZONES, with_date
from tests.tools.bim.unreadable_note_helpers import fail_on_b

_LATE = "9999-12-31T23:59:59+00:00"
# One hour earlier is 9999-12-31T23:59:59+01:00 in Prague: the last representable second.
_NEAR = "9999-12-31T22:59:59+00:00"
_PRAGUE_RANGE_MESSAGE = "date 9999-12-31T23:59:59+00:00 is outside the calendar range of time zone Europe/Prague"


def _note(folder: Path, name: str, zettel: str, date: str, title: str = "Original Title") -> Path:
    path = folder / name
    path.write_text(with_date(zettel, date).replace("Original Title", title), encoding="utf-8")
    return path


def _show(paths: list[Path]) -> CommandResult:
    params = ShowNoteParams(paths=paths)
    return CommandShowNote(params=params, repo=MarkdownZettelRepository(), formatter=get_formatter()).execute()


@pytest.fixture
def zettel_file(tmp_path: Path, minimal_zettel: str) -> Path:
    p = tmp_path / "202401151030 Test note.md"
    p.write_text(minimal_zettel, encoding="utf-8")
    return p


class TestCommandShowNote:
    def test_execute_returns_formatted_content(self, zettel_file: Path) -> None:
        repo = MagicMock()
        note = MagicMock()
        note.get_data.return_value = {"title": "Test Note"}
        repo.find_by_location.return_value = note
        formatter = MagicMock()
        formatter.format.return_value = "formatted content"

        params = ShowNoteParams(paths=[zettel_file])
        cmd = CommandShowNote(params=params, repo=repo, formatter=formatter)
        result = cmd.execute()

        assert isinstance(result, CommandResult)
        assert result.success is True
        assert result.output == "formatted content"
        assert result.warnings == []
        assert result.metadata == {"count": 1}
        repo.find_by_location.assert_called_once_with(str(zettel_file))
        formatter.format.assert_called_once_with(note.get_data.return_value)

    def test_execute_missing_path_returns_failure(self, tmp_path: Path) -> None:
        missing = tmp_path / "missing.md"
        repo = MagicMock()
        formatter = MagicMock()

        params = ShowNoteParams(paths=[missing])
        cmd = CommandShowNote(params=params, repo=repo, formatter=formatter)
        result = cmd.execute()

        assert result.success is False
        assert result.output is None
        assert result.error == f"{missing} doesn't exist"
        assert result.warnings == [f"{missing} doesn't exist"]
        repo.find_by_location.assert_not_called()
        formatter.format.assert_not_called()

    def test_execute_mixed_paths_returns_warning(
        self,
        zettel_file: Path,
        tmp_path: Path,
    ) -> None:
        missing = tmp_path / "missing.md"
        repo = MagicMock()
        note = MagicMock()
        note.get_data.return_value = {"title": "Test Note"}
        repo.find_by_location.return_value = note
        formatter = MagicMock()
        formatter.format.return_value = "formatted content"

        params = ShowNoteParams(paths=[zettel_file, missing])
        cmd = CommandShowNote(params=params, repo=repo, formatter=formatter)
        result = cmd.execute()

        assert result.success is True
        assert result.output == "formatted content"
        assert result.warnings == [f"{missing} doesn't exist"]
        assert result.metadata == {"count": 1}
        repo.find_by_location.assert_called_once_with(str(zettel_file))


class TestShowNoteDateRange:
    def test_show_date_range_returns_failed_result_with_the_error(self, tmp_path: Path, minimal_zettel: str) -> None:
        late = _note(tmp_path, "202401151030 Late note.md", minimal_zettel, _LATE)

        result = _show([late])

        assert result.success is False
        assert result.error == f"{late.name}: {_PRAGUE_RANGE_MESSAGE}"
        assert result.warnings == [f"{late.name}: {_PRAGUE_RANGE_MESSAGE}"]
        assert not result.output

    def test_show_date_range_skips_failing_path_and_shows_the_rest(self, tmp_path: Path, minimal_zettel: str) -> None:
        late = _note(tmp_path, "202401151030 Late note.md", minimal_zettel, _LATE, "Late Title")
        edge = _note(tmp_path, "202401151031 Edge note.md", minimal_zettel, _NEAR, "Edge Title")

        result = _show([late, edge])

        assert result.success is True
        assert result.warnings == [f"{late.name}: {_PRAGUE_RANGE_MESSAGE}"]
        assert result.metadata == {"count": 1}
        assert "Edge Title" in result.output
        assert "Late Title" not in result.output

    def test_show_date_range_near_miss_is_shown_without_warning(self, tmp_path: Path, minimal_zettel: str) -> None:
        edge = _note(tmp_path, "202401151031 Edge note.md", minimal_zettel, _NEAR, "Edge Title")

        result = _show([edge])

        assert result.success is True
        assert result.warnings == []
        assert result.metadata == {"count": 1}
        assert "Edge Title" in result.output

    def test_show_date_range_error_joins_every_failure(self, tmp_path: Path, minimal_zettel: str) -> None:
        missing = tmp_path / "missing.md"
        prague = _note(tmp_path, "prague-edge.md", minimal_zettel, _LATE)
        late = _note(tmp_path, "half-hour-late.md", minimal_zettel, "9999-12-31T23:30:00+00:00")
        late_message = "date 9999-12-31T23:30:00+00:00 is outside the calendar range of time zone Europe/Prague"

        result = _show([missing, prague, late])

        assert result.success is False
        assert result.warnings == [
            f"{missing} doesn't exist",
            f"{prague.name}: {_PRAGUE_RANGE_MESSAGE}",
            f"{late.name}: {late_message}",
        ]
        assert result.error == "\n".join(result.warnings)

    @DATE_RANGE_THREE_ZONES
    def test_show_date_range_follows_configured_zone(
        self,
        tmp_path: Path,
        minimal_zettel: str,
        zone: str,
        other_zone: str,
        value: datetime,
        near: datetime,
        message: str,
    ) -> None:
        out = _note(tmp_path, "out-of-range.md", minimal_zettel, value.isoformat(), "Out Title")
        edge = _note(tmp_path, "in-range.md", minimal_zettel, near.isoformat(), "Near Title")
        set_naive_timezone(zone)

        result = _show([out, edge])

        assert result.success is True
        assert result.warnings == [f"{out.name}: {message}"]
        assert "Near Title" in result.output
        assert "Out Title" not in result.output

        set_naive_timezone(other_zone)
        shown = _show([out])

        assert shown.success is True
        assert shown.warnings == []
        assert "Out Title" in shown.output

    @pytest.mark.parametrize(
        "exc",
        [OSError("disk full"), KeyboardInterrupt(), RuntimeError("x")],
        ids=["os-error", "keyboard-interrupt", "runtime-error"],
    )
    def test_show_date_range_handling_lets_other_format_errors_escape(
        self, tmp_path: Path, minimal_zettel: str, exc: BaseException
    ) -> None:
        note = _note(tmp_path, "in-range.md", minimal_zettel, "2024-01-15T10:30:00+00:00")
        formatter = MagicMock()
        formatter.format.side_effect = exc
        params = ShowNoteParams(paths=[note])

        with pytest.raises(type(exc)) as raised:
            CommandShowNote(params=params, repo=MarkdownZettelRepository(), formatter=formatter).execute()

        assert raised.value is exc

    # Unreadable loads now warn and skip; save failures still propagate.
    @pytest.mark.parametrize("message", ["broken front matter", "Failed to parse metadata: bad id"])
    def test_show_load_value_error_is_skipped_with_a_warning(
        self, tmp_path: Path, minimal_zettel: str, message: str
    ) -> None:
        good = _note(tmp_path, "a.md", minimal_zettel, "2024-01-15T10:30:00+00:00", "Good Title")
        note = _note(tmp_path, "b.md", minimal_zettel, "2024-01-15T10:30:00+00:00", "Skipped Title")
        original = note.read_bytes()

        with patch.object(MarkdownZettelRepository, "find_by_location", fail_on_b(ValueError(message))):
            alone = _show([note])
            mixed = _show([good, note])

        assert alone.success is False
        assert alone.error == f"b.md: {message}"
        assert alone.warnings == [f"b.md: {message}"]
        assert mixed.success is True
        assert mixed.warnings == [f"b.md: {message}"]
        assert "Good Title" in mixed.output
        assert "Skipped Title" not in mixed.output
        assert note.read_bytes() == original
