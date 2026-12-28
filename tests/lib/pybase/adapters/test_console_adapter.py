import io
import logging
import sys
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
from buvis.pybase.adapters.console.capturing_rich_handler import CapturingRichHandler
from buvis.pybase.adapters.console.console import (
    ConsoleAdapter,
    _stylize_text,
    console,
    logging_to_console,
)
from buvis.pybase.result import CommandResult
from rich.columns import Columns
from rich.console import Group, Text
from rich.markdown import Markdown
from rich.markup import escape
from rich.status import Status


@pytest.fixture
def console_adapter() -> ConsoleAdapter:
    return ConsoleAdapter()


class TestConsoleAdapterFormatting:
    def test_format_success(self, console_adapter: ConsoleAdapter) -> None:
        message = "Success message"
        expected = " [bold green1]\u2714[/bold green1] [spring_green1]Success message[/spring_green1]"
        assert console_adapter.format_success(message) == expected

    def test_format_warning(self, console_adapter: ConsoleAdapter) -> None:
        message = "Warning message"
        expected = " [bold orange3]\u26a0[/bold orange3] [light_goldenrod3]Warning message[/light_goldenrod3]"
        assert console_adapter.format_warning(message) == expected

    def test_format_failure(self, console_adapter: ConsoleAdapter) -> None:
        message = "Failure message"
        details = "Failure details"
        expected = " [bold indian_red]\u2718[/bold indian_red] [bold light_salmon3]Failure message[/bold light_salmon3]"
        assert console_adapter.format_failure(message) == expected

        expected_with_details = (
            " [bold indian_red]\u2718[/bold indian_red] [bold light_salmon3]Failure message[/bold light_salmon3] \n\n "
            "Details:\n\n Failure details"
        )
        assert console_adapter.format_failure(message, details) == expected_with_details


