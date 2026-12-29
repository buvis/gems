from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

import pytest
from bim.cli import cli
from bim.shared import import_helpers
from bim.shared.import_helpers import interactive_import, resolve_output_path
from click.testing import CliRunner
from pytest_mock import MockerFixture
from rich.markup import escape

from tests.tools.bim.unreadable_note_helpers import (
    FOREIGN_LOAD_ERRORS,
    MALFORMED_BYTES,
    MALFORMED_OTHER_BYTES,
    load_error,
)

HAS_RUST = (
    "buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository._HAS_RUST"
)
FIND_BY_LOCATION = (
    "buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository."
    "markdown_zettel_repository.MarkdownZettelRepository.find_by_location"
)
BAD_BYTES = b"---\nid: 1\n---\n\xff\xfe bad\n"
GOOD_NOTE = b"---\nid: 202401151030\ntitle: Good\ntype: note\ntags:\n  - alpha\n---\n\nbody\n"
DEST_NAME = "202401151030.md"
OVERWRITE = call("Overwrite file?")
UNICODE_ERROR = UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")
PARSERS = pytest.mark.parametrize("use_rust", [True, False], ids=["rust", "python"])


@contextmanager
def _parser(use_rust: bool) -> Iterator[None]:
    if use_rust:
        yield
    else:
        with patch(HAS_RUST, False):
            yield


def _vault(tmp_path: Path) -> tuple[Path, Path]:
    inbox = tmp_path / "inbox"
    zettels = tmp_path / "zettelkasten"
    inbox.mkdir()
    zettels.mkdir()
    return inbox, zettels


def _settings(zettels: Path) -> SimpleNamespace:
    return SimpleNamespace(
        path_zettelkasten=str(zettels),
        path_projects=str(zettels / "projects"),
        path_daily=str(zettels / "daily"),
        path_articles=str(zettels / "articles"),
        ollama_model=None,
        ollama_url=None,
    )


def _read_text_denied_for(target: Path, error: OSError):
    original = Path.read_text

    def fake(self: Path, *args, **kwargs) -> str:
        if self == target:
            raise error
        return original(self, *args, **kwargs)

    return patch.object(Path, "read_text", fake)


def _assert_untouched(path_note: Path, before: bytes, zettels: Path) -> None:
    assert path_note.read_bytes() == before
    assert list(zettels.iterdir()) == []


class TestInteractiveImportUnreadableSource:
    @PARSERS
    @pytest.mark.parametrize("name", ["b.md", "other-note.md"])
    def test_interactive_import_reports_unreadable_note_and_stops(
        self, tmp_path: Path, mocker: MockerFixture, use_rust: bool, name: str
    ) -> None:
        inbox, zettels = _vault(tmp_path)
        path_note = inbox / name
        path_note.write_bytes(BAD_BYTES)
        console = mocker.patch("bim.shared.import_helpers.console")
        console.confirm.return_value = True

        with _parser(use_rust):
            outcome = interactive_import(path_note, zettels, _settings(zettels))

        assert outcome is False
        console.failure.assert_called_once()
        assert console.failure.call_args.args[0].startswith(f"{name}:")
        console.confirm.assert_not_called()
        console.print_side_by_side.assert_not_called()
        console.panic.assert_not_called()
        console.success.assert_not_called()
        _assert_untouched(path_note, BAD_BYTES, zettels)

    @PARSERS
    def test_bim_import_cli_skips_unreadable_note_without_traceback(
        self, tmp_path: Path, mocker: MockerFixture, use_rust: bool
    ) -> None:
        inbox, zettels = _vault(tmp_path)
        path_note = inbox / "b.md"
        path_note.write_bytes(BAD_BYTES)
        console = mocker.patch("bim.shared.import_helpers.console")
        console.confirm.return_value = True
        mocker.patch("bim.note_write_cli.get_settings", return_value=_settings(zettels))

        with _parser(use_rust):
            result = CliRunner().invoke(cli, ["import", str(path_note)])

        assert isinstance(result.exception, SystemExit)
        assert result.exit_code == 1
        assert "Traceback" not in result.output
        console.failure.assert_called_once()
        assert console.failure.call_args.args[0].startswith("b.md:")
        console.confirm.assert_not_called()
        _assert_untouched(path_note, BAD_BYTES, zettels)

    @pytest.mark.parametrize(
        "error",
        [OSError("denied"), UNICODE_ERROR],
        ids=["os-error", "unicode-error"],
    )
    def test_interactive_import_reports_repository_read_failure_and_stops(
        self, tmp_path: Path, mocker: MockerFixture, error: Exception
    ) -> None:
        inbox, zettels = _vault(tmp_path)
        path_note = inbox / "b.md"
        path_note.write_bytes(GOOD_NOTE)
        console = mocker.patch("bim.shared.import_helpers.console")
        console.confirm.return_value = True
        mocker.patch(FIND_BY_LOCATION, side_effect=error)

        assert interactive_import(path_note, zettels, _settings(zettels)) is False

        console.failure.assert_called_once_with(escape(f"b.md: {error}"))
        console.confirm.assert_not_called()
        console.print_side_by_side.assert_not_called()
        _assert_untouched(path_note, GOOD_NOTE, zettels)

    def test_interactive_import_still_imports_a_readable_note(self, tmp_path: Path, mocker: MockerFixture) -> None:
        inbox, zettels = _vault(tmp_path)
        path_note = inbox / "b.md"
        path_note.write_bytes(GOOD_NOTE)
        console = mocker.patch("bim.shared.import_helpers.console")
        console.confirm.side_effect = [True, False]

        assert interactive_import(path_note, zettels, _settings(zettels)) is True

        console.failure.assert_not_called()
        assert [p.name for p in zettels.iterdir()] == [DEST_NAME]
        assert path_note.read_bytes() == GOOD_NOTE


