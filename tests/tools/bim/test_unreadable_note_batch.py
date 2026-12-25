from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from bim.commands.archive_note.archive_note import CommandArchiveNote
from bim.commands.delete_note.delete_note import CommandDeleteNote
from bim.commands.edit_note.edit_note import CommandEditNote
from bim.commands.show_note.show_note import CommandShowNote
from bim.dependencies import get_formatter
from bim.params.archive_note import ArchiveNoteParams
from bim.params.delete_note import DeleteNoteParams
from bim.params.edit_note import EditNoteParams
from bim.params.show_note import ShowNoteParams
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)

from tests.tools.bim.unreadable_note_helpers import (
    BAD_BYTES as _BAD_BYTES,
    FOREIGN_LOAD_ERRORS as _FOREIGN_LOAD_ERRORS,
    MALFORMED_BYTES as _MALFORMED_BYTES,
    MALFORMED_OTHER_BYTES as _MALFORMED_OTHER_BYTES,
    READ_ERRORS as _READ_ERRORS,
    fail_on_b as _fail_on_b,
    load_error as _load_error,
)

_NOTE = """---
id: 202401151030
title: {title}
date: 2024-01-15T10:30:00+00:00
type: note
tags: []
publish: false
processed: false
---

# {title}

Body of {title}.
"""


class _Batch:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.a = root / "zettelkasten" / "a.md"
        self.b = root / "zettelkasten" / "b.md"
        self.c = root / "zettelkasten" / "c.md"

    def edit(self, paths: list[Path]) -> CommandEditNote:
        params = EditNoteParams(paths=paths, changes={"web": "https://example.com"}, target="reference")
        return CommandEditNote(params, repo=MarkdownZettelRepository())

    def archive(self, paths: list[Path]) -> CommandArchiveNote:
        return CommandArchiveNote(
            ArchiveNoteParams(paths=paths),
            path_archive=self.root / "archive",
            path_zettelkasten=self.root / "zettelkasten",
            repo=MarkdownZettelRepository(),
        )

    def delete(self, paths: list[Path]) -> CommandDeleteNote:
        return CommandDeleteNote(DeleteNoteParams(paths=paths, force=True), repo=MarkdownZettelRepository())

    def show(self, paths: list[Path]) -> CommandShowNote:
        return CommandShowNote(ShowNoteParams(paths=paths), repo=MarkdownZettelRepository(), formatter=get_formatter())

    def run(self, command: str, paths: list[Path]) -> CommandResult:
        builders = {"edit": self.edit, "archive": self.archive, "delete": self.delete, "show": self.show}
        return builders[command](paths).execute()


@pytest.fixture
def batch(tmp_path: Path) -> _Batch:
    b = _Batch(tmp_path)
    b.a.parent.mkdir()
    b.a.write_text(_NOTE.format(title="Good"), encoding="utf-8")
    b.c.write_text(_NOTE.format(title="Last"), encoding="utf-8")
    b.b.write_bytes(_BAD_BYTES)
    return b


def _assert_skipped_b(result: CommandResult, batch: _Batch) -> None:
    assert result.success is True
    assert batch.b.read_bytes() == _BAD_BYTES
    assert len(result.warnings) == 1
    assert result.warnings[0].startswith("b.md: ")


