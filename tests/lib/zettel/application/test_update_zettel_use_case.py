from __future__ import annotations

import copy
from unittest.mock import MagicMock

import pytest
from buvis.pybase.zettel.application.use_cases.update_zettel_use_case import UpdateZettelUseCase
from buvis.pybase.zettel.domain.interfaces.zettel_repository import ZettelWriter


class TestUpdateZettelUseCase:
    def test_updates_metadata(self, make_zettel) -> None:
        writer = MagicMock(spec=ZettelWriter)
        zettel = make_zettel(title="Old")

        UpdateZettelUseCase(writer).execute(zettel, {"title": "New"})

        assert zettel.get_data().metadata["title"] == "New"
        writer.save.assert_called_once_with(zettel)

    def test_updates_reference(self, make_zettel) -> None:
        writer = MagicMock(spec=ZettelWriter)
        zettel = make_zettel()

        UpdateZettelUseCase(writer).execute(zettel, {"source": "http://x"}, "reference")

        assert zettel.get_data().reference["source"] == "http://x"
        writer.save.assert_called_once_with(zettel)

    def test_replaces_existing_section(self, make_zettel) -> None:
        writer = MagicMock(spec=ZettelWriter)
        zettel = make_zettel(sections=[("# Title", "old body")])

        UpdateZettelUseCase(writer).execute(zettel, {"# Title": "new body"}, "section")

        assert zettel.get_data().sections == [("# Title", "new body")]
        writer.save.assert_called_once_with(zettel)

    def test_changes_only_the_first_of_repeated_sections(self, make_zettel) -> None:
        writer = MagicMock(spec=ZettelWriter)
        zettel = make_zettel(sections=[("## Log", "first"), ("## Log", "second")])

        UpdateZettelUseCase(writer).execute(zettel, {"## Log": "edited"}, "section")

        assert zettel.get_data().sections == [("## Log", "edited"), ("## Log", "second")]

    def test_appends_missing_section(self, make_zettel) -> None:
        writer = MagicMock(spec=ZettelWriter)
        zettel = make_zettel(sections=[("# Existing", "body")])

        UpdateZettelUseCase(writer).execute(zettel, {"# New": "content"}, "section")

        assert zettel.get_data().sections == [("# Existing", "body"), ("# New", "content")]
        writer.save.assert_called_once_with(zettel)

    def test_merges_multiple_metadata_fields(self, make_zettel) -> None:
        writer = MagicMock(spec=ZettelWriter)
        zettel = make_zettel(title="Old", type="note")

        UpdateZettelUseCase(writer).execute(zettel, {"title": "New", "processed": True})

        assert zettel.get_data().metadata == {"title": "New", "type": "note", "processed": True}

    def test_extend_fills_an_empty_field(self, make_zettel) -> None:
        writer = MagicMock(spec=ZettelWriter)
        zettel = make_zettel(title="T", type="note")
        metadata_before = dict(zettel.get_data().metadata)
        zettel.get_data().reference = {"us": None, "psd": None}

        UpdateZettelUseCase(writer).execute(zettel, {"us": "A"}, "reference_extend")

        reference = zettel.get_data().reference
        assert reference == {"us": "A", "psd": None}
        assert list(reference) == ["us", "psd"]
        assert zettel.get_data().metadata == metadata_before
        writer.save.assert_called_once_with(zettel)

    def test_extend_appends_only_new_values(self, make_zettel) -> None:
        writer = MagicMock(spec=ZettelWriter)
        zettel = make_zettel(title="T", type="note")
        metadata_before = dict(zettel.get_data().metadata)
        zettel.get_data().reference = {"us": "A"}
        incoming = ["A", " A ", "B"]

        UpdateZettelUseCase(writer).execute(zettel, {"us": incoming, "ticket": "T"}, "reference_extend")

        reference = zettel.get_data().reference
        assert reference == {"us": ["A", "B"], "ticket": "T"}
        assert list(reference) == ["us", "ticket"]
        assert incoming == ["A", " A ", "B"]
        assert reference["us"] is not incoming
        assert zettel.get_data().metadata == metadata_before
        writer.save.assert_called_once_with(zettel)

    def test_delete_removes_fields_and_ignores_missing_ones(self, make_zettel) -> None:
        writer = MagicMock(spec=ZettelWriter)
        zettel = make_zettel(title="T", type="note")
        metadata_before = dict(zettel.get_data().metadata)
        zettel.get_data().reference = {"parent": "p", "psd": None}

        UpdateZettelUseCase(writer).execute(zettel, {"psd": None, "absent": None}, "reference_delete")

        assert zettel.get_data().reference == {"parent": "p"}
        assert zettel.get_data().metadata == metadata_before
        writer.save.assert_called_once_with(zettel)

    @pytest.mark.parametrize(
        ("start", "changes", "expected"),
        [
            ({"us": "X"}, {"us": ["A"]}, {"us": ["X", "A"]}),
            ({"us": "A"}, {"us": "B"}, {"us": ["A", "B"]}),
            ({"us": ["A", "B"]}, {"us": ["B", "C", "C"]}, {"us": ["A", "B", "C"]}),
            ({"us": "a"}, {"us": "A"}, {"us": ["a", "A"]}),
            ({"us": ""}, {"us": "B"}, {"us": "B"}),
            ({"us": None, "parent": "p"}, {"us": "A"}, {"us": "A", "parent": "p"}),
            ({"parent": "p", "us": "A"}, {"us": "B"}, {"parent": "p", "us": ["A", "B"]}),
            ({"parent": "p", "psd": None}, {"ticket": ["T", "U"]}, {"parent": "p", "psd": None, "ticket": ["T", "U"]}),
        ],
    )
    def test_extend_keeps_old_values_then_adds_new_ones_and_leaves_other_fields(
        self, make_zettel, start, changes, expected
    ) -> None:
        writer = MagicMock(spec=ZettelWriter)
        zettel = make_zettel(title="T", type="note")
        metadata_before = dict(zettel.get_data().metadata)
        zettel.get_data().reference = copy.deepcopy(start)
        changes_before = copy.deepcopy(changes)

        UpdateZettelUseCase(writer).execute(zettel, changes, "reference_extend")

        reference = zettel.get_data().reference
        assert reference == expected
        assert list(reference) == list(expected)
        assert changes == changes_before
        assert zettel.get_data().metadata == metadata_before
        writer.save.assert_called_once_with(zettel)

    @pytest.mark.parametrize(
        ("start", "changes", "expected"),
        [
            ({"parent": "p", "psd": None, "other": None}, {"psd": None}, {"parent": "p", "other": None}),
            ({"parent": "p", "psd": "x"}, {"psd": None}, {"parent": "p"}),
            ({"us": ["A", "B"], "parent": "p", "ticket": "T"}, {"us": None, "ticket": None}, {"parent": "p"}),
        ],
    )
    def test_delete_removes_only_named_fields_with_all_their_values(
        self, make_zettel, start, changes, expected
    ) -> None:
        writer = MagicMock(spec=ZettelWriter)
        zettel = make_zettel(title="T", type="note")
        metadata_before = dict(zettel.get_data().metadata)
        zettel.get_data().reference = copy.deepcopy(start)

        UpdateZettelUseCase(writer).execute(zettel, changes, "reference_delete")

        reference = zettel.get_data().reference
        assert reference == expected
        assert list(reference) == list(expected)
        assert zettel.get_data().metadata == metadata_before
        writer.save.assert_called_once_with(zettel)
