from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from bim.commands.create_note.create_note import CommandCreateNote
from bim.note_write_cli import create_note
from bim.params.create_note import CreateNoteParams
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.domain.templates import Question
from buvis.pybase.zettel.domain.templates.note import NoteTemplate as BuiltinNoteTemplate
from click.testing import CliRunner, Result

from tests.tools.bim.create_note_helpers import NoteTemplate, ScratchVault, create_command

KEY_ERROR = "invalid backmatter key '{key}': use lowercase letters, digits and '-'"
VALUE_ERROR = "backmatter '{key}' needs a value on one line"


def backmatter_lines(content: str) -> list[str]:
    """Return the non-blank lines after the last ``---`` rule of a note."""
    tail = content.rsplit("\n---\n", 1)[1]
    return [line for line in tail.splitlines() if line.strip()]


def written_notes(scratch_vault: ScratchVault) -> list[Path]:
    return list(scratch_vault[0].parent.rglob("*.md"))


class TestBackmatterWrite:
    def test_create_writes_backmatter_link(self, scratch_vault: ScratchVault) -> None:
        params = CreateNoteParams(zettel_type="note", title="T", backmatter={"web": "https://x"})

        result = create_command(scratch_vault, params).execute()

        assert result.success is True, result.error
        content = Path(result.metadata["path"]).read_text()
        assert backmatter_lines(content) == ["- web:: https://x"]
        assert content.count("- web:: https://x") == 1
        assert "Keep this section" in content.rsplit("\n---\n", 1)[0]

    @pytest.mark.parametrize(
        ("backmatter", "expected"),
        [
            ({"video": "  https://y  "}, ["- video:: https://y"]),
            ({"web": "https://x\n"}, ["- web:: https://x"]),
            ({"web": "https://x", "src-2": "file:///a b"}, ["- web:: https://x", "- src-2:: file:///a b"]),
            ({"0-a": "v", "a1": "w"}, ["- 0-a:: v", "- a1:: w"]),
            ({"web": " https://x ", "video": "v"}, ["- web:: https://x", "- video:: v"]),
            ({"zz": "\tz\t", "aa": " a ", "mm": "m"}, ["- zz:: z", "- aa:: a", "- mm:: m"]),
        ],
        ids=["strips-value", "strips-trailing-newline", "two-entries", "digit-keys", "strips-first", "input-order"],
    )
    def test_create_writes_each_backmatter_entry_stripped(
        self, scratch_vault: ScratchVault, backmatter: dict[str, str], expected: list[str]
    ) -> None:
        params = CreateNoteParams(zettel_type="note", title="T", backmatter=backmatter)

        result = create_command(scratch_vault, params).execute()

        assert result.success is True, result.error
        assert backmatter_lines(Path(result.metadata["path"]).read_text()) == expected

    @pytest.mark.parametrize("dry_run", [False, True], ids=["saved", "dry-run"])
    def test_backmatter_works_for_a_template_not_named_note(self, scratch_vault: ScratchVault, dry_run: bool) -> None:
        class ProjectTemplate(NoteTemplate):
            name = "project"

        params = CreateNoteParams(
            zettel_type="note", title="T", backmatter={"web": " https://x ", "video": "v"}, dry_run=dry_run
        )

        result = create_command(scratch_vault, params, ProjectTemplate()).execute()

        assert result.success is True, result.error
        content = result.metadata["content"] if dry_run else Path(result.metadata["path"]).read_text()
        assert backmatter_lines(content) == ["- web:: https://x", "- video:: v"]

    @pytest.mark.parametrize("backmatter", [None, {}], ids=["none", "empty"])
    def test_create_without_backmatter_writes_no_link(
        self, scratch_vault: ScratchVault, backmatter: dict[str, str] | None
    ) -> None:
        params = CreateNoteParams(zettel_type="note", title="T", backmatter=backmatter)

        result = create_command(scratch_vault, params).execute()

        assert result.success is True, result.error
        assert "::" not in Path(result.metadata["path"]).read_text()

    def test_dry_run_shows_backmatter(self, scratch_vault: ScratchVault) -> None:
        params = CreateNoteParams(zettel_type="note", title="T", backmatter={"web": "https://x"}, dry_run=True)

        result = create_command(scratch_vault, params).execute()

        assert result.success is True, result.error
        assert "- web:: https://x" in result.metadata["content"]
        assert backmatter_lines(result.metadata["content"]) == ["- web:: https://x"]
        assert list(scratch_vault[0].rglob("*.md")) == []
        assert written_notes(scratch_vault) == []

    def test_dry_run_shows_other_backmatter_value(self, scratch_vault: ScratchVault) -> None:
        params = CreateNoteParams(zettel_type="note", title="T", backmatter={"video": " https://y "}, dry_run=True)

        result = create_command(scratch_vault, params).execute()

        assert result.success is True, result.error
        assert backmatter_lines(result.metadata["content"]) == ["- video:: https://y"]
        assert written_notes(scratch_vault) == []

    @pytest.mark.parametrize(
        ("backmatter", "expected"),
        [
            ({"us": ["A", "B", "A"]}, ["- us:: A", "- us:: B"]),
            ({"us": [" C ", "D", "C"], "web": "https://x"}, ["- us:: C", "- us:: D", "- web:: https://x"]),
            ({"web": "https://x", "us": ["E"]}, ["- web:: https://x", "- us:: E"]),
            ({"us": ["B", "A"]}, ["- us:: B", "- us:: A"]),
            ({"us": ["A", "B", "C"]}, ["- us:: A", "- us:: B", "- us:: C"]),
            ({"us": ["Z", "Y", "X", "W"]}, ["- us:: Z", "- us:: Y", "- us:: X", "- us:: W"]),
        ],
        ids=["dedup", "stripped-then-string", "one-item-list", "given-order", "three-values", "four-reversed"],
    )
    def test_repeated_backmatter_key_writes_one_line_per_value(
        self, scratch_vault: ScratchVault, backmatter: dict[str, str | list[str]], expected: list[str]
    ) -> None:
        params = CreateNoteParams(zettel_type="note", title="T", backmatter=backmatter)

        result = create_command(scratch_vault, params, NoteTemplate()).execute()

        assert result.success is True, result.error
        content = Path(result.metadata["path"]).read_text()
        assert "---\n\n" + "\n".join(expected) in content
        assert backmatter_lines(content) == expected
        for line in expected:
            assert content.count(line) == 1

    def test_dry_run_shows_every_value_of_a_repeated_key(self, scratch_vault: ScratchVault) -> None:
        params = CreateNoteParams(
            zettel_type="note", title="T", backmatter={"us": ["C", " A ", "B", "A"], "web": "W"}, dry_run=True
        )

        result = create_command(scratch_vault, params, NoteTemplate()).execute()

        assert result.success is True, result.error
        expected = ["- us:: C", "- us:: A", "- us:: B", "- web:: W"]
        assert backmatter_lines(result.metadata["content"]) == expected
        assert written_notes(scratch_vault) == []