class TestControlCharReplacement:
    def test_replace_control_chars_replaces_c0_del_and_c1_and_keeps_tab_and_newline(self) -> None:
        from buvis.pybase.adapters.console.console import replace_control_chars

        assert replace_control_chars("a\x1b[31mb\x00\x07\x7f\x9bc\td\ne") == "a?[31mb????c\td\ne"
        assert replace_control_chars("") == ""
        assert replace_control_chars("plain [bold] ? ~ \u00a0\u00e9\u2714") == "plain [bold] ? ~ \u00a0\u00e9\u2714"

        replaced = {*range(0x00, 0x09), *range(0x0B, 0x20), *range(0x7F, 0xA0)}
        every_char = "".join(map(chr, range(0x100)))
        expected = "".join("?" if code in replaced else chr(code) for code in range(0x100))
        assert replace_control_chars(every_char) == expected

    @pytest.mark.parametrize(
        ("method", "marker"),
        [("success", "\u2714"), ("warning", "\u26a0"), ("failure", "\u2718"), ("info", "")],
    )
    def test_status_messages_never_print_escape_bytes(
        self, capsys: Any, console_adapter: ConsoleAdapter, method: str, marker: str
    ) -> None:
        report = getattr(console_adapter, method)

        report("\x1b]0;TITLE\x1b[31mRED\x1b[0m")
        first = capsys.readouterr().out
        report("one\x9b2J two\x7f")
        second = capsys.readouterr().out

        assert "\x1b" not in first
        assert first.strip() == f"{marker} ?]0;TITLE?[31mRED?[0m".strip()
        assert second.strip() == f"{marker} one?2J two?".strip()

    def test_failure_details_never_hold_escape_bytes(self, console_adapter: ConsoleAdapter) -> None:
        formatted = console_adapter.format_failure("m", "d\x1b[2K")
        both = console_adapter.format_failure("head\x1b[1A", "line1\x9b\nline2\x1b")

        assert "\x1b" not in formatted
        assert formatted.endswith("Details:\n\n d?[2K")
        assert "\x1b" not in both
        assert "\x9b" not in both
        assert "head?[1A" in both
        assert both.endswith("line1?\nline2?")

    def test_literal_report_result_never_prints_escape_bytes(
        self, capsys: Any, console_adapter: ConsoleAdapter
    ) -> None:
        console_adapter.report_result(CommandResult(success=False, error="x\x1b[31my"), literal=True)
        failed = capsys.readouterr().out
        console_adapter.report_result(
            CommandResult(success=True, info=["i\x1b[1A"], warnings=["[bold]\x9bw"], output="o\x7fk"),
            literal=True,
        )
        succeeded = capsys.readouterr().out

        assert "\x1b" not in failed
        assert failed.strip() == "\u2718 x?[31my"
        lines = [line.strip() for line in succeeded.splitlines() if line.strip()]
        assert lines == ["\u2714 i?[1A", "\u26a0 [bold]?w", "\u2714 o?k"]

    @pytest.mark.parametrize(
        ("text", "printed"),
        [("a[\x1b/b].txt", "a[?/b].txt"), ("c[\x00red]d.md", "c[?red]d.md")],
    )
    def test_control_char_inside_brackets_never_becomes_markup(
        self, capsys: Any, console_adapter: ConsoleAdapter, text: str, printed: str
    ) -> None:
        console_adapter.failure(escape(text))

        assert capsys.readouterr().out.strip() == f"\u2718 {printed}"

    def test_formatted_message_keeps_tab_and_newline(self, console_adapter: ConsoleAdapter) -> None:
        formatted = console_adapter.format_warning("col1\tcol2\nrow2\x1b")

        assert "col1\tcol2\nrow2?" in formatted
        assert formatted.startswith(" [bold orange3]\u26a0[/bold orange3] ")

    def test_prompts_and_spinner_never_hold_escape_bytes(self, mocker, console_adapter: ConsoleAdapter) -> None:
        import importlib

        console_module = importlib.import_module("buvis.pybase.adapters.console.console")
        confirm = mocker.patch.object(console_module.Confirm, "ask", return_value=True)
        choose = mocker.patch.object(console_module.Prompt, "ask", return_value="a")

        console_adapter.confirm("Delete \x1b[2Kx.md?")
        console_adapter.choose("Pick \x9b2J", ["a"])
        console_adapter.choose("Pick \x07", ["a"], default="a")

        assert confirm.call_args.args == ("Delete ?[2Kx.md?",)
        assert [call.args for call in choose.call_args_list] == [("Pick ?2J",), ("Pick ?",)]
        assert console_adapter.status("Strip \x1b[1A").status == "Strip ?[1A"


class TestConsoleAdapterOutput:
    def test_success(self, capsys: Any, console_adapter: ConsoleAdapter) -> None:
        message = "Success message"
        console_adapter.success(message)
        captured = capsys.readouterr()
        assert captured.out.strip() == f"\u2714 {message}"

    def test_warning(self, capsys: Any, console_adapter: ConsoleAdapter) -> None:
        message = "Warning message"
        console_adapter.warning(message)
        captured = capsys.readouterr()
        assert captured.out.strip() == f"\u26a0 {message}"

    def test_failure(self, capsys: Any, console_adapter: ConsoleAdapter) -> None:
        message = "Failure message"
        details = "Failure details"
        console_adapter.failure(message, details)
        captured = capsys.readouterr()
        assert captured.out.strip() == f"\u2718 {message} \n\n Details:\n\n {details}"

    def test_panic(self, capsys: Any, console_adapter: ConsoleAdapter) -> None:
        message = "Panic message"
        details = "Panic details"
        with pytest.raises(SystemExit) as exc_info:
            console_adapter.panic(message, details)
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert captured.out.strip() == f"\u2718 {message} \n\n Details:\n\n {details}"

    def test_failure_with_stderr_flag_prints_on_stderr_only(self, capsys: Any, console_adapter: ConsoleAdapter) -> None:
        console_adapter.failure("m", stderr=True)
        captured = capsys.readouterr()
        assert captured.err.strip() == "\u2718 m"
        assert captured.out == ""

    def test_panic_with_stderr_flag_prints_on_stderr_and_exits_one(
        self, capsys: Any, console_adapter: ConsoleAdapter
    ) -> None:
        with pytest.raises(SystemExit) as exc_info:
            console_adapter.panic("m", stderr=True)
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert captured.err.strip() == "\u2718 m"
        assert captured.out == ""

    def test_status(self, console_adapter: ConsoleAdapter) -> None:
        message = "Status message"
        status = console_adapter.status(message)
        assert isinstance(status, Status)
        assert status.status == message

    def test_print(self, capsys: Any, console_adapter: ConsoleAdapter) -> None:
        message = "Print message"
        console_adapter.print(message)
        captured = capsys.readouterr()
        assert captured.out.strip() == message

    def test_nl(self, capsys: Any, console_adapter: ConsoleAdapter) -> None:
        console_adapter.nl()
        captured = capsys.readouterr()
        assert captured.out.strip() == ""

    def test_render(self, console_adapter: ConsoleAdapter, monkeypatch) -> None:
        mock_print = Mock()
        monkeypatch.setattr(console_adapter.console, "print", mock_print)
        renderable = Text("hello")
        console_adapter.render(renderable)
        mock_print.assert_called_once_with(renderable)