class TestInteractiveImportMalformedFrontMatter:
    @PARSERS
    @pytest.mark.parametrize(
        ("name", "data"),
        [
            pytest.param("b.md", MALFORMED_BYTES, id="b-unclosed-id"),
            pytest.param("other-note.md", MALFORMED_OTHER_BYTES, id="other-unclosed-title"),
        ],
    )
    def test_interactive_import_reports_malformed_front_matter_and_stops(
        self, tmp_path: Path, mocker: MockerFixture, use_rust: bool, name: str, data: bytes
    ) -> None:
        inbox, zettels = _vault(tmp_path)
        path_note = inbox / name
        path_note.write_bytes(data)
        console = mocker.patch("bim.shared.import_helpers.console")
        console.confirm.return_value = True

        with _parser(use_rust):
            detail = load_error(path_note)
            outcome = interactive_import(path_note, zettels, _settings(zettels))

        assert outcome is False
        console.failure.assert_called_once()
        message = console.failure.call_args.args[0]
        assert message.startswith(f"{name}:")
        assert escape(detail) in message
        console.confirm.assert_not_called()
        console.print_side_by_side.assert_not_called()
        console.panic.assert_not_called()
        console.success.assert_not_called()
        _assert_untouched(path_note, data, zettels)

    @PARSERS
    def test_bim_import_cli_skips_malformed_note_without_traceback(
        self, tmp_path: Path, mocker: MockerFixture, use_rust: bool
    ) -> None:
        inbox, zettels = _vault(tmp_path)
        path_note = inbox / "b.md"
        path_note.write_bytes(MALFORMED_BYTES)
        console = mocker.patch("bim.shared.import_helpers.console")
        console.confirm.return_value = True
        mocker.patch("bim.note_write_cli.get_settings", return_value=_settings(zettels))

        with _parser(use_rust):
            detail = load_error(path_note)
            result = CliRunner().invoke(cli, ["import", str(path_note)])

        assert isinstance(result.exception, SystemExit)
        assert result.exit_code == 1
        assert "Traceback" not in result.output
        console.failure.assert_called_once()
        assert console.failure.call_args.args[0].startswith("b.md:")
        assert escape(detail) in console.failure.call_args.args[0]
        console.confirm.assert_not_called()
        _assert_untouched(path_note, MALFORMED_BYTES, zettels)

    @PARSERS
    def test_interactive_import_still_imports_a_note_with_a_bracket_only_in_the_body(
        self, tmp_path: Path, mocker: MockerFixture, use_rust: bool
    ) -> None:
        inbox, zettels = _vault(tmp_path)
        path_note = inbox / "b.md"
        data = GOOD_NOTE + b"\nid: [1\n"
        path_note.write_bytes(data)
        console = mocker.patch("bim.shared.import_helpers.console")
        console.confirm.side_effect = [True, False]

        with _parser(use_rust):
            interactive_import(path_note, zettels, _settings(zettels))

        console.failure.assert_not_called()
        assert [p.name for p in zettels.iterdir()] == [DEST_NAME]
        assert path_note.read_bytes() == data

    @pytest.mark.parametrize("error", FOREIGN_LOAD_ERRORS)
    def test_interactive_import_lets_a_load_error_that_is_not_oserror_or_valueerror_escape(
        self, tmp_path: Path, mocker: MockerFixture, error: BaseException
    ) -> None:
        inbox, zettels = _vault(tmp_path)
        path_note = inbox / "b.md"
        path_note.write_bytes(GOOD_NOTE)
        console = mocker.patch("bim.shared.import_helpers.console")
        console.confirm.return_value = True
        mocker.patch(FIND_BY_LOCATION, side_effect=error)

        with pytest.raises(type(error)) as raised:
            interactive_import(path_note, zettels, _settings(zettels))

        assert raised.value is error
        console.failure.assert_not_called()
        console.confirm.assert_not_called()
        _assert_untouched(path_note, GOOD_NOTE, zettels)

    def test_interactive_import_lets_a_value_error_from_the_save_escape(
        self, tmp_path: Path, mocker: MockerFixture
    ) -> None:
        inbox, zettels = _vault(tmp_path)
        path_note = inbox / "b.md"
        path_note.write_bytes(GOOD_NOTE)
        console = mocker.patch("bim.shared.import_helpers.console")
        console.confirm.return_value = True
        error = ValueError("save failed")
        write = mocker.patch("bim.shared.import_helpers.atomic_write_text", side_effect=error)

        with pytest.raises(ValueError) as raised:
            interactive_import(path_note, zettels, _settings(zettels))

        assert raised.value is error
        write.assert_called_once()
        console.failure.assert_not_called()
        console.success.assert_not_called()
        assert call("Do you want to remove the original?") not in console.confirm.call_args_list
        assert len(console.confirm.call_args_list) == 1
        _assert_untouched(path_note, GOOD_NOTE, zettels)


