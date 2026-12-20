"""The batch CLI commands print a skipped note's loader error literally, never as Rich markup."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest
from bim.cli import cli

from tests.tools.bim.unreadable_note_helpers import load_error

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from click.testing import CliRunner

WARNING_MARK = "⚠"
FAILURE_MARK = "✘"

_GOOD = """---
id: {id}
title: {title}
date: 2024-01-15T10:30:00+00:00
type: project
tags: []
publish: false
processed: false
---

# {title}

Body of {title}.
"""

# Front matter that does not parse; each loader message can carry bracket text Rich reads as markup.
_BRACKET_NOTES = [
    pytest.param("b.md", b"---\nid: [/x\ntitle: [word\n---\n\n# X\n\nBody.\n", ("[/x", "[word"), id="closing-tag"),
    pytest.param("d.md", b"---\ntitle: ok\nid: [/q, [zz\n---\n\n# Z\n", ("[/q", "[zz"), id="swallowed-span"),
    # Escaping markup alone still turns these emoji codes into emoji.
    pytest.param("e.md", b"---\nid: [:smile: :x:\n---\n\n# E\n", (":smile:", ":x:"), id="emoji-code"),
]

# Wide enough that Rich never wraps a line, so each output line can be compared whole.
_WIDE = {"COLUMNS": "500"}


class _Vault:
    def __init__(self, root: Path, bad_name: str, bad_bytes: bytes) -> None:
        self.root = root
        self.zk = root / "zettelkasten"
        self.archive = root / "archive"
        self.src = root / "src"
        for directory in (self.zk, self.archive, self.src):
            directory.mkdir()
        self.a = self.src / "a.md"
        self.c = self.src / "c.md"
        self.bad = self.src / bad_name
        self.a.write_text(_GOOD.format(id=202401151030, title="Alpha"), encoding="utf-8")
        self.c.write_text(_GOOD.format(id=202401151045, title="Gamma"), encoding="utf-8")
        self.bad.write_bytes(bad_bytes)

    def snapshot(self) -> dict[str, bytes]:
        return {str(p.relative_to(self.root)): p.read_bytes() for p in sorted(self.root.rglob("*.md"))}


@pytest.fixture
def jira(tmp_path: Path) -> Iterator[MagicMock]:
    """Point bim at the scratch vault and stand in for the Jira server."""
    settings = MagicMock(
        path_zettelkasten=str(tmp_path / "zettelkasten"),
        path_archive=str(tmp_path / "archive"),
        path_projects=str(tmp_path / "zettelkasten"),
        path_daily=str(tmp_path / "zettelkasten"),
        path_articles=str(tmp_path / "zettelkasten"),
        adapters={"jira": {}},
    )
    with (
        patch("bim.note_write_cli.get_settings", return_value=settings),
        patch("bim.note_read_cli.get_settings", return_value=settings),
        patch("bim.commands.sync_note.sync_note.ZettelJiraAdapter") as adapter_cls,
    ):
        yield adapter_cls.return_value


_ARGV: dict[str, Callable[[list[Path]], list[str]]] = {
    "edit": lambda paths: ["edit", *map(str, paths), "--title", "Changed"],
    "archive": lambda paths: ["archive", *map(str, paths)],
    "delete": lambda paths: ["delete", *map(str, paths), "--force"],
    "import": lambda paths: ["import", *map(str, paths), "--tags", "t"],
    "format": lambda paths: ["format", *map(str, paths)],
    "sync": lambda paths: ["sync", *map(str, paths), "-t", "jira", "--force"],
    "show": lambda paths: ["show", *map(str, paths)],
}

_COMMANDS = list(_ARGV)


def _squash(text: str) -> str:
    return "".join(text.split())


def _loader_warning(vault: _Vault, parser: str, tokens: tuple[str, ...]) -> str:
    message = load_error(vault.bad)
    if parser == "python":
        # Only the pure-Python loader quotes the source line; the Rust message has no snippet.
        assert all(token in message for token in tokens), message
    return f"{vault.bad.name}: {message}"


def _assert_reported_line_by_line(output: str, parser: str, mark: str, warning: str, tokens: tuple[str, ...]) -> None:
    """Assert the loader message keeps its own lines (snippet, caret) and, for Python, its raw tokens."""
    first, *rest = warning.splitlines()
    lines = output.splitlines()
    assert f" {mark} {first}" in lines, output
    for line in rest:
        assert line in lines, (line, output)
    if parser == "python":
        assert all(token in output for token in tokens), output


def _assert_good_notes_processed(command: str, vault: _Vault, output: str, jira: MagicMock) -> None:
    if command == "edit":
        assert "title: Changed" in vault.a.read_text(encoding="utf-8")
        assert "title: Changed" in vault.c.read_text(encoding="utf-8")
    elif command == "archive":
        assert sorted(p.name for p in vault.archive.iterdir()) == ["a.md", "c.md"]
    elif command == "delete":
        assert (vault.a.exists(), vault.c.exists()) == (False, False)
    elif command == "import":
        assert sorted(p.name for p in vault.zk.iterdir()) == ["202401151030.md", "202401151045.md"]
    elif command == "format":
        assert "Formatted2files" in _squash(output)
    elif command == "sync":
        assert jira.create_from_project.call_count == 2
    else:
        assert ("Body of Alpha." in output, "Body of Gamma." in output) == (True, True)


@pytest.mark.parametrize("command", _COMMANDS)
@pytest.mark.parametrize(("bad_name", "bad_bytes", "tokens"), _BRACKET_NOTES)
class TestSkippedNoteWarningIsLiteral:
    def test_batch_warns_with_bracketed_loader_text_and_processes_the_other_notes(
        self,
        runner: CliRunner,
        tmp_path: Path,
        parser: str,
        jira: MagicMock,
        command: str,
        bad_name: str,
        bad_bytes: bytes,
        tokens: tuple[str, ...],
    ) -> None:
        vault = _Vault(tmp_path, bad_name, bad_bytes)
        warning = _loader_warning(vault, parser, tokens)

        result = runner.invoke(cli, _ARGV[command]([vault.a, vault.bad, vault.c]), env=_WIDE)

        assert result.exception is None, repr(result.exception)
        assert result.exit_code == 0
        assert _squash(result.output).count(_squash(f"{WARNING_MARK} {warning}")) == 1
        _assert_reported_line_by_line(result.output, parser, WARNING_MARK, warning, tokens)
        assert "a.md:" not in result.output
        assert "c.md:" not in result.output
        assert vault.bad.read_bytes() == bad_bytes
        _assert_good_notes_processed(command, vault, result.output, jira)

    def test_lone_skipped_note_reports_bracketed_loader_text_without_traceback(
        self,
        runner: CliRunner,
        tmp_path: Path,
        parser: str,
        jira: MagicMock,
        command: str,
        bad_name: str,
        bad_bytes: bytes,
        tokens: tuple[str, ...],
    ) -> None:
        vault = _Vault(tmp_path, bad_name, bad_bytes)
        warning = _loader_warning(vault, parser, tokens)
        before = vault.snapshot()
        # sync still succeeds when every note is skipped; the others fail the lone note.
        mark, exit_code = (WARNING_MARK, 0) if command == "sync" else (FAILURE_MARK, 1)

        result = runner.invoke(cli, _ARGV[command]([vault.bad]), env=_WIDE)

        if command == "sync":
            assert result.exception is None
        else:
            assert isinstance(result.exception, SystemExit)
            assert result.exception.code == 1
        assert result.exit_code == exit_code
        assert _squash(result.output).count(_squash(f"{mark} {warning}")) == 1
        _assert_reported_line_by_line(result.output, parser, mark, warning, tokens)
        assert vault.snapshot() == before
        assert jira.method_calls == []


class TestShowPrintsTitleLiterally:
    @pytest.mark.parametrize("title", ["[bold]Loud[/bold] and [/x", "[red]Quiet[/] [link=y]z"])
    def test_show_prints_a_title_holding_markup_as_written(
        self, runner: CliRunner, tmp_path: Path, parser: str, title: str
    ) -> None:
        note = tmp_path / "a.md"
        note.write_text(
            f'---\nid: 202401151030\ntitle: "{title}"\ntype: note\n---\n\n# {title}\n\nBody.\n', encoding="utf-8"
        )

        result = runner.invoke(cli, ["show", str(note)])

        assert result.exception is None, repr(result.exception)
        assert result.exit_code == 0
        assert f"# {title}" in result.output


# Commands whose success text names the note. delete ("Deleted N zettel(s)"), format ("Formatted N files"
# or the note content) and show (the note content) never name it, so they are left out.
_NAMING_COMMANDS = ["edit", "archive", "import", "sync"]


class TestSuccessTextNamingANoteIsLiteral:
    @pytest.mark.parametrize("command", _NAMING_COMMANDS)
    def test_success_text_keeps_a_bracketed_note_name_with_no_skipped_note(
        self, runner: CliRunner, tmp_path: Path, jira: MagicMock, command: str
    ) -> None:
        for directory in ("zettelkasten", "archive", "src"):
            (tmp_path / directory).mkdir()
        note = tmp_path / "src" / "[draft] a.md"
        note.write_text(_GOOD.format(id=202401151030, title="Alpha"), encoding="utf-8")

        result = runner.invoke(cli, _ARGV[command]([note]), env=_WIDE)

        assert result.exception is None, repr(result.exception)
        assert result.exit_code == 0
        assert WARNING_MARK not in result.output
        assert "[draft] a.md" in result.output, result.output


class TestFormatPrintsNoteContentAsWritten:
    def test_single_note_format_prints_markup_in_the_body_unescaped(self, runner: CliRunner, tmp_path: Path) -> None:
        note = tmp_path / "a.md"
        note.write_text(_GOOD.format(id=202401151030, title="Alpha") + "\n[bold]x[/bold]\n", encoding="utf-8")

        result = runner.invoke(cli, ["format", str(note)], env=_WIDE)

        assert result.exception is None, repr(result.exception)
        assert result.exit_code == 0
        assert "[bold]x[/bold]" in result.output, result.output
        assert "\\" not in result.output, result.output