class TestConsoleAdapterMisc:
    def test_console_instance(self) -> None:
        assert isinstance(console, ConsoleAdapter)

    def test_windows_stdout_wrapping(self, mocker) -> None:
        import importlib

        console_module = importlib.import_module("buvis.pybase.adapters.console.console")

        class DummyStdout:
            def __init__(self) -> None:
                self.buffer = io.BytesIO()

        class DummyConsole:
            def __init__(
                self, file: io.TextIOWrapper | None = None, log_path: bool = True, stderr: bool = False
            ) -> None:
                self.file = file
                self.log_path = log_path
                self.stderr = stderr

        mocker.patch.object(sys, "platform", "win32")
        mocker.patch.object(sys, "stdout", DummyStdout())
        mocker.patch.object(console_module, "Console", DummyConsole)

        adapter = ConsoleAdapter()

        assert isinstance(adapter.console, DummyConsole)
        assert isinstance(adapter.console.file, io.TextIOWrapper)
        assert adapter.console.log_path is False
        assert adapter.err_console.stderr is True
        assert adapter.err_console.file is None

    def test_capture_returns_context_manager(self, console_adapter: ConsoleAdapter) -> None:
        with console_adapter.capture() as capture:
            console_adapter.print("captured output")

        assert "captured output" in capture.get()

    def test_confirm_returns_mocked_answer(self, mocker, console_adapter: ConsoleAdapter) -> None:
        import importlib

        console_module = importlib.import_module("buvis.pybase.adapters.console.console")
        answers = iter([True, False])

        mocker.patch.object(console_module.Confirm, "ask", side_effect=lambda _: next(answers))
        assert console_adapter.confirm("Proceed?")
        assert not console_adapter.confirm("Proceed?")

    def test_print_side_by_side_renders_columns(self, console_adapter: ConsoleAdapter, monkeypatch) -> None:
        mock_print = Mock()
        monkeypatch.setattr(console_adapter.console, "print", mock_print)

        console_adapter.print_side_by_side(
            title_left="Left",
            text_left="left text",
            title_right="Right",
            text_right="right text",
        )

        mock_print.assert_called_once()
        printed_columns = mock_print.call_args[0][0]
        assert isinstance(printed_columns, Columns)
        assert len(printed_columns.renderables) == 2


class TestStylizeText:
    def test_raw_returns_text(self) -> None:
        result = _stylize_text("raw text", "raw")
        assert isinstance(result, Text)
        assert result.plain == "raw text"

    def test_markdown_with_frontmatter_returns_group(self) -> None:
        markdown_input = "key: value\n---\n# Title\nBody text"

        result = _stylize_text(markdown_input, "markdown_with_frontmatter")

        assert isinstance(result, Group)
        assert isinstance(result.renderables[0], Text)
        assert isinstance(result.renderables[-1], Markdown)


