from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from bim.tui.edit_note import EditNoteApp, EditScreen, _gather_changes
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.naive_timezone import set_naive_timezone
from textual.app import App, ComposeResult
from textual.screen import Screen
from textual.widgets import Button, Checkbox, Input, Select, Static

from tests.tools.bim.date_range_cases import DATE_RANGE, DATE_RANGE_THREE_ZONES, with_date


def _fake_zettel_data(
    metadata: dict[str, Any] | None = None,
) -> MagicMock:
    data = MagicMock()
    data.metadata = metadata or {
        "title": "Test Note",
        "type": "note",
        "tags": ["tag1", "tag2"],
        "processed": False,
        "publish": False,
    }
    data.reference = {}
    data.sections = [("body", "Some content")]
    return data


class EditHost(App[dict[str, Any] | None]):
    """Host app for testing EditScreen modal."""

    def __init__(self, path: Path) -> None:
        super().__init__()
        self._path = path
        self.result: dict[str, Any] | None = None

    def compose(self) -> ComposeResult:
        yield Button("trigger")

    def on_mount(self) -> None:
        self.push_screen(EditScreen(self._path), callback=self._on_result)

    def _on_result(self, value: dict[str, Any] | None) -> None:
        self.result = value
        self.exit()


class TestGatherChanges:
    def test_no_changes(self):
        original = {"title": "T", "type": "note", "tags": ["a"], "processed": False, "publish": False}
        query_one = MagicMock()

        title_input = MagicMock(spec=Input)
        title_input.value = "T"
        type_select = MagicMock(spec=Select)
        type_select.value = "note"
        tags_input = MagicMock(spec=Input)
        tags_input.value = "a"
        processed_cb = MagicMock(spec=Checkbox)
        processed_cb.value = False
        publish_cb = MagicMock(spec=Checkbox)
        publish_cb.value = False

        def side_effect(selector, cls):
            return {
                "#edit-title": title_input,
                "#edit-type": type_select,
                "#edit-tags": tags_input,
                "#edit-processed": processed_cb,
                "#edit-publish": publish_cb,
            }[selector]

        query_one.side_effect = side_effect
        assert _gather_changes(query_one, original) == {}

    def test_title_changed(self):
        original = {"title": "Old", "type": "note", "tags": [], "processed": False, "publish": False}
        query_one = MagicMock()

        title_input = MagicMock(spec=Input)
        title_input.value = "New"
        type_select = MagicMock(spec=Select)
        type_select.value = "note"
        tags_input = MagicMock(spec=Input)
        tags_input.value = ""
        processed_cb = MagicMock(spec=Checkbox)
        processed_cb.value = False
        publish_cb = MagicMock(spec=Checkbox)
        publish_cb.value = False

        def side_effect(selector, cls):
            return {
                "#edit-title": title_input,
                "#edit-type": type_select,
                "#edit-tags": tags_input,
                "#edit-processed": processed_cb,
                "#edit-publish": publish_cb,
            }[selector]

        query_one.side_effect = side_effect
        changes = _gather_changes(query_one, original)
        assert changes == {"title": "New"}


