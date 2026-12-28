from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from bim.commands.import_note.import_note import CommandImportNote
from bim.dependencies import get_formatter
from bim.params.import_note import ImportNoteParams
from bim.shared.import_helpers import interactive_import
from buvis.pybase.filesystem import atomic_write_text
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


def _import(paths: list[Path], vault: Path, *, remove_original: bool = True):
    return CommandImportNote(
        params=ImportNoteParams(paths=paths, force=True, remove_original=remove_original),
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


def _self_source(existing: Path, vault: Path, tmp_path: Path, alias_kind: str) -> Path:
    if alias_kind == "direct":
        return existing
    if alias_kind == "symlink":
        source = tmp_path / "source.md"
        source.symlink_to(existing)
        return source
    return _alias(existing, vault, tmp_path, alias_kind)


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
        assert any(warning.startswith(f"{alias.name}: ") for warning in result.warnings)
        assert (
            f"{blocked.name} was skipped as unreadable and is left unchanged; not overwritten by {writer.name}"
            in result.warnings
        )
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


class TestReadableImportIdentity:
    @pytest.mark.parametrize("alias_kind", ["case", "hardlink"])
    @pytest.mark.parametrize("source_first", [False, True])
    @pytest.mark.parametrize("date", ["2024-09-15T10:30:00+00:00", "2024-09-16T10:30:00+00:00"])
    def test_preserves_readable_alias_and_continues_distinct_replacements(
        self, tmp_path: Path, minimal_zettel: str, parser: str, alias_kind: str, source_first: bool, date: str
    ) -> None:
        vault = tmp_path / "ChosenVault"
        vault.mkdir()
        draft = _write_note(tmp_path / "draft.md", minimal_zettel, "Retain readable", date)
        existing = _destination(draft, vault)
        draft.rename(existing)
        source = _alias(existing, vault, tmp_path, alias_kind)
        before = existing.read_bytes()
        source_identity = source.stat().st_ino
        siblings, destinations = _readable_siblings(tmp_path, existing, vault, minimal_zettel)

        result = _import([source, *siblings] if source_first else [*siblings, source], vault)

        assert existing.read_bytes() == before
        assert source.read_bytes() == before
        assert source.stat().st_ino == source_identity
        assert source.samefile(existing)
        assert result.success is True
        assert result.metadata == {"imported_count": 2}
        assert result.warnings == [f"{source.name} is already at its import destination and is left unchanged"]
        for sibling, destination, title in zip(
            siblings, destinations, ["Accepted first", "Accepted second"], strict=True
        ):
            assert not sibling.exists()
            content = destination.read_text(encoding="utf-8")
            assert title in content
            assert "Existing readable" not in content
        assert sorted(vault.iterdir()) == sorted([existing, *destinations])

    @pytest.mark.parametrize("alias_kind", ["direct", "symlink", "case", "hardlink"])
    @pytest.mark.parametrize("writer_first", [False, True])
    @pytest.mark.parametrize("remove_original", [False, True])
    def test_refuses_to_overwrite_self_destination_input_with_same_id_input_in_either_order(
        self,
        tmp_path: Path,
        minimal_zettel: str,
        parser: str,
        alias_kind: str,
        writer_first: bool,
        remove_original: bool,
    ) -> None:
        vault = tmp_path / "ChosenVault"
        vault.mkdir()
        date = "2024-11-15T10:30:00+00:00" if writer_first else "2024-11-18T08:45:00+00:00"
        draft = _write_note(tmp_path / "draft.md", minimal_zettel, "Retain self", date)
        writer = _write_note(tmp_path / "inbox" / "writer.md", minimal_zettel, "Refused writer", date)
        existing = _destination(draft, vault)
        assert _destination(writer, vault) == existing
        draft.rename(existing)
        source = _self_source(existing, vault, tmp_path, alias_kind)
        before, writer_before = existing.read_bytes(), writer.read_bytes()
        identity = source.lstat().st_ino
        siblings, destinations = _readable_siblings(tmp_path, existing, vault, minimal_zettel)
        first, second = (writer, source) if writer_first else (source, writer)

        result = _import([first, siblings[0], second, siblings[1]], vault, remove_original=remove_original)

        assert existing.read_bytes() == before
        assert source.read_bytes() == before
        assert source.lstat().st_ino == identity
        assert source.samefile(existing)
        assert source.is_symlink() == (alias_kind == "symlink")
        assert writer.read_bytes() == writer_before
        assert result.success is True
        assert result.metadata == {"imported_count": 2}
        assert sorted(result.warnings) == sorted(
            [
                f"{source.name} is already at its import destination and is left unchanged",
                f"{existing.name} is an input of this import and is left unchanged; not overwritten by {writer.name}",
            ]
        )
        for sibling, destination, title in zip(
            siblings, destinations, ["Accepted first", "Accepted second"], strict=True
        ):
            assert sibling.exists() is not remove_original
            content = destination.read_text(encoding="utf-8")
            assert title in content
            assert "Existing readable" not in content
        assert sorted(vault.iterdir()) == sorted([existing, *destinations])

    @pytest.mark.parametrize("alias_kind", ["direct", "symlink", "case", "hardlink"])
    @pytest.mark.parametrize("date", ["2024-10-15T10:30:00+00:00", "2024-10-16T10:30:00+00:00"])
    def test_interactive_import_preserves_readable_identity_before_any_confirmation(
        self, tmp_path: Path, minimal_zettel: str, parser: str, mocker: MockerFixture, alias_kind: str, date: str
    ) -> None:
        vault = tmp_path / "ChosenVault"
        vault.mkdir()
        draft = _write_note(tmp_path / "draft.md", minimal_zettel, "Retain interactive", date)
        existing = _destination(draft, vault)
        draft.rename(existing)
        source = existing
        if alias_kind == "symlink":
            source = tmp_path / "source.md"
            source.symlink_to(existing)
        elif alias_kind != "direct":
            source = _alias(existing, vault, tmp_path, alias_kind)
        before = existing.read_bytes()
        identity = source.lstat().st_ino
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

        assert existing.read_bytes() == before
        assert source.read_bytes() == before
        assert source.lstat().st_ino == identity
        assert source.samefile(existing)
        assert sorted(vault.iterdir()) == [existing]
        if alias_kind == "symlink":
            assert source.is_symlink()
        console.confirm.assert_not_called()
        console.warning.assert_called_once_with(
            f"{source.name} is already at its import destination and is left unchanged"
        )


def _import_with_stat_failure(paths: list[Path], vault: Path, listed: Path, error: OSError):
    """Run a forced import where identity checks of `listed` raise once every input has been read.

    Reading a file is left working, so only the destination checks see the failure.
    """
    unread = set(paths)
    reading: list[str] = []

    class ReadTrackingRepository(MarkdownZettelRepository):
        def find_by_location(self, location: str):
            reading.append(location)
            try:
                note = super().find_by_location(location)
            finally:
                reading.pop()
            unread.discard(Path(location))
            return note

    original = Path.stat

    def fail_stat(path: Path, *args, **kwargs):
        if not unread and not reading and path == listed:
            raise error
        return original(path, *args, **kwargs)

    command = CommandImportNote(
        params=ImportNoteParams(paths=paths, force=True, remove_original=True),
        path_zettelkasten=vault,
        repo=ReadTrackingRepository(),
        formatter=get_formatter(),
    )
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(Path, "stat", fail_stat)
        return command.execute()


class TestForcedImportKeepsListedInputs:
    @pytest.mark.parametrize(
        ("draft_date", "note_date"),
        [
            ("2024-03-10T09:00:00+00:00", "2024-03-11T09:00:00+00:00"),
            ("2024-05-20T14:15:00+00:00", "2024-04-02T07:45:00+00:00"),
        ],
    )
    @pytest.mark.parametrize("writer_first", [False, True])
    @pytest.mark.parametrize("remove_original", [False, True])
    def test_never_writes_over_a_listed_vault_note_named_unlike_its_own_date(
        self,
        tmp_path: Path,
        minimal_zettel: str,
        parser: str,
        draft_date: str,
        note_date: str,
        writer_first: bool,
        remove_original: bool,
    ) -> None:
        vault = tmp_path / "vault"
        vault.mkdir()
        draft = _write_note(tmp_path / "b.md", minimal_zettel, "Draft writer", draft_date)
        note = _write_note(_destination(draft, vault), minimal_zettel, "Original vault note", note_date)
        moved = _destination(note, vault)
        assert moved != note
        before, draft_before = note.read_bytes(), draft.read_bytes()
        siblings, destinations = _readable_siblings(tmp_path, note, vault, minimal_zettel)
        missing = tmp_path / "missing.md"
        pair = [draft, note] if writer_first else [note, draft]

        result = _import([missing, *pair, *siblings], vault, remove_original=remove_original)

        assert draft.read_bytes() == draft_before
        assert "Original vault note" in moved.read_text(encoding="utf-8")
        assert note.exists() is not remove_original
        if not remove_original:
            assert note.read_bytes() == before
        assert result.success is True
        assert result.metadata == {"imported_count": 3}
        assert sorted(result.warnings) == sorted(
            [
                f"{missing} doesn't exist",
                f"{note.name} is an input of this import and is left unchanged; not overwritten by {draft.name}",
            ]
        )
        for destination, title in zip(destinations, ["Accepted first", "Accepted second"], strict=True):
            assert title in destination.read_text(encoding="utf-8")
        kept = [] if remove_original else [note]
        assert sorted(vault.iterdir()) == sorted([moved, *destinations, *kept])

    @pytest.mark.parametrize("writer_first", [False, True])
    @pytest.mark.parametrize(
        ("error", "refused"),
        [
            (PermissionError("identity denied"), True),
            (OSError("identity device failure"), True),
            (FileNotFoundError("input vanished"), False),
            (NotADirectoryError("input parent replaced"), False),
        ],
        ids=["permission", "oserror", "not-found", "not-a-directory"],
    )
    def test_refuses_the_write_only_when_a_listed_input_identity_cannot_be_checked(
        self,
        tmp_path: Path,
        minimal_zettel: str,
        parser: str,
        writer_first: bool,
        error: OSError,
        refused: bool,
    ) -> None:
        vault = tmp_path / "vault"
        vault.mkdir()
        writer = _write_note(tmp_path / "writer.md", minimal_zettel, "New writer", "2024-06-15T10:30:00+00:00")
        listed = _write_note(tmp_path / "listed.md", minimal_zettel, "Listed input", "2024-06-16T10:30:00+00:00")
        destination = _destination(writer, vault)
        destination.write_text(minimal_zettel.replace("Original Title", "Existing target"), encoding="utf-8")
        before, writer_before = destination.read_bytes(), writer.read_bytes()
        paths = [writer, listed] if writer_first else [listed, writer]

        result = _import_with_stat_failure(paths, vault, listed, error)

        # The listed note cannot be checked either, so a refused write leaves nothing imported.
        assert result.success is not refused
        if refused:
            assert listed.exists()
            assert f"{listed.name}: {error}" in result.warnings
            assert destination.read_bytes() == before
            assert writer.read_bytes() == writer_before
            assert f"{writer.name}: {error}" in result.warnings
        else:
            assert "New writer" in destination.read_text(encoding="utf-8")
            assert not writer.exists()
            assert f"{writer.name}: {error}" not in result.warnings

    def test_keeps_a_listed_note_when_its_first_existence_check_is_denied(
        self, tmp_path: Path, minimal_zettel: str, parser: str
    ) -> None:
        vault = tmp_path / "vault"
        vault.mkdir()
        writer = _write_note(tmp_path / "writer.md", minimal_zettel, "New writer", "2024-06-15T10:30:00+00:00")
        listed = _write_note(
            _destination(writer, vault), minimal_zettel, "Listed vault note", "2024-06-16T10:30:00+00:00"
        )
        moved = _destination(listed, vault)
        assert moved != listed
        writer_before = writer.read_bytes()
        denied: list[str] = []

        def deny_first(original):
            def stat(path, *args, **kwargs):
                if not denied and path in (listed, str(listed)):
                    denied.append(str(path))
                    raise PermissionError("identity denied once")
                return original(path, *args, **kwargs)

            return stat

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(Path, "stat", deny_first(Path.stat))
            patch.setattr(os, "stat", deny_first(os.stat))
            _import([writer, listed], vault)

        assert denied == [str(listed)]
        survivors = [path.read_text(encoding="utf-8") for path in (listed, moved) if path.exists()]
        assert any("Listed vault note" in text for text in survivors)
        assert writer.read_bytes() == writer_before

    def test_imports_the_text_a_listed_input_holds_when_its_turn_comes(
        self, tmp_path: Path, minimal_zettel: str, parser: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        vault = tmp_path / "vault"
        vault.mkdir()
        first = _write_note(tmp_path / "first.md", minimal_zettel, "First input", "2024-12-01T10:30:00+00:00")
        later = _write_note(tmp_path / "later.md", minimal_zettel, "Before edit", "2024-12-02T10:30:00+00:00")
        destination = _destination(later, vault)

        def write_then_edit_later_source(path: Path, content: str) -> None:
            atomic_write_text(path, content)
            if later.exists() and "Before edit" in later.read_text(encoding="utf-8"):
                _write_note(later, minimal_zettel, "Edited mid-batch", "2024-12-02T10:30:00+00:00")

        monkeypatch.setattr("bim.commands.import_note.import_note.atomic_write_text", write_then_edit_later_source)

        _import([first, later], vault)

        assert "Edited mid-batch" in destination.read_text(encoding="utf-8")

    def test_writes_a_new_note_when_another_listed_path_cannot_be_resolved(
        self, tmp_path: Path, minimal_zettel: str, parser: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        vault = tmp_path / "vault"
        vault.mkdir()
        writer = _write_note(tmp_path / "writer.md", minimal_zettel, "New note", "2024-12-03T10:30:00+00:00")
        destination = _destination(writer, vault)
        loop = tmp_path / "loop.md"
        loop.symlink_to(loop)
        original = Path.resolve

        # Before Python 3.13, resolving a looping symlink raises RuntimeError.
        def resolve(path: Path, *args, **kwargs):
            if path == loop:
                raise RuntimeError("Symlink loop")
            return original(path, *args, **kwargs)

        monkeypatch.setattr(Path, "resolve", resolve)

        result = _import([loop, writer], vault)

        assert "New note" in destination.read_text(encoding="utf-8")
        assert result.warnings == [f"{loop} doesn't exist"]

    @pytest.mark.parametrize("error", [RuntimeError("Symlink loop"), OSError("resolve failed")])
    def test_keeps_an_existing_note_when_another_listed_path_cannot_be_resolved(
        self, tmp_path: Path, minimal_zettel: str, parser: str, monkeypatch: pytest.MonkeyPatch, error: Exception
    ) -> None:
        vault = tmp_path / "vault"
        vault.mkdir()
        writer = _write_note(tmp_path / "writer.md", minimal_zettel, "New note", "2024-12-04T10:30:00+00:00")
        destination = _destination(writer, vault)
        destination.write_text(minimal_zettel.replace("Original Title", "Existing target"), encoding="utf-8")
        before, writer_before = destination.read_bytes(), writer.read_bytes()
        unresolvable = tmp_path / "unresolvable.md"
        original = Path.resolve

        def resolve(path: Path, *args, **kwargs):
            if path == unresolvable:
                raise error
            return original(path, *args, **kwargs)

        monkeypatch.setattr(Path, "resolve", resolve)

        result = _import([unresolvable, writer], vault)

        assert destination.read_bytes() == before
        assert writer.read_bytes() == writer_before
        assert result.warnings == [f"{unresolvable} doesn't exist", f"writer.md: {error}"]


class TestImportWritesEachNoteOnce:
    def test_forced_batch_keeps_the_first_of_two_inputs_with_the_same_id(
        self, tmp_path: Path, minimal_zettel: str
    ) -> None:
        vault = tmp_path / "vault"
        vault.mkdir()
        date = "2024-07-15T10:30:00+00:00"
        first = _write_note(tmp_path / "inbox" / "first.md", minimal_zettel, "First input", date)
        second = _write_note(tmp_path / "inbox" / "second.md", minimal_zettel, "Second input", date)
        second_bytes = second.read_bytes()
        destination = _destination(first, vault)
        destination.write_text(minimal_zettel.replace("Original Title", "Replaced"), encoding="utf-8")

        result = _import([first, second], vault)

        assert "First input" in destination.read_text(encoding="utf-8")
        assert not first.exists()
        assert second.read_bytes() == second_bytes
        assert result.metadata["imported_count"] == 1
        assert result.warnings == [
            f"{destination.name} was already written by this import; not overwritten by {second.name}"
        ]

    def test_interactive_import_writes_the_accepted_new_id(
        self, tmp_path: Path, minimal_zettel: str, mocker: MockerFixture
    ) -> None:
        vault = tmp_path / "vault"
        vault.mkdir()
        date = "2024-07-15T10:30:00+00:00"
        source = _write_note(tmp_path / "source.md", minimal_zettel, "Source", date)
        taken = _destination(source, vault)
        taken.write_text(minimal_zettel.replace("Original Title", "Existing"), encoding="utf-8")
        new_id = int(taken.stem) + 1
        # continue importing, do not overwrite, change the id, keep the original
        mocker.patch("bim.shared.import_helpers.console.confirm", side_effect=[True, False, True, False])

        interactive_import(source, vault, SimpleNamespace(ollama_model=None))

        note = MarkdownZettelRepository().find_by_location(str(vault / f"{new_id}.md"))
        assert note.id == new_id