class TestLoggingToConsole:
    def test_manages_handler_and_level(self, monkeypatch) -> None:
        logger = logging.getLogger()
        previous_level = logger.level
        logger.setLevel(logging.WARNING)

        initial_handler_ids = {id(handler) for handler in logger.handlers}
        mock_console_print = Mock()
        monkeypatch.setattr(console, "print", mock_console_print)

        capturing_handler: CapturingRichHandler | None = None

        with logging_to_console():
            logging.getLogger().info("test log")
            assert logger.level == logging.INFO
            capturing_handler = next(
                (
                    handler
                    for handler in logger.handlers
                    if isinstance(handler, CapturingRichHandler) and id(handler) not in initial_handler_ids
                ),
                None,
            )
            assert capturing_handler is not None

        assert logger.level == logging.WARNING
        assert capturing_handler not in logger.handlers

        logger.setLevel(previous_level)


class TestReportResult:
    @pytest.mark.parametrize("success", [True, False])
    @pytest.mark.parametrize("message", [r"C:\music\[bold]\:heart:.mp3", "path\\", "path\\\\"])
    def test_literal_messages_preserve_markup_and_emoji_codes(self, capsys, console_adapter, success, message):
        # The error differs from the warning: an error that only repeats the
        # warnings is printed once (see the dedupe test below).
        result = CommandResult(success=success, info=[message], warnings=[message], output=message, error=f"{message}!")

        console_adapter.report_result(result, literal=True)

        output = capsys.readouterr().out
        assert output.count(message) == 3
        assert "✔" in output
        assert "⚠" in output
        assert result.info == [message]

    def test_success_with_output(self, capsys: Any, console_adapter: ConsoleAdapter) -> None:
        result = CommandResult(success=True, output="Created note")
        console_adapter.report_result(result)
        captured = capsys.readouterr()
        assert "Created note" in captured.out

    def test_success_with_override_msg(self, capsys: Any, console_adapter: ConsoleAdapter) -> None:
        result = CommandResult(success=True, output="original")
        console_adapter.report_result(result, success_msg="override")
        captured = capsys.readouterr()
        assert "override" in captured.out
        assert "original" not in captured.out

    def test_success_no_output_prints_nothing(self, capsys: Any, console_adapter: ConsoleAdapter) -> None:
        result = CommandResult(success=True)
        console_adapter.report_result(result)
        captured = capsys.readouterr()
        assert captured.out.strip() == ""

    def test_failure_with_error(self, capsys: Any, console_adapter: ConsoleAdapter) -> None:
        result = CommandResult(success=False, error="Disk full")
        console_adapter.report_result(result)
        captured = capsys.readouterr()
        assert "Disk full" in captured.out

    def test_failure_fallback_msg(self, capsys: Any, console_adapter: ConsoleAdapter) -> None:
        result = CommandResult(success=False)
        console_adapter.report_result(result, failure_msg="Custom fail")
        captured = capsys.readouterr()
        assert "Custom fail" in captured.out

    def test_warnings_printed(self, capsys: Any, console_adapter: ConsoleAdapter) -> None:
        result = CommandResult(success=True, output="ok", warnings=["w1", "w2"])
        console_adapter.report_result(result)
        captured = capsys.readouterr()
        assert "w1" in captured.out
        assert "w2" in captured.out

    def test_failure_that_only_repeats_its_warnings_prints_each_line_once(
        self, capsys: Any, console_adapter: ConsoleAdapter
    ) -> None:
        lines = ["a.md doesn't exist", "b.md doesn't exist"]
        result = CommandResult(success=False, error="\n".join(lines), warnings=lines)

        console_adapter.report_result(result)

        out = capsys.readouterr().out
        assert out.count("a.md doesn't exist") == 1
        assert out.count("b.md doesn't exist") == 1
        assert out.count("✘") == 2
        assert "⚠" not in out

    def test_failure_with_its_own_error_keeps_the_warnings(self, capsys: Any, console_adapter: ConsoleAdapter) -> None:
        result = CommandResult(success=False, error="No file could be renamed", warnings=["Path not found: a"])

        console_adapter.report_result(result)

        out = capsys.readouterr().out
        assert "⚠" in out
        assert "Path not found: a" in out
        assert "No file could be renamed" in out
        console_adapter.report_result(
            CommandResult(success=False, error="Path not found: a", warnings=["Path not found: a"])
        )
        assert capsys.readouterr().out.count("Path not found: a") == 1

    def test_square_brackets_in_a_failure_print_verbatim_and_do_not_raise(
        self, capsys: Any, console_adapter: ConsoleAdapter
    ) -> None:
        console_adapter.report_result(CommandResult(success=False, error="a[/b] [live]", warnings=["a[/b] [live]"]))
        assert capsys.readouterr().out.strip() == "\u2718 a[/b] [live]"

        console_adapter.report_result(CommandResult(success=False, error="[red]c.md[/red]"))
        assert capsys.readouterr().out.strip() == "\u2718 [red]c.md[/red]"

        console_adapter.report_result(CommandResult(success=False), failure_msg="d[/e] [bold]")
        assert capsys.readouterr().out.strip() == "\u2718 d[/e] [bold]"

    def test_square_brackets_in_a_warning_print_verbatim(self, capsys: Any, console_adapter: ConsoleAdapter) -> None:
        result = CommandResult(
            success=False,
            error="No file could be renamed",
            warnings=["Album [live]/Song [remaster].txt", "x[/y].txt"],
        )

        console_adapter.report_result(result)

        lines = [line.strip() for line in capsys.readouterr().out.splitlines() if line.strip()]
        assert lines == [
            "\u26a0 Album [live]/Song [remaster].txt",
            "\u26a0 x[/y].txt",
            "\u2718 No file could be renamed",
        ]

    def test_square_brackets_in_success_and_info_print_verbatim(
        self, capsys: Any, console_adapter: ConsoleAdapter
    ) -> None:
        console_adapter.report_result(CommandResult(success=True, output="done a[/b]", info=["i [live]", "j[/k]"]))
        lines = [line.strip() for line in capsys.readouterr().out.splitlines() if line.strip()]
        assert lines == ["\u2714 i [live]", "\u2714 j[/k]", "\u2714 done a[/b]"]

        console_adapter.report_result(CommandResult(success=True, output="unused"), success_msg="saved [draft]")
        assert capsys.readouterr().out.strip() == "\u2714 saved [draft]"

    def test_on_success_callback(self, console_adapter: ConsoleAdapter) -> None:
        result = CommandResult(success=True, metadata={"count": 3})
        callback = Mock()
        console_adapter.report_result(result, on_success=callback)
        callback.assert_called_once_with(result)

    def test_on_failure_callback(self, console_adapter: ConsoleAdapter) -> None:
        result = CommandResult(success=False, error="err")
        callback = Mock()
        console_adapter.report_result(result, on_failure=callback)
        callback.assert_called_once_with(result)


