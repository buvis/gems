from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from bim.commands.import_note.import_note import CommandImportNote
from bim.dependencies import get_formatter
from bim.params.import_note import ImportNoteParams
from bim.shared.import_helpers import interactive_import
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)
from pytest_mock import MockerFixture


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


class TestForcedImportPreservation:
    @pytest.mark.parametrize("writer_first", [False, True])
    @pytest.mark.parametrize(
        "malformed", [b"---\ntitle: [broken\n---\nkeep me\n", b"---\nsummary: [unfinished\n---\nretain me\n"]
    )
    def test_preserves_unreadable_input_and_refused_writer_in_either_order(
        self, tmp_path: Path, minimal_zettel: str, parser: str, writer_first: bool, malformed: bytes
    ) -> None:
        vault = tmp_path / "vault"
        vault.mkdir()
        writer = _write_note(
            tmp_path / "inbox" / "writer.md", minimal_zettel, "Blocked title", "2024-01-15T10:30:00+00:00"
        )
        blocked = _destination(writer, vault)
        blocked.write_bytes(malformed)
        # A readable input with the same basename must remain eligible to import.
        good = _write_note(
            tmp_path / "inbox" / blocked.name, minimal_zettel, "Accepted title", "2024-01-16T10:30:00+00:00"
        )
        accepted = _destination(good, vault)
        writer_bytes = writer.read_bytes()
        paths = [writer, blocked, good] if writer_first else [blocked, writer, good]

        result = _import(paths, vault)

        assert blocked.read_bytes() == malformed
        assert writer.read_bytes() == writer_bytes
        assert not good.exists()
        assert "Accepted title" in accepted.read_text(encoding="utf-8")
        assert result.success is True
        assert result.metadata == {"imported_count": 1}
        assert (
            f"{blocked.name} was skipped as unreadable and is left unchanged; not overwritten by {writer.name}"
            in result.warnings
        )
        assert any(warning.startswith(f"{blocked.name}: ") for warning in result.warnings)
        assert sorted(vault.iterdir()) == sorted([blocked, accepted])

    def test_force_overwrites_readable_destinations_and_imports_whole_batch(
        self, tmp_path: Path, minimal_zettel: str, parser: str
    ) -> None:
        vault = tmp_path / "chosen-vault"
        vault.mkdir()
        sources = [
            _write_note(tmp_path / "inbox" / "first.md", minimal_zettel, "First incoming", "2024-02-15T10:30:00+00:00"),
            _write_note(
                tmp_path / "inbox" / "first-extra.md", minimal_zettel, "Second incoming", "2024-02-16T10:30:00+00:00"
            ),
        ]
        destinations = [_destination(source, vault) for source in sources]
        for destination in destinations:
            destination.write_text(minimal_zettel.replace("Original Title", "Existing title"), encoding="utf-8")

        result = _import(sources, vault)

        assert result.success is True
        assert result.metadata == {"imported_count": 2}
        for source, destination, title in zip(
            sources, destinations, ["First incoming", "Second incoming"], strict=True
        ):
            assert not source.exists()
            content = destination.read_text(encoding="utf-8")
            assert title in content
            assert "Existing title" not in content
        assert sorted(vault.iterdir()) == sorted(destinations)

    @pytest.mark.parametrize("blocked_first", [False, True])
    def test_preserves_self_symlink_destination_and_continues_after_resolve_runtime_error(
        self,
        tmp_path: Path,
        minimal_zettel: str,
        parser: str,
        monkeypatch: pytest.MonkeyPatch,
        blocked_first: bool,
    ) -> None:
        vault = tmp_path / "vault"
        vault.mkdir()
        writer = _write_note(tmp_path / "inbox" / "writer.md", minimal_zettel, "Blocked", "2024-03-15T10:30:00+00:00")
        blocked = _destination(writer, vault)
        blocked.symlink_to(blocked.name)
        good = _write_note(tmp_path / "inbox" / blocked.name, minimal_zettel, "Accepted", "2024-03-16T10:30:00+00:00")
        accepted = _destination(good, vault)
        before = writer.read_bytes()
        resolve = Path.resolve

        def resolve_with_python312_loop_error(path: Path, *args, **kwargs):
            if path == blocked:
                raise RuntimeError(f"Symlink loop from {path!r}")
            return resolve(path, *args, **kwargs)

        monkeypatch.setattr(Path, "resolve", resolve_with_python312_loop_error)
        result = _import([writer, good] if blocked_first else [good, writer], vault)

        assert writer.read_bytes() == before
        assert blocked.is_symlink()
        assert blocked.readlink() == Path(blocked.name)
        assert not good.exists()
        assert "Accepted" in accepted.read_text(encoding="utf-8")
        assert result.success is True
        assert result.metadata == {"imported_count": 1}
        assert any(blocked.name in warning or writer.name in warning for warning in result.warnings)
        assert sorted(vault.iterdir()) == sorted([blocked, accepted])

    @pytest.mark.parametrize("alias", [False, True])
    def test_preserves_source_resolving_to_destination_and_continues_distinct_replacement(
        self, tmp_path: Path, minimal_zettel: str, parser: str, alias: bool
    ) -> None:
        vault = tmp_path / "chosen-vault"
        vault.mkdir()
        draft = _write_note(tmp_path / "draft.md", minimal_zettel, "Keep original", "2024-04-15T10:30:00+00:00")
        existing = _destination(draft, vault)
        draft.rename(existing)
        source = existing
        if alias:
            source = tmp_path / "source.md"
            source.symlink_to(existing)
        before = existing.read_bytes()
        sibling = _write_note(
            tmp_path / "inbox" / existing.name, minimal_zettel, "Replace sibling", "2024-04-16T10:30:00+00:00"
        )
        replaced = _destination(sibling, vault)
        replaced.write_text(minimal_zettel.replace("Original Title", "Old sibling"), encoding="utf-8")

        result = _import([source, sibling], vault)

        assert existing.read_bytes() == before
        assert source.read_bytes() == before
        if alias:
            assert source.is_symlink()
        assert not sibling.exists()
        assert "Replace sibling" in replaced.read_text(encoding="utf-8")
        assert "Old sibling" not in replaced.read_text(encoding="utf-8")
        assert result.success is True
        assert result.metadata == {"imported_count": 1}
        assert any(source.name in warning or existing.name in warning for warning in result.warnings)
        assert sorted(vault.iterdir()) == sorted([existing, replaced])

    @pytest.mark.parametrize("detail", ["repository invariant failed", "unexpected lookup failure"])
    def test_does_not_swallow_repository_runtime_errors(
        self, tmp_path: Path, minimal_zettel: str, parser: str, monkeypatch: pytest.MonkeyPatch, detail: str
    ) -> None:
        vault = tmp_path / "vault"
        vault.mkdir()
        source = _write_note(tmp_path / "source.md", minimal_zettel, "Keep", "2024-05-15T10:30:00+00:00")
        before = source.read_bytes()
        repo = MarkdownZettelRepository()
        error = RuntimeError(detail)

        def fail_lookup(*args, **kwargs):
            raise error

        monkeypatch.setattr(repo, "find_by_location", fail_lookup)
        command = CommandImportNote(
            params=ImportNoteParams(paths=[source], force=True, remove_original=True),
            path_zettelkasten=vault,
            repo=repo,
            formatter=get_formatter(),
        )

        with pytest.raises(RuntimeError) as raised:
            command.execute()

        assert raised.value is error
        assert source.read_bytes() == before
        assert list(vault.iterdir()) == []

    @pytest.mark.parametrize("date", ["2024-06-15T10:30:00+00:00", "2024-06-16T10:30:00+00:00"])
    def test_interactive_import_preserves_original_when_source_is_destination(
        self, tmp_path: Path, minimal_zettel: str, parser: str, mocker: MockerFixture, date: str
    ) -> None:
        vault = tmp_path / "chosen-vault"
        vault.mkdir()
        draft = _write_note(tmp_path / "draft.md", minimal_zettel, "Keep interactive", date)
        source = _destination(draft, vault)
        draft.rename(source)
        before = source.read_bytes()
        settings = SimpleNamespace(
            path_zettelkasten=str(vault),
            path_projects=str(vault / "projects"),
            path_daily=str(vault / "daily"),
            path_articles=str(vault / "articles"),
            ollama_model=None,
            ollama_url=None,
        )
        console = mocker.patch("bim.shared.import_helpers.console")
        console.confirm.return_value = True

        interactive_import(source, vault, settings)

        assert source.read_bytes() == before
        assert list(vault.iterdir()) == [source]
        messages = [str(call.args[0]) for call in console.method_calls if call.args]
        assert any(source.name in message for message in messages)
        assert any(source.name in str(call.args[0]) for call in console.warning.call_args_list)