class TestBackmatterValidation:
    @pytest.mark.usefixtures("parser")
    @pytest.mark.parametrize("dry_run", [True, False])
    def test_unreadable_final_rule_keeps_source_without_creating_a_note(
        self, scratch_vault: ScratchVault, dry_run: bool
    ) -> None:
        notes, repo, formatter = scratch_vault
        source = notes.parent / "inbox" / "Topic.md"
        original = b"Intro\n\n---\n\nMore prose\n"
        source.write_bytes(original)
        params = CreateNoteParams(zettel_type="note", source=source, dry_run=dry_run)

        result = CommandCreateNote(params, notes, repo, {"note": BuiltinNoteTemplate()}, None, formatter).execute()

        assert not result.success
        assert source.read_bytes() == original
        assert written_notes(scratch_vault) == [source]
        assert result.error is not None
        assert result.error.startswith("Failed to parse reference: ")

    @pytest.mark.parametrize(
        "key",
        ["Web Link", "Web", "web ", "-web", "", "web/x", "a:b", "a::b", "web.x", "wéb", "web\n", "web\t", "a=b"],
    )
    def test_bad_backmatter_key_fails(self, scratch_vault: ScratchVault, key: str) -> None:
        params = CreateNoteParams(zettel_type="note", title="T", backmatter={key: "x"})

        result = create_command(scratch_vault, params).execute()

        assert result.success is False
        assert result.error == KEY_ERROR.format(key=key)
        assert written_notes(scratch_vault) == []

    def test_backmatter_key_with_underscore_fails(self, scratch_vault: ScratchVault) -> None:
        params = CreateNoteParams(zettel_type="note", title="T", backmatter={"my_key": "x"})

        result = create_command(scratch_vault, params).execute()

        assert result.success is False
        assert result.error == KEY_ERROR.format(key="my_key")
        assert written_notes(scratch_vault) == []

    @pytest.mark.parametrize(
        "backmatter",
        [{"web": "https://x", "my_key": "y"}, {"my_key": "y", "web": "https://x"}, {"a": "1", "B": "2", "c": "3"}],
        ids=["bad-last", "bad-first", "bad-middle"],
    )
    def test_one_bad_key_among_good_ones_fails(self, scratch_vault: ScratchVault, backmatter: dict[str, str]) -> None:
        params = CreateNoteParams(zettel_type="note", title="T", backmatter=backmatter)

        result = create_command(scratch_vault, params).execute()

        bad = next(key for key in backmatter if key in ("my_key", "B"))
        assert result.success is False
        assert result.error == KEY_ERROR.format(key=bad)
        assert written_notes(scratch_vault) == []

    @pytest.mark.parametrize(
        "backmatter",
        [{"web": "a\nb", "video": "v"}, {"web": " ", "video": "v"}, {"video": "v", "web": "", "src": "s"}],
        ids=["multiline-first", "empty-first", "empty-middle"],
    )
    def test_one_bad_value_among_good_ones_fails(self, scratch_vault: ScratchVault, backmatter: dict[str, str]) -> None:
        params = CreateNoteParams(zettel_type="note", title="T", backmatter=backmatter)

        result = create_command(scratch_vault, params).execute()

        assert result.success is False
        assert result.error == VALUE_ERROR.format(key="web")
        assert written_notes(scratch_vault) == []

    @pytest.mark.parametrize(
        "backmatter",
        [
            {"us": ["A", "a\nb"]},
            {"us": ["A", " "]},
            {"us": ["", "A"]},
            {"us": ["A", "B", "a\rb"]},
            {"web": "W", "us": ["A", "B", "C", "\n"]},
        ],
        ids=["multiline-second", "blank-second", "empty-first", "carriage-return-third", "newline-fourth"],
    )
    def test_every_value_of_a_repeated_key_is_checked(
        self, scratch_vault: ScratchVault, backmatter: dict[str, str | list[str]]
    ) -> None:
        params = CreateNoteParams(zettel_type="note", title="T", backmatter=backmatter)

        result = create_command(scratch_vault, params, NoteTemplate()).execute()

        assert result.success is False
        assert result.error == VALUE_ERROR.format(key="us")
        assert written_notes(scratch_vault) == []

    @pytest.mark.parametrize(("key", "value"), [("web", "a\nb"), ("video", "a\r\nb"), ("web", "a\rb")])
    def test_multiline_backmatter_value_fails(self, scratch_vault: ScratchVault, key: str, value: str) -> None:
        params = CreateNoteParams(zettel_type="note", title="T", backmatter={key: value})

        result = create_command(scratch_vault, params).execute()

        assert result.success is False
        assert result.error == VALUE_ERROR.format(key=key)
        assert written_notes(scratch_vault) == []

    @pytest.mark.parametrize(("key", "value"), [("web", " "), ("video", ""), ("web", "\n")])
    def test_empty_backmatter_value_fails(self, scratch_vault: ScratchVault, key: str, value: str) -> None:
        params = CreateNoteParams(zettel_type="note", title="T", backmatter={key: value})

        result = create_command(scratch_vault, params).execute()

        assert result.success is False
        assert result.error == VALUE_ERROR.format(key=key)
        assert written_notes(scratch_vault) == []

    @pytest.mark.parametrize(
        ("backmatter", "error"),
        [
            ({"web": " "}, VALUE_ERROR.format(key="web")),
            ({"Web": "x"}, KEY_ERROR.format(key="Web")),
            ({"my_key": "x", "web": "y"}, KEY_ERROR.format(key="my_key")),
            ({"video": "a\nb", "web": "y"}, VALUE_ERROR.format(key="video")),
        ],
        ids=["empty-value", "bad-key", "bad-key-first", "multiline-first"],
    )
    def test_invalid_backmatter_fails_in_dry_run(
        self, scratch_vault: ScratchVault, backmatter: dict[str, str], error: str
    ) -> None:
        params = CreateNoteParams(zettel_type="note", title="T", backmatter=backmatter, dry_run=True)

        result = create_command(scratch_vault, params).execute()

        assert result.success is False
        assert result.error == error
        assert written_notes(scratch_vault) == []


