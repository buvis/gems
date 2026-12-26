from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx2")

from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)
from buvis.pybase.zettel.naive_timezone import get_naive_timezone, set_naive_timezone, to_naive_timezone
from starlette.requests import Request
from starlette.testclient import TestClient

from tests.tools.bim.date_range_cases import DATE_RANGE
from tests.tools.bim.unreadable_note_helpers import (
    FOREIGN_LOAD_ERRORS,
    MALFORMED_BYTES,
    MALFORMED_OTHER_BYTES,
    READ_ERRORS,
    fail_on_b,
    load_error,
)

GOOD_NOTE = b"---\ntitle: Good Note\n---\n\n# Good Note\n\nBody.\n"
# Valid front matter; the malformed text `id: [1` sits only in the body.
NEAR_MISS_NOTE = b"---\ntitle: Near Miss\n---\n\n# Near Miss\n\nid: [1\ntitle: x\n"
ESCAPING_ERRORS = [p for p in FOREIGN_LOAD_ERRORS if p.id != "keyboard-interrupt"] + [
    # Neighbours of the contract types, so a handler that catches a wider net fails.
    pytest.param(IndexError("x"), id="index"),
    pytest.param(NameError("x"), id="name"),
    pytest.param(ImportError("x"), id="import"),
    pytest.param(NotImplementedError("x"), id="not-implemented"),
    pytest.param(LookupError("x"), id="lookup"),
]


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


def _write_note(tmp_path: Path, name: str, content: bytes) -> Path:
    path = tmp_path / "zettels" / name
    path.write_bytes(content)
    return path


