from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from bim.commands.format_note.format_note import CommandFormatNote
from bim.commands.import_note.import_note import CommandImportNote
from bim.commands.sync_note.sync_note import CommandSyncNote
from bim.dependencies import get_formatter
from bim.params.format_note import FormatNoteParams
from bim.params.import_note import ImportNoteParams
from bim.params.sync_note import SyncNoteParams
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
id: {id}
title: {title}
date: 2024-01-15T10:30:00+00:00
type: {type}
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
        self.zk = root / "zettelkasten"
        self.src = root / "src"
        self.a = self.src / "a.md"
        self.b = self.src / "b.md"
        self.c = self.src / "c.md"

    def note(self, path: Path, note_id: int, title: str, note_type: str = "note") -> None:
        path.write_text(_NOTE.format(id=note_id, title=title, type=note_type), encoding="utf-8")

    def format(self, paths: list[Path]) -> CommandFormatNote:
        return CommandFormatNote(
            FormatNoteParams(paths=paths), repo=MarkdownZettelRepository(), formatter=get_formatter()
        )

    def import_(self, paths: list[Path], remove_original: bool = False) -> CommandImportNote:
        return CommandImportNote(
            ImportNoteParams(paths=paths, remove_original=remove_original),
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


@pytest.fixture
def batch(tmp_path: Path) -> _Batch:
    b = _Batch(tmp_path)
    b.zk.mkdir()
    b.src.mkdir()
    b.note(b.a, 202401151030, "Good")
    b.note(b.c, 202401151045, "Last")
    b.b.write_bytes(_BAD_BYTES)
    return b


@pytest.fixture
def jira() -> Iterator[MagicMock]:
    with patch("bim.commands.sync_note.sync_note.ZettelJiraAdapter") as adapter_cls:
        yield adapter_cls.return_value


def _assert_b_skipped(result: CommandResult, batch: _Batch) -> None:
    assert result.success is True
    assert batch.b.read_bytes() == _BAD_BYTES
    assert len([w for w in result.warnings if w.startswith("b.md: ")]) == 1


class TestUnreadableFormattedBackmatter:
    @pytest.mark.parametrize("operation", ["format", "import", "sync"])
    def test_refuses_to_write_or_remove_the_original(
        self, batch: _Batch, parser: str, operation: str, jira: MagicMock
    ) -> None:
        # The quoted value loads, but the formatter would write it as an unclosed mapping.
        original = (_NOTE.format(id=202401151035, title="Quoted", type="project") + '\n---\n- source: "{x"\n').encode()
        batch.b.write_bytes(original)
        if operation == "format":
            result = batch.format([batch.a, batch.b]).execute()
            assert result.metadata == {"formatted_count": 1}
        elif operation == "import":
            result = batch.import_([batch.b], remove_original=True).execute()
            assert not result.success
            assert not list(batch.zk.glob("*.md"))
        else:
            result = batch.sync([batch.b]).execute()
            assert not jira.mock_calls

        assert batch.b.read_bytes() == original
        assert len(result.warnings) == 1
        assert result.warnings[0].startswith("b.md: Failed to parse reference: ")


class TestFormatSkipsUnreadableNote:
    def test_format_skips_unreadable_note_and_formats_the_rest(self, batch: _Batch, parser: str) -> None:
        batch.note(batch.a, 202401151030, "good")
        batch.note(batch.c, 202401151045, "last")

        result = batch.format([batch.a, batch.b, batch.c]).execute()

        _assert_b_skipped(result, batch)
        assert len(result.warnings) == 1
        assert result.metadata == {"formatted_count": 2}
        assert "title: Good" in batch.a.read_text(encoding="utf-8")
        assert "title: Last" in batch.c.read_text(encoding="utf-8")

    def test_format_single_unreadable_note_fails_without_writing_it(self, batch: _Batch, parser: str) -> None:
        result = batch.format([batch.b]).execute()

        assert result.success is False
        assert result.error is not None
        assert result.error.startswith("b.md: ")
        assert batch.b.read_bytes() == _BAD_BYTES

    def test_format_multi_path_of_only_unreadable_notes_succeeds_with_zero_formatted(
        self, batch: _Batch, parser: str
    ) -> None:
        other = batch.src / "d.md"
        other.write_bytes(_BAD_BYTES)

        result = batch.format([batch.b, other]).execute()

        assert result.success is True
        assert result.metadata == {"formatted_count": 0}
        assert [w.split(":")[0] for w in result.warnings] == ["b.md", "d.md"]
        assert batch.b.read_bytes() == _BAD_BYTES
        assert other.read_bytes() == _BAD_BYTES


class TestImportSkipsUnreadableNote:
    def test_import_skips_unreadable_note_and_imports_the_rest(self, batch: _Batch, parser: str) -> None:
        result = batch.import_([batch.a, batch.b, batch.c]).execute()

        _assert_b_skipped(result, batch)
        assert len(result.warnings) == 1
        assert result.metadata["imported_count"] == 2
        assert "title: Good" in (batch.zk / "202401151030.md").read_text(encoding="utf-8")
        assert "title: Last" in (batch.zk / "202401151045.md").read_text(encoding="utf-8")
        assert sorted(p.name for p in batch.zk.iterdir()) == ["202401151030.md", "202401151045.md"]

    def test_import_remove_original_never_removes_a_skipped_note(self, batch: _Batch, parser: str) -> None:
        result = batch.import_([batch.a, batch.b, batch.c], remove_original=True).execute()

        _assert_b_skipped(result, batch)
        assert not batch.a.exists()
        assert not batch.c.exists()
        assert batch.b.exists()

    def test_import_only_unreadable_note_fails_without_touching_it(self, batch: _Batch, parser: str) -> None:
        result = batch.import_([batch.b], remove_original=True).execute()

        assert result.success is False
        assert result.error is not None
        assert "b.md: " in result.error
        assert batch.b.read_bytes() == _BAD_BYTES
        assert list(batch.zk.iterdir()) == []


class TestSyncSkipsUnreadableNote:
    def test_sync_skips_unreadable_note_and_continues_with_the_rest(
        self, batch: _Batch, parser: str, jira: MagicMock
    ) -> None:
        result = batch.sync([batch.a, batch.b, batch.c]).execute()

        assert result.success is True
        assert batch.b.read_bytes() == _BAD_BYTES
        assert len([w for w in result.warnings if w.startswith("b.md: ")]) == 1
        assert any("a.md" in w and "is not a project" in w for w in result.warnings)
        assert any("c.md" in w and "is not a project" in w for w in result.warnings)

    def test_sync_only_unreadable_note_warns_once_and_still_succeeds(
        self, batch: _Batch, parser: str, jira: MagicMock
    ) -> None:
        result = batch.sync([batch.b]).execute()

        assert result.success is True
        assert len(result.warnings) == 1
        assert result.warnings[0].startswith("b.md: ")
        assert batch.b.read_bytes() == _BAD_BYTES

    def test_sync_makes_no_jira_call_for_a_skipped_note(self, batch: _Batch, parser: str, jira: MagicMock) -> None:
        result = batch.sync([batch.b]).execute()

        assert result.success is True
        assert jira.method_calls == []

    def test_sync_with_project_note_still_skips_unreadable_neighbour_untouched(
        self, batch: _Batch, parser: str, jira: MagicMock
    ) -> None:
        batch.note(batch.a, 202401151030, "Proj", note_type="project")

        result = batch.sync([batch.b, batch.a]).execute()

        assert result.success is True
        assert result.warnings[0].startswith("b.md: ")
        assert batch.b.read_bytes() == _BAD_BYTES
        assert not any("b.md" in str(call) for call in jira.method_calls)


class TestUnreadableNoteWhenReadRaises:
    @pytest.mark.parametrize("exc", _READ_ERRORS)
    def test_format_skips_note_whose_read_raises(self, batch: _Batch, parser: str, exc: Exception) -> None:
        batch.note(batch.b, 202401151100, "Fine")
        before = batch.b.read_bytes()

        with patch.object(MarkdownZettelRepository, "find_by_location", _fail_on_b(exc)):
            result = batch.format([batch.a, batch.b, batch.c]).execute()
            single = batch.format([batch.b]).execute()

        assert result.success is True
        assert result.metadata == {"formatted_count": 2}
        assert len(result.warnings) == 1
        assert result.warnings[0] == f"b.md: {exc}"
        assert single.success is False
        assert single.error == f"b.md: {exc}"
        assert batch.b.read_bytes() == before

    @pytest.mark.parametrize("exc", _READ_ERRORS)
    def test_import_skips_note_whose_read_raises(self, batch: _Batch, parser: str, exc: Exception) -> None:
        batch.note(batch.b, 202401151100, "Fine")
        before = batch.b.read_bytes()

        with patch.object(MarkdownZettelRepository, "find_by_location", _fail_on_b(exc)):
            result = batch.import_([batch.a, batch.b, batch.c], remove_original=True).execute()

        assert result.success is True
        assert result.metadata["imported_count"] == 2
        assert result.warnings == [f"b.md: {exc}"]
        assert batch.b.read_bytes() == before
        assert not (batch.zk / "202401151100.md").exists()

    @pytest.mark.parametrize("exc", _READ_ERRORS)
    def test_sync_skips_note_whose_read_raises(
        self, batch: _Batch, parser: str, jira: MagicMock, exc: Exception
    ) -> None:
        batch.note(batch.b, 202401151100, "Fine", note_type="project")
        before = batch.b.read_bytes()

        with patch.object(MarkdownZettelRepository, "find_by_location", _fail_on_b(exc)):
            result = batch.sync([batch.a, batch.b, batch.c]).execute()

        assert result.success is True
        assert f"b.md: {exc}" in result.warnings
        assert batch.b.read_bytes() == before
        assert jira.method_calls == []


class TestLoadErrorOutsideSkipContractEscapes:
    @pytest.mark.parametrize("paths", ["batch", "single"])
    @pytest.mark.parametrize("exc", _FOREIGN_LOAD_ERRORS)
    def test_format_lets_a_load_error_that_is_not_oserror_or_valueerror_escape(
        self, batch: _Batch, parser: str, exc: BaseException, paths: str
    ) -> None:
        batch.note(batch.b, 202401151100, "fine")
        before_b, before_c = batch.b.read_bytes(), batch.c.read_bytes()
        targets = [batch.a, batch.b, batch.c] if paths == "batch" else [batch.b]

        with (
            patch.object(MarkdownZettelRepository, "find_by_location", _fail_on_b(exc)),
            pytest.raises(type(exc)) as raised,
        ):
            batch.format(targets).execute()

        assert raised.value is exc
        assert (batch.b.read_bytes(), batch.c.read_bytes()) == (before_b, before_c)

    @pytest.mark.parametrize("exc", _FOREIGN_LOAD_ERRORS)
    def test_import_lets_a_load_error_that_is_not_oserror_or_valueerror_escape(
        self, batch: _Batch, parser: str, exc: BaseException
    ) -> None:
        batch.note(batch.b, 202401151100, "Fine")
        before = batch.b.read_bytes()

        with (
            patch.object(MarkdownZettelRepository, "find_by_location", _fail_on_b(exc)),
            pytest.raises(type(exc)) as raised,
        ):
            batch.import_([batch.a, batch.b, batch.c], remove_original=True).execute()

        assert raised.value is exc
        assert batch.b.read_bytes() == before
        assert batch.c.exists()
        assert sorted(p.name for p in batch.zk.iterdir()) == ["202401151030.md"]

    @pytest.mark.parametrize("exc", _FOREIGN_LOAD_ERRORS)
    def test_sync_lets_a_load_error_that_is_not_oserror_or_valueerror_escape(
        self, batch: _Batch, parser: str, jira: MagicMock, exc: BaseException
    ) -> None:
        batch.note(batch.b, 202401151100, "Fine", note_type="project")
        before = batch.b.read_bytes()

        with (
            patch.object(MarkdownZettelRepository, "find_by_location", _fail_on_b(exc)),
            pytest.raises(type(exc)) as raised,
        ):
            batch.sync([batch.a, batch.b, batch.c]).execute()

        assert raised.value is exc
        assert batch.b.read_bytes() == before
        assert jira.method_calls == []


@pytest.fixture
def malformed(batch: _Batch) -> _Batch:
    """``b.md`` and ``d.md`` hold front matter that does not parse; ``c.md`` only has ``id: [1`` in its body."""
    batch.b.write_bytes(_MALFORMED_BYTES)
    (batch.src / "d.md").write_bytes(_MALFORMED_OTHER_BYTES)
    batch.c.write_text(
        _NOTE.format(id=202401151045, title="last", type="note") + "\nid: [1\n",
        encoding="utf-8",
    )
    return batch


class TestFormatSkipsMalformedNote:
    def test_format_skips_malformed_note_and_formats_the_rest(self, malformed: _Batch, parser: str) -> None:
        malformed.note(malformed.a, 202401151030, "good")
        message = _load_error(malformed.b)

        result = malformed.format([malformed.a, malformed.b, malformed.c]).execute()

        assert result.success is True
        assert result.metadata == {"formatted_count": 2}
        assert result.warnings == [f"b.md: {message}"]
        assert malformed.b.read_bytes() == _MALFORMED_BYTES
        assert "title: Good" in malformed.a.read_text(encoding="utf-8")
        assert "title: Last" in malformed.c.read_text(encoding="utf-8")

    def test_format_warns_with_each_malformed_notes_own_message(self, malformed: _Batch, parser: str) -> None:
        d = malformed.src / "d.md"
        b_message, d_message = _load_error(malformed.b), _load_error(d)
        assert b_message != d_message

        result = malformed.format([malformed.b, d]).execute()

        assert result.success is True
        assert result.metadata == {"formatted_count": 0}
        assert result.warnings == [f"b.md: {b_message}", f"d.md: {d_message}"]
        assert (malformed.b.read_bytes(), d.read_bytes()) == (_MALFORMED_BYTES, _MALFORMED_OTHER_BYTES)

    def test_format_single_malformed_note_fails_without_writing_it(self, malformed: _Batch, parser: str) -> None:
        message = _load_error(malformed.b)

        result = malformed.format([malformed.b]).execute()

        assert result.success is False
        assert result.error == f"b.md: {message}"
        assert malformed.b.read_bytes() == _MALFORMED_BYTES


class TestImportSkipsMalformedNote:
    def test_import_skips_malformed_note_and_imports_the_rest(self, malformed: _Batch, parser: str) -> None:
        message = _load_error(malformed.b)

        result = malformed.import_([malformed.a, malformed.b, malformed.c], remove_original=True).execute()

        assert result.success is True
        assert result.metadata["imported_count"] == 2
        assert result.warnings == [f"b.md: {message}"]
        assert malformed.b.read_bytes() == _MALFORMED_BYTES
        assert not malformed.a.exists()
        assert not malformed.c.exists()
        assert sorted(p.name for p in malformed.zk.iterdir()) == ["202401151030.md", "202401151045.md"]

    def test_import_only_malformed_notes_fail_without_touching_them(self, malformed: _Batch, parser: str) -> None:
        d = malformed.src / "d.md"
        b_message, d_message = _load_error(malformed.b), _load_error(d)

        single = malformed.import_([malformed.b], remove_original=True).execute()
        both = malformed.import_([malformed.b, d], remove_original=True).execute()

        assert single.success is False
        assert single.error == f"b.md: {b_message}"
        assert single.warnings == [f"b.md: {b_message}"]
        assert both.success is False
        assert both.warnings == [f"b.md: {b_message}", f"d.md: {d_message}"]
        assert both.error == "\n".join(both.warnings)
        assert (malformed.b.read_bytes(), d.read_bytes()) == (_MALFORMED_BYTES, _MALFORMED_OTHER_BYTES)
        assert list(malformed.zk.iterdir()) == []


class TestSyncSkipsMalformedNote:
    def test_sync_skips_malformed_note_and_continues_with_the_rest(
        self, malformed: _Batch, parser: str, jira: MagicMock
    ) -> None:
        message = _load_error(malformed.b)

        result = malformed.sync([malformed.a, malformed.b, malformed.c]).execute()

        assert result.success is True
        assert [w for w in result.warnings if w.startswith("b.md: ")] == [f"b.md: {message}"]
        assert any("a.md" in w and "is not a project" in w for w in result.warnings)
        assert any("c.md" in w and "is not a project" in w for w in result.warnings)
        assert malformed.b.read_bytes() == _MALFORMED_BYTES

    def test_sync_only_malformed_note_warns_once_and_still_succeeds(
        self, malformed: _Batch, parser: str, jira: MagicMock
    ) -> None:
        message = _load_error(malformed.b)

        result = malformed.sync([malformed.b]).execute()

        assert result.success is True
        assert result.warnings == [f"b.md: {message}"]
        assert malformed.b.read_bytes() == _MALFORMED_BYTES
        assert jira.method_calls == []

    def test_sync_with_project_note_skips_malformed_neighbour_untouched(
        self, malformed: _Batch, parser: str, jira: MagicMock
    ) -> None:
        malformed.note(malformed.a, 202401151030, "Proj", note_type="project")
        message = _load_error(malformed.b)

        result = malformed.sync([malformed.b, malformed.a]).execute()

        assert result.success is True
        assert result.warnings[0] == f"b.md: {message}"
        assert malformed.b.read_bytes() == _MALFORMED_BYTES
        assert jira.method_calls != []
        assert not any("b.md" in str(call) for call in jira.method_calls)