@pytest.mark.usefixtures("parser")
class TestUnreadableNoteInBatch:
    @pytest.mark.parametrize("line_break", ["\n", "\r\n"])
    @pytest.mark.parametrize("back", ["- source: {x", "- source: x\n---\n- source: y"])
    def test_edit_preserves_broken_back_matter_and_updates_other_notes(
        self, batch: _Batch, line_break: str, back: str
    ) -> None:
        text = _NOTE.format(title="Broken") + f"\n---\n{back}\n"
        original = text.replace("\n", line_break).encode()
        batch.b.write_bytes(original)

        result = batch.run("edit", [batch.a, batch.b, batch.c])

        assert result.success
        assert batch.b.read_bytes() == original
        assert len(result.warnings) == 1
        assert result.warnings[0].startswith("b.md: Failed to parse reference: ")
        _assert_rest_handled("edit", batch, result)

    def test_edit_keeps_indented_sources_without_a_document_marker(self, batch: _Batch) -> None:
        text = _NOTE.format(title="Sources") + "\n---\n  - source: x\n  - source: y\n"
        batch.b.write_text(text, encoding="utf-8")

        assert batch.run("edit", [batch.b]).success
        assert "- source:: x\n- source:: y\n" in batch.b.read_text(encoding="utf-8")

    @pytest.mark.parametrize("indent", ["", "  "])
    def test_edit_keeps_repeated_sources_in_one_marked_document(self, batch: _Batch, indent: str) -> None:
        text = _NOTE.format(title="Sources") + (
            f"\n---\n---\n\n{indent}# links\n\n{indent}- source: x\n\n# more\n\n{indent}- source: y\n...\n"
        )
        batch.b.write_text(text, encoding="utf-8")

        result = batch.run("edit", [batch.b])

        assert result.success
        updated = batch.b.read_text(encoding="utf-8")
        assert "- source:: x\n- source:: y\n" in updated
        assert "- web:: https://example.com" in updated

    @pytest.mark.parametrize("footer", ["", "\n---\n# links\n- source: original\n"])
    @pytest.mark.parametrize(
        "middle",
        [
            "---\nkeep: this\n---\nBody",
            "---\n\n- [ ] task",
            "---\n\n- [ ] Read https://example.com",
            "---\n\n- https://example.com",
            "---\n\nMore prose",
        ],
    )
    def test_edit_keeps_body_rules_before_a_later_section(self, batch: _Batch, footer: str, middle: str) -> None:
        body = middle + "\n\n# Details\n\nKeep this section"
        batch.b.write_text(_NOTE.format(title="Sections") + "\n" + body + "\n" + footer, encoding="utf-8")

        result = batch.run("edit", [batch.b])

        assert result.success
        updated = batch.b.read_text(encoding="utf-8")
        assert body in updated
        assert "- web:: https://example.com" in updated
        if footer:
            assert "- source:: original" in updated

    @pytest.mark.parametrize("tail", ["#tag\n#another", "# Details", "- 10:30 standup", "- https://example.com/a"])
    def test_edit_refuses_to_erase_text_after_a_final_rule(self, batch: _Batch, tail: str) -> None:
        original = (_NOTE.format(title="Body") + "\n---\n" + tail + "\n").encode()
        batch.b.write_bytes(original)

        result = batch.run("edit", [batch.b])

        assert not result.success
        assert batch.b.read_bytes() == original
        assert len(result.warnings) == 1
        assert result.warnings[0].startswith("b.md: Failed to parse reference: ")

    @pytest.mark.parametrize("middle", ["---", "---\n\nMore prose"])
    @pytest.mark.parametrize("ending", ["\n", "\n\n", ""])
    def test_repeated_edits_keep_an_empty_section_after_a_rule(self, batch: _Batch, middle: str, ending: str) -> None:
        body = middle + "\n\n# Details"
        batch.b.write_text(_NOTE.format(title="Sections") + "\n" + body + ending, encoding="utf-8")

        for _ in range(2):
            assert batch.run("edit", [batch.b]).success
            updated = batch.b.read_text(encoding="utf-8")
            assert body in updated
            assert updated.count("- web:: https://example.com") == 1

    @pytest.mark.parametrize(
        "text",
        [
            "# Body\n\nText\n---\n- source: x\n---\n\n# more\n\n- source: y\n",
            "# Body\n\nText\n---\n- source : x\n\n# more\n\n---\n- source: y\n",
            "# Body\n\nText\n---\n# links\n\n  - source: {x\n\n# more\n\n- source: y\n",
            "#hashtag\nIntro\n---\nkeep: this\n---\nBody\n\n# Details\n\nText\n",
        ],
    )
    def test_edit_refuses_ambiguous_rules_without_dropping_text(self, batch: _Batch, text: str) -> None:
        original = ("---\ntitle: X\n---\n" + text).encode()
        batch.b.write_bytes(original)

        result = batch.run("edit", [batch.b])
        assert not result.success
        assert len(result.warnings) == 1
        assert result.warnings[0].startswith("b.md: Failed to parse reference: ")
        assert batch.b.read_bytes() == original

    def test_edit_skips_unreadable_note_and_updates_the_rest(self, batch: _Batch) -> None:
        result = batch.run("edit", [batch.a, batch.b, batch.c])

        _assert_skipped_b(result, batch)
        assert "- web:: https://example.com" in batch.a.read_text(encoding="utf-8")
        assert "- web:: https://example.com" in batch.c.read_text(encoding="utf-8")

    def test_archive_skips_unreadable_note_and_archives_the_rest(self, batch: _Batch) -> None:
        result = batch.run("archive", [batch.a, batch.b, batch.c])

        _assert_skipped_b(result, batch)
        assert (batch.root / "archive" / "a.md").exists()
        assert (batch.root / "archive" / "c.md").exists()
        assert batch.b.exists()

    def test_delete_skips_unreadable_note_and_deletes_the_rest(self, batch: _Batch) -> None:
        result = batch.run("delete", [batch.a, batch.b, batch.c])

        _assert_skipped_b(result, batch)
        assert not batch.a.exists()
        assert not batch.c.exists()
        assert batch.b.exists()

    def test_show_skips_unreadable_note_and_shows_the_rest(self, batch: _Batch) -> None:
        result = batch.run("show", [batch.a, batch.b, batch.c])

        _assert_skipped_b(result, batch)
        assert "Good" in result.output
        assert "Last" in result.output

    @pytest.mark.parametrize("command", ["edit", "archive", "delete", "show"])
    def test_only_unreadable_note_fails_without_touching_it(self, batch: _Batch, command: str) -> None:
        result = batch.run(command, [batch.b])

        assert result.success is False
        assert result.error is not None
        assert result.error.startswith("b.md: ")
        assert batch.b.read_bytes() == _BAD_BYTES


