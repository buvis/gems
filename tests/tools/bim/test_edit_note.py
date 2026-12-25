from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import ANY, MagicMock, patch

import pytest
from bim.cli import cli
from bim.commands.edit_note.edit_note import CommandEditNote
from bim.params.edit_note import EditNoteParams
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)
from buvis.pybase.zettel.naive_timezone import set_naive_timezone
from click.testing import CliRunner

from tests.tools.bim.date_range_cases import with_date
from tests.tools.bim.unreadable_note_helpers import fail_on_b

_PRAGUE_RANGE_MESSAGE = "date 9999-12-31T23:59:59+00:00 is outside the calendar range of time zone Europe/Prague"


@pytest.fixture
def zettel_file(tmp_path: Path, minimal_zettel: str) -> Path:
    p = tmp_path / "202401151030 Test note.md"
    p.write_text(minimal_zettel, encoding="utf-8")
    return p


class TestCommandEditNote:
    def test_scripted_updates_note(self, zettel_file: Path) -> None:
        mock_repo = MagicMock()
        mock_zettel = MagicMock()
        mock_repo.find_by_location.return_value = mock_zettel
        with patch("bim.commands.edit_note.edit_note.UpdateZettelUseCase") as mock_use_case:
            instance = mock_use_case.return_value
            params = EditNoteParams(paths=[zettel_file], changes={"title": "X"})
            cmd = CommandEditNote(params=params, repo=mock_repo)
            result = cmd.execute()

            assert result.success is True
            instance.execute.assert_called_once_with(mock_zettel, {"title": "X"}, "metadata")

    def test_batch_edits_all(self, tmp_path: Path, minimal_zettel: str) -> None:
        a = tmp_path / "a.md"
        b = tmp_path / "b.md"
        a.write_text(minimal_zettel, encoding="utf-8")
        b.write_text(minimal_zettel, encoding="utf-8")

        mock_repo = MagicMock()
        mock_zettel = MagicMock()
        mock_repo.find_by_location.return_value = mock_zettel
        with patch("bim.commands.edit_note.edit_note.UpdateZettelUseCase") as mock_use_case:
            params = EditNoteParams(paths=[a, b], changes={"title": "X"})
            cmd = CommandEditNote(params=params, repo=mock_repo)
            result = cmd.execute()

            assert result.metadata["updated_count"] == 2
            assert mock_use_case.return_value.execute.call_count == 2

    def test_missing_file(self, tmp_path: Path) -> None:
        missing = tmp_path / "missing.md"
        mock_repo = MagicMock()

        params = EditNoteParams(paths=[missing], changes={"title": "X"})
        cmd = CommandEditNote(params=params, repo=mock_repo)
        result = cmd.execute()

        assert result.success is False
        assert f"{missing} doesn't exist" in result.warnings

    @pytest.mark.parametrize(
        ("date", "zone", "message"),
        [
            ("9999-12-31T23:59:59+00:00", "Europe/Prague", _PRAGUE_RANGE_MESSAGE),
            ("9999-12-31 23:59:59Z", "Europe/Prague", _PRAGUE_RANGE_MESSAGE),
            (
                "0001-01-01T00:00:00+00:00",
                "America/New_York",
                "date 0001-01-01T00:00:00+00:00 is outside the calendar range of time zone America/New_York",
            ),
            (
                "9999-12-31T23:30:00+00:00",
                "Asia/Tokyo",
                "date 9999-12-31T23:30:00+00:00 is outside the calendar range of time zone Asia/Tokyo",
            ),
        ],
        ids=["prague-edge", "prague-z-suffix", "new-york-year-1", "tokyo-half-hour"],
    )
    def test_edit_date_range_returns_failed_result_and_keeps_note(
        self, tmp_path: Path, minimal_zettel: str, date: str, zone: str, message: str
    ) -> None:
        note = tmp_path / "202401151030 Edge note.md"
        note.write_text(with_date(minimal_zettel, date), encoding="utf-8")
        original = note.read_bytes()
        set_naive_timezone(zone)

        params = EditNoteParams(paths=[note], changes={"title": "Edge 2"})
        result = CommandEditNote(params=params, repo=MarkdownZettelRepository()).execute()

        assert result.success is False
        assert result.error == f"{note.name}: {message}"
        assert result.warnings == [f"{note.name}: {message}"]
        assert not result.output
        assert not (result.metadata or {}).get("updated_count")
        assert note.read_bytes() == original

    def test_edit_date_range_error_joins_every_failure(self, tmp_path: Path, minimal_zettel: str) -> None:
        missing = tmp_path / "missing.md"
        prague = tmp_path / "prague-edge.md"
        prague.write_text(with_date(minimal_zettel, "9999-12-31T23:59:59+00:00"), encoding="utf-8")
        late = tmp_path / "half-hour-late.md"
        late.write_text(with_date(minimal_zettel, "9999-12-31T23:30:00+00:00"), encoding="utf-8")
        late_message = "date 9999-12-31T23:30:00+00:00 is outside the calendar range of time zone Europe/Prague"

        params = EditNoteParams(paths=[missing, prague, late], changes={"title": "Edge 5"})
        result = CommandEditNote(params=params, repo=MarkdownZettelRepository()).execute()

        assert result.success is False
        assert sorted(result.warnings) == sorted(
            [
                f"{missing} doesn't exist",
                f"{prague.name}: {_PRAGUE_RANGE_MESSAGE}",
                f"{late.name}: {late_message}",
            ]
        )
        assert result.error == "\n".join(result.warnings)

    def test_edit_save_keyboard_interrupt_escapes(self, tmp_path: Path, minimal_zettel: str) -> None:
        note = tmp_path / "in-range.md"
        note.write_text(with_date(minimal_zettel, "2024-01-15T10:30:00+00:00"), encoding="utf-8")
        original = note.read_bytes()

        params = EditNoteParams(paths=[note], changes={"title": "Edge 6"})
        exc = KeyboardInterrupt()
        with (
            patch.object(MarkdownZettelRepository, "save", side_effect=exc),
            pytest.raises(KeyboardInterrupt) as raised,
        ):
            CommandEditNote(params=params, repo=MarkdownZettelRepository()).execute()

        assert raised.value is exc
        assert note.read_bytes() == original

    @pytest.fixture
    def unwritable_note(self, tmp_path: Path, minimal_zettel: str, monkeypatch: pytest.MonkeyPatch) -> Path:
        blocked = tmp_path / "blocked"
        blocked.mkdir()
        note = blocked / "b.md"
        note.write_text(minimal_zettel, encoding="utf-8")
        replace = os.replace

        def deny_replace(source: Path, destination: Path) -> None:
            if destination.parent == blocked:
                raise PermissionError("write denied")
            replace(source, destination)

        monkeypatch.setattr("buvis.pybase.filesystem.atomic_write.os.replace", deny_replace)
        return note

    def test_batch_skips_unwritable_note_and_saves_the_rest(
        self, tmp_path: Path, minimal_zettel: str, unwritable_note: Path
    ) -> None:
        first = tmp_path / "a.md"
        last = tmp_path / "c.md"
        first.write_text(minimal_zettel, encoding="utf-8")
        last.write_text(minimal_zettel, encoding="utf-8")
        original = unwritable_note.read_bytes()
        repo = MarkdownZettelRepository()

        params = EditNoteParams(paths=[first, unwritable_note, last], changes={"title": "Updated"})
        result = CommandEditNote(params=params, repo=repo).execute()

        assert result.success is True
        assert result.metadata == {"updated_count": 2}
        assert result.output == "Updated a.md\nUpdated c.md"
        assert result.warnings == ["b.md: write denied"]
        assert unwritable_note.read_bytes() == original
        assert repo.find_by_location(str(first)).get_data().metadata["title"] == "Updated"
        assert repo.find_by_location(str(last)).get_data().metadata["title"] == "Updated"

    def test_batch_fails_when_no_note_can_be_saved(self, unwritable_note: Path) -> None:
        original = unwritable_note.read_bytes()
        params = EditNoteParams(paths=[unwritable_note], changes={"title": "Updated"})

        result = CommandEditNote(params=params, repo=MarkdownZettelRepository()).execute()

        assert result.success is False
        assert result.error == "b.md: write denied"
        assert result.warnings == ["b.md: write denied"]
        assert not result.output
        assert not (result.metadata or {}).get("updated_count")
        assert unwritable_note.read_bytes() == original

    @pytest.mark.parametrize("message", ["broken front matter", "Failed to parse metadata: bad id"])
    def test_edit_load_value_error_is_skipped_with_a_warning(
        self, tmp_path: Path, minimal_zettel: str, message: str
    ) -> None:
        good = tmp_path / "a.md"
        good.write_text(with_date(minimal_zettel, "2024-01-15T10:30:00+00:00"), encoding="utf-8")
        note = tmp_path / "b.md"
        note.write_text(with_date(minimal_zettel, "2024-01-16T10:30:00+00:00"), encoding="utf-8")
        original = note.read_bytes()
        repo = MarkdownZettelRepository()
        changes = {"title": "Edge 6"}

        with patch.object(MarkdownZettelRepository, "find_by_location", fail_on_b(ValueError(message))):
            alone = CommandEditNote(EditNoteParams(paths=[note], changes=changes), repo=repo).execute()
            mixed = CommandEditNote(EditNoteParams(paths=[good, note], changes=changes), repo=repo).execute()

        assert alone.success is False
        assert alone.error == f"b.md: {message}"
        assert alone.warnings == [f"b.md: {message}"]
        assert mixed.success is True
        assert mixed.metadata == {"updated_count": 1}
        assert mixed.warnings == [f"b.md: {message}"]
        assert note.read_bytes() == original
        assert repo.find_by_location(str(good)).get_data().metadata["title"] == "Edge 6"

    def test_edit_date_range_skips_failing_path_and_saves_the_rest(self, tmp_path: Path, minimal_zettel: str) -> None:
        late = tmp_path / "out-of-range.md"
        late.write_text(with_date(minimal_zettel, "9999-12-31T23:59:59+00:00"), encoding="utf-8")
        late_original = late.read_bytes()
        # One hour earlier is 9999-12-31T23:59:59+01:00 in Prague: the last representable second.
        edge = tmp_path / "in-range.md"
        edge.write_text(with_date(minimal_zettel, "9999-12-31T22:59:59+00:00"), encoding="utf-8")
        repo = MarkdownZettelRepository()

        params = EditNoteParams(paths=[late, edge], changes={"title": "Edge 3"})
        result = CommandEditNote(params=params, repo=repo).execute()

        assert result.success is True
        assert result.metadata == {"updated_count": 1}
        assert result.warnings == [f"{late.name}: {_PRAGUE_RANGE_MESSAGE}"]
        assert edge.name in result.output
        assert late.name not in result.output
        assert late.read_bytes() == late_original
        assert repo.find_by_location(str(edge)).get_data().metadata["title"] == "Edge 3"

    @pytest.mark.parametrize("zone", ["UTC", "Atlantic/Azores"])
    def test_edit_date_range_follows_configured_zone(self, tmp_path: Path, minimal_zettel: str, zone: str) -> None:
        note = tmp_path / "utc-note.md"
        note.write_text(with_date(minimal_zettel, "9999-12-31T23:59:59+00:00"), encoding="utf-8")
        set_naive_timezone(zone)
        repo = MarkdownZettelRepository()

        params = EditNoteParams(paths=[note], changes={"title": "Edge 4"})
        result = CommandEditNote(params=params, repo=repo).execute()

        assert result.success is True
        assert result.metadata == {"updated_count": 1}
        assert repo.find_by_location(str(note)).get_data().metadata["title"] == "Edge 4"


