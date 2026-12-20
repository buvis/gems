from __future__ import annotations

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx2")

from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.naive_timezone import get_naive_timezone, set_naive_timezone, to_naive_timezone
from starlette.testclient import TestClient

from tests.tools.bim.date_range_cases import DATE_RANGE


class TestServeZettels:
    def test_get_zettel(self, client: TestClient, tmp_path: Path) -> None:
        file_path = tmp_path / "zettels" / "note.md"
        data = SimpleNamespace(
            metadata={"title": "Note"},
            reference={"ref": "A1"},
            sections=[("Heading", "Body")],
            file_path="note.md",
        )
        zettel = MagicMock()
        zettel.get_data.return_value = data
        repo = MagicMock()
        repo.find_by_location.return_value = zettel

        with (
            patch("pathlib.Path.is_file", return_value=True),
            patch("bim.commands.serve._routes.get_repo", return_value=repo),
        ):
            response = client.get(f"/api/zettels/{file_path}")

        assert response.status_code == 200
        body = response.json()
        assert body["metadata"]["title"] == "Note"
        assert body["reference"]["ref"] == "A1"
        assert body["sections"] == [{"heading": "Heading", "body": "Body"}]
        assert body["file_path"] == "note.md"
        repo.find_by_location.assert_called_once_with(str(file_path))

    def test_get_zettel_outside_vault_returns_403(self, client: TestClient) -> None:
        outside_path = Path("/etc/passwd")

        with patch("bim.commands.serve._routes.get_repo") as mock_get_repo:
            response = client.get(f"/api/zettels/{outside_path}")

        assert response.status_code == 403
        mock_get_repo.assert_not_called()

    def test_patch_zettel_outside_vault_returns_403(self, client: TestClient) -> None:
        client.app.state.buvis_token = "test-token"
        outside_path = Path("/etc/passwd")

        with patch("bim.commands.serve._routes.get_repo") as mock_get_repo:
            response = client.patch(
                f"/api/zettels/{outside_path}",
                json={"field": "title", "value": "New Title"},
                headers={"X-Buvis-Token": "test-token"},
            )

        assert response.status_code == 403
        mock_get_repo.assert_not_called()

    def test_patch_zettel_without_token_returns_401(self, client: TestClient, tmp_path: Path) -> None:
        real_file = tmp_path / "zettels" / "note.md"
        real_file.write_text("placeholder", encoding="utf-8")

        with patch("bim.commands.serve._routes.get_repo") as mock_get_repo:
            response = client.patch(
                f"/api/zettels/{real_file}",
                json={"field": "title", "value": "New Title"},
            )

        assert response.status_code == 401
        mock_get_repo.assert_not_called()

    def test_patch_zettel_with_wrong_token_returns_401(self, client: TestClient, tmp_path: Path) -> None:
        client.app.state.buvis_token = "correct-token"
        real_file = tmp_path / "zettels" / "note.md"
        real_file.write_text("placeholder", encoding="utf-8")

        with patch("bim.commands.serve._routes.get_repo") as mock_get_repo:
            response = client.patch(
                f"/api/zettels/{real_file}",
                json={"field": "title", "value": "New Title"},
                headers={"X-Buvis-Token": "wrong-token"},
            )

        assert response.status_code == 401
        mock_get_repo.assert_not_called()

    def test_patch_zettel_success_returns_200_envelope(self, client: TestClient, tmp_path: Path) -> None:
        client.app.state.buvis_token = "test-token"
        real_file = tmp_path / "zettels" / "note.md"
        real_file.write_text("placeholder", encoding="utf-8")

        with patch("bim.commands.edit_note.edit_note.CommandEditNote") as mock_command:
            mock_command.return_value.execute.return_value = CommandResult(
                success=True,
                output="Updated note.md",
                metadata={"updated_count": 1},
            )

            response = client.patch(
                f"/api/zettels/{real_file}",
                json={"field": "title", "value": "New Title"},
                headers={"X-Buvis-Token": "test-token"},
            )

        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True
        assert body["output"] == "Updated note.md"
        assert body["metadata"] == {"updated_count": 1}

    def test_patch_zettel_real_repository_persists_metadata_change(
        self, client: TestClient, tmp_path: Path, minimal_zettel: str
    ) -> None:
        """No CommandEditNote mock, no repository mock: drives the route through the
        real MarkdownZettelRepository / UpdateZettelUseCase and asserts the file on
        disk actually changed, proving PATCH delegates to a real persisted update."""
        client.app.state.buvis_token = "test-token"
        real_file = tmp_path / "zettels" / "note.md"
        real_file.write_text(minimal_zettel, encoding="utf-8")

        response = client.patch(
            f"/api/zettels/{real_file}",
            json={"field": "title", "value": "New Title"},
            headers={"X-Buvis-Token": "test-token"},
        )

        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True

        updated = real_file.read_text(encoding="utf-8")
        assert "title: New Title" in updated
        assert "type: note" in updated
        assert "alpha" in updated
        assert "beta" in updated
        assert "processed: false" in updated
        assert "publish: false" in updated
        assert "Some body text." in updated

    def test_patch_zettel_real_repository_persists_section_change(
        self, client: TestClient, tmp_path: Path, minimal_zettel: str
    ) -> None:
        client.app.state.buvis_token = "test-token"
        real_file = tmp_path / "zettels" / "note.md"
        real_file.write_text(minimal_zettel, encoding="utf-8")

        # The parser folds body content under a section keyed on the title
        # ("# Original Title"), not the literal "## Content" heading in the
        # fixture, so that's the heading a section-target edit must address.
        response = client.patch(
            f"/api/zettels/{real_file}",
            json={"field": "# Original Title", "value": "New body text.", "target": "section"},
            headers={"X-Buvis-Token": "test-token"},
        )

        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True

        updated = real_file.read_text(encoding="utf-8")
        assert "New body text." in updated
        assert "Some body text." not in updated
        assert "title: Original Title" in updated

    def test_patch_route_and_patch_action_persist_identical_metadata_change(
        self, client: TestClient, tmp_path: Path, minimal_zettel: str
    ) -> None:
        """PATCH /api/zettels/{path} and POST /api/actions/patch must run the same
        field/value/target through the same underlying command: driving both against
        identical starting files must leave identical files on disk, proving the two
        entry points cannot silently diverge."""
        client.app.state.buvis_token = "test-token"
        route_file = tmp_path / "zettels" / "route_note.md"
        action_file = tmp_path / "zettels" / "action_note.md"
        route_file.write_text(minimal_zettel, encoding="utf-8")
        action_file.write_text(minimal_zettel, encoding="utf-8")

        route_response = client.patch(
            f"/api/zettels/{route_file}",
            json={"field": "title", "value": "New Title"},
            headers={"X-Buvis-Token": "test-token"},
        )
        action_response = client.post(
            "/api/actions/patch",
            json={"file_path": str(action_file), "args": {"field": "title", "value": "New Title"}},
            headers={"X-Buvis-Token": "test-token"},
        )

        assert route_response.status_code == 200
        assert action_response.status_code == 200
        assert route_response.json()["success"] is True
        assert action_response.json()["success"] is True

        route_content = route_file.read_text(encoding="utf-8")
        action_content = action_file.read_text(encoding="utf-8")
        assert route_content == action_content
        assert "title: New Title" in route_content

    def test_patch_route_and_patch_action_persist_identical_section_change(
        self, client: TestClient, tmp_path: Path, minimal_zettel: str
    ) -> None:
        """Same parity guarantee as the metadata case, but for target: "section",
        since section edits take a different branch inside the use case than
        metadata edits do."""
        client.app.state.buvis_token = "test-token"
        route_file = tmp_path / "zettels" / "route_note.md"
        action_file = tmp_path / "zettels" / "action_note.md"
        route_file.write_text(minimal_zettel, encoding="utf-8")
        action_file.write_text(minimal_zettel, encoding="utf-8")
        body = {"field": "# Original Title", "value": "New body text.", "target": "section"}

        route_response = client.patch(
            f"/api/zettels/{route_file}",
            json=body,
            headers={"X-Buvis-Token": "test-token"},
        )
        action_response = client.post(
            "/api/actions/patch",
            json={"file_path": str(action_file), "args": body},
            headers={"X-Buvis-Token": "test-token"},
        )

        assert route_response.status_code == 200
        assert action_response.status_code == 200
        assert route_response.json()["success"] is True
        assert action_response.json()["success"] is True

        route_content = route_file.read_text(encoding="utf-8")
        action_content = action_file.read_text(encoding="utf-8")
        assert route_content == action_content
        assert "New body text." in route_content
        assert "Some body text." not in route_content

    def test_patch_zettel_missing_returns_404(self, client: TestClient, tmp_path: Path) -> None:
        client.app.state.buvis_token = "test-token"
        missing_file = tmp_path / "zettels" / "missing.md"

        with patch("bim.commands.edit_note.edit_note.CommandEditNote") as mock_command:
            response = client.patch(
                f"/api/zettels/{missing_file}",
                json={"field": "title", "value": "New Title"},
                headers={"X-Buvis-Token": "test-token"},
            )

        assert response.status_code == 404
        assert "File not found" in response.json()["detail"]
        mock_command.assert_not_called()

    def test_patch_zettel_failure_returns_422_envelope(self, client: TestClient, tmp_path: Path) -> None:
        client.app.state.buvis_token = "test-token"
        real_file = tmp_path / "zettels" / "note.md"
        real_file.write_text("placeholder", encoding="utf-8")

        with patch("bim.commands.edit_note.edit_note.CommandEditNote") as mock_command:
            mock_command.return_value.execute.return_value = CommandResult(
                success=False,
                error="No changes provided",
            )

            response = client.patch(
                f"/api/zettels/{real_file}",
                json={"field": "title", "value": "New Title"},
                headers={"X-Buvis-Token": "test-token"},
            )

        assert response.status_code == 422
        body = response.json()
        assert body["success"] is False
        assert body["error"] == "No changes provided"

    def test_get_zettel_missing_returns_404(self, client: TestClient, tmp_path: Path) -> None:
        file_path = tmp_path / "zettels" / "missing.md"
        with patch("pathlib.Path.is_file", return_value=False):
            response = client.get(f"/api/zettels/{file_path}")

        assert response.status_code == 404
        assert "File not found" in response.json()["detail"]

    @pytest.mark.parametrize("placement", ["top-level", "nested", "reference"])
    @DATE_RANGE
    def test_serve_note_date_range_returns_422(
        self,
        client: TestClient,
        tmp_path: Path,
        zone: str,
        other_zone: str,
        value: datetime,
        near: datetime,
        message: str,
        placement: str,
    ) -> None:
        def get(when: datetime) -> Any:
            return _get_note(client, tmp_path, _note_repo(_note_fields(placement, near, when)))

        set_naive_timezone(zone)
        expected = _shown_fields(placement, near, near)
        failed = get(value)
        # The note fails as a whole: no partial metadata with the in-range dates.
        assert (failed.status_code, failed.json()) == (422, {"detail": message})
        # The failure leaves the configured zone in place for the next request.
        assert get_naive_timezone().key == zone
        assert _served_fields(get(near)) == expected
        # The same instant fits in another zone, so the configured zone decides.
        set_naive_timezone(other_zone)
        expected = _shown_fields(placement, near, value)
        assert _served_fields(get(value)) == expected

    @pytest.mark.parametrize("error", [TypeError("not a date"), KeyError("unrelated")], ids=["type", "key"])
    def test_serve_note_date_range_handling_lets_other_errors_raise(
        self, client: TestClient, tmp_path: Path, error: Exception
    ) -> None:
        repo = MagicMock()
        repo.find_by_location.return_value.get_data.side_effect = error

        # Only a ValueError becomes a 422; a real bug still raises instead of a 422 with its message.
        with pytest.raises(type(error)):
            _get_note(client, tmp_path, repo)


