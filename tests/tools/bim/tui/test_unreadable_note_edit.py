from __future__ import annotations

from pathlib import Path

import pytest
from bim.cli import cli
from bim.tui.query import KanbanCard, KanbanTuiApp, QueryTuiApp
from textual.widgets import DataTable

_REPO_PKG = "buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository"
_RUST_OFF = f"{_REPO_PKG}.markdown_zettel_repository._HAS_RUST"
_FIND = f"{_REPO_PKG}.MarkdownZettelRepository.find_by_location"
_BAD_BYTES = b"---\nid: 1\n---\n\xff\xfe bad\n"
_GOOD_BYTES = b"---\nid: 2\ntitle: Good\ntype: note\n---\nbody\n"

_READ_ERRORS = [
    pytest.param(lambda: OSError("denied"), "denied", id="oserror"),
    pytest.param(
        lambda: UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte"),
        "invalid start byte",
        id="unicode",
    ),
]


@pytest.fixture(params=["rust", "python"])
def parser(request, mocker):
    if request.param == "python":
        mocker.patch(_RUST_OFF, False)
    return request.param


@pytest.fixture
def notes(tmp_path):
    a = tmp_path / "a.md"
    b = tmp_path / "b.md"
    a.write_bytes(_GOOD_BYTES)
    b.write_bytes(_BAD_BYTES)
    return a, b


def _rows(a: Path, b: Path) -> list[dict]:
    return [
        {"title": "Alpha", "status": "todo", "file_path": str(a)},
        {"title": "Beta", "status": "todo", "file_path": str(b)},
    ]


def _query_app(a: Path, b: Path) -> QueryTuiApp:
    return QueryTuiApp(rows=_rows(a, b), columns=["title", "status", "file_path"])


def _kanban_app(a: Path, b: Path) -> KanbanTuiApp:
    return KanbanTuiApp(rows=_rows(a, b), columns=["title", "status", "file_path"], group_by="status")


def _card_for(app: KanbanTuiApp, path: Path) -> KanbanCard:
    return next(c for c in app.query(KanbanCard) if c.row["file_path"] == str(path))


def _table_rows(app: QueryTuiApp) -> list[list]:
    table = app.query_one(DataTable)
    return [list(table.get_row_at(i)) for i in range(table.row_count)]


def _assert_error_toast(notify_mock, name: str, detail: str | None = None) -> None:
    assert notify_mock.call_count >= 1
    for call in notify_mock.call_args_list:
        assert call.args[0].startswith(f"{name}:")
        assert call.kwargs["severity"] == "error"
        assert call.kwargs["markup"] is False
        if detail is not None:
            assert detail in call.args[0]


async def _select_query(app: QueryTuiApp, pilot, row: int) -> None:
    await pilot.pause()
    app.query_one(DataTable).move_cursor(row=row)
    await pilot.pause()


async def _select_kanban(app: KanbanTuiApp, pilot, path: Path) -> None:
    await pilot.pause()
    _card_for(app, path).focus()
    await pilot.pause()


class TestEditCliUnreadableNote:
    def test_edit_bad_bytes_note_exits_1_with_failure_and_no_traceback(self, runner, tmp_path, parser):
        note = tmp_path / "b.md"
        note.write_bytes(_BAD_BYTES)

        result = runner.invoke(cli, ["edit", str(note)])

        assert result.exit_code == 1
        assert "b.md:" in result.output
        assert "Traceback" not in result.output
        assert note.read_bytes() == _BAD_BYTES

    @pytest.mark.parametrize(("make_exc", "detail"), _READ_ERRORS)
    def test_edit_good_note_with_failing_read_exits_1_with_failure(self, runner, tmp_path, mocker, make_exc, detail):
        note = tmp_path / "c.md"
        note.write_bytes(_GOOD_BYTES)
        mocker.patch(_FIND, side_effect=make_exc())

        result = runner.invoke(cli, ["edit", str(note)])

        assert result.exit_code == 1
        assert "c.md:" in result.output
        assert detail in result.output
        assert "Traceback" not in result.output
        assert note.read_bytes() == _GOOD_BYTES

    def test_edit_failure_text_with_markup_brackets_reaches_console_verbatim(self, runner, tmp_path, mocker):
        note = tmp_path / "c.md"
        note.write_bytes(_GOOD_BYTES)
        mocker.patch(_FIND, side_effect=OSError("[bad] denied"))

        result = runner.invoke(cli, ["edit", str(note)])

        assert result.exit_code == 1
        assert "c.md: [bad] denied" in result.output
        assert "Traceback" not in result.output

    def test_edit_never_runs_the_app_when_note_is_unreadable(self, runner, tmp_path, mocker):
        note = tmp_path / "c.md"
        note.write_bytes(_GOOD_BYTES)
        mocker.patch(_FIND, side_effect=OSError("denied"))
        run = mocker.patch("bim.tui.edit_note.EditNoteApp.run")

        result = runner.invoke(cli, ["edit", str(note)])

        assert isinstance(result.exception, SystemExit)
        assert "c.md:" in result.output
        run.assert_not_called()