@pytest.mark.usefixtures("parser")
class TestUnreadableNoteWhenReadRaises:
    @pytest.mark.parametrize("command", ["edit", "archive", "delete", "show"])
    @pytest.mark.parametrize("exc", _READ_ERRORS)
    def test_command_skips_note_whose_read_raises(self, batch: _Batch, command: str, exc: Exception) -> None:
        batch.b.write_text(_NOTE.format(title="Fine"), encoding="utf-8")
        before = batch.b.read_bytes()

        with patch.object(MarkdownZettelRepository, "find_by_location", _fail_on_b(exc)):
            result = batch.run(command, [batch.a, batch.b, batch.c])

        assert result.success is True
        assert len(result.warnings) == 1
        assert result.warnings[0] == f"b.md: {exc}"
        assert batch.b.read_bytes() == before

    @pytest.mark.parametrize("command", ["edit", "archive", "delete", "show"])
    @pytest.mark.parametrize("exc", _READ_ERRORS)
    def test_only_note_whose_read_raises_fails_without_touching_it(
        self, batch: _Batch, command: str, exc: Exception
    ) -> None:
        batch.b.write_text(_NOTE.format(title="Fine"), encoding="utf-8")
        before = batch.b.read_bytes()

        with patch.object(MarkdownZettelRepository, "find_by_location", _fail_on_b(exc)):
            result = batch.run(command, [batch.b])

        assert result.success is False
        assert result.error == f"b.md: {exc}"
        assert batch.b.read_bytes() == before


_COMMANDS = ["edit", "archive", "delete", "show"]