class TestServeUnreadableNote:
    """GET of a note whose front matter does not parse (PRD 00265), on the real repository."""

    def test_get_malformed_note_returns_422_with_loader_message_and_keeps_bytes(
        self, client: TestClient, tmp_path: Path, parser: str
    ) -> None:
        first = _write_note(tmp_path, "a.md", MALFORMED_BYTES)
        second = _write_note(tmp_path, "c.md", MALFORMED_OTHER_BYTES)
        expected = {first: load_error(first), second: load_error(second)}
        # Two different parse errors, so a hardcoded detail cannot satisfy both notes.
        assert expected[first] != expected[second]

        for path, content in ((first, MALFORMED_BYTES), (second, MALFORMED_OTHER_BYTES)):
            response = client.get(f"/api/zettels/{path}")
            assert (response.status_code, response.json()) == (422, {"detail": expected[path]})
            assert path.read_bytes() == content
        assert sorted(p.name for p in (tmp_path / "zettels").iterdir()) == ["a.md", "c.md"]

    def test_get_note_with_malformed_text_only_in_body_returns_200(
        self, client: TestClient, tmp_path: Path, parser: str
    ) -> None:
        path = _write_note(tmp_path, "a.md", NEAR_MISS_NOTE)

        response = client.get(f"/api/zettels/{path}")

        assert response.status_code == 200
        assert response.json()["metadata"]["title"] == "Near Miss"
        assert path.read_bytes() == NEAR_MISS_NOTE

    def test_get_good_note_beside_malformed_note_returns_200(
        self, client: TestClient, tmp_path: Path, parser: str
    ) -> None:
        bad = _write_note(tmp_path, "a.md", MALFORMED_BYTES)
        good = _write_note(tmp_path, "b.md", GOOD_NOTE)
        near_miss = _write_note(tmp_path, "c.md", NEAR_MISS_NOTE)

        titles = {}
        for path in (good, near_miss):
            response = client.get(f"/api/zettels/{path}")
            assert response.status_code == 200
            titles[path.name] = response.json()["metadata"]["title"]

        assert titles == {"b.md": "Good Note", "c.md": "Near Miss"}
        assert bad.read_bytes() == MALFORMED_BYTES

    def test_get_missing_note_beside_malformed_note_keeps_404(
        self, client: TestClient, tmp_path: Path, parser: str
    ) -> None:
        bad = _write_note(tmp_path, "a.md", MALFORMED_BYTES)
        missing = tmp_path / "zettels" / "a.md.bak"

        response = client.get(f"/api/zettels/{missing}")

        assert response.status_code == 404
        assert response.json() == {"detail": f"File not found: {missing}"}
        assert not missing.exists()
        assert bad.read_bytes() == MALFORMED_BYTES

    @pytest.mark.parametrize("error", ESCAPING_ERRORS)
    def test_get_lets_a_non_load_error_raise_instead_of_422(
        self, client: TestClient, tmp_path: Path, error: Exception
    ) -> None:
        good = _write_note(tmp_path, "a.md", GOOD_NOTE)
        failing = _write_note(tmp_path, "b.md", GOOD_NOTE)

        with patch.object(MarkdownZettelRepository, "find_by_location", fail_on_b(error)):
            # The unaffected note still loads through the real repository.
            response = client.get(f"/api/zettels/{good}")
            assert response.status_code == 200
            assert response.json()["metadata"]["title"] == "Good Note"
            # Only OSError/ValueError become a 422; any other error still raises.
            with pytest.raises(type(error)):
                client.get(f"/api/zettels/{failing}")

        assert failing.read_bytes() == GOOD_NOTE

    @pytest.mark.parametrize("error", READ_ERRORS)
    def test_get_note_whose_load_cannot_read_it_returns_422_with_its_message(
        self, client: TestClient, tmp_path: Path, error: Exception
    ) -> None:
        good = _write_note(tmp_path, "a.md", GOOD_NOTE)
        failing = _write_note(tmp_path, "b.md", GOOD_NOTE)

        with patch.object(MarkdownZettelRepository, "find_by_location", fail_on_b(error)):
            assert client.get(f"/api/zettels/{good}").json()["metadata"]["title"] == "Good Note"
            response = client.get(f"/api/zettels/{failing}")

        # Any OSError or ValueError from the load is a 422 with its own message: not a 404, not a 500.
        assert (response.status_code, response.json()) == (422, {"detail": str(error)})
        assert failing.read_bytes() == GOOD_NOTE

    def test_get_lets_keyboard_interrupt_from_the_load_raise(self, client: TestClient, tmp_path: Path) -> None:
        from bim.commands.serve._routes import get_zettel

        failing = _write_note(tmp_path, "b.md", GOOD_NOTE)
        request = Request({"type": "http", "app": client.app})

        # The TestClient portal turns a KeyboardInterrupt into CancelledError and stops,
        # so the handler runs directly: the interrupt must leave it as itself, not a 422.
        with (
            patch.object(MarkdownZettelRepository, "find_by_location", fail_on_b(KeyboardInterrupt())),
            pytest.raises(KeyboardInterrupt),
        ):
            asyncio.run(get_zettel(str(failing), request))

        assert failing.read_bytes() == GOOD_NOTE

    @pytest.mark.parametrize("error", [OSError("denied"), ValueError("bad data")], ids=["oserror", "value"])
    def test_get_lets_an_error_after_the_load_raise_instead_of_422(
        self, client: TestClient, tmp_path: Path, error: Exception
    ) -> None:
        repo = MagicMock()
        repo.find_by_location.return_value.get_data.side_effect = error

        # Only the load is guarded; the same error types from get_data() still raise.
        with pytest.raises(type(error), match=str(error)):
            _get_note(client, tmp_path, repo)

    def test_get_lets_a_malformed_section_raise_instead_of_422(self, client: TestClient, tmp_path: Path) -> None:
        data = SimpleNamespace(metadata={}, reference={}, sections=[("Heading", "Body", "extra")], file_path="note.md")

        # A ValueError while building the response is a bug, not an unreadable note.
        with pytest.raises(ValueError, match="unpack"):
            _get_note(client, tmp_path, _note_repo(data))