class TestReportResultExitOnFailure:
    @pytest.mark.parametrize("error", ["Disk full", "Permission denied"])
    def test_failed_result_exits_with_code_one_after_printing_error(
        self, capsys: Any, console_adapter: ConsoleAdapter, error: str
    ) -> None:
        result = CommandResult(success=False, error=error)
        with pytest.raises(SystemExit) as exc_info:
            console_adapter.report_result(result, exit_on_failure=True)
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert captured.out.strip() == f"\u2718 {error}"

    @pytest.mark.parametrize("failure_msg", ["Custom fail", "Sync aborted"])
    def test_failed_result_without_error_prints_failure_msg_then_exits(
        self, capsys: Any, console_adapter: ConsoleAdapter, failure_msg: str
    ) -> None:
        result = CommandResult(success=False)
        with pytest.raises(SystemExit) as exc_info:
            console_adapter.report_result(result, failure_msg=failure_msg, exit_on_failure=True)
        assert exc_info.value.code == 1
        assert capsys.readouterr().out.strip() == f"\u2718 {failure_msg}"

    def test_failed_result_without_error_or_failure_msg_prints_default_then_exits(
        self, capsys: Any, console_adapter: ConsoleAdapter
    ) -> None:
        result = CommandResult(success=False)
        with pytest.raises(SystemExit) as exc_info:
            console_adapter.report_result(result, exit_on_failure=True)
        assert exc_info.value.code == 1
        assert capsys.readouterr().out.strip() == "\u2718 Failed"

    def test_failed_result_runs_on_failure_callback_instead_of_default_output_then_exits(
        self, capsys: Any, console_adapter: ConsoleAdapter
    ) -> None:
        result = CommandResult(success=False, error="callback-only error")
        callback = Mock()
        with pytest.raises(SystemExit) as exc_info:
            console_adapter.report_result(result, on_failure=callback, exit_on_failure=True)
        assert exc_info.value.code == 1
        callback.assert_called_once_with(result)
        out = capsys.readouterr().out
        assert "callback-only error" not in out
        assert out.strip() == ""

    def test_failed_result_propagates_on_failure_callback_exception_instead_of_exiting(
        self, console_adapter: ConsoleAdapter
    ) -> None:
        result = CommandResult(success=False, error="err")
        callback = Mock(side_effect=ValueError("callback broke"))
        with pytest.raises(ValueError, match="callback broke"):
            console_adapter.report_result(result, on_failure=callback, exit_on_failure=True)
        callback.assert_called_once_with(result)

    def test_failed_result_prints_every_info_and_warning_before_exiting(
        self, capsys: Any, console_adapter: ConsoleAdapter
    ) -> None:
        result = CommandResult(success=False, error="boom", info=["i1", "i2"], warnings=["w1", "w2"])
        with pytest.raises(SystemExit) as exc_info:
            console_adapter.report_result(result, exit_on_failure=True)
        assert exc_info.value.code == 1
        lines = [line.strip() for line in capsys.readouterr().out.splitlines() if line.strip()]
        assert lines == ["\u2714 i1", "\u2714 i2", "\u26a0 w1", "\u26a0 w2", "\u2718 boom"]

    def test_literal_failure_preserves_markup_then_exits(self, capsys: Any, console_adapter: ConsoleAdapter) -> None:
        message = r"C:\music\[bold]\:heart:.mp3"
        result = CommandResult(success=False, error=message)
        with pytest.raises(SystemExit) as exc_info:
            console_adapter.report_result(result, literal=True, exit_on_failure=True)
        assert exc_info.value.code == 1
        assert capsys.readouterr().out.count(message) == 1

    @pytest.mark.parametrize("kwargs", [{}, {"exit_on_failure": False}, {"exit_on_failure": 0}])
    def test_failed_result_does_not_exit_unless_opted_in(
        self, capsys: Any, console_adapter: ConsoleAdapter, kwargs: dict[str, Any]
    ) -> None:
        result = CommandResult(success=False, error="Disk full")
        console_adapter.report_result(result, **kwargs)
        assert capsys.readouterr().out.strip() == "\u2718 Disk full"

    def test_failed_result_with_callback_does_not_exit_by_default(self, console_adapter: ConsoleAdapter) -> None:
        result = CommandResult(success=False, error="err")
        callback = Mock()
        console_adapter.report_result(result, on_failure=callback)
        callback.assert_called_once_with(result)

    @pytest.mark.parametrize("output", ["Created note", "Synced 3 files"])
    def test_successful_result_does_not_exit_when_opted_in(
        self, capsys: Any, console_adapter: ConsoleAdapter, output: str
    ) -> None:
        result = CommandResult(success=True, output=output, warnings=["w1"])
        console_adapter.report_result(result, exit_on_failure=True)
        lines = [line.strip() for line in capsys.readouterr().out.splitlines() if line.strip()]
        assert lines == ["\u26a0 w1", f"\u2714 {output}"]

    def test_successful_result_with_no_output_does_not_exit_when_opted_in(
        self, capsys: Any, console_adapter: ConsoleAdapter
    ) -> None:
        result = CommandResult(success=True)
        console_adapter.report_result(result, exit_on_failure=True)
        assert capsys.readouterr().out.strip() == ""

    def test_successful_result_runs_on_success_callback_and_does_not_exit_when_opted_in(
        self, console_adapter: ConsoleAdapter
    ) -> None:
        result = CommandResult(success=True, output="done")
        on_success = Mock()
        on_failure = Mock()
        console_adapter.report_result(result, on_success=on_success, on_failure=on_failure, exit_on_failure=True)
        on_success.assert_called_once_with(result)
        on_failure.assert_not_called()

    def test_exit_on_failure_rejects_positional_argument(self, console_adapter: ConsoleAdapter) -> None:
        positional: list[Any] = [CommandResult(success=False, error="err"), True]
        with pytest.raises(TypeError):
            console_adapter.report_result(*positional)


