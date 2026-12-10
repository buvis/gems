from __future__ import annotations

from pathlib import Path

import pytest
from bim.params.create_note import CreateNoteParams
from buvis.pybase.zettel.domain.templates import Question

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
            ({"video": "  https://y  "}, {"- video:: https://y"}),
            ({"web": "https://x\n"}, {"- web:: https://x"}),
            ({"web": "https://x", "src-2": "file:///a b"}, {"- web:: https://x", "- src-2:: file:///a b"}),
            ({"0-a": "v", "a1": "w"}, {"- 0-a:: v", "- a1:: w"}),
        ],
        ids=["strips-value", "strips-trailing-newline", "two-entries", "digit-keys"],
    )
    def test_create_writes_each_backmatter_entry_stripped(
        self, scratch_vault: ScratchVault, backmatter: dict[str, str], expected: set[str]
    ) -> None:
        params = CreateNoteParams(zettel_type="note", title="T", backmatter=backmatter)

        result = create_command(scratch_vault, params).execute()

        assert result.success is True, result.error
        lines = backmatter_lines(Path(result.metadata["path"]).read_text())
        assert len(lines) == len(expected)
        assert set(lines) == expected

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


class TestBackmatterValidation:
    @pytest.mark.parametrize("key", ["Web Link", "Web", "web ", "-web", "", "web/x"])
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

    def test_one_bad_key_among_good_ones_fails(self, scratch_vault: ScratchVault) -> None:
        params = CreateNoteParams(zettel_type="note", title="T", backmatter={"web": "https://x", "my_key": "y"})

        result = create_command(scratch_vault, params).execute()

        assert result.success is False
        assert result.error == KEY_ERROR.format(key="my_key")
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

    def test_invalid_backmatter_fails_in_dry_run(self, scratch_vault: ScratchVault) -> None:
        params = CreateNoteParams(zettel_type="note", title="T", backmatter={"web": " "}, dry_run=True)

        result = create_command(scratch_vault, params).execute()

        assert result.success is False
        assert result.error == VALUE_ERROR.format(key="web")


class TestUndeclaredAnswers:
    def test_undeclared_answer_fails_and_writes_nothing(self, scratch_vault: ScratchVault) -> None:
        params = CreateNoteParams(zettel_type="note", title="T", extra_answers={"web": "https://x"})

        result = create_command(scratch_vault, params, NoteTemplate()).execute()

        assert result.success is False
        assert result.error == "template 'note' has no question 'web'; use --backmatter web=... for a backmatter link"
        assert list(scratch_vault[0].rglob("*.md")) == []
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
