from __future__ import annotations

from pathlib import Path

import click
import pytest
from bim.cli import cli
from bim.tui.query import KanbanCard, KanbanTuiApp, QueryTuiApp
from textual.widgets import DataTable

from tests.tools.bim.unreadable_note_helpers import (
    FOREIGN_LOAD_ERRORS,
    MALFORMED_BYTES,
    MALFORMED_OTHER_BYTES,
    load_error,
)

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
        assert call.kwargs.get("timeout") != 0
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


# PRD 00265: a note whose front matter does not parse (the loader raises ValueError).
_BODY_ONLY_BRACKET = _GOOD_BYTES + b"id: [1\n"

_MALFORMED_CASES = [
    pytest.param(("b.md", MALFORMED_BYTES), id="b-unclosed-id"),
    pytest.param(("a.md", MALFORMED_OTHER_BYTES), id="a-unclosed-title"),
]

_APPS = [pytest.param(_query_app, id="query"), pytest.param(_kanban_app, id="kanban")]


@pytest.fixture(params=_MALFORMED_CASES)
def malformed_notes(request, tmp_path):
    """``a.md`` and ``b.md`` readable, then the named one overwritten with front matter that does not parse."""
    name, data = request.param
    a = tmp_path / "a.md"
    b = tmp_path / "b.md"
    a.write_bytes(_GOOD_BYTES)
    b.write_bytes(_GOOD_BYTES)
    bad = tmp_path / name
    bad.write_bytes(data)
    return a, b, bad


async def _select(app, pilot, a: Path, path: Path) -> None:
    if isinstance(app, KanbanTuiApp):
        await _select_kanban(app, pilot, path)
    else:
        await _select_query(app, pilot, 0 if path == a else 1)


def _shown(app, path: Path):
    if isinstance(app, KanbanTuiApp):
        return dict(_card_for(app, path).row)
    return _table_rows(app)


def _all_bytes(*paths: Path) -> list[bytes]:
    return [p.read_bytes() for p in paths]


class TestTuiEditMalformedFrontMatter:
    @pytest.mark.anyio
    @pytest.mark.parametrize("make_app", _APPS)
    async def test_tui_edit_on_malformed_note_notifies_parse_error_and_opens_no_screen(
        self, mocker, malformed_notes, parser, make_app
    ):
        a, b, bad = malformed_notes
        detail = load_error(bad)
        before = _all_bytes(a, b)
        app = make_app(a, b)
        async with app.run_test(size=(100, 30)) as pilot:
            await _select(app, pilot, a, bad)
            notify_mock = mocker.patch.object(app, "notify")
            push_mock = mocker.patch.object(app, "push_screen")
            app.action_edit()
            await pilot.pause()

            assert len(app.screen_stack) == 1
        _assert_error_toast(notify_mock, bad.name, detail)
        push_mock.assert_not_called()
        assert _all_bytes(a, b) == before

    @pytest.mark.anyio
    @pytest.mark.parametrize("make_app", _APPS)
    async def test_tui_edit_done_on_malformed_note_notifies_parse_error_and_keeps_entry(
        self, mocker, malformed_notes, parser, make_app
    ):
        a, b, bad = malformed_notes
        detail = load_error(bad)
        before_bytes = _all_bytes(a, b)
        app = make_app(a, b)
        async with app.run_test(size=(100, 30)) as pilot:
            await _select(app, pilot, a, bad)
            before = _shown(app, bad)
            notify_mock = mocker.patch.object(app, "notify")
            app._on_edit_done({"file_path": str(bad)})
            await pilot.pause()
            after = _shown(app, bad)

        _assert_error_toast(notify_mock, bad.name, detail)
        assert after == before
        assert _all_bytes(a, b) == before_bytes

    @pytest.mark.anyio
    @pytest.mark.parametrize("make_app", _APPS)
    async def test_tui_edit_opens_screen_when_bracket_sits_only_in_the_body(self, mocker, tmp_path, parser, make_app):
        a = tmp_path / "a.md"
        b = tmp_path / "b.md"
        a.write_bytes(_GOOD_BYTES)
        b.write_bytes(_BODY_ONLY_BRACKET)
        app = make_app(a, b)
        async with app.run_test(size=(100, 30)) as pilot:
            await _select(app, pilot, a, b)
            notify_mock = mocker.patch.object(app, "notify")
            app.action_edit()
            await pilot.pause()

            assert len(app.screen_stack) == 2
        notify_mock.assert_not_called()
        assert b.read_bytes() == _BODY_ONLY_BRACKET

    @pytest.mark.anyio
    @pytest.mark.parametrize("entry", ["edit", "edit_done"])
    @pytest.mark.parametrize("make_app", _APPS)
    async def test_tui_malformed_note_toast_stays_visible_with_real_notify(
        self, malformed_notes, parser, make_app, entry
    ):
        a, b, bad = malformed_notes
        detail = load_error(bad)
        app = make_app(a, b)
        async with app.run_test(size=(100, 30)) as pilot:
            await _select(app, pilot, a, bad)
            if entry == "edit":
                app.action_edit()
            else:
                app._on_edit_done({"file_path": str(bad)})
            await pilot.pause()

            assert len(app.screen_stack) == 1
            assert any(detail in n.message for n in app._notifications)


_OTHER_VALUE_ERROR = "date outside the calendar range"


