from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any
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

_BAD_BYTES = b"---\nid: 1\n---\n\xff\xfe bad\n"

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


_HAS_RUST = (
    "buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository._HAS_RUST"
)

_READ_ERRORS = [
    pytest.param(OSError("denied"), id="oserror"),
    pytest.param(UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte"), id="unicode"),
]


@pytest.fixture(params=["rust", "python"])
def parser(request: pytest.FixtureRequest) -> Iterator[str]:
    if request.param == "python":
        with patch(_HAS_RUST, False):
            yield "python"
    else:
        yield "rust"


def _fail_on_b(exc: Exception) -> Any:
    original = MarkdownZettelRepository.find_by_location

    def find_by_location(self: MarkdownZettelRepository, location: Any, *args: Any, **kwargs: Any) -> Any:
        if Path(str(location)).name == "b.md":
            raise exc
        return original(self, location, *args, **kwargs)

    return find_by_location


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