class TestUndeclaredAnswers:
    def test_undeclared_answer_fails_and_writes_nothing(self, scratch_vault: ScratchVault) -> None:
        params = CreateNoteParams(zettel_type="note", title="T", extra_answers={"web": "https://x"})

        result = create_command(scratch_vault, params, NoteTemplate()).execute()

        assert result.success is False
        assert result.error == "template 'note' has no question 'web'; use --backmatter web=... for a backmatter link"
        assert list(scratch_vault[0].rglob("*.md")) == []
        assert written_notes(scratch_vault) == []

    @pytest.mark.parametrize(("name", "key"), [("note", "web"), ("project", "video")])
    def test_undeclared_answer_fails_in_dry_run(self, scratch_vault: ScratchVault, name: str, key: str) -> None:
        template = NoteTemplate()
        template.name = name
        params = CreateNoteParams(zettel_type="note", title="T", extra_answers={key: "https://x"}, dry_run=True)

        result = create_command(scratch_vault, params, template).execute()

        assert result.success is False
        assert result.error == (
            f"template '{name}' has no question '{key}'; use --backmatter {key}=... for a backmatter link"
        )
        assert written_notes(scratch_vault) == []

    @pytest.mark.parametrize(
        "answers", [{"webx": "https://x"}, {"web": "https://x", "video": "v"}], ids=["near-miss", "one-of-two"]
    )
    def test_answer_the_template_does_not_ask_fails(self, scratch_vault: ScratchVault, answers: dict[str, str]) -> None:
        template = NoteTemplate([Question("web", "Web link")])
        params = CreateNoteParams(zettel_type="note", title="T", extra_answers=answers)

        result = create_command(scratch_vault, params, template).execute()

        undeclared = next(key for key in answers if key != "web")
        assert result.success is False
        assert result.error == (
            f"template 'note' has no question '{undeclared}'; use --backmatter {undeclared}=... for a backmatter link"
        )
        assert written_notes(scratch_vault) == []

    @pytest.mark.parametrize("answers", [{"web": "https://x"}, {"web": "https://y", "video": "v"}])
    def test_declared_answers_reach_the_template(self, scratch_vault: ScratchVault, answers: dict[str, str]) -> None:
        template = NoteTemplate([Question("web", "Web link"), Question("video", "Video id")])
        params = CreateNoteParams(zettel_type="note", title="T", extra_answers=answers)

        result = create_command(scratch_vault, params, template).execute()

        assert result.success is True, result.error
        assert {key: template.answers[key] for key in answers} == answers
        assert Path(result.metadata["path"]).is_file()