class TestEditNoteApp:
    @pytest.mark.anyio
    async def test_form_renders_fields(self, mocker):
        fake_data = _fake_zettel_data()
        mocker.patch(
            "bim.tui.edit_note.get_repo"
        ).return_value.find_by_location.return_value.get_data.return_value = fake_data
        mocker.patch("bim.tui.edit_note.get_formatter").return_value = MagicMock()
        mocker.patch("bim.tui.edit_note.PrintZettelUseCase").return_value.execute.return_value = "preview"

        app = EditNoteApp(Path("/tmp/test.md"))
        async with app.run_test(size=(80, 30)) as pilot:
            await pilot.pause()
            title = app.query_one("#edit-title", Input)
            assert title.value == "Test Note"
            tags = app.query_one("#edit-tags", Input)
            assert tags.value == "tag1, tag2"

    @pytest.mark.anyio
    async def test_cancel_exits(self, mocker):
        fake_data = _fake_zettel_data()
        mocker.patch(
            "bim.tui.edit_note.get_repo"
        ).return_value.find_by_location.return_value.get_data.return_value = fake_data
        mocker.patch("bim.tui.edit_note.get_formatter").return_value = MagicMock()
        mocker.patch("bim.tui.edit_note.PrintZettelUseCase").return_value.execute.return_value = "preview"

        app = EditNoteApp(Path("/tmp/test.md"))
        async with app.run_test(size=(80, 30)) as pilot:
            await pilot.pause()
            await pilot.press("escape")
            await pilot.pause()
        assert app.return_code == 0

    @pytest.mark.anyio
    async def test_save_failure_notifies_error_severity(self, mocker):
        fake_data = _fake_zettel_data()
        mocker.patch(
            "bim.tui.edit_note.get_repo"
        ).return_value.find_by_location.return_value.get_data.return_value = fake_data
        mocker.patch("bim.dependencies.get_repo")
        mocker.patch("bim.tui.edit_note.get_formatter").return_value = MagicMock()
        mocker.patch("bim.tui.edit_note.PrintZettelUseCase").return_value.execute.return_value = "preview"
        mock_command = mocker.patch("bim.commands.edit_note.edit_note.CommandEditNote")
        mock_command.return_value.execute.return_value = CommandResult(success=False, error="No changes provided")

        app = EditNoteApp(Path("/tmp/test.md"))
        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.pause()
            notify_mock = mocker.patch.object(app, "notify")
            title = app.query_one("#edit-title", Input)
            title.value = "Changed Title"
            await pilot.pause()
            await pilot.click("#save-btn")
            await pilot.pause()

        notify_mock.assert_any_call("No changes provided", severity="error", markup=False)

    @pytest.mark.anyio
    async def test_save_success_notifies_information_severity(self, mocker):
        fake_data = _fake_zettel_data()
        mocker.patch(
            "bim.tui.edit_note.get_repo"
        ).return_value.find_by_location.return_value.get_data.return_value = fake_data
        mocker.patch("bim.dependencies.get_repo")
        mocker.patch("bim.tui.edit_note.get_formatter").return_value = MagicMock()
        mocker.patch("bim.tui.edit_note.PrintZettelUseCase").return_value.execute.return_value = "preview"
        mock_command = mocker.patch("bim.commands.edit_note.edit_note.CommandEditNote")
        mock_command.return_value.execute.return_value = CommandResult(success=True, output="Updated test.md")

        app = EditNoteApp(Path("/tmp/test.md"))
        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.pause()
            notify_mock = mocker.patch.object(app, "notify")
            title = app.query_one("#edit-title", Input)
            title.value = "Changed Title"
            await pilot.pause()
            await pilot.click("#save-btn")
            await pilot.pause()

        notify_mock.assert_any_call("Updated test.md", severity="information", markup=False)

    @pytest.mark.anyio
    async def test_save_warning_notifies_warning_severity(self, mocker):
        fake_data = _fake_zettel_data()
        mocker.patch(
            "bim.tui.edit_note.get_repo"
        ).return_value.find_by_location.return_value.get_data.return_value = fake_data
        mocker.patch("bim.dependencies.get_repo")
        mocker.patch("bim.tui.edit_note.get_formatter").return_value = MagicMock()
        mocker.patch("bim.tui.edit_note.PrintZettelUseCase").return_value.execute.return_value = "preview"
        mock_command = mocker.patch("bim.commands.edit_note.edit_note.CommandEditNote")
        mock_command.return_value.execute.return_value = CommandResult(
            success=True, warnings=["stale.md doesn't exist"]
        )

        app = EditNoteApp(Path("/tmp/test.md"))
        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.pause()
            notify_mock = mocker.patch.object(app, "notify")
            title = app.query_one("#edit-title", Input)
            title.value = "Changed Title"
            await pilot.pause()
            await pilot.click("#save-btn")
            await pilot.pause()

        notify_mock.assert_any_call("stale.md doesn't exist", severity="warning", markup=False)