class TestResolveOutputPathUnreadableDestination:
    @pytest.mark.parametrize("kind", ["bad-bytes", "os-error"])
    def test_resolve_output_path_reports_unreadable_destination_and_exits(
        self, tmp_path: Path, mocker: MockerFixture, kind: str
    ) -> None:
        _, zettels = _vault(tmp_path)
        path_note = tmp_path / "inbox" / "b.md"
        path_output = zettels / DEST_NAME
        path_output.write_bytes(BAD_BYTES if kind == "bad-bytes" else GOOD_NOTE)
        before = path_output.read_bytes()
        console = mocker.patch("bim.shared.import_helpers.console")
        console.panic.side_effect = SystemExit(1)
        note = MagicMock(id=202401151030)
        target = path_output if kind == "os-error" else tmp_path / "unrelated.md"

        with _read_text_denied_for(target, OSError("denied")), pytest.raises(SystemExit) as excinfo:
            resolve_output_path(note, path_output, path_note, zettels)

        assert excinfo.value.code == 1
        named = [c.args[0] for c in console.failure.call_args_list if c.args[0].startswith(f"{DEST_NAME}:")]
        assert len(named) == 1
        if kind == "os-error":
            assert named == [escape(f"{DEST_NAME}: denied")]
        console.panic.assert_called_once_with(escape(f"Can't import {path_note}"))
        assert OVERWRITE not in console.confirm.call_args_list
        assert path_output.read_bytes() == before

    @pytest.mark.parametrize("kind", ["bad-bytes", "os-error"])
    def test_interactive_import_exits_on_unreadable_destination_before_overwrite_prompt(
        self, tmp_path: Path, mocker: MockerFixture, kind: str
    ) -> None:
        inbox, zettels = _vault(tmp_path)
        path_note = inbox / "b.md"
        path_note.write_bytes(GOOD_NOTE)
        path_output = zettels / DEST_NAME
        path_output.write_bytes(BAD_BYTES if kind == "bad-bytes" else GOOD_NOTE)
        before = path_output.read_bytes()
        console = mocker.patch("bim.shared.import_helpers.console")
        console.confirm.return_value = True
        console.panic.side_effect = SystemExit(1)
        target = path_output if kind == "os-error" else tmp_path / "unrelated.md"

        with _read_text_denied_for(target, OSError("denied")), pytest.raises(SystemExit) as excinfo:
            interactive_import(path_note, zettels, _settings(zettels))

        assert excinfo.value.code == 1
        assert any(c.args[0].startswith(f"{DEST_NAME}:") for c in console.failure.call_args_list)
        console.panic.assert_called_once_with(escape(f"Can't import {path_note}"))
        assert OVERWRITE not in console.confirm.call_args_list
        assert len(console.confirm.call_args_list) == 1
        assert [p.name for p in zettels.iterdir()] == [DEST_NAME]
        assert path_output.read_bytes() == before
        assert path_note.read_bytes() == GOOD_NOTE

    def test_resolve_output_path_still_asks_to_overwrite_a_readable_destination(
        self, tmp_path: Path, mocker: MockerFixture
    ) -> None:
        _, zettels = _vault(tmp_path)
        path_output = zettels / DEST_NAME
        path_output.write_bytes(GOOD_NOTE)
        console = mocker.patch("bim.shared.import_helpers.console")
        console.confirm.return_value = True

        result = resolve_output_path(MagicMock(id=202401151030), path_output, tmp_path / "b.md", zettels)

        assert result == path_output
        console.failure.assert_called_once_with(f"{path_output} already exists")
        console.confirm.assert_called_once_with("Overwrite file?")
        console.panic.assert_not_called()


