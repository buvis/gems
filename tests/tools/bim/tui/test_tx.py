from __future__ import annotations

import threading
from unittest.mock import MagicMock, patch

import pytest
from bim.cli import cli
from bim.settings import BimSettings
from bim.shared import query_presentation
from bim.tui.query import KanbanCard, KanbanTuiApp, QueryTuiApp
from bim.tui.tx import TxScreen
from buvis.pybase.result import CommandResult
from click.testing import CliRunner
from textual.app import App
from textual.binding import Binding
from textual.widgets import Checkbox, DataTable, ListItem, ListView, OptionList, RichLog, Static, Switch

VERBS = ["status", "validate", "ingest", "maintain"]


def _sample_rows():
    return [
        {"title": "Alpha note", "type": "note", "file_path": "/tmp/alpha.md"},
        {"title": "Beta project", "type": "project", "file_path": "/tmp/beta.md"},
    ]


def _sample_columns():
    return ["title", "type", "file_path"]


def _settings(tag: str) -> BimSettings:
    return BimSettings(path_zettelkasten=f"/tmp/zk-{tag}", path_archive=f"/tmp/archive-{tag}")


class _FakeTxCommand:
    def __init__(self, recorder: _TxRecorder, verb: str) -> None:
        self._recorder = recorder
        self._verb = verb

    def execute(self) -> CommandResult:
        recorder = self._recorder
        recorder.executed.append(self._verb)
        recorder.exec_threads.append(threading.get_ident())
        recorder.started.set()
        if recorder.gate is not None:
            recorder.gate.wait(timeout=5)
        outcome = recorder.runs.get(self._verb, CommandResult(success=True, output=f"{self._verb}-done"))
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


class _TxRecorder:
    """Stands in for bim.dependencies.build_tx_command and records every call."""

    def __init__(self, runs=None, builds=None) -> None:
        self.runs = runs or {}
        self.builds = builds or {}
        self.calls: list[tuple[str, object, dict]] = []
        self.executed: list[str] = []
        self.exec_threads: list[int] = []
        self.gate: threading.Event | None = None
        self.started = threading.Event()

    def build(self, verb, settings, args):
        self.calls.append((verb, settings, dict(args)))
        if verb in self.builds:
            return self.builds[verb]
        return _FakeTxCommand(self, verb)


class _TxHost(App[None]):
    def __init__(self, settings) -> None:
        super().__init__()
        self._settings = settings

    def on_mount(self) -> None:
        self.push_screen(TxScreen(self._settings))


def _verb_list(screen):
    for widget_type in (OptionList, ListView):
        found = list(screen.query(widget_type))
        if found:
            return found[0]
    raise AssertionError("TxScreen has no ListView or OptionList of verbs")


def _verb_labels(screen) -> list[str]:
    widget = _verb_list(screen)
    if isinstance(widget, OptionList):
        return [str(widget.get_option_at_index(i).prompt) for i in range(widget.option_count)]
    return [" ".join(str(s.content) for s in item.query(Static)) for item in widget.query(ListItem)]


def _toggle(screen):
    for widget_type in (Switch, Checkbox):
        found = list(screen.query(widget_type))
        if found:
            return found[0]
    raise AssertionError("TxScreen has no Switch or Checkbox dry-run toggle")


def _log_lines(screen) -> list[str]:
    return [strip.text for strip in screen.query_one(RichLog).lines]


def _first_index(lines: list[str], text: str) -> int:
    return next(i for i, line in enumerate(lines) if text in line)


async def _select(pilot, index: int) -> None:
    widget = _verb_list(pilot.app.screen)
    widget.focus()
    await pilot.pause()
    if isinstance(widget, OptionList):
        widget.highlighted = index
    else:
        widget.index = index
    await pilot.pause()
    await pilot.press("enter")
    await pilot.pause()


async def _settle(pilot) -> None:
    await pilot.app.workers.wait_for_complete()
    await pilot.pause()
    await pilot.pause()


async def _run_verb(pilot, index: int) -> None:
    await _select(pilot, index)
    await _settle(pilot)


