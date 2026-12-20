from __future__ import annotations

from pathlib import Path

import pytest
from bim.commands.import_note.import_note import CommandImportNote
from bim.dependencies import get_formatter
from bim.params.import_note import ImportNoteParams
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)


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


def _import(paths: list[Path], vault: Path):
    return CommandImportNote(
        params=ImportNoteParams(paths=paths, force=True, remove_original=True),
        path_zettelkasten=vault,
        repo=MarkdownZettelRepository(),
        formatter=get_formatter(),
    ).execute()


def _alias(blocked: Path, vault: Path, tmp_path: Path, alias_kind: str) -> Path:
    if alias_kind == "case":
        alternate = tmp_path / "chosenvault"
        if not alternate.exists():
            pytest.skip("filesystem distinguishes case-variant directory names")
        assert alternate.samefile(vault)
        alias = alternate / blocked.name
    else:
        alias = tmp_path / "aliases" / blocked.name
        alias.parent.mkdir()
        alias.hardlink_to(blocked)
    assert alias.samefile(blocked)
    return alias


def _readable_siblings(tmp_path: Path, blocked: Path, vault: Path, minimal_zettel: str):
    siblings = [
        _write_note(tmp_path / "inbox" / blocked.name, minimal_zettel, "Accepted first", "2024-07-16T10:30:00+00:00"),
        _write_note(
            tmp_path / "inbox" / f"{blocked.stem}-extra.md",
            minimal_zettel,
            "Accepted second",
            "2024-07-17T10:30:00+00:00",
        ),
    ]
    destinations = [_destination(source, vault) for source in siblings]
    for destination in destinations:
        destination.write_text(minimal_zettel.replace("Original Title", "Existing readable"), encoding="utf-8")
    return siblings, destinations


class TestForcedImportIdentity:
    @pytest.mark.parametrize("alias_kind", ["case", "hardlink"])
    @pytest.mark.parametrize("writer_first", [False, True])
    @pytest.mark.parametrize(
        "malformed", [b"---\ntitle: [broken\n---\nkeep me\n", b"---\nsummary: [unfinished\n---\nretain me\n"]
    )
    def test_preserves_unreadable_alias_and_writer_but_replaces_readable_near_miss_siblings(
        self,
        tmp_path: Path,
        minimal_zettel: str,
        parser: str,
        alias_kind: str,
        writer_first: bool,
        malformed: bytes,
    ) -> None:
        vault = tmp_path / "ChosenVault"
        vault.mkdir()
        writer = _write_note(tmp_path / "inbox" / "writer.md", minimal_zettel, "Refused", "2024-07-15T10:30:00+00:00")
        blocked = _destination(writer, vault)
        blocked.write_bytes(malformed)
        alias = _alias(blocked, vault, tmp_path, alias_kind)
        siblings, destinations = _readable_siblings(tmp_path, blocked, vault, minimal_zettel)
        before = writer.read_bytes()
        paths = [writer, alias, *siblings] if writer_first else [alias, writer, *siblings]

        result = _import(paths, vault)

        assert blocked.read_bytes() == malformed
        assert alias.read_bytes() == malformed
        assert alias.samefile(blocked)
        assert writer.read_bytes() == before
        assert result.success is True
        assert result.metadata == {"imported_count": 2}
        assert any(alias.name in warning for warning in result.warnings)
        assert any(writer.name in warning for warning in result.warnings)
        for source, destination, title in zip(
            siblings, destinations, ["Accepted first", "Accepted second"], strict=True
        ):
            assert not source.exists()
            content = destination.read_text(encoding="utf-8")
            assert title in content
            assert "Existing readable" not in content
        assert sorted(vault.iterdir()) == sorted([blocked, *destinations])

    @pytest.mark.parametrize("operation", ["stat", "resolve"])
    @pytest.mark.parametrize("writer_first", [False, True])
    def test_preserves_files_and_continues_sibling_when_destination_identity_cannot_be_checked(
        self,
        tmp_path: Path,
        minimal_zettel: str,
        parser: str,
        monkeypatch: pytest.MonkeyPatch,
        operation: str,
        writer_first: bool,
    ) -> None:
        vault = tmp_path / "chosen-vault"
        vault.mkdir()
        writer = _write_note(tmp_path / "writer.md", minimal_zettel, "Retain writer", "2024-08-15T10:30:00+00:00")
        blocked = _destination(writer, vault)
        malformed = b"---\ntitle: [broken\n---\nretain destination\n"
        blocked.write_bytes(malformed)
        sibling = _write_note(
            tmp_path / "inbox" / blocked.name, minimal_zettel, "Accepted sibling", "2024-08-16T10:30:00+00:00"
        )
        accepted = _destination(sibling, vault)
        before = writer.read_bytes()
        original = getattr(Path, operation)

        def fail_identity(path: Path, *args, **kwargs):
            if path == blocked:
                raise PermissionError("destination identity unavailable")
            return original(path, *args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(Path, operation, fail_identity)
            result = _import([writer, sibling] if writer_first else [sibling, writer], vault)

        assert writer.read_bytes() == before
        assert blocked.read_bytes() == malformed
        assert not sibling.exists()
        assert "Accepted sibling" in accepted.read_text(encoding="utf-8")
        assert result.success is True
        assert result.metadata == {"imported_count": 1}
        assert any(writer.name in warning or blocked.name in warning for warning in result.warnings)
        assert sorted(vault.iterdir()) == sorted([blocked, accepted])