class TestRequireImport:
    def test_panics_with_install_hint(self, console_adapter: ConsoleAdapter) -> None:
        with pytest.raises(SystemExit) as exc_info:
            console_adapter.require_import("muc")
        assert exc_info.value.code == 1

    def test_message_format(self, capsys: Any, console_adapter: ConsoleAdapter) -> None:
        with pytest.raises(SystemExit) as exc_info:
            console_adapter.require_import("muc")
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "muc requires the 'muc' extra" in captured.out
        assert "uv tool install buvis-gems" in captured.out
        assert "muc" in captured.out

    def test_custom_tool_name(self, capsys: Any, console_adapter: ConsoleAdapter) -> None:
        with pytest.raises(SystemExit) as exc_info:
            console_adapter.require_import("morph", tool_name="morph")
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "morph requires the 'morph' extra" in captured.out


class TestValidatePath:
    def test_valid_dir_passes(self, console_adapter: ConsoleAdapter, tmp_path: Path) -> None:
        console_adapter.validate_path(tmp_path)

    def test_invalid_dir_panics(self, console_adapter: ConsoleAdapter, tmp_path: Path) -> None:
        bad = tmp_path / "nonexistent"
        with pytest.raises(SystemExit) as exc_info:
            console_adapter.validate_path(bad)
        assert exc_info.value.code == 1

    def test_invalid_dir_message(self, capsys: Any, console_adapter: ConsoleAdapter, tmp_path: Path) -> None:
        bad = tmp_path / "nonexistent"
        with pytest.raises(SystemExit) as exc_info:
            console_adapter.validate_path(bad)
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        output = " ".join(captured.out.split())
        assert "isn't a directory" in output

    def test_valid_file_passes(self, console_adapter: ConsoleAdapter, tmp_path: Path) -> None:
        f = tmp_path / "test.txt"
        f.write_text("x")
        console_adapter.validate_path(f, kind="file")

    def test_invalid_file_panics(self, capsys: Any, console_adapter: ConsoleAdapter, tmp_path: Path) -> None:
        bad = tmp_path / "missing.txt"
        with pytest.raises(SystemExit) as exc_info:
            console_adapter.validate_path(bad, kind="file")
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        output = " ".join(captured.out.split())
        assert "doesn't exist" in output

    def test_custom_label(self, capsys: Any, console_adapter: ConsoleAdapter, tmp_path: Path) -> None:
        bad = tmp_path / "nope"
        with pytest.raises(SystemExit) as exc_info:
            console_adapter.validate_path(bad, label="music library")
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "music library" in captured.out


class TestChoose:
    def test_choose_delegates_to_prompt_ask(self, mocker, console_adapter: ConsoleAdapter) -> None:
        import importlib

        console_module = importlib.import_module("buvis.pybase.adapters.console.console")
        mock_ask = mocker.patch.object(console_module.Prompt, "ask", return_value="keep-source")

        result = console_adapter.choose(
            "Resolve",
            ["keep-source", "keep-target", "cancel"],
            default="cancel",
        )

        assert result == "keep-source"
        mock_ask.assert_called_once_with(
            "Resolve",
            choices=["keep-source", "keep-target", "cancel"],
            default="cancel",
        )

    def test_choose_without_default(self, mocker, console_adapter: ConsoleAdapter) -> None:
        import importlib

        console_module = importlib.import_module("buvis.pybase.adapters.console.console")
        mock_ask = mocker.patch.object(console_module.Prompt, "ask", return_value="yes")

        result = console_adapter.choose("Proceed?", ["yes", "no"])

        assert result == "yes"
        mock_ask.assert_called_once_with("Proceed?", choices=["yes", "no"])