class TestTxScreenVerbs:
    @pytest.mark.anyio
    async def test_lists_exactly_the_four_verbs_in_order(self):
        app = _TxHost(_settings("a"))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            labels = _verb_labels(app.screen)

        assert len(labels) == 4
        for label, verb in zip(labels, VERBS, strict=True):
            assert verb in label.lower()
            assert not any(other in label.lower() for other in VERBS if other != verb)

    @pytest.mark.anyio
    async def test_each_selection_builds_that_verb_with_the_screen_settings_and_dry_run_off(self, mocker):
        recorder = _TxRecorder()
        mocker.patch("bim.dependencies.build_tx_command", new=recorder.build)
        settings = _settings("a")
        app = _TxHost(settings)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            for index in range(4):
                await _run_verb(pilot, index)

        assert [call[0] for call in recorder.calls] == VERBS
        assert all(call[1] is settings for call in recorder.calls)
        assert all(call[2] == {"dry_run": False} for call in recorder.calls)
        assert recorder.executed == VERBS

    @pytest.mark.anyio
    @pytest.mark.parametrize("index", range(4), ids=VERBS)
    async def test_dry_run_toggle_defaults_off_and_is_read_at_selection_time_for_every_verb(self, mocker, index):
        recorder = _TxRecorder()
        mocker.patch("bim.dependencies.build_tx_command", new=recorder.build)
        settings = _settings("b")
        app = _TxHost(settings)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            toggle = _toggle(app.screen)
            assert toggle.value is False
            toggle.value = True
            await pilot.pause()
            await _run_verb(pilot, index)
            toggle.value = False
            await pilot.pause()
            await _run_verb(pilot, index)

        assert recorder.calls == [
            (VERBS[index], settings, {"dry_run": True}),
            (VERBS[index], settings, {"dry_run": False}),
        ]