class TestEditCliCommand:
    def test_edit_scripted(self, runner: CliRunner, tmp_path: Path, minimal_zettel: str) -> None:
        note = tmp_path / "note.md"
        note.write_text(minimal_zettel)

        with (
            patch("bim.commands.edit_note.edit_note.CommandEditNote") as mock_cmd,
            patch("bim.dependencies.get_repo") as mock_get_repo,
        ):
            mock_get_repo.return_value = MagicMock()
            instance = mock_cmd.return_value
            instance.execute.return_value = CommandResult(success=True, output="Updated note.md")
            result = runner.invoke(
                cli,
                ["edit", str(note), "--title", "New", "--tags", "a,b", "--type", "project"],
                catch_exceptions=False,
            )

            assert result.exit_code == 0
            mock_cmd.assert_called_once_with(
                params=EditNoteParams(
                    paths=[note],
                    changes={"title": "New", "tags": ["a", "b"], "type": "project"},
                    title="New",
                    tags="a,b",
                    zettel_type="project",
                ),
                repo=ANY,
            )
            instance.execute.assert_called_once()

    def test_edit_boolean_flags(self, runner: CliRunner, tmp_path: Path, minimal_zettel: str) -> None:
        note = tmp_path / "note.md"
        note.write_text(minimal_zettel)

        with (
            patch("bim.commands.edit_note.edit_note.CommandEditNote") as mock_cmd,
            patch("bim.dependencies.get_repo") as mock_get_repo,
        ):
            mock_get_repo.return_value = MagicMock()
            instance = mock_cmd.return_value
            instance.execute.return_value = CommandResult(success=True, output="Updated note.md")
            result = runner.invoke(
                cli,
                ["edit", str(note), "--processed", "--publish"],
                catch_exceptions=False,
            )

            assert result.exit_code == 0
            mock_cmd.assert_called_once_with(
                params=EditNoteParams(
                    paths=[note],
                    changes={"processed": True, "publish": True},
                    processed=True,
                    publish=True,
                ),
                repo=ANY,
            )
            instance.execute.assert_called_once()

    def test_edit_no_flags_launches_tui(self, runner: CliRunner, tmp_path: Path, minimal_zettel: str) -> None:
        note = tmp_path / "note.md"
        note.write_text(minimal_zettel)

        with patch("bim.tui.edit_note.EditNoteApp") as mock_app:
            result = runner.invoke(
                cli,
                ["edit", str(note)],
                catch_exceptions=False,
            )

            assert result.exit_code == 0
            mock_app.assert_called_once_with(path=note)
            mock_app.return_value.run.assert_called_once()

    def test_edit_extra_set(self, runner: CliRunner, tmp_path: Path, minimal_zettel: str) -> None:
        note = tmp_path / "note.md"
        note.write_text(minimal_zettel)

        with (
            patch("bim.commands.edit_note.edit_note.CommandEditNote") as mock_cmd,
            patch("bim.dependencies.get_repo") as mock_get_repo,
        ):
            mock_get_repo.return_value = MagicMock()
            instance = mock_cmd.return_value
            instance.execute.return_value = CommandResult(success=True, output="Updated note.md")
            result = runner.invoke(
                cli,
                ["edit", str(note), "-s", "custom=val"],
                catch_exceptions=False,
            )

            assert result.exit_code == 0
            mock_cmd.assert_called_once_with(
                params=EditNoteParams(
                    paths=[note],
                    changes={"custom": "val"},
                ),
                repo=ANY,
            )
            instance.execute.assert_called_once()

    @pytest.mark.parametrize(
        ("items", "bad"),
        [(["-s", "custom"], "custom"), (["-s", "custom=val", "-s", "other"], "other"), (["-s", "=val"], "=val")],
        ids=["only-item", "second-item", "empty-key"],
    )
    def test_set_without_equals_fails(self, runner: CliRunner, zettel_file: Path, items: list[str], bad: str) -> None:
        before = zettel_file.read_bytes()

        with patch("bim.tui.edit_note.EditNoteApp") as mock_app:
            result = runner.invoke(cli, ["edit", str(zettel_file), *items], catch_exceptions=False)

        assert result.exit_code == 1
        assert f"invalid --set '{bad}': use key=value" in " ".join(result.output.split())
        assert "Traceback" not in result.output
        assert zettel_file.read_bytes() == before
        mock_app.assert_not_called()

    def test_edit_multiple_scripted(self, runner: CliRunner, tmp_path: Path, minimal_zettel: str) -> None:
        a = tmp_path / "a.md"
        b = tmp_path / "b.md"
        a.write_text(minimal_zettel)
        b.write_text(minimal_zettel)

        with (
            patch("bim.commands.edit_note.edit_note.CommandEditNote") as mock_cmd,
            patch("bim.dependencies.get_repo") as mock_get_repo,
        ):
            mock_get_repo.return_value = MagicMock()
            instance = mock_cmd.return_value
            instance.execute.return_value = CommandResult(success=True, output="Updated note.md")
            result = runner.invoke(
                cli,
                ["edit", str(a), str(b), "--title", "X"],
                catch_exceptions=False,
            )

            assert result.exit_code == 0
            mock_cmd.assert_called_once_with(
                params=EditNoteParams(
                    paths=[a, b],
                    changes={"title": "X"},
                    title="X",
                ),
                repo=ANY,
            )
            instance.execute.assert_called_once()

    def test_edit_missing_file(self, runner: CliRunner) -> None:
        result = runner.invoke(cli, ["edit", "/nonexistent.md"], catch_exceptions=False)
        assert result.exit_code == 1
        assert "doesn't exist" in result.output

    def test_edit_multiple_no_changes_errors(self, runner: CliRunner, tmp_path: Path, minimal_zettel: str) -> None:
        a = tmp_path / "a.md"
        b = tmp_path / "b.md"
        a.write_text(minimal_zettel)
        b.write_text(minimal_zettel)

        result = runner.invoke(
            cli,
            ["edit", str(a), str(b)],
            catch_exceptions=False,
        )

        assert result.exit_code == 1
        assert "TUI edit requires a single path" in result.output