class TestEditScreen:
    @pytest.mark.anyio
    async def test_cancel_dismisses_none(self, mocker):
        fake_data = _fake_zettel_data()
        mocker.patch(
            "bim.tui.edit_note.get_repo"
        ).return_value.find_by_location.return_value.get_data.return_value = fake_data
        mocker.patch("bim.tui.edit_note.get_formatter").return_value = MagicMock()
        mocker.patch("bim.tui.edit_note.PrintZettelUseCase").return_value.execute.return_value = "preview"

        app = EditHost(Path("/tmp/test.md"))
        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.pause()
            await pilot.click("#cancel-btn")
            await pilot.pause()
        assert app.result is None

    @pytest.mark.anyio
    async def test_save_failure_notifies_error_severity(self, mocker):
        fake_data = _fake_zettel_data()
        mocker.patch(
            "bim.tui.edit_note.get_repo"
        ).return_value.find_by_location.return_value.get_data.return_value = fake_data
        mocker.patch("bim.dependencies.get_repo")
        mocker.patch("bim.tui.edit_note.get_formatter").return_value = MagicMock()
        mocker.patch("bim.tui.edit_note.PrintZettelUseCase").return_value.execute.return_value = "preview"
        mock_command = mocker.patch("bim.commands.edit_note.edit_note.CommandEditNote")
        mock_command.return_value.execute.return_value = CommandResult(success=False, error="No changes provided")

        app = EditHost(Path("/tmp/test.md"))
        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.pause()
            notify_mock = mocker.patch.object(app, "notify")
            title = app.screen.query_one("#edit-title", Input)
            title.value = "Changed Title"
            await pilot.pause()
            await pilot.click("#save-btn")
            await pilot.pause()

        notify_mock.assert_any_call("No changes provided", severity="error", markup=False)
        assert app.result == {"file_path": "/tmp/test.md"}

    @pytest.mark.anyio
    async def test_save_success_notifies_information_severity(self, mocker):
        fake_data = _fake_zettel_data()
        mocker.patch(
            "bim.tui.edit_note.get_repo"
        ).return_value.find_by_location.return_value.get_data.return_value = fake_data
        mocker.patch("bim.dependencies.get_repo")
        mocker.patch("bim.tui.edit_note.get_formatter").return_value = MagicMock()
        mocker.patch("bim.tui.edit_note.PrintZettelUseCase").return_value.execute.return_value = "preview"
        mock_command = mocker.patch("bim.commands.edit_note.edit_note.CommandEditNote")
        mock_command.return_value.execute.return_value = CommandResult(success=True, output="Updated test.md")

        app = EditHost(Path("/tmp/test.md"))
        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.pause()
            notify_mock = mocker.patch.object(app, "notify")
            title = app.screen.query_one("#edit-title", Input)
            title.value = "Changed Title"
            await pilot.pause()
            await pilot.click("#save-btn")
            await pilot.pause()

        notify_mock.assert_any_call("Updated test.md", severity="information", markup=False)
        assert app.result == {"file_path": "/tmp/test.md"}

    @pytest.mark.anyio
    async def test_save_success_with_warning_and_no_output_skips_information_call(self, mocker):
        fake_data = _fake_zettel_data()
        mocker.patch(
            "bim.tui.edit_note.get_repo"
        ).return_value.find_by_location.return_value.get_data.return_value = fake_data
        mocker.patch("bim.dependencies.get_repo")
        mocker.patch("bim.tui.edit_note.get_formatter").return_value = MagicMock()
        mocker.patch("bim.tui.edit_note.PrintZettelUseCase").return_value.execute.return_value = "preview"
        mock_command = mocker.patch("bim.commands.edit_note.edit_note.CommandEditNote")
        mock_command.return_value.execute.return_value = CommandResult(
            success=True, warnings=["stale.md doesn't exist"]
        )

        app = EditHost(Path("/tmp/test.md"))
        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.pause()
            notify_mock = mocker.patch.object(app, "notify")
            title = app.screen.query_one("#edit-title", Input)
            title.value = "Changed Title"
            await pilot.pause()
            await pilot.click("#save-btn")
            await pilot.pause()

        notify_mock.assert_any_call("stale.md doesn't exist", severity="warning", markup=False)
        assert all(call.kwargs.get("severity") != "information" for call in notify_mock.call_args_list)
        assert app.result == {"file_path": "/tmp/test.md"}


def _write_dated_note(tmp_path: Path, minimal_zettel: str, when: datetime) -> Path:
    path = tmp_path / "dated-note.md"
    path.write_text(with_date(minimal_zettel, when.isoformat()), encoding="utf-8")
    return path


def _preview_text(root: App[Any] | Screen[Any]) -> str:
    return str(root.query_one("#preview", Static).render())