class TestQueryTuiEditUnreadableNote:
    @pytest.mark.anyio
    async def test_query_tui_edit_on_unreadable_note_notifies_error_and_opens_no_screen(self, mocker, notes, parser):
        a, b = notes
        app = _query_app(a, b)
        async with app.run_test(size=(80, 24)) as pilot:
            await _select_query(app, pilot, 1)
            notify_mock = mocker.patch.object(app, "notify")
            push_mock = mocker.patch.object(app, "push_screen")
            app.action_edit()
            await pilot.pause()

            assert len(app.screen_stack) == 1
        _assert_error_toast(notify_mock, "b.md")
        push_mock.assert_not_called()

    @pytest.mark.anyio
    async def test_query_tui_edit_on_readable_note_opens_screen_without_error(self, mocker, notes):
        a, b = notes
        app = _query_app(a, b)
        async with app.run_test(size=(80, 24)) as pilot:
            await _select_query(app, pilot, 0)
            notify_mock = mocker.patch.object(app, "notify")
            app.action_edit()
            await pilot.pause()

            assert len(app.screen_stack) == 2
        notify_mock.assert_not_called()

    @pytest.mark.anyio
    @pytest.mark.parametrize(("make_exc", "detail"), _READ_ERRORS)
    async def test_query_tui_edit_surfaces_each_read_error_kind(self, mocker, notes, make_exc, detail):
        a, b = notes
        app = _query_app(a, b)
        async with app.run_test(size=(80, 24)) as pilot:
            await _select_query(app, pilot, 0)
            mocker.patch(_FIND, side_effect=make_exc())
            notify_mock = mocker.patch.object(app, "notify")
            push_mock = mocker.patch.object(app, "push_screen")
            app.action_edit()
            await pilot.pause()

        _assert_error_toast(notify_mock, "a.md", detail)
        push_mock.assert_not_called()

    @pytest.mark.anyio
    async def test_query_tui_edit_toast_with_markup_brackets_raises_nothing_with_real_notify(self, mocker, notes):
        a, b = notes
        app = _query_app(a, b)
        async with app.run_test(size=(80, 24)) as pilot:
            await _select_query(app, pilot, 0)
            mocker.patch(_FIND, side_effect=OSError("[bad] denied"))
            app.action_edit()
            await pilot.pause()

            assert len(app.screen_stack) == 1
            assert any("[bad] denied" in n.message for n in app._notifications)

    @pytest.mark.anyio
    async def test_query_tui_edit_done_on_unreadable_note_notifies_error_and_keeps_row(self, mocker, notes, parser):
        a, b = notes
        app = _query_app(a, b)
        async with app.run_test(size=(80, 24)) as pilot:
            await _select_query(app, pilot, 1)
            before = _table_rows(app)
            notify_mock = mocker.patch.object(app, "notify")
            app._on_edit_done({"file_path": str(b)})
            await pilot.pause()
            after = _table_rows(app)

        _assert_error_toast(notify_mock, "b.md")
        assert after == before
        assert "Beta" in after[1]

    @pytest.mark.anyio
    @pytest.mark.parametrize(("make_exc", "detail"), _READ_ERRORS)
    async def test_query_tui_edit_done_surfaces_each_read_error_kind(self, mocker, notes, make_exc, detail):
        a, b = notes
        app = _query_app(a, b)
        async with app.run_test(size=(80, 24)) as pilot:
            await _select_query(app, pilot, 0)
            before = _table_rows(app)
            mocker.patch(_FIND, side_effect=make_exc())
            notify_mock = mocker.patch.object(app, "notify")
            app._on_edit_done({"file_path": str(a)})
            await pilot.pause()
            after = _table_rows(app)

        _assert_error_toast(notify_mock, "a.md", detail)
        assert after == before

    @pytest.mark.anyio
    async def test_query_tui_edit_done_toast_with_markup_brackets_raises_nothing_with_real_notify(self, mocker, notes):
        a, b = notes
        app = _query_app(a, b)
        async with app.run_test(size=(80, 24)) as pilot:
            await _select_query(app, pilot, 0)
            mocker.patch(_FIND, side_effect=OSError("[bad] denied"))
            app._on_edit_done({"file_path": str(a)})
            await pilot.pause()

            assert any("[bad] denied" in n.message for n in app._notifications)

    @pytest.mark.anyio
    async def test_query_tui_edit_done_with_none_result_does_not_notify(self, mocker, notes):
        a, b = notes
        app = _query_app(a, b)
        async with app.run_test(size=(80, 24)) as pilot:
            await _select_query(app, pilot, 1)
            notify_mock = mocker.patch.object(app, "notify")
            app._on_edit_done(None)
            await pilot.pause()

        notify_mock.assert_not_called()