class TestTxScreenRun:
    @pytest.mark.anyio
    async def test_execute_runs_on_a_worker_thread_not_the_event_loop_thread(self, mocker):
        recorder = _TxRecorder()
        mocker.patch("bim.dependencies.build_tx_command", new=recorder.build)
        loop_thread = threading.get_ident()
        app = _TxHost(_settings("a"))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _run_verb(pilot, 0)

        assert recorder.executed == ["status"]
        assert recorder.exec_threads[0] != loop_thread

    @pytest.mark.anyio
    async def test_renders_output_then_each_warning_then_marked_error(self, mocker):
        result = CommandResult(
            success=False,
            output="partial-out-9",
            warnings=["warn-first-3", "warn-second-4"],
            error="sink-error-5",
        )
        recorder = _TxRecorder(runs={"ingest": result})
        mocker.patch("bim.dependencies.build_tx_command", new=recorder.build)
        app = _TxHost(_settings("a"))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _run_verb(pilot, 2)
            lines = _log_lines(app.screen)

        texts = ("partial-out-9", "warn-first-3", "warn-second-4", "sink-error-5")
        order = [_first_index(lines, text) for text in texts]
        assert order == sorted(order)
        assert len(set(order)) == 4
        error_line = lines[order[-1]]
        assert error_line.replace("sink-error-5", "").strip() != ""

    @pytest.mark.anyio
    async def test_successful_result_renders_each_warning_after_the_output(self, mocker):
        result = CommandResult(success=True, output="green-out-11", warnings=["green-warn-a", "green-warn-b"])
        recorder = _TxRecorder(runs={"validate": result})
        mocker.patch("bim.dependencies.build_tx_command", new=recorder.build)
        app = _TxHost(_settings("a"))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _run_verb(pilot, 1)
            lines = _log_lines(app.screen)

        order = [_first_index(lines, text) for text in ("green-out-11", "green-warn-a", "green-warn-b")]
        assert order == sorted(order)
        assert len(set(order)) == 3

    @pytest.mark.anyio
    async def test_second_successful_run_clears_the_first_runs_output(self, mocker):
        recorder = _TxRecorder(
            runs={
                "status": CommandResult(success=True, output="first-ok-12"),
                "maintain": CommandResult(success=True, output="second-ok-13"),
            }
        )
        mocker.patch("bim.dependencies.build_tx_command", new=recorder.build)
        app = _TxHost(_settings("a"))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _run_verb(pilot, 0)
            first_lines = _log_lines(app.screen)
            await _run_verb(pilot, 3)
            second_lines = _log_lines(app.screen)

        assert any("first-ok-12" in line for line in first_lines)
        assert any("second-ok-13" in line for line in second_lines)
        assert not any("first-ok-12" in line for line in second_lines)

    @pytest.mark.anyio
    async def test_result_without_output_prints_no_literal_none(self, mocker):
        recorder = _TxRecorder(
            runs={
                "status": CommandResult(success=True, output=None, warnings=["only-warn-14"]),
                "ingest": CommandResult(success=False, output=None, error="no-output-err-15"),
            }
        )
        mocker.patch("bim.dependencies.build_tx_command", new=recorder.build)
        app = _TxHost(_settings("a"))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _run_verb(pilot, 0)
            success_lines = _log_lines(app.screen)
            await _run_verb(pilot, 2)
            failed_lines = _log_lines(app.screen)

        assert any("only-warn-14" in line for line in success_lines)
        assert any("no-output-err-15" in line for line in failed_lines)
        assert not any("None" in line for line in success_lines + failed_lines)

    @pytest.mark.anyio
    async def test_success_shows_no_error_marker_and_log_is_cleared_between_runs(self, mocker):
        recorder = _TxRecorder(
            runs={
                "status": CommandResult(success=False, error="E-alpha-1"),
                "validate": CommandResult(success=True, output="ok-beta-2"),
            }
        )
        mocker.patch("bim.dependencies.build_tx_command", new=recorder.build)
        app = _TxHost(_settings("a"))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _run_verb(pilot, 0)
            failed_lines = _log_lines(app.screen)
            await _run_verb(pilot, 1)
            success_lines = _log_lines(app.screen)

        marker = failed_lines[_first_index(failed_lines, "E-alpha-1")].replace("E-alpha-1", "").strip()
        assert marker != ""
        assert any("ok-beta-2" in line for line in success_lines)
        assert not any("E-alpha-1" in line for line in success_lines)
        assert not any(marker in line for line in success_lines)

    @pytest.mark.anyio
    async def test_failed_build_result_is_rendered_and_nothing_executes(self, mocker):
        failed_build = CommandResult(success=False, error="tiromex folder unset-6")
        recorder = _TxRecorder(builds={"maintain": failed_build})
        mocker.patch("bim.dependencies.build_tx_command", new=recorder.build)
        app = _TxHost(_settings("a"))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _run_verb(pilot, 3)
            lines = _log_lines(app.screen)

        assert recorder.calls[0][0] == "maintain"
        assert recorder.executed == []
        error_line = lines[_first_index(lines, "tiromex folder unset-6")]
        assert error_line.replace("tiromex folder unset-6", "").strip() != ""
        assert not any("None" in line for line in lines)

    @pytest.mark.anyio
    async def test_rejects_second_run_while_running(self, mocker):
        recorder = _TxRecorder(runs={"status": CommandResult(success=True, output="slow-status-8")})
        recorder.gate = threading.Event()
        mocker.patch("bim.dependencies.build_tx_command", new=recorder.build)
        app = _TxHost(_settings("a"))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _select(pilot, 0)
            for _ in range(100):
                if recorder.started.is_set():
                    break
                await pilot.pause(0.05)
            assert recorder.started.is_set()
            await _select(pilot, 1)
            builds_after_rejected = list(recorder.calls)
            recorder.gate.set()
            await _settle(pilot)
            lines_after_first = _log_lines(app.screen)
            recorder.gate = None
            await _run_verb(pilot, 1)

        settings_used = recorder.calls[0][1]
        assert [call[0] for call in builds_after_rejected] == ["status"]
        assert recorder.calls == [
            ("status", settings_used, {"dry_run": False}),
            ("validate", settings_used, {"dry_run": False}),
        ]
        assert recorder.executed == ["status", "validate"]
        assert any("slow-status-8" in line for line in lines_after_first)
        assert not any("validate-done" in line for line in lines_after_first)

    @pytest.mark.anyio
    async def test_execute_exception_is_logged_as_error_and_screen_stays_usable(self, mocker):
        recorder = _TxRecorder(
            runs={
                "ingest": RuntimeError("boom-ingest-7"),
                "status": CommandResult(success=True, output="after-boom-ok"),
            }
        )
        mocker.patch("bim.dependencies.build_tx_command", new=recorder.build)
        app = _TxHost(_settings("a"))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _run_verb(pilot, 2)
            boom_lines = _log_lines(app.screen)
            assert isinstance(app.screen, TxScreen)
            await _run_verb(pilot, 0)
            later_lines = _log_lines(app.screen)

        boom_line = boom_lines[_first_index(boom_lines, "boom-ingest-7")]
        assert boom_line.replace("boom-ingest-7", "").strip() != ""
        assert recorder.executed == ["ingest", "status"]
        assert any("after-boom-ok" in line for line in later_lines)
        assert not any("boom-ingest-7" in line for line in later_lines)