_FORM_CONTROLS = (
    "#edit-title",
    "#edit-type",
    "#edit-tags",
    "#edit-processed",
    "#edit-publish",
    "#save-btn",
    "#cancel-btn",
)

NON_VALUE_ERRORS = pytest.mark.parametrize("error_type", [RuntimeError, TypeError, KeyError, AttributeError])


def _assert_form_enabled(root: App[Any] | Screen[Any]) -> None:
    for selector in _FORM_CONTROLS:
        widget = root.query_one(selector)
        assert widget.disabled is False, selector
        assert widget.is_disabled is False, selector


def _patch_edit_command(mocker) -> MagicMock:
    mocker.patch("bim.dependencies.get_repo")
    command = mocker.patch("bim.commands.edit_note.edit_note.CommandEditNote")
    command.return_value.execute.return_value = CommandResult(success=True, output="Updated dated-note.md")
    return command


def _assert_saved_title_change(command: MagicMock) -> None:
    assert command.call_count == 1
    assert command.call_args.kwargs["params"].changes == {"title": "Changed Title"}
    command.return_value.execute.assert_called_once_with()


def _execute_failing_for(bad_title: str, error: Exception):
    def execute(data):
        if data.metadata.get("title") == bad_title:
            raise error
        return f"formatted {data.metadata.get('title')}"

    return execute


class TestEditNoteAppDateRange:
    @DATE_RANGE_THREE_ZONES
    @pytest.mark.anyio
    async def test_date_range_error_shows_message_and_keeps_form_enabled(
        self, tmp_path, minimal_zettel, zone, other_zone, value, near, message
    ):
        set_naive_timezone(zone)
        app = EditNoteApp(_write_dated_note(tmp_path, minimal_zettel, value))
        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.pause()
            assert _preview_text(app) == message
            _assert_form_enabled(app)
            assert app.query_one("#edit-title", Input).value == "Original Title"
            assert app.is_running is True

            app.query_one("#edit-title", Input).value = "Changed Title"
            await pilot.pause()
            assert _preview_text(app) == message
            _assert_form_enabled(app)
            assert app.is_running is True

    @DATE_RANGE_THREE_ZONES
    @pytest.mark.anyio
    async def test_date_range_error_save_click_applies_changes(
        self, mocker, tmp_path, minimal_zettel, zone, other_zone, value, near, message
    ):
        set_naive_timezone(zone)
        command = _patch_edit_command(mocker)
        path = _write_dated_note(tmp_path, minimal_zettel, value)
        app = EditNoteApp(path)
        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.pause()
            app.query_one("#edit-title", Input).value = "Changed Title"
            await pilot.pause()
            assert _preview_text(app) == message
            await pilot.click("#save-btn")
            await pilot.pause()

        _assert_saved_title_change(command)
        assert command.call_args.kwargs["params"].paths == [path]

    @NON_VALUE_ERRORS
    @pytest.mark.anyio
    async def test_date_range_guard_lets_non_value_errors_propagate(self, mocker, tmp_path, minimal_zettel, error_type):
        path = tmp_path / "note.md"
        path.write_text(minimal_zettel, encoding="utf-8")
        use_case = mocker.patch("bim.tui.edit_note.PrintZettelUseCase").return_value
        use_case.execute.side_effect = _execute_failing_for("Broken", error_type("formatter exploded"))

        app = EditNoteApp(path)
        with pytest.raises(error_type, match="formatter exploded"):
            async with app.run_test(size=(100, 50)) as pilot:
                await pilot.pause()
                preview = app.query_one("#preview", Static)
                assert "formatted Original Title" in str(preview.render())
                app.query_one("#edit-title", Input).value = "Broken"
                await pilot.pause()

        assert "formatter exploded" not in str(preview.render())

    @DATE_RANGE
    @pytest.mark.anyio
    async def test_date_range_near_miss_shows_formatted_note(
        self, tmp_path, minimal_zettel, zone, other_zone, value, near, message
    ):
        set_naive_timezone(zone)
        app = EditNoteApp(_write_dated_note(tmp_path, minimal_zettel, near))
        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.pause()
            text = _preview_text(app)
            assert "Original Title" in text
            assert "outside the calendar range" not in text

            app.query_one("#edit-title", Input).value = "Changed Title"
            await pilot.pause()
            text = _preview_text(app)
            assert "Changed Title" in text
            assert "outside the calendar range" not in text

    @DATE_RANGE
    @pytest.mark.anyio
    async def test_date_range_zone_where_instant_fits_shows_formatted_note(
        self, tmp_path, minimal_zettel, zone, other_zone, value, near, message
    ):
        set_naive_timezone(other_zone)
        app = EditNoteApp(_write_dated_note(tmp_path, minimal_zettel, value))
        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.pause()
            text = _preview_text(app)
            assert "Original Title" in text
            assert "outside the calendar range" not in text