@contextmanager
def patched_create(tmp_path: Path) -> Iterator[tuple[MagicMock, MagicMock]]:
    """Patch the create command and the TUI; yield ``(command class, TUI class)``."""
    with (
        patch("bim.note_write_cli.get_settings") as mock_settings,
        patch("bim.commands.create_note.create_note.CommandCreateNote") as mock_cmd,
        patch("bim.dependencies.get_repo"),
        patch("bim.dependencies.get_templates"),
        patch("bim.dependencies.get_hook_runner"),
        patch("bim.dependencies.get_formatter"),
        patch("bim.tui.create_note.CreateNoteApp") as mock_app,
    ):
        mock_settings.return_value = MagicMock(
            path_zettelkasten=str(tmp_path),
            path_projects=str(tmp_path),
            path_daily=str(tmp_path),
            path_articles=str(tmp_path),
        )
        mock_cmd.return_value.execute.return_value = CommandResult(success=True, output="Created note.md")
        yield mock_cmd, mock_app


def built_params(mock_cmd: MagicMock) -> CreateNoteParams:
    mock_cmd.assert_called_once()
    mock_cmd.return_value.execute.assert_called_once_with()
    return mock_cmd.call_args.kwargs["params"]


def assert_cli_failure(result: Result, message: str, as_json: bool) -> None:
    assert result.exit_code == 1
    if as_json:
        assert json.loads(result.output) == {"error": message}
    else:
        assert message in " ".join(result.output.split())
    assert "Traceback" not in result.output


