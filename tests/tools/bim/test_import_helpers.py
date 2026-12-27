from __future__ import annotations

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, call

import pytest
from bim.dependencies import get_formatter, get_repo
from bim.shared.import_helpers import interactive_import
from buvis.pybase.zettel import ReadZettelUseCase
from buvis.pybase.zettel.application.use_cases.print_zettel_use_case import PrintZettelUseCase
from buvis.pybase.zettel.naive_timezone import set_naive_timezone
from pytest_mock import MockerFixture

from tests.tools.bim.date_range_cases import DATE_RANGE_THREE_ZONES, with_date

PRAGUE_MESSAGE = "date 9999-12-31T23:59:59+00:00 is outside the calendar range of time zone Europe/Prague"
PRINT_EXECUTE = "buvis.pybase.zettel.application.use_cases.print_zettel_use_case.PrintZettelUseCase.execute"
NO_OLLAMA = SimpleNamespace(ollama_model=None, ollama_url=None)


def _make_note(note_id: str = "202401151030") -> MagicMock:
    note = MagicMock()
    note.type = "note"
    note.id = note_id
    note.tags = ["test"]
    note.data = MagicMock()
    note.data.metadata = {}
    note.get_data.return_value = MagicMock()
    return note


class TestInteractiveImport:
    def test_overwrite_write_failure_leaves_existing_note_untouched(
        self,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        """os.replace failure during the atomic write leaves the pre-existing note byte-for-byte intact."""
        path_note = tmp_path / "source.md"
        path_note.write_text("# Original", encoding="utf-8")

        path_zettelkasten = tmp_path / "zettelkasten"
        path_zettelkasten.mkdir()

        note = _make_note()
        output_path = path_zettelkasten / f"{note.id}.md"
        output_path.write_text("old content", encoding="utf-8")

        mock_console = mocker.patch("bim.shared.import_helpers.console")
        mock_console.confirm.side_effect = [True, True]

        mock_reader_cls = mocker.patch("buvis.pybase.zettel.ReadZettelUseCase")
        mock_reader_cls.return_value.execute.return_value = note

        mock_printer_cls = mocker.patch(
            "buvis.pybase.zettel.application.use_cases.print_zettel_use_case.PrintZettelUseCase"
        )
        mock_printer_cls.return_value.execute.return_value = "formatted content"

        mocker.patch("bim.dependencies.get_repo")
        mocker.patch("bim.dependencies.get_formatter")

        mocker.patch(
            "buvis.pybase.filesystem.atomic_write.os.replace",
            side_effect=OSError("disk full"),
        )

        global_settings = MagicMock()
        global_settings.ollama_model = None

        with pytest.raises(OSError):
            interactive_import(path_note, path_zettelkasten, global_settings)

        assert output_path.read_text(encoding="utf-8") == "old content"

    def test_cancelled_import_is_not_a_failure(self, tmp_path: Path, mocker: MockerFixture) -> None:
        path_note = tmp_path / "source.md"
        path_note.write_text("# Original", encoding="utf-8")
        path_zettelkasten = tmp_path / "zettelkasten"
        path_zettelkasten.mkdir()

        mock_console = mocker.patch("bim.shared.import_helpers.console")
        mock_console.confirm.return_value = False
        mock_reader_cls = mocker.patch("buvis.pybase.zettel.ReadZettelUseCase")
        mock_reader_cls.return_value.execute.return_value = _make_note()
        mock_printer_cls = mocker.patch(
            "buvis.pybase.zettel.application.use_cases.print_zettel_use_case.PrintZettelUseCase"
        )
        mock_printer_cls.return_value.execute.return_value = "formatted content"
        mocker.patch("bim.dependencies.get_repo")
        mocker.patch("bim.dependencies.get_formatter")

        assert interactive_import(path_note, path_zettelkasten, NO_OLLAMA) is True
        assert list(path_zettelkasten.iterdir()) == []
        assert path_note.read_text(encoding="utf-8") == "# Original"


class TestInteractiveImportOutcome:
    @pytest.mark.parametrize("name", ["missing.md", "inbox"], ids=["missing", "directory"])
    def test_path_that_is_not_a_file_is_a_failure(self, tmp_path: Path, mocker: MockerFixture, name: str) -> None:
        _, zettels = _dirs(tmp_path)
        console = mocker.patch("bim.shared.import_helpers.console")

        assert interactive_import(tmp_path / name, zettels, NO_OLLAMA) is False
        assert console.method_calls == [call.failure(f"{tmp_path / name} doesn't exist")]

    def test_note_that_is_not_utf8_is_a_failure(self, tmp_path: Path, mocker: MockerFixture) -> None:
        inbox, zettels = _dirs(tmp_path)
        path_note = inbox / "note.md"
        path_note.write_bytes(b"\xff\xfe\xfa")
        console = mocker.patch("bim.shared.import_helpers.console")

        assert interactive_import(path_note, zettels, NO_OLLAMA) is False
        console.failure.assert_called_once()
        assert console.failure.call_args.args[0].startswith("note.md: ")
        assert list(zettels.iterdir()) == []

    def test_note_without_id_is_a_failure(self, tmp_path: Path, mocker: MockerFixture) -> None:
        inbox, zettels = _dirs(tmp_path)
        path_note = _write_note(inbox, "# Test")
        console = mocker.patch("bim.shared.import_helpers.console")
        mocker.patch("bim.shared.import_helpers._load_note_for_import", return_value=MagicMock(id=None))

        assert interactive_import(path_note, zettels, NO_OLLAMA) is False
        assert console.method_calls == [call.failure(f"Note at {path_note} has no ID, skipping")]
        assert list(zettels.iterdir()) == []

    def test_note_already_at_its_destination_is_not_a_failure(
        self, tmp_path: Path, mocker: MockerFixture, minimal_zettel: str
    ) -> None:
        inbox, zettels = _dirs(tmp_path)
        loaded = ReadZettelUseCase(get_repo()).execute(str(_write_note(inbox, minimal_zettel)))
        path_note = zettels / f"{loaded.id}.md"
        path_note.write_text(minimal_zettel, encoding="utf-8")
        console = mocker.patch("bim.shared.import_helpers.console")

        assert interactive_import(path_note, zettels, NO_OLLAMA) is True
        console.warning.assert_called_once()
        console.failure.assert_not_called()
        assert path_note.read_text(encoding="utf-8") == minimal_zettel

    def test_unresolvable_destination_is_not_a_failure(
        self, tmp_path: Path, mocker: MockerFixture, minimal_zettel: str
    ) -> None:
        inbox, zettels = _dirs(tmp_path)
        path_note = _write_note(inbox, minimal_zettel)
        loaded = ReadZettelUseCase(get_repo()).execute(str(path_note))
        destination = zettels / f"{loaded.id}.md"
        destination.symlink_to(destination)
        console = mocker.patch("bim.shared.import_helpers.console")

        assert interactive_import(path_note, zettels, NO_OLLAMA) is True
        console.warning.assert_called_once()
        console.failure.assert_not_called()
        assert destination.is_symlink()
        assert path_note.read_text(encoding="utf-8") == minimal_zettel


def _dirs(tmp_path: Path) -> tuple[Path, Path]:
    inbox = tmp_path / "inbox"
    zettels = tmp_path / "zettels"
    inbox.mkdir(exist_ok=True)
    zettels.mkdir(exist_ok=True)
    return inbox, zettels


def _write_note(inbox: Path, text: str) -> Path:
    path_note = inbox / "note.md"
    path_note.write_bytes(text.encode("utf-8"))
    return path_note


def _without_tags(zettel: str) -> str:
    return zettel.replace("tags:\n  - alpha\n  - beta\n", "", 1)


class TestInteractiveImportDateRange:
    def test_date_range_error_on_first_format_reports_bare_message_and_writes_nothing(
        self, tmp_path: Path, mocker: MockerFixture, minimal_zettel: str
    ) -> None:
        inbox, zettels = _dirs(tmp_path)
        path_note = _write_note(inbox, with_date(minimal_zettel, "9999-12-31T23:59:59+00:00"))
        before = path_note.read_bytes()
        console = mocker.patch("bim.shared.import_helpers.console")
        console.confirm.return_value = True

        assert interactive_import(path_note, zettels, NO_OLLAMA) is False

        assert console.method_calls == [call.failure(PRAGUE_MESSAGE)]
        assert list(zettels.iterdir()) == []
        assert list(inbox.iterdir()) == [path_note]
        assert path_note.read_bytes() == before

    @pytest.mark.parametrize("remove", [True, False], ids=["remove", "keep"])
    def test_date_range_near_miss_in_prague_imports_formatted_note_under_its_id(
        self, tmp_path: Path, mocker: MockerFixture, minimal_zettel: str, remove: bool
    ) -> None:
        inbox, zettels = _dirs(tmp_path)
        path_note = _write_note(inbox, with_date(minimal_zettel, "9999-12-31T22:59:59+00:00"))
        before = path_note.read_bytes()
        loaded = ReadZettelUseCase(get_repo()).execute(str(path_note))
        expected_text = PrintZettelUseCase(get_formatter()).execute(loaded.get_data())
        expected_path = zettels / f"{loaded.id}.md"
        assert expected_path.name != path_note.name
        assert expected_text.encode("utf-8") != before
        console = mocker.patch("bim.shared.import_helpers.console")
        console.confirm.side_effect = [True, remove]

        assert interactive_import(path_note, zettels, NO_OLLAMA) is True

        console.failure.assert_not_called()
        console.panic.assert_not_called()
        assert list(zettels.iterdir()) == [expected_path]
        assert expected_path.read_text(encoding="utf-8") == expected_text
        console.success.assert_any_call(f"Note imported as {expected_path}")
        assert console.confirm.call_args_list[-1] == call("Do you want to remove the original?")
        assert path_note.exists() is not remove
        assert list(inbox.iterdir()) == ([] if remove else [path_note])

    @DATE_RANGE_THREE_ZONES
    def test_date_range_follows_the_configured_zone(
        self,
        tmp_path: Path,
        mocker: MockerFixture,
        minimal_zettel: str,
        zone: str,
        other_zone: str,
        value: datetime,
        near: datetime,
        message: str,
    ) -> None:
        inbox, zettels = _dirs(tmp_path)
        path_note = _write_note(inbox, with_date(minimal_zettel, value.isoformat()))
        before = path_note.read_bytes()
        console = mocker.patch("bim.shared.import_helpers.console")
        console.confirm.return_value = True

        set_naive_timezone(zone)
        assert interactive_import(path_note, zettels, NO_OLLAMA) is False

        assert console.method_calls == [call.failure(message)]
        assert list(zettels.iterdir()) == []
        assert list(inbox.iterdir()) == [path_note]
        assert path_note.read_bytes() == before

        console.reset_mock()
        set_naive_timezone(other_zone)
        assert interactive_import(path_note, zettels, NO_OLLAMA) is True

        console.failure.assert_not_called()
        written = list(zettels.iterdir())
        assert len(written) == 1
        console.success.assert_any_call(f"Note imported as {written[0]}")

    def test_date_range_error_on_second_format_after_tag_suggestion_writes_nothing(
        self, tmp_path: Path, mocker: MockerFixture, minimal_zettel: str
    ) -> None:
        inbox, zettels = _dirs(tmp_path)
        path_note = _write_note(inbox, _without_tags(minimal_zettel))
        before = path_note.read_bytes()
        console = mocker.patch("bim.shared.import_helpers.console")
        console.confirm.return_value = True
        suggest = mocker.patch("bim.shared.suggest_tags.suggest_tags", return_value=["gamma", "delta"])
        mocker.patch(PRINT_EXECUTE, side_effect=["---\ntitle: Formatted\n---\n", ValueError(PRAGUE_MESSAGE)])
        settings = SimpleNamespace(ollama_model="llama3", ollama_url="http://localhost:11434")

        assert interactive_import(path_note, zettels, settings) is False

        suggest.assert_called_once()
        questions = [c.args[0] for c in console.confirm.call_args_list]
        assert questions == [
            "Check the resulting note and compare to original. Should I continue importing?",
            "Tag with 'gamma'?",
            "Tag with 'delta'?",
        ]
        last_tag = console.method_calls.index(call.confirm("Tag with 'delta'?"))
        assert console.method_calls[last_tag + 1 :] == [call.failure(PRAGUE_MESSAGE)]
        console.failure.assert_called_once_with(PRAGUE_MESSAGE)
        console.panic.assert_not_called()
        console.success.assert_not_called()
        assert list(zettels.iterdir()) == []
        assert list(inbox.iterdir()) == [path_note]
        assert path_note.read_bytes() == before

    @pytest.mark.parametrize(
        "error",
        [
            RuntimeError("x"),
            TypeError("x"),
            OSError("x"),
            KeyError("x"),
            AttributeError("x"),
            ZeroDivisionError("x"),
            KeyboardInterrupt(),
        ],
        ids=["runtime", "type", "os", "key", "attribute", "zero-division", "keyboard-interrupt"],
    )
    def test_date_range_guard_lets_other_format_errors_propagate(
        self, tmp_path: Path, mocker: MockerFixture, minimal_zettel: str, error: BaseException
    ) -> None:
        inbox, zettels = _dirs(tmp_path)
        path_note = _write_note(inbox, with_date(minimal_zettel, "9999-12-31T22:59:59+00:00"))
        before = path_note.read_bytes()
        console = mocker.patch("bim.shared.import_helpers.console")
        console.confirm.return_value = True
        mocker.patch(PRINT_EXECUTE, side_effect=error)

        with pytest.raises(type(error)) as excinfo:
            interactive_import(path_note, zettels, NO_OLLAMA)

        assert excinfo.value is error
        assert console.method_calls == []
        assert list(zettels.iterdir()) == []
        assert list(inbox.iterdir()) == [path_note]
        assert path_note.read_bytes() == before

    @pytest.mark.parametrize(
        "error",
        [RuntimeError("x"), KeyError("x"), ZeroDivisionError("x"), KeyboardInterrupt()],
        ids=["runtime", "key", "zero-division", "keyboard-interrupt"],
    )
    def test_date_range_tag_guard_lets_other_second_format_errors_propagate(
        self, tmp_path: Path, mocker: MockerFixture, minimal_zettel: str, error: BaseException
    ) -> None:
        inbox, zettels = _dirs(tmp_path)
        path_note = _write_note(inbox, _without_tags(minimal_zettel))
        before = path_note.read_bytes()
        console = mocker.patch("bim.shared.import_helpers.console")
        console.confirm.return_value = True
        mocker.patch("bim.shared.suggest_tags.suggest_tags", return_value=["gamma"])
        mocker.patch(PRINT_EXECUTE, side_effect=["---\ntitle: Formatted\n---\n", error])
        settings = SimpleNamespace(ollama_model="llama3", ollama_url="http://localhost:11434")

        with pytest.raises(type(error)) as excinfo:
            interactive_import(path_note, zettels, settings)

        assert excinfo.value is error
        assert console.method_calls[-1] == call.confirm("Tag with 'gamma'?")
        console.failure.assert_not_called()
        console.panic.assert_not_called()
        console.success.assert_not_called()
        assert list(zettels.iterdir()) == []
        assert list(inbox.iterdir()) == [path_note]
        assert path_note.read_bytes() == before

    def test_load_value_error_is_reported_as_a_named_skip_and_writes_nothing(
        self, tmp_path: Path, mocker: MockerFixture, minimal_zettel: str
    ) -> None:
        inbox, zettels = _dirs(tmp_path)
        path_note = _write_note(inbox, with_date(minimal_zettel, "9999-12-31T23:59:59+00:00"))
        before = path_note.read_bytes()
        console = mocker.patch("bim.shared.import_helpers.console")
        error = ValueError(PRAGUE_MESSAGE)
        mocker.patch("buvis.pybase.zettel.ReadZettelUseCase").return_value.execute.side_effect = error

        assert interactive_import(path_note, zettels, NO_OLLAMA) is False

        assert console.method_calls == [call.failure(f"note.md: {PRAGUE_MESSAGE}")]
        assert list(zettels.iterdir()) == []
        assert list(inbox.iterdir()) == [path_note]
        assert path_note.read_bytes() == before