class TestEditScreenDateRange:
    @DATE_RANGE_THREE_ZONES
    @pytest.mark.anyio
    async def test_date_range_error_shows_message_and_keeps_form_enabled(
        self, tmp_path, minimal_zettel, zone, other_zone, value, near, message
    ):
        set_naive_timezone(zone)
        app = EditHost(_write_dated_note(tmp_path, minimal_zettel, value))
        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.pause()
            assert isinstance(app.screen, EditScreen)
            assert _preview_text(app.screen) == message
            _assert_form_enabled(app.screen)
            assert app.screen.query_one("#edit-title", Input).value == "Original Title"
            assert app.is_running is True

            app.screen.query_one("#edit-title", Input).value = "Changed Title"
            await pilot.pause()
            assert _preview_text(app.screen) == message
            _assert_form_enabled(app.screen)
            assert app.is_running is True
            assert app.result is None

    @DATE_RANGE_THREE_ZONES
    @pytest.mark.anyio
    async def test_date_range_error_save_click_applies_changes(
        self, mocker, tmp_path, minimal_zettel, zone, other_zone, value, near, message
    ):
        set_naive_timezone(zone)
        command = _patch_edit_command(mocker)
        path = _write_dated_note(tmp_path, minimal_zettel, value)
        app = EditHost(path)
        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.pause()
            assert isinstance(app.screen, EditScreen)
            app.screen.query_one("#edit-title", Input).value = "Changed Title"
            await pilot.pause()
            assert _preview_text(app.screen) == message
            await pilot.click("#save-btn")
            await pilot.pause()

        _assert_saved_title_change(command)
        assert command.call_args.kwargs["params"].paths == [path]
        assert app.result == {"file_path": str(path)}

    @NON_VALUE_ERRORS
    @pytest.mark.anyio
    async def test_date_range_guard_lets_non_value_errors_propagate(self, mocker, tmp_path, minimal_zettel, error_type):
        path = tmp_path / "note.md"
        path.write_text(minimal_zettel, encoding="utf-8")
        use_case = mocker.patch("bim.tui.edit_note.PrintZettelUseCase").return_value
        use_case.execute.side_effect = _execute_failing_for("Broken", error_type("formatter exploded"))

        app = EditHost(path)
        with pytest.raises(error_type, match="formatter exploded"):
            async with app.run_test(size=(100, 50)) as pilot:
                await pilot.pause()
                assert isinstance(app.screen, EditScreen)
                preview = app.screen.query_one("#preview", Static)
                assert "formatted Original Title" in str(preview.render())
                app.screen.query_one("#edit-title", Input).value = "Broken"
                await pilot.pause()

        assert "formatter exploded" not in str(preview.render())
        assert app.result is None

    @DATE_RANGE
    @pytest.mark.anyio
    async def test_date_range_near_miss_shows_formatted_note(
        self, tmp_path, minimal_zettel, zone, other_zone, value, near, message
    ):
        set_naive_timezone(zone)
        app = EditHost(_write_dated_note(tmp_path, minimal_zettel, near))
        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.pause()
            text = _preview_text(app.screen)
            assert "Original Title" in text
            assert "outside the calendar range" not in text

            app.screen.query_one("#edit-title", Input).value = "Changed Title"
            await pilot.pause()
            text = _preview_text(app.screen)
            assert "Changed Title" in text
            assert "outside the calendar range" not in text

    @DATE_RANGE
    @pytest.mark.anyio
    async def test_date_range_zone_where_instant_fits_shows_formatted_note(
        self, tmp_path, minimal_zettel, zone, other_zone, value, near, message
    ):
        set_naive_timezone(other_zone)
        app = EditHost(_write_dated_note(tmp_path, minimal_zettel, value))
        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.pause()
            text = _preview_text(app.screen)
            assert "Original Title" in text
            assert "outside the calendar range" not in text
