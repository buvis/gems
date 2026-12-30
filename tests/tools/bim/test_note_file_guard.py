from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from bim.cli import cli
from bim.commands.archive_note.archive_note import CommandArchiveNote
from bim.commands.delete_note.delete_note import CommandDeleteNote
from bim.commands.edit_note.edit_note import CommandEditNote
from bim.commands.format_note.format_note import CommandFormatNote
from bim.commands.import_note.import_note import CommandImportNote
from bim.commands.show_note.show_note import CommandShowNote
from bim.commands.sync_note.sync_note import CommandSyncNote
from bim.dependencies import get_formatter
from bim.params.archive_note import ArchiveNoteParams
from bim.params.delete_note import DeleteNoteParams
from bim.params.edit_note import EditNoteParams
from bim.params.format_note import FormatNoteParams
from bim.params.import_note import ImportNoteParams
from bim.params.show_note import ShowNoteParams
from bim.params.sync_note import SyncNoteParams
from bim.shared.import_helpers import interactive_import
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)

_NOTE = """---
id: {id}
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


def _deny_stat(monkeypatch: pytest.MonkeyPatch, denied: Path, error: OSError) -> None:
    """Make ``Path.stat`` raise ``error`` for ``denied`` only.

    ``Path.is_file`` is no fault point: from Python 3.14 it answers False instead of raising.
    """
    original = Path.stat

    def stat(path: Path, *args: Any, **kwargs: Any) -> os.stat_result:
        if path == denied:
            raise error
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", stat)


class TestNoteFileProblem:
    @pytest.mark.parametrize("name", ["note.md", "202401151030 Other.txt"])
    def test_returns_none_for_a_file(self, tmp_path: Path, name: str) -> None:
        from bim.shared.note_files import note_file_problem

        note = tmp_path / name
        note.write_text("", encoding="utf-8")

        assert note_file_problem(note) is None

    @pytest.mark.parametrize("name", ["note", "note.md.bak", "other.md"])
    def test_names_a_missing_path(self, tmp_path: Path, name: str) -> None:
        from bim.shared.note_files import note_file_problem

        (tmp_path / "note.md").write_text("# Note", encoding="utf-8")
        missing = tmp_path / name

        assert note_file_problem(missing) == f"{missing} doesn't exist"

    @pytest.mark.parametrize("name", ["folder", "looks-like-a-note.md"])
    def test_names_a_directory_as_missing(self, tmp_path: Path, name: str) -> None:
        from bim.shared.note_files import note_file_problem

        directory = tmp_path / name
        directory.mkdir()

        assert note_file_problem(directory) == f"{directory} doesn't exist"

    @pytest.mark.parametrize(
        ("name", "error", "text"),
        [
            ("a.md", PermissionError("denied"), "denied"),
            ("second.md", OSError("stale handle"), "stale handle"),
        ],
    )
    def test_reports_name_and_error_when_stat_raises(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, error: OSError, text: str
    ) -> None:
        from bim.shared.note_files import note_file_problem

        denied = tmp_path / name
        neighbour = tmp_path / f"a{name}"
        denied.write_text("# Denied", encoding="utf-8")
        neighbour.write_text("# Fine", encoding="utf-8")
        _deny_stat(monkeypatch, denied, error)

        assert note_file_problem(denied) == f"{name}: {text}"
        assert note_file_problem(neighbour) is None

    @pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="root can search every folder")
    def test_a_note_in_an_unsearchable_folder_is_not_called_missing(self, tmp_path: Path) -> None:
        from bim.shared.note_files import note_file_problem

        folder = tmp_path / "locked"
        folder.mkdir()
        note = folder / "a.md"
        note.write_text("# A", encoding="utf-8")
        folder.chmod(0o600)
        try:
            problem = note_file_problem(note)
        finally:
            folder.chmod(0o700)

        assert problem is not None
        assert problem.startswith("a.md: ")
        assert "Permission denied" in problem

    @pytest.mark.parametrize("name", ["loop.md", "dangling.md", "file.md/below.md", "nul\x00.md"])
    def test_a_path_that_leads_to_no_file_is_missing(self, tmp_path: Path, name: str) -> None:
        from bim.shared.note_files import note_file_problem

        (tmp_path / "loop.md").symlink_to(tmp_path / "loop.md")
        (tmp_path / "dangling.md").symlink_to(tmp_path / "gone.md")
        (tmp_path / "file.md").write_text("# F", encoding="utf-8")
        path = tmp_path / name

        assert note_file_problem(path) == f"{path} doesn't exist"


class _Vault:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.zk = root / "zettelkasten"
        self.a = self.zk / "a.md"
        self.b = self.zk / "b.md"
        self.zk.mkdir()
        self.a.write_text(_NOTE.format(id=202401151030, title="good"), encoding="utf-8")
        self.b.write_text(_NOTE.format(id=202401151045, title="last"), encoding="utf-8")

    def show(self, paths: list[Path]) -> CommandShowNote:
        return CommandShowNote(ShowNoteParams(paths=paths), repo=MarkdownZettelRepository(), formatter=get_formatter())

    def delete(self, paths: list[Path]) -> CommandDeleteNote:
        return CommandDeleteNote(DeleteNoteParams(paths=paths, force=True), repo=MarkdownZettelRepository())

    def format(self, paths: list[Path]) -> CommandFormatNote:
        return CommandFormatNote(
            FormatNoteParams(paths=paths), repo=MarkdownZettelRepository(), formatter=get_formatter()
        )

    def archive(self, paths: list[Path]) -> CommandArchiveNote:
        return CommandArchiveNote(
            ArchiveNoteParams(paths=paths),
            path_archive=self.root / "archive",
            path_zettelkasten=self.zk,
            repo=MarkdownZettelRepository(),
        )

    def edit(self, paths: list[Path]) -> CommandEditNote:
        params = EditNoteParams(paths=paths, changes={"web": "https://example.com"}, target="reference")
        return CommandEditNote(params, repo=MarkdownZettelRepository())

    def import_(self, paths: list[Path]) -> CommandImportNote:
        return CommandImportNote(
            ImportNoteParams(paths=paths),
            path_zettelkasten=self.zk,
            repo=MarkdownZettelRepository(),
            formatter=get_formatter(),
        )

    def sync(self, paths: list[Path]) -> CommandSyncNote:
        return CommandSyncNote(
            SyncNoteParams(paths=paths, target_system="jira"),
            jira_adapter_config={},
            repo=MarkdownZettelRepository(),
            formatter=get_formatter(),
        )


def _assert_second_note_processed(command: str, vault: _Vault, result: CommandResult) -> None:
    if command == "show":
        assert "Body of last." in result.output
        assert "Body of good." not in result.output
    elif command == "delete":
        assert not vault.b.exists()
        assert result.metadata == {"deleted_count": 1}
    elif command == "format":
        assert "title: Last" in vault.b.read_text(encoding="utf-8")
        assert result.metadata == {"formatted_count": 1}
    elif command == "archive":
        assert not vault.b.exists()
        assert [p.name for p in (vault.root / "archive").iterdir()] == ["b.md"]
    elif command == "edit":
        assert "- web:: https://example.com" in vault.b.read_text(encoding="utf-8")
        assert result.metadata == {"updated_count": 1}
    elif command == "import":
        assert (vault.zk / "202401151045.md").is_file()
        assert result.metadata == {"imported_count": 1}
    else:
        assert len(result.warnings) == 2
        assert "b.md" in result.warnings[1]
        assert "is not a project" in result.warnings[1]


@pytest.fixture
def jira() -> Iterator[MagicMock]:
    with patch("bim.commands.sync_note.sync_note.ZettelJiraAdapter") as adapter_cls:
        yield adapter_cls.return_value


class TestCommandsSkipUnsearchableNote:
    @pytest.mark.parametrize("command", ["show", "delete", "format", "archive", "edit", "import", "sync"])
    def test_batch_skips_a_note_whose_stat_raises(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, jira: MagicMock, command: str
    ) -> None:
        vault = _Vault(tmp_path)
        before = vault.a.read_bytes()
        _deny_stat(monkeypatch, vault.a, PermissionError("denied"))

        run = vault.import_ if command == "import" else getattr(vault, command)

        result = run([vault.a, vault.b]).execute()

        assert result.success is True
        assert result.warnings[0] == "a.md: denied"
        assert len([w for w in result.warnings if "a.md" in w]) == 1
        if command != "sync":
            assert result.warnings == ["a.md: denied"]
        assert vault.a.read_bytes() == before
        _assert_second_note_processed(command, vault, result)

    def test_interactive_import_fails_on_an_unsearchable_note(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        vault = _Vault(tmp_path)
        _deny_stat(monkeypatch, vault.a, PermissionError("denied"))

        with patch("bim.shared.import_helpers.console.failure") as failure:
            imported = interactive_import(vault.a, vault.zk, MagicMock())

        assert imported is False
        failure.assert_called_once_with("a.md: denied")

    def test_single_format_and_edit_tui_fail_with_the_same_text(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, runner
    ) -> None:
        vault = _Vault(tmp_path)
        before = vault.a.read_bytes()
        _deny_stat(monkeypatch, vault.a, PermissionError("denied"))

        formatted = vault.format([vault.a]).execute()
        with patch("bim.tui.edit_note.EditNoteApp.run") as run:
            edited = runner.invoke(cli, ["edit", str(vault.a)])

        assert formatted.success is False
        assert formatted.error == "a.md: denied"
        assert isinstance(edited.exception, SystemExit)
        assert edited.exit_code == 1
        output = " ".join(edited.output.split())
        assert output.count("a.md: denied") == 1
        assert "doesn't exist" not in output
        assert "Traceback" not in output
        run.assert_not_called()
        assert vault.a.read_bytes() == before