def _note_fields(placement: str, near: Any, when: Any) -> SimpleNamespace:
    """Note data with `when` at the named placement; `near` sits beside it as an in-range date."""
    metadata: dict[str, Any] = {"title": "Note", "created": near}
    reference: dict[str, Any] = {}
    if placement == "top-level":
        metadata["date"] = when
    elif placement == "nested":
        metadata["log"] = [{"at": near}, {"at": when}]
    else:
        reference["date"] = when
    return SimpleNamespace(metadata=metadata, reference=reference, sections=[], file_path="note.md")


def _shown_fields(placement: str, near: datetime, when: datetime) -> dict[str, Any]:
    """The metadata and reference serve must show, with each date in the configured zone."""
    data = _note_fields(placement, to_naive_timezone(near).isoformat(), to_naive_timezone(when).isoformat())
    return {"metadata": data.metadata, "reference": data.reference}


def _served_fields(response: Any) -> dict[str, Any]:
    assert response.status_code == 200
    body = response.json()
    return {"metadata": body["metadata"], "reference": body["reference"]}


def _note_repo(data: SimpleNamespace) -> MagicMock:
    repo = MagicMock()
    repo.find_by_location.return_value.get_data.return_value = data
    return repo


def _get_note(client: TestClient, tmp_path: Path, repo: MagicMock) -> Any:
    with (
        patch("pathlib.Path.is_file", return_value=True),
        patch("bim.commands.serve._routes.get_repo", return_value=repo),
    ):
        return client.get(f"/api/zettels/{tmp_path / 'zettels' / 'note.md'}")