class TestQueryTuiAppTxBinding:
    @pytest.mark.anyio
    async def test_t_pushes_tx_screen_carrying_the_app_bim_settings(self, mocker):
        recorder = _TxRecorder()
        mocker.patch("bim.dependencies.build_tx_command", new=recorder.build)
        settings = _settings("c")
        app = QueryTuiApp(rows=_sample_rows(), columns=_sample_columns(), bim_settings=settings)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            app.query_one(DataTable).focus()
            await pilot.press("t")
            await pilot.pause()
            assert isinstance(app.screen, TxScreen)
            await _run_verb(pilot, 0)

        assert recorder.calls == [("status", settings, {"dry_run": False})]

    @pytest.mark.anyio
    async def test_t_without_bim_settings_warns_and_pushes_nothing(self, mocker):
        app = QueryTuiApp(rows=_sample_rows(), columns=_sample_columns())
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            notify_mock = mocker.patch.object(app, "notify")
            app.query_one(DataTable).focus()
            await pilot.press("t")
            await pilot.pause()
            stack_size = len(app.screen_stack)
            on_tx = isinstance(app.screen, TxScreen)

        notify_mock.assert_any_call("bim settings are not available", severity="warning")
        assert stack_size == 1
        assert not on_tx

    @pytest.mark.anyio
    async def test_escape_closes_tx_screen_and_returns_to_query_app(self):
        app = QueryTuiApp(rows=_sample_rows(), columns=_sample_columns(), bim_settings=_settings("d"))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            app.query_one(DataTable).focus()
            await pilot.press("t")
            await pilot.pause()
            assert isinstance(app.screen, TxScreen)
            await pilot.press("escape")
            await pilot.pause()
            assert len(app.screen_stack) == 1
            assert not isinstance(app.screen, TxScreen)
            assert app.query_one(DataTable).row_count == 2


async def _open_tx(pilot) -> TxScreen:
    pilot.app.query_one(DataTable).focus()
    await pilot.press("t")
    await pilot.pause()
    screen = pilot.app.screen
    assert isinstance(screen, TxScreen)
    return screen


async def _escape_during_blocked_run(pilot, recorder: _TxRecorder, index: int) -> TxScreen:
    """Start a run that blocks inside execute(), close TxScreen, then let execute() finish."""
    app = pilot.app
    first_screen = await _open_tx(pilot)
    await _select(pilot, index)
    for _ in range(100):
        if recorder.started.is_set():
            break
        await pilot.pause(0.05)
    assert recorder.started.is_set()
    await pilot.press("escape")
    await pilot.pause()
    assert len(app.screen_stack) == 1
    assert not isinstance(app.screen, TxScreen)
    assert app.query_one(DataTable).row_count == 2
    recorder.gate.set()
    await _settle(pilot)
    await pilot.pause(0.3)
    return first_screen


def _keep_worker_alive_after_close(mocker, enabled: bool) -> None:
    """Textual cancels a screen's workers when the screen is removed, which hides errors raised by a
    late render. Disabling that lets the render land on the closed screen with a live worker."""
    if enabled:
        mocker.patch("textual.worker_manager.WorkerManager.cancel_node")


def _assert_app_survived(app) -> None:
    assert app._exception is None
    assert app.return_code is None
    assert len(app.screen_stack) == 1
    assert not isinstance(app.screen, TxScreen)


