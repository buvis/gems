import logging
import re
from io import StringIO
from logging import LogRecord

import pytest
from buvis.pybase.adapters.console.capturing_rich_handler import CapturingRichHandler
from rich.console import Console


@pytest.fixture
def console_stream() -> StringIO:
    return StringIO()


@pytest.fixture
def rich_console(console_stream: StringIO) -> Console:
    return Console(file=console_stream, force_terminal=True, color_system=None, width=80)


@pytest.fixture
def log_record() -> LogRecord:
    return LogRecord(__name__, logging.INFO, __file__, 1, "fixture message", args=(), exc_info=None)


class TestCapturingRichHandler:
    def test_init_stores_console(self, rich_console: Console) -> None:
        handler = CapturingRichHandler(rich_console)
        assert handler.console is rich_console

    def test_emit_calls_format_render_and_print_in_order(
        self, monkeypatch: pytest.MonkeyPatch, rich_console: Console, log_record: LogRecord
    ) -> None:
        handler = CapturingRichHandler(rich_console)
        calls: list[str] = []

        def fake_format(record: LogRecord) -> str:
            calls.append("format")
            assert record is log_record
            return "formatted message"

        def fake_render_message(record: LogRecord, message: str) -> str:
            calls.append("render_message")
            assert record is log_record
            assert message == "formatted message"
            return "message renderable"

        def fake_render(record: LogRecord, traceback: object, message_renderable: str) -> str:
            calls.append("render")
            assert record is log_record
            assert traceback is None
            assert message_renderable == "message renderable"
            return "rendered"

        def fake_print(rendered: str) -> None:
            calls.append("print")
            assert rendered == "rendered"

        monkeypatch.setattr(handler, "format", fake_format, raising=True)
        monkeypatch.setattr(handler, "render_message", fake_render_message, raising=True)
        monkeypatch.setattr(handler, "render", fake_render, raising=True)
        monkeypatch.setattr(rich_console, "print", fake_print, raising=True)

        handler.emit(log_record)

        assert calls == ["format", "render_message", "render", "print"]

    def test_emit_outputs_to_console(
        self, console_stream: StringIO, rich_console: Console, log_record: LogRecord
    ) -> None:
        handler = CapturingRichHandler(rich_console, show_time=False, show_path=False)
        handler.emit(log_record)
        assert "fixture message" in console_stream.getvalue()

    @pytest.mark.parametrize("path", ["/tmp/" + 200 * "a" + "/bad.yaml", "/srv/" + 300 * "b" + "/other.toml"])
    def test_soft_wrap_prints_a_long_path_on_one_line(
        self, console_stream: StringIO, rich_console: Console, path: str
    ) -> None:
        handler = CapturingRichHandler(rich_console, show_time=False, show_path=False, soft_wrap=True)
        record = LogRecord(__name__, logging.INFO, __file__, 1, "template %s", args=(path,), exc_info=None)

        handler.emit(record)

        assert console_stream.getvalue().splitlines() == [f"INFO     template {path}"]

    @pytest.mark.parametrize(
        ("level", "prefix"),
        [(logging.DEBUG, "DEBUG    "), (logging.INFO, "INFO     "), (logging.CRITICAL, "CRITICAL ")],
    )
    def test_soft_wrap_keeps_the_level_name(
        self, console_stream: StringIO, rich_console: Console, level: int, prefix: str
    ) -> None:
        handler = CapturingRichHandler(rich_console, show_time=False, show_path=False, soft_wrap=True)
        handler.setFormatter(logging.Formatter("%(name)s: %(message)s"))

        for message in ("first", "second"):
            handler.emit(LogRecord("probe.tool", level, __file__, 1, message, args=(), exc_info=None))

        assert console_stream.getvalue().splitlines() == [
            f"{prefix}probe.tool: first",
            f"{prefix}probe.tool: second",
        ]

    def test_soft_wrap_keeps_the_level_style(self, console_stream: StringIO, log_record: LogRecord) -> None:
        console = Console(file=console_stream, force_terminal=True, color_system="standard", no_color=False, width=80)

        CapturingRichHandler(console, soft_wrap=True).emit(log_record)

        assert re.match(r"\x1b\[[0-9;]+mINFO    \x1b\[0m fixture message", console_stream.getvalue())

    def test_works_with_logging(self, console_stream: StringIO, rich_console: Console) -> None:
        handler = CapturingRichHandler(rich_console, show_time=False, show_path=False)
        logger = logging.getLogger("buvis.pybase.adapters.console.tests")
        logger.setLevel(logging.DEBUG)
        original_propagate = logger.propagate
        logger.propagate = False
        logger.addHandler(handler)
        try:
            logger.info("logging module message")
        finally:
            logger.removeHandler(handler)
            logger.propagate = original_propagate

        assert "logging module message" in console_stream.getvalue()