@pytest.mark.usefixtures("parser")
class TestLoadErrorOutsideSkipContractEscapes:
    @pytest.mark.parametrize("command", ["edit", "archive", "delete", "show"])
    @pytest.mark.parametrize("exc", _FOREIGN_LOAD_ERRORS)
    def test_command_lets_a_load_error_that_is_not_oserror_or_valueerror_escape(
        self, batch: _Batch, command: str, exc: BaseException
    ) -> None:
        batch.b.write_text(_NOTE.format(title="Fine"), encoding="utf-8")
        before_b, before_c = batch.b.read_bytes(), batch.c.read_bytes()

        with (
            patch.object(MarkdownZettelRepository, "find_by_location", _fail_on_b(exc)),
            pytest.raises(type(exc)) as raised,
        ):
            batch.run(command, [batch.a, batch.b, batch.c])

        assert raised.value is exc
        assert batch.b.read_bytes() == before_b
        assert batch.c.read_bytes() == before_c
        assert not (batch.root / "archive" / "b.md").exists()


@pytest.fixture
def malformed(batch: _Batch) -> _Batch:
    """``b.md`` and ``d.md`` hold front matter that does not parse; ``c.md`` only has ``id: [1`` in its body."""
    batch.b.write_bytes(_MALFORMED_BYTES)
    (batch.root / "zettelkasten" / "d.md").write_bytes(_MALFORMED_OTHER_BYTES)
    batch.c.write_text(_NOTE.format(title="Last") + "\nid: [1\n", encoding="utf-8")
    return batch


def _assert_rest_handled(command: str, batch: _Batch, result: CommandResult) -> None:
    if command == "edit":
        assert result.metadata == {"updated_count": 2}
        assert "- web:: https://example.com" in batch.a.read_text(encoding="utf-8")
        assert "- web:: https://example.com" in batch.c.read_text(encoding="utf-8")
    elif command == "archive":
        assert sorted(p.name for p in (batch.root / "archive").iterdir()) == ["a.md", "c.md"]
    elif command == "delete":
        assert not batch.a.exists()
        assert not batch.c.exists()
    else:
        assert "Good" in result.output
        assert "Last" in result.output


@pytest.mark.usefixtures("parser")
class TestMalformedFrontMatterInBatch:
    @pytest.mark.parametrize("command", _COMMANDS)
    def test_command_skips_malformed_note_and_handles_the_rest(self, malformed: _Batch, command: str) -> None:
        message = _load_error(malformed.b)

        result = malformed.run(command, [malformed.a, malformed.b, malformed.c])

        assert result.success is True
        assert result.warnings == [f"b.md: {message}"]
        assert malformed.b.read_bytes() == _MALFORMED_BYTES
        _assert_rest_handled(command, malformed, result)

    @pytest.mark.parametrize("command", _COMMANDS)
    def test_command_warns_once_per_malformed_note_with_its_own_message(self, malformed: _Batch, command: str) -> None:
        d = malformed.root / "zettelkasten" / "d.md"
        b_message, d_message = _load_error(malformed.b), _load_error(d)
        assert b_message != d_message

        result = malformed.run(command, [malformed.b, malformed.a, d])

        assert result.success is True
        assert result.warnings == [f"b.md: {b_message}", f"d.md: {d_message}"]
        assert malformed.b.read_bytes() == _MALFORMED_BYTES
        assert d.read_bytes() == _MALFORMED_OTHER_BYTES

    @pytest.mark.parametrize("command", _COMMANDS)
    def test_only_malformed_note_fails_without_touching_it(self, malformed: _Batch, command: str) -> None:
        message = _load_error(malformed.b)

        result = malformed.run(command, [malformed.b])

        assert result.success is False
        assert result.error == f"b.md: {message}"
        assert result.warnings == [f"b.md: {message}"]
        assert malformed.b.read_bytes() == _MALFORMED_BYTES
        assert not (malformed.root / "archive" / "b.md").exists()
