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
