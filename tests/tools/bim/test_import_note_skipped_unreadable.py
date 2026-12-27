from __future__ import annotations

from pathlib import Path

import pytest
from bim.commands.import_note.import_note import CommandImportNote
from bim.dependencies import get_formatter
from bim.params.import_note import ImportNoteParams
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)

UNREADABLE = b"caf\xe9"


def _write_note(path: Path, text: str, title: str, date: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        text.replace("Original Title", title).replace("type: note", f"type: note\ndate: {date}"),
        encoding="utf-8",
    )
    return path


def _destination(source: Path, vault: Path) -> Path:
    note = MarkdownZettelRepository().find_by_location(str(source))
    return vault / f"{note.id}.md"


def _import(paths: list[Path], vault: Path, *, force: bool):
    return CommandImportNote(
        params=ImportNoteParams(paths=paths, force=force, remove_original=True),
        path_zettelkasten=vault,
        repo=MarkdownZettelRepository(),
        formatter=get_formatter(),
    ).execute()


def _refusal(destination: Path, writer: Path) -> str:
    return f"{destination.name} was skipped as unreadable and is left unchanged; not overwritten by {writer.name}"


class TestForceKeepsSkippedUnreadableInput:
    @pytest.mark.parametrize(
        ("writer_name", "date"),
        [("writer.md", "2024-01-15T10:30:00+00:00"), ("second-draft.md", "2023-11-02T08:15:00+00:00")],
    )
    def test_force_does_not_overwrite_an_input_skipped_as_unreadable(
        self, tmp_path: Path, minimal_zettel: str, parser: str, writer_name: str, date: str
    ) -> None:
        vault = tmp_path / "vault"
        vault.mkdir()
        writer = _write_note(tmp_path / "inbox" / writer_name, minimal_zettel, "Blocked title", date)
        blocked = _destination(writer, vault)
        blocked.write_bytes(UNREADABLE)
        writer_bytes = writer.read_bytes()

        result = _import([blocked, writer], vault, force=True)

        assert blocked.read_bytes() == UNREADABLE
        assert _refusal(blocked, writer) in result.warnings
        assert writer.read_bytes() == writer_bytes
        assert result.metadata.get("imported_count", 0) == 0
        assert list(vault.iterdir()) == [blocked]

    @pytest.mark.parametrize("title", ["Replacement title", "Another replacement"])
    def test_force_still_overwrites_a_readable_existing_destination(
        self, tmp_path: Path, minimal_zettel: str, parser: str, title: str
    ) -> None:
        vault = tmp_path / "vault"
        vault.mkdir()
        date = "2024-01-15T10:30:00+00:00"
        writer = _write_note(tmp_path / "inbox" / "writer.md", minimal_zettel, title, date)
        existing = _write_note(_destination(writer, vault), minimal_zettel, "Existing title", date)

        # The destination is not listed as an input: a listed one is protected as already imported.
        result = _import([writer], vault, force=True)

        content = existing.read_text(encoding="utf-8")
        assert title in content
        assert "Existing title" not in content
        assert not writer.exists()
        assert result.success is True
        assert result.metadata["imported_count"] == 1
        assert result.warnings == []

    @pytest.mark.parametrize("writer_first", [False, True])
    def test_without_force_reports_skipped_unreadable_input_and_imports_the_rest(
        self, tmp_path: Path, minimal_zettel: str, parser: str, writer_first: bool
    ) -> None:
        vault = tmp_path / "vault"
        vault.mkdir()
        writer = _write_note(
            tmp_path / "inbox" / "writer.md", minimal_zettel, "Blocked title", "2024-01-15T10:30:00+00:00"
        )
        blocked = _destination(writer, vault)
        blocked.write_bytes(UNREADABLE)
        # Same basename as the unreadable input, but a different file with its own destination.
        other = _write_note(
            tmp_path / "inbox" / blocked.name, minimal_zettel, "Accepted title", "2024-01-16T10:30:00+00:00"
        )
        accepted = _destination(other, vault)
        writer_bytes = writer.read_bytes()
        paths = [writer, blocked, other] if writer_first else [blocked, writer, other]

        result = _import(paths, vault, force=False)

        assert blocked.read_bytes() == UNREADABLE
        assert _refusal(blocked, writer) in result.warnings
        assert writer.read_bytes() == writer_bytes
        assert not other.exists()
        assert "Accepted title" in accepted.read_text(encoding="utf-8")
        assert result.success is True
        assert result.metadata["imported_count"] == 1
        assert sorted(vault.iterdir()) == sorted([blocked, accepted])