class TestUnreadableNoteMarkupEscaping:
    def test_import_keeps_the_source_when_formatted_backmatter_fails(
        self, tmp_path: Path, mocker: MockerFixture, capfd: pytest.CaptureFixture[str], parser: str
    ) -> None:
        inbox, zettels = _vault(tmp_path)
        path_note = inbox / "quoted.md"
        original = GOOD_NOTE + b'\n---\n- note: "say \\"[/b]\\" x"\n'
        path_note.write_bytes(original)
        confirm = mocker.patch.object(import_helpers.console, "confirm")

        assert interactive_import(path_note, zettels, _settings(zettels)) is False

        captured = capfd.readouterr()
        assert "Failed to parse reference:" in captured.out + captured.err
        if parser == "python":
            assert "[/b]" in captured.out + captured.err
        confirm.assert_not_called()
        _assert_untouched(path_note, original, zettels)

    def test_source_failure_with_square_brackets_prints_literally(
        self, tmp_path: Path, mocker: MockerFixture, capfd: pytest.CaptureFixture[str]
    ) -> None:
        inbox, zettels = _vault(tmp_path)
        path_note = inbox / "b.md"
        path_note.write_bytes(GOOD_NOTE)
        mocker.patch(FIND_BY_LOCATION, side_effect=OSError("[bad] denied"))
        confirm = mocker.patch.object(import_helpers.console, "confirm", return_value=True)

        assert interactive_import(path_note, zettels, _settings(zettels)) is False

        captured = capfd.readouterr()
        assert "b.md: [bad] denied" in captured.out + captured.err
        confirm.assert_not_called()
        _assert_untouched(path_note, GOOD_NOTE, zettels)

    def test_destination_failure_with_square_brackets_prints_literally(
        self, tmp_path: Path, mocker: MockerFixture, capfd: pytest.CaptureFixture[str]
    ) -> None:
        inbox, zettels = _vault(tmp_path)
        path_note = inbox / "b.md"
        path_note.write_bytes(GOOD_NOTE)
        path_output = zettels / DEST_NAME
        path_output.write_bytes(GOOD_NOTE)
        confirm = mocker.patch.object(import_helpers.console, "confirm", return_value=True)

        with _read_text_denied_for(path_output, OSError("[bad] denied")), pytest.raises(SystemExit) as excinfo:
            interactive_import(path_note, zettels, _settings(zettels))

        captured = capfd.readouterr()
        assert excinfo.value.code == 1
        assert f"{DEST_NAME}: [bad] denied" in captured.out + captured.err
        assert OVERWRITE not in confirm.call_args_list
        assert path_output.read_bytes() == GOOD_NOTE