class TestTxScreenClosedDuringRun:
    @pytest.mark.anyio
    @pytest.mark.parametrize("worker_survives_close", [False, True], ids=["textual-cancels", "worker-survives"])
    async def test_escape_during_run_does_not_crash_when_the_result_arrives(self, mocker, worker_survives_close):
        _keep_worker_alive_after_close(mocker, worker_survives_close)
        recorder = _TxRecorder(runs={"status": CommandResult(success=True, output="late-ok-17")})
        recorder.gate = threading.Event()
        mocker.patch("bim.dependencies.build_tx_command", new=recorder.build)
        settings = _settings("j")
        app = QueryTuiApp(rows=_sample_rows(), columns=_sample_columns(), bim_settings=settings)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            first_screen = await _escape_during_blocked_run(pilot, recorder, 0)
            _assert_app_survived(app)
            recorder.gate = None
            fresh_screen = await _open_tx(pilot)
            await _run_verb(pilot, 1)
            lines = _log_lines(fresh_screen)

        assert fresh_screen is not first_screen
        assert recorder.executed == ["status", "validate"]
        assert recorder.calls[-1] == ("validate", settings, {"dry_run": False})
        assert any("validate-done" in line for line in lines)
        assert not any("late-ok-17" in line for line in lines)

    @pytest.mark.anyio
    @pytest.mark.parametrize("worker_survives_close", [False, True], ids=["textual-cancels", "worker-survives"])
    async def test_escape_during_run_does_not_crash_when_execute_raises(self, mocker, worker_survives_close):
        _keep_worker_alive_after_close(mocker, worker_survives_close)
        recorder = _TxRecorder(runs={"ingest": RuntimeError("late-boom-16")})
        recorder.gate = threading.Event()
        mocker.patch("bim.dependencies.build_tx_command", new=recorder.build)
        settings = _settings("k")
        app = QueryTuiApp(rows=_sample_rows(), columns=_sample_columns(), bim_settings=settings)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            first_screen = await _escape_during_blocked_run(pilot, recorder, 2)
            _assert_app_survived(app)
            recorder.gate = None
            fresh_screen = await _open_tx(pilot)
            await _run_verb(pilot, 3)
            lines = _log_lines(fresh_screen)

        assert fresh_screen is not first_screen
        assert recorder.executed == ["ingest", "maintain"]
        assert recorder.calls[-1] == ("maintain", settings, {"dry_run": False})
        assert any("maintain-done" in line for line in lines)
        assert not any("late-boom-16" in line for line in lines)


def _bindings(app_class) -> list[Binding]:
    return [b if isinstance(b, Binding) else Binding(*b) for b in app_class.BINDINGS]


def _has_key(binding: Binding, key: str) -> bool:
    return key in [k.strip() for k in binding.key.split(",")]


class TestTxBindingFooter:
    def test_query_app_footer_lists_t_as_tiromex(self):
        matches = [b for b in _bindings(QueryTuiApp) if _has_key(b, "t")]
        assert len(matches) == 1
        assert matches[0].description == "Tiromex"
        assert matches[0].show is True

    def test_kanban_app_has_no_t_binding(self):
        assert not any(_has_key(b, "t") for b in _bindings(KanbanTuiApp))

    @pytest.mark.anyio
    async def test_kanban_app_pressing_t_pushes_no_tx_screen(self, mocker):
        recorder = _TxRecorder()
        mocker.patch("bim.dependencies.build_tx_command", new=recorder.build)
        app = KanbanTuiApp(rows=_sample_rows(), columns=_sample_columns(), group_by="type")
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            app.query(KanbanCard).first().focus()
            await pilot.pause()
            await pilot.press("t")
            await pilot.pause()
            stack_size = len(app.screen_stack)
            on_tx = isinstance(app.screen, TxScreen)

        assert stack_size == 1
        assert not on_tx
        assert recorder.calls == []


def _spec(fmt: str, group_by: str | None = None) -> MagicMock:
    spec = MagicMock()
    spec.output.format = fmt
    spec.output.group_by = group_by
    return spec


def _present(rows, spec, archive, *, edit: bool = False, **extra) -> None:
    query_presentation.present_query_result(
        rows,
        _sample_columns(),
        spec,
        tui=True,
        edit=edit,
        archive_directory=archive,
        directory="/tmp/zk",
        repo=MagicMock(),
        evaluator=MagicMock(),
        **extra,
    )