class TestCreateCli:
    def test_create_reports_literal_backmatter_errors(self, tmp_path: Path, runner: CliRunner) -> None:
        error = "Failed to parse reference: [/b]"
        with patched_create(tmp_path) as (command, _):
            command.return_value.execute.return_value = CommandResult(success=False, error=error)
            result = runner.invoke(create_note, ["-t", "note", "--title", "Test"])

        assert result.exit_code == 1
        assert error in result.output

    @pytest.mark.parametrize("prefix", [["-t", "note", "--title", "T"], []], ids=["scripted", "no-type-no-title"])
    @pytest.mark.parametrize("as_json", [True, False], ids=["json", "console"])
    @pytest.mark.parametrize(
        ("answers", "bad"),
        [(["-a", "web"], "web"), (["-a", "first=1", "-a", "video"], "video")],
        ids=["only-item", "second-item"],
    )
    def test_answer_without_equals_fails(
        self, runner: CliRunner, tmp_path: Path, prefix: list[str], answers: list[str], bad: str, as_json: bool
    ) -> None:
        args = [*prefix, *answers, *(["--json"] if as_json else [])]
        with patched_create(tmp_path) as (mock_cmd, mock_app):
            result = runner.invoke(create_note, args, catch_exceptions=False)

        assert_cli_failure(result, f"invalid --answer '{bad}': use key=value", as_json)
        mock_cmd.assert_not_called()
        mock_app.assert_not_called()

    @pytest.mark.parametrize(
        ("answers", "expected"),
        [
            (["-a", "web=1", "-a", "video=two"], {"web": "1", "video": "two"}),
            (["-a", "web=https://x?a=b", "-a", "video=two"], {"web": "https://x?a=b", "video": "two"}),
        ],
        ids=["plain", "first-equals-only"],
    )
    def test_answer_with_equals_reaches_params(
        self, runner: CliRunner, tmp_path: Path, answers: list[str], expected: dict[str, str]
    ) -> None:
        args = ["-t", "note", "--title", "T", *answers]
        with patched_create(tmp_path) as (mock_cmd, _):
            result = runner.invoke(create_note, args, catch_exceptions=False)

        assert result.exit_code == 0, result.output
        assert built_params(mock_cmd).extra_answers == expected

    @pytest.mark.parametrize("as_json", [True, False], ids=["json", "console"])
    @pytest.mark.parametrize(
        ("items", "bad"),
        [(["--backmatter", "web"], "web"), (["--backmatter", "web=https://x", "--backmatter", "video"], "video")],
        ids=["only-item", "second-item"],
    )
    def test_backmatter_without_equals_fails(
        self, runner: CliRunner, tmp_path: Path, items: list[str], bad: str, as_json: bool
    ) -> None:
        args = ["-t", "note", "--title", "T", *items, *(["--json"] if as_json else [])]
        with patched_create(tmp_path) as (mock_cmd, mock_app):
            result = runner.invoke(create_note, args, catch_exceptions=False)

        assert_cli_failure(result, f"invalid --backmatter '{bad}': use key=value", as_json)
        mock_cmd.assert_not_called()
        mock_app.assert_not_called()

    @pytest.mark.parametrize("prefix", [["-t", "note", "--title", "T"], []], ids=["scripted", "no-type-no-title"])
    @pytest.mark.parametrize(
        ("items", "expected"),
        [
            (["--backmatter", "web=https://x"], [("web", "https://x")]),
            (["--backmatter", "video=https://y"], [("video", "https://y")]),
            (["--backmatter", "web=https://x?a=b"], [("web", "https://x?a=b")]),
            (
                ["--backmatter", "video=v", "--backmatter", "web=https://x", "--backmatter", "src-2=s"],
                [("video", "v"), ("web", "https://x"), ("src-2", "s")],
            ),
        ],
        ids=["web", "video", "first-equals-only", "three-in-order"],
    )
    def test_backmatter_option_reaches_params(
        self,
        runner: CliRunner,
        tmp_path: Path,
        prefix: list[str],
        items: list[str],
        expected: list[tuple[str, str]],
    ) -> None:
        with patched_create(tmp_path) as (mock_cmd, mock_app):
            result = runner.invoke(create_note, [*prefix, *items], catch_exceptions=False)

        assert result.exit_code == 0, result.output
        params = built_params(mock_cmd)
        assert params.backmatter == dict(expected)
        assert list(params.backmatter.items()) == expected
        mock_app.assert_not_called()

    @pytest.mark.parametrize(
        ("items", "expected"),
        [
            (["--backmatter", "us=A", "--backmatter", "us=B"], {"us": ["A", "B"]}),
            (
                ["--backmatter", "us=B", "--backmatter", "web=W", "--backmatter", "us=A"],
                {"us": ["B", "A"], "web": "W"},
            ),
        ],
        ids=["two-values", "mixed-with-single"],
    )
    def test_repeated_backmatter_option_collects_values(
        self, runner: CliRunner, tmp_path: Path, items: list[str], expected: dict[str, str | list[str]]
    ) -> None:
        with patched_create(tmp_path) as (mock_cmd, mock_app):
            result = runner.invoke(create_note, ["-t", "note", "--title", "T", *items], catch_exceptions=False)

        assert result.exit_code == 0, result.output
        params = built_params(mock_cmd)
        assert params.backmatter == expected
        assert list(params.backmatter) == list(expected)
        mock_app.assert_not_called()

    def test_create_without_backmatter_option_passes_none(self, runner: CliRunner, tmp_path: Path) -> None:
        with patched_create(tmp_path) as (mock_cmd, _):
            result = runner.invoke(create_note, ["-t", "note", "--title", "T"], catch_exceptions=False)

        assert result.exit_code == 0, result.output
        assert built_params(mock_cmd).backmatter is None
