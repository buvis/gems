from __future__ import annotations

from unittest.mock import MagicMock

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
        zettel = make_zettel()
        zettel.get_data().reference = {"us": None, "psd": None}

        UpdateZettelUseCase(writer).execute(zettel, {"us": "A"}, "reference_extend")

        reference = zettel.get_data().reference
        assert reference == {"us": "A", "psd": None}
        assert list(reference) == ["us", "psd"]
        assert zettel.get_data().metadata == {"processed": False}
        writer.save.assert_called_once_with(zettel)

    def test_extend_appends_only_new_values(self, make_zettel) -> None:
        writer = MagicMock(spec=ZettelWriter)
        zettel = make_zettel()
        zettel.get_data().reference = {"us": "A"}

        UpdateZettelUseCase(writer).execute(zettel, {"us": ["A", " A ", "B"], "ticket": "T"}, "reference_extend")

        reference = zettel.get_data().reference
        assert reference == {"us": ["A", "B"], "ticket": "T"}
        assert list(reference) == ["us", "ticket"]
        assert zettel.get_data().metadata == {"processed": False}
        writer.save.assert_called_once_with(zettel)

    def test_delete_removes_fields_and_ignores_missing_ones(self, make_zettel) -> None:
        writer = MagicMock(spec=ZettelWriter)
        zettel = make_zettel()
        zettel.get_data().reference = {"parent": "p", "psd": None}

        UpdateZettelUseCase(writer).execute(zettel, {"psd": None, "absent": None}, "reference_delete")

        assert zettel.get_data().reference == {"parent": "p"}
        assert zettel.get_data().metadata == {"processed": False}
        writer.save.assert_called_once_with(zettel)
