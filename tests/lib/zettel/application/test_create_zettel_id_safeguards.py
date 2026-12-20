from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from buvis.pybase.zettel.application.use_cases import create_zettel_use_case as create_module
from buvis.pybase.zettel.application.use_cases.create_zettel_use_case import CreateZettelUseCase
from buvis.pybase.zettel.domain.entities.zettel.zettel import Zettel
from buvis.pybase.zettel.domain.interfaces.zettel_repository import ZettelWriter
from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData

BASE_ID = 20231026120000


@pytest.fixture
def mock_zettel_writer() -> MagicMock:
    return MagicMock(spec=ZettelWriter)


class IdTemplate:
    """Template with the default ``id`` file stem, so it retries on collision."""

    name = "Example"

    def __init__(self, zettel_id: int | None) -> None:
        self.zettel_id = zettel_id

    def questions(self) -> list:
        return []

    def hooks(self) -> list:
        return []

    def build_data(self, answers: dict[str, Any]) -> ZettelData:
        return ZettelData(
            metadata={
                "id": self.zettel_id,
                "date": datetime(2023, 10, 26, 12, tzinfo=timezone.utc),
                "type": "note",
                "title": answers.get("title", "Example Title"),
            },
            sections=[("# Example Title", "existing")],
        )


def _spy_id_setter(mocker: Any) -> list[Any]:
    assigned: list[Any] = []
    original = Zettel.id

    def record(zettel: Zettel, value: Any) -> None:
        assigned.append(value)
        original.fset(zettel, value)

    mocker.patch.object(Zettel, "id", property(original.fget, record))
    return assigned


class TestCreateZettelIdSafeguards:
    @pytest.mark.parametrize("method", ["prepare", "execute"])
    def test_missing_base_id_bypasses_id_setter(
        self, mocker: Any, tmp_path: Path, mock_zettel_writer: MagicMock, method: str
    ) -> None:
        mocker.patch.object(create_module, "ZettelFactory").create.side_effect = lambda zettel: zettel
        assigned = _spy_id_setter(mocker)
        suffixed = mocker.spy(create_module, "_suffixed_id")
        path_for = mocker.spy(CreateZettelUseCase, "_path_for")
        base_path = tmp_path / "None.md"
        base_path.write_text("existing")

        with pytest.raises(FileExistsError, match="^Zettel already exists: "):
            getattr(CreateZettelUseCase(tmp_path, mock_zettel_writer), method)(IdTemplate(None), {})

        assert assigned == []
        suffixed.assert_not_called()
        assert path_for.call_count == 1
        assert {p: p.read_text() for p in tmp_path.iterdir()} == {base_path: "existing"}
        mock_zettel_writer.save.assert_not_called()

    @pytest.mark.parametrize("method", ["prepare", "execute"])
    def test_free_base_ignores_unused_outside_suffix_symlink(
        self, mocker: Any, tmp_path: Path, mock_zettel_writer: MagicMock, method: str
    ) -> None:
        vault = tmp_path / "vault"
        vault.mkdir()
        target = tmp_path / "outside" / "target.md"
        target.parent.mkdir()
        target.write_text("outside note")
        link = vault / f"{str(BASE_ID)[:12]}60.md"
        link.symlink_to(target)
        path_for = mocker.spy(CreateZettelUseCase, "_path_for")

        result = getattr(CreateZettelUseCase(vault, mock_zettel_writer), method)(IdTemplate(BASE_ID), {})

        path = result[0] if method == "prepare" else result
        zettel = result[1] if method == "prepare" else mock_zettel_writer.save.call_args.args[0]
        assert path == vault / f"{BASE_ID}.md"
        assert zettel.id == BASE_ID
        assert path_for.call_count == 1
        assert link.is_symlink() and link.readlink() == target
        assert target.read_text() == "outside note"
        if method == "execute":
            mock_zettel_writer.save.assert_called_once()
        else:
            mock_zettel_writer.save.assert_not_called()