class TestTuiEditAnyLoadValueError:
    @pytest.mark.anyio
    @pytest.mark.parametrize("entry", ["edit", "edit_done"])
    @pytest.mark.parametrize("make_app", _APPS)
    async def test_tui_reports_a_load_value_error_whatever_its_message(self, mocker, notes, parser, make_app, entry):
        a, b = notes
        before = _all_bytes(a, b)
        app = make_app(a, b)
        async with app.run_test(size=(100, 30)) as pilot:
            await _select(app, pilot, a, a)
            shown = _shown(app, a)
            mocker.patch(_FIND, side_effect=ValueError(_OTHER_VALUE_ERROR))
            notify_mock = mocker.patch.object(app, "notify")
            push_mock = mocker.patch.object(app, "push_screen")
            if entry == "edit":
                app.action_edit()
            else:
                app._on_edit_done({"file_path": str(a)})
            await pilot.pause()

            assert len(app.screen_stack) == 1
            assert _shown(app, a) == shown
        notify_mock.assert_called_once()
        assert notify_mock.call_args.args[0] == f"a.md: {_OTHER_VALUE_ERROR}"
        _assert_error_toast(notify_mock, "a.md", _OTHER_VALUE_ERROR)
        push_mock.assert_not_called()
        assert _all_bytes(a, b) == before


class TestTuiLoadErrorOutsideSkipContractEscapes:
    @pytest.mark.anyio
    @pytest.mark.parametrize("entry", ["edit", "edit_done"])
    @pytest.mark.parametrize("make_app", _APPS)
    @pytest.mark.parametrize("exc", FOREIGN_LOAD_ERRORS)
    async def test_tui_lets_a_load_error_that_is_not_oserror_or_valueerror_escape(
        self, mocker, notes, make_app, entry, exc
    ):
        a, b = notes
        before = _all_bytes(a, b)
        app = make_app(a, b)
        async with app.run_test(size=(100, 30)) as pilot:
            await _select(app, pilot, a, a)
            mocker.patch(_FIND, side_effect=exc)
            notify_mock = mocker.patch.object(app, "notify")
            with pytest.raises(type(exc)) as raised:
                if entry == "edit":
                    app.action_edit()
                else:
                    app._on_edit_done({"file_path": str(a)})

        assert raised.value is exc
        notify_mock.assert_not_called()
        assert _all_bytes(a, b) == before


def _squash(text: str) -> str:
    return " ".join(text.split())


class TestEditCliMalformedFrontMatter:
    @pytest.mark.parametrize(
        ("name", "data"),
        [
            pytest.param("b.md", MALFORMED_BYTES, id="b-unclosed-id"),
            pytest.param("other-note.md", MALFORMED_OTHER_BYTES, id="other-unclosed-title"),
        ],
    )
    def test_edit_malformed_note_exits_1_with_parse_error_and_never_runs_the_app(
        self, runner, tmp_path, mocker, parser, name, data
    ):
        note = tmp_path / name
        note.write_bytes(data)
        detail = load_error(note)
        run = mocker.patch("bim.tui.edit_note.EditNoteApp.run")

        result = runner.invoke(cli, ["edit", str(note)])

        assert isinstance(result.exception, SystemExit)
        assert result.exit_code == 1
        assert f"{name}:" in result.output
        assert _squash(detail) in _squash(result.output)
        assert "Traceback" not in result.output
        run.assert_not_called()
        assert note.read_bytes() == data

    def test_edit_runs_the_app_when_bracket_sits_only_in_the_body(self, runner, tmp_path, mocker, parser):
        note = tmp_path / "b.md"
        note.write_bytes(_BODY_ONLY_BRACKET)
        run = mocker.patch("bim.tui.edit_note.EditNoteApp.run")

        result = runner.invoke(cli, ["edit", str(note)])

        run.assert_called_once()
        assert "Failed to parse metadata" not in result.output
        assert note.read_bytes() == _BODY_ONLY_BRACKET

    def test_edit_reports_a_load_value_error_whatever_its_message(self, runner, tmp_path, mocker):
        note = tmp_path / "c.md"
        note.write_bytes(_GOOD_BYTES)
        mocker.patch(_FIND, side_effect=ValueError("other"))
        run = mocker.patch("bim.tui.edit_note.EditNoteApp.run")

        result = runner.invoke(cli, ["edit", str(note)])

        assert isinstance(result.exception, SystemExit)
        assert result.exit_code == 1
        assert "c.md: other" in _squash(result.output)
        assert "Traceback" not in result.output
        run.assert_not_called()
        assert note.read_bytes() == _GOOD_BYTES

    @pytest.mark.parametrize("exc", FOREIGN_LOAD_ERRORS)
    def test_edit_lets_a_load_error_that_is_not_oserror_or_valueerror_escape(self, runner, tmp_path, mocker, exc):
        note = tmp_path / "b.md"
        note.write_bytes(_GOOD_BYTES)
        mocker.patch(_FIND, side_effect=exc)
        run = mocker.patch("bim.tui.edit_note.EditNoteApp.run")

        # Click turns KeyboardInterrupt into Abort, chained to the original.
        expected_type = click.exceptions.Abort if isinstance(exc, KeyboardInterrupt) else type(exc)
        with pytest.raises(expected_type) as raised:
            runner.invoke(cli, ["edit", str(note)], catch_exceptions=False, standalone_mode=False)

        if isinstance(exc, KeyboardInterrupt):
            assert isinstance(raised.value, click.exceptions.Abort)
            assert raised.value.__cause__ is exc
        else:
            assert raised.value is exc
        run.assert_not_called()
        assert note.read_bytes() == _GOOD_BYTES