class TestQueryPresentationForwardsBimSettings:
    @pytest.mark.parametrize("tag", ["e", "f"])
    def test_run_tui_forwards_bim_settings_to_query_app(self, mocker, tmp_path, tag):
        fake_app = mocker.patch("bim.tui.query.QueryTuiApp")
        settings = _settings(tag)
        rows = _sample_rows()

        query_presentation._run_tui(rows, _sample_columns(), str(tmp_path / "arch"), bim_settings=settings)

        args, kwargs = fake_app.call_args
        assert args == (rows, _sample_columns())
        assert kwargs["bim_settings"] is settings
        assert kwargs["archive_dir"] == (tmp_path / "arch").resolve()
        fake_app.return_value.run.assert_called_once_with()

    def test_run_tui_without_bim_settings_passes_none(self, mocker):
        fake_app = mocker.patch("bim.tui.query.QueryTuiApp")

        query_presentation._run_tui(_sample_rows(), _sample_columns())

        assert fake_app.call_args.kwargs.get("bim_settings") is None
        assert fake_app.call_args.kwargs.get("archive_dir") is None

    @pytest.mark.parametrize("edit", [False, True])
    @pytest.mark.parametrize("tag", ["g", "h"])
    def test_present_query_result_forwards_bim_settings_to_table_tui(self, mocker, tmp_path, tag, edit):
        mocker.patch("bim.shared.query_presentation._start_cache_refresh", return_value=None)
        fzf_edit = mocker.patch("bim.shared.query_presentation._fzf_edit")
        fake_app = mocker.patch("bim.tui.query.QueryTuiApp")
        fake_kanban = mocker.patch("bim.tui.query.KanbanTuiApp")
        settings = _settings(tag)
        rows = _sample_rows()

        _present(rows, _spec("table"), str(tmp_path / "arch"), edit=edit, bim_settings=settings)

        args, kwargs = fake_app.call_args
        assert args == (rows, _sample_columns())
        assert kwargs["bim_settings"] is settings
        assert kwargs["archive_dir"] == (tmp_path / "arch").resolve()
        fake_app.return_value.run.assert_called_once_with()
        fake_kanban.assert_not_called()
        assert fzf_edit.call_count == int(edit)

    def test_present_query_result_without_bim_settings_keeps_old_call_working(self, mocker, tmp_path):
        mocker.patch("bim.shared.query_presentation._start_cache_refresh", return_value=None)
        fake_app = mocker.patch("bim.tui.query.QueryTuiApp")

        _present(_sample_rows(), _spec("table"), str(tmp_path / "arch"))

        assert fake_app.call_args.kwargs.get("bim_settings") is None
        fake_app.return_value.run.assert_called_once_with()

    def test_kanban_tui_path_does_not_take_bim_settings(self, mocker, tmp_path):
        mocker.patch("bim.shared.query_presentation._start_cache_refresh", return_value=None)
        fake_app = mocker.patch("bim.tui.query.QueryTuiApp")
        fake_kanban = mocker.patch("bim.tui.query.KanbanTuiApp")
        rows = _sample_rows()

        _present(rows, _spec("kanban", group_by="type"), str(tmp_path / "arch"), bim_settings=_settings("i"))

        fake_kanban.assert_called_once_with(rows, _sample_columns(), "type", archive_dir=(tmp_path / "arch").resolve())
        fake_app.assert_not_called()


class TestQueryCliPassesBimSettings:
    @pytest.mark.parametrize("tui_flag", [["--tui"], []])
    def test_query_handler_passes_its_settings_as_bim_settings(self, tmp_path, tui_flag):
        settings = MagicMock(path_zettelkasten=str(tmp_path), path_archive=str(tmp_path / "archive"))
        spec = MagicMock()
        spec.source.extensions = [".md"]
        rows = [{"title": "Note"}, {"title": "Other"}]
        with (
            patch("bim.note_read_cli.get_settings", return_value=settings),
            patch("bim.dependencies.parse_query_string", return_value=spec),
            patch("bim.dependencies.get_repo"),
            patch("bim.dependencies.get_evaluator"),
            patch("bim.commands.query.query.CommandQuery") as mock_cmd,
            patch("bim.shared.query_presentation.present_query_result") as mock_present,
        ):
            mock_cmd.return_value.execute.return_value = CommandResult(
                success=True,
                metadata={"rows": rows, "columns": ["title"], "count": 2, "directory": str(tmp_path), "spec": spec},
            )
            result = CliRunner().invoke(cli, ["query", "-q", "sort: title", *tui_flag], catch_exceptions=False)

        assert result.exit_code == 0
        kwargs = mock_present.call_args.kwargs
        assert kwargs["bim_settings"] is settings
        assert kwargs["tui"] is bool(tui_flag)