class TestKanbanTuiEditUnreadableNote:
    @pytest.mark.anyio
    async def test_kanban_tui_edit_on_unreadable_note_notifies_error_and_opens_no_screen(self, mocker, notes, parser):
        a, b = notes
        app = _kanban_app(a, b)
        async with app.run_test(size=(100, 30)) as pilot:
            await _select_kanban(app, pilot, b)
            notify_mock = mocker.patch.object(app, "notify")
            push_mock = mocker.patch.object(app, "push_screen")
            app.action_edit()
            await pilot.pause()

            assert len(app.screen_stack) == 1
        _assert_error_toast(notify_mock, "b.md")
        push_mock.assert_not_called()

    @pytest.mark.anyio
    async def test_kanban_tui_edit_on_readable_note_opens_screen_without_error(self, mocker, notes):
        a, b = notes
        app = _kanban_app(a, b)
        async with app.run_test(size=(100, 30)) as pilot:
            await _select_kanban(app, pilot, a)
            notify_mock = mocker.patch.object(app, "notify")
            app.action_edit()
            await pilot.pause()

            assert len(app.screen_stack) == 2
        notify_mock.assert_not_called()

    @pytest.mark.anyio
    @pytest.mark.parametrize(("make_exc", "detail"), _READ_ERRORS)
    async def test_kanban_tui_edit_surfaces_each_read_error_kind(self, mocker, notes, make_exc, detail):
        a, b = notes
        app = _kanban_app(a, b)
        async with app.run_test(size=(100, 30)) as pilot:
            await _select_kanban(app, pilot, a)
            mocker.patch(_FIND, side_effect=make_exc())
            notify_mock = mocker.patch.object(app, "notify")
            push_mock = mocker.patch.object(app, "push_screen")
            app.action_edit()
            await pilot.pause()

        _assert_error_toast(notify_mock, "a.md", detail)
        push_mock.assert_not_called()

    @pytest.mark.anyio
    async def test_kanban_tui_edit_toast_with_markup_brackets_raises_nothing_with_real_notify(self, mocker, notes):
        a, b = notes
        app = _kanban_app(a, b)
        async with app.run_test(size=(100, 30)) as pilot:
            await _select_kanban(app, pilot, a)
            mocker.patch(_FIND, side_effect=OSError("[bad] denied"))
            app.action_edit()
            await pilot.pause()

            assert len(app.screen_stack) == 1
            assert any("[bad] denied" in n.message for n in app._notifications)

    @pytest.mark.anyio
    async def test_kanban_tui_edit_done_on_unreadable_note_notifies_error_and_keeps_card(self, mocker, notes, parser):
        a, b = notes
        app = _kanban_app(a, b)
        async with app.run_test(size=(100, 30)) as pilot:
            await _select_kanban(app, pilot, b)
            before = dict(_card_for(app, b).row)
            notify_mock = mocker.patch.object(app, "notify")
            app._on_edit_done({"file_path": str(b)})
            await pilot.pause()
            after = dict(_card_for(app, b).row)

        _assert_error_toast(notify_mock, "b.md")
        assert after == before
        assert after["title"] == "Beta"

    @pytest.mark.anyio
    @pytest.mark.parametrize(("make_exc", "detail"), _READ_ERRORS)
    async def test_kanban_tui_edit_done_surfaces_each_read_error_kind(self, mocker, notes, make_exc, detail):
        a, b = notes
        app = _kanban_app(a, b)
        async with app.run_test(size=(100, 30)) as pilot:
            await _select_kanban(app, pilot, a)
            before = dict(_card_for(app, a).row)
            mocker.patch(_FIND, side_effect=make_exc())
            notify_mock = mocker.patch.object(app, "notify")
            app._on_edit_done({"file_path": str(a)})
            await pilot.pause()
            after = dict(_card_for(app, a).row)

        _assert_error_toast(notify_mock, "a.md", detail)
        assert after == before

    @pytest.mark.anyio
    async def test_kanban_tui_edit_done_toast_with_markup_brackets_raises_nothing_with_real_notify(self, mocker, notes):
        a, b = notes
        app = _kanban_app(a, b)
        async with app.run_test(size=(100, 30)) as pilot:
            await _select_kanban(app, pilot, a)
            mocker.patch(_FIND, side_effect=OSError("[bad] denied"))
            app._on_edit_done({"file_path": str(a)})
            await pilot.pause()

            assert any("[bad] denied" in n.message for n in app._notifications)
