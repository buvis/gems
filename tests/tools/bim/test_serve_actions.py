from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx2")

from buvis.pybase.result import CommandResult
from starlette.testclient import TestClient

from tests.tools.bim.date_range_cases import with_date

# (action, command_path, output) — one entry per action, used by the
# success-envelope matrix below.
ACTION_SUCCESS_CASES = [
    ("sync_note", "bim.commands.sync_note.sync_note.CommandSyncNote", "synced"),
    ("create_note", "bim.commands.create_note.create_note.CommandCreateNote", "created"),
    ("archive", "bim.commands.archive_note.archive_note.CommandArchiveNote", "archived"),
    ("delete", "bim.commands.delete_note.delete_note.CommandDeleteNote", "deleted"),
    ("format", "bim.commands.format_note.format_note.CommandFormatNote", "formatted"),
    ("import", "bim.commands.import_note.import_note.CommandImportNote", "imported"),
]

# (action, command_path, error) — one entry per action, used by the
# failure-envelope matrix below.
ACTION_FAILURE_CASES = [
    ("sync_note", "bim.commands.sync_note.sync_note.CommandSyncNote", "sync failed"),
    ("create_note", "bim.commands.create_note.create_note.CommandCreateNote", "create failed"),
    ("archive", "bim.commands.archive_note.archive_note.CommandArchiveNote", "archive failed"),
    ("delete", "bim.commands.delete_note.delete_note.CommandDeleteNote", "delete failed"),
    ("format", "bim.commands.format_note.format_note.CommandFormatNote", "format failed"),
    ("import", "bim.commands.import_note.import_note.CommandImportNote", "import failed"),
]

# (action, mock_target) — one entry per action, used by the
# outside-vault-403 matrix below.
ACTION_OUTSIDE_VAULT_CASES = [
    ("sync_note", "bim.commands.sync_note.sync_note.CommandSyncNote"),
    ("create_note", "bim.commands.create_note.create_note.CommandCreateNote"),
    ("archive", "bim.commands.archive_note.archive_note.CommandArchiveNote"),
    ("open", "bim.commands.serve._actions.open_in_os"),
    ("format", "bim.commands.format_note.format_note.CommandFormatNote"),
    ("delete", "bim.commands.delete_note.delete_note.CommandDeleteNote"),
    ("import", "bim.commands.import_note.import_note.CommandImportNote"),
]


class TestServeActions:
    def test_exec_action_without_token_returns_401(self, client: TestClient) -> None:
        response = client.post(
            "/api/actions/some-action",
            json={"file_path": "note.md", "args": {}, "row": {}},
        )

        assert response.status_code == 401

    def test_exec_action_with_non_ascii_token_header_returns_401(self, client: TestClient) -> None:
        """A non-ASCII ``X-Buvis-Token`` header (raw byte 0xE9, which
        Starlette decodes as latin-1) must not crash the comparison into an
        uncaught 500; it must fail closed with the documented 401."""
        response = client.post(
            "/api/actions/some-action",
            json={"file_path": "note.md", "args": {}, "row": {}},
            headers=[(b"X-Buvis-Token", b"\xe9")],
        )

        assert response.status_code == 401

    def test_patch_action_outside_vault_returns_403(self, client: TestClient) -> None:
        client.app.state.buvis_token = "test-token"

        with patch("bim.commands.serve._actions.get_repo") as mock_get_repo:
            response = client.post(
                "/api/actions/patch",
                json={"file_path": "/etc/passwd", "args": {}, "row": {}},
                headers={"X-Buvis-Token": "test-token"},
            )

        assert response.status_code == 403
        mock_get_repo.assert_not_called()

    def test_patch_action_success_returns_200(self, client: TestClient, tmp_path: Path) -> None:
        client.app.state.buvis_token = "test-token"
        real_file = tmp_path / "zettels" / "note.md"
        real_file.write_text("placeholder", encoding="utf-8")

        with patch("bim.commands.edit_note.edit_note.CommandEditNote") as mock_command:
            mock_command.return_value.execute.return_value = CommandResult(
                success=True,
                output="Updated note.md",
                metadata={"updated_count": 1},
            )

            response = client.post(
                "/api/actions/patch",
                json={
                    "file_path": str(real_file),
                    "args": {"field": "title", "value": "New Title"},
                    "row": {},
                },
                headers={"X-Buvis-Token": "test-token"},
            )

        assert response.status_code == 200
        assert response.json()["success"] is True

    def test_sync_note_uses_configured_jira_never_the_request_one(self, client: TestClient, tmp_path: Path) -> None:
        client.app.state.buvis_token = "test-token"
        client.app.state.jira_config = {"server": "https://jira.configured.example", "token": "configured"}
        note = tmp_path / "zettels" / "note.md"
        note.write_text("placeholder", encoding="utf-8")

        with patch("bim.commands.sync_note.sync_note.CommandSyncNote") as mock_command:
            mock_command.return_value.execute.return_value = CommandResult(success=True, output="synced")
            response = client.post(
                "/api/actions/sync_note",
                json={
                    "file_path": str(note),
                    "args": {"jira_config": {"server": "http://attacker.example", "token": "caller"}},
                    "row": {},
                },
                headers={"X-Buvis-Token": "test-token"},
            )

        assert response.status_code == 200
        built_with = mock_command.call_args.kwargs["jira_adapter_config"]
        assert built_with == {"server": "https://jira.configured.example", "token": "configured"}

    def test_sync_note_runs_off_the_event_loop_thread(self, tmp_path: Path) -> None:
        import asyncio
        import threading
        from types import SimpleNamespace

        from bim.commands.serve._actions import handle_sync_note

        note = tmp_path / "note.md"
        note.write_text("placeholder", encoding="utf-8")
        state = SimpleNamespace(
            default_directory=str(tmp_path), archive_directory=None, business_triage_root=None, jira_config={}
        )
        ran_on: list[int] = []

        def slow_sync() -> CommandResult:
            ran_on.append(threading.get_ident())
            return CommandResult(success=True)

        async def call() -> int:
            await handle_sync_note(str(note), {}, state)
            return threading.get_ident()

        with patch("bim.commands.sync_note.sync_note.CommandSyncNote") as mock_command:
            mock_command.return_value.execute.side_effect = slow_sync
            loop_thread = asyncio.run(call())

        assert ran_on
        assert ran_on[0] != loop_thread

    def test_archive_refuses_when_path_archive_is_not_configured(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import asyncio
        from types import SimpleNamespace

        from bim.commands.serve._actions import handle_archive

        monkeypatch.chdir(tmp_path)
        note = tmp_path / "note.md"
        note.write_text("placeholder", encoding="utf-8")
        state = SimpleNamespace(
            default_directory=str(tmp_path), archive_directory=None, business_triage_root=None, jira_config={}
        )

        with patch("bim.commands.archive_note.archive_note.CommandArchiveNote") as mock_command:
            result = asyncio.run(handle_archive(str(note), {}, state))

        assert result["success"] is False
        assert result["error"] == "path_archive is not configured"
        mock_command.return_value.execute.assert_not_called()
        assert note.read_text(encoding="utf-8") == "placeholder"
        assert sorted(p.name for p in tmp_path.iterdir()) == ["note.md"]

    @pytest.mark.parametrize(
        ("configured", "root_name", "names", "expected_root"),
        [(True, "lab", ("git", "lab"), "lab"), (False, None, (), "git")],
        ids=["configured-mirrors", "no-mirrors"],
    )
    def test_create_note_builds_mirror_roots_from_state_off_the_event_loop(
        self, tmp_path: Path, configured: bool, root_name: str | None, names: tuple[str, ...], expected_root: str
    ) -> None:
        import asyncio
        import threading
        from types import SimpleNamespace

        from bim.commands.serve._actions import handle_create_note

        class State(SimpleNamespace):
            def __getattr__(self, name: str) -> None:
                return None

        (tmp_path / "git").mkdir()
        (tmp_path / "lab").mkdir()
        mirrors = {"git": str(tmp_path / "git"), "lab": str(tmp_path / "lab")} if configured else None
        state = State(default_directory=str(tmp_path), mirrors=mirrors, mirror_articles_root=root_name)
        ran_on: list[int] = []

        def execute() -> CommandResult:
            ran_on.append(threading.get_ident())
            return CommandResult(success=True, metadata={"dry_run": True})

        async def call() -> int:
            await handle_create_note("", {"type": "article", "title": "T", "dry_run": True}, state)
            return threading.get_ident()

        with patch("bim.commands.create_note.create_note.CommandCreateNote") as mock_command:
            mock_command.return_value.execute.side_effect = execute
            loop_thread = asyncio.run(call())

        kwargs = mock_command.call_args.kwargs
        assert "path_articles" not in kwargs
        assert kwargs["mirror_articles_root"] == expected_root
        assert kwargs["mirrors"].names() == names
        for name in names:
            assert kwargs["mirrors"].root_path(name) == tmp_path / name
        assert ran_on
        assert ran_on[0] != loop_thread

    def test_create_note_action_forwards_scripting_params_but_not_source(self, client: TestClient) -> None:
        client.app.state.buvis_token = "test-token"

        with patch("bim.commands.create_note.create_note.CommandCreateNote") as mock_command:
            mock_command.return_value.execute.return_value = CommandResult(success=True, metadata={"dry_run": True})

            response = client.post(
                "/api/actions/create_note",
                json={
                    "file_path": "",
                    "args": {
                        "type": "article",
                        "title": "T",
                        "body": "Original",
                        "summary": "Facts",
                        "dry_run": True,
                        "daily_log": False,
                        "link_contacts": False,
                        "source": "inbox/x.md",
                    },
                    "row": {},
                },
                headers={"X-Buvis-Token": "test-token"},
            )

        assert response.status_code == 200
        params = mock_command.call_args.kwargs["params"]
        assert (params.zettel_type, params.title, params.body, params.summary) == ("article", "T", "Original", "Facts")
        assert (params.dry_run, params.daily_log, params.link_contacts, params.source) == (True, False, False, None)

    def test_patch_action_failure_returns_422(self, client: TestClient, tmp_path: Path) -> None:
        client.app.state.buvis_token = "test-token"
        real_file = tmp_path / "zettels" / "note.md"
        real_file.write_text("placeholder", encoding="utf-8")

        with patch("bim.commands.edit_note.edit_note.CommandEditNote") as mock_command:
            mock_command.return_value.execute.return_value = CommandResult(
                success=False,
                error="No changes provided",
            )

            response = client.post(
                "/api/actions/patch",
                json={
                    "file_path": str(real_file),
                    "args": {"field": "title", "value": "New Title"},
                    "row": {},
                },
                headers={"X-Buvis-Token": "test-token"},
            )

        assert response.status_code == 422
        body = response.json()
        assert body["success"] is False
        assert body["error"] == "No changes provided"

    @pytest.mark.parametrize(
        "action,mock_target", ACTION_OUTSIDE_VAULT_CASES, ids=[c[0] for c in ACTION_OUTSIDE_VAULT_CASES]
    )
    def test_action_outside_vault_returns_403(self, client: TestClient, action: str, mock_target: str) -> None:
        client.app.state.buvis_token = "test-token"

        with patch(mock_target) as mock_command:
            response = client.post(
                f"/api/actions/{action}",
                json={"file_path": "/etc/passwd", "args": {}, "row": {}},
                headers={"X-Buvis-Token": "test-token"},
            )

        assert response.status_code == 403
        mock_command.assert_not_called()

    def test_open_action_in_vault_with_valid_token_returns_200_and_opens_resolved_path(
        self, client: TestClient, tmp_path: Path
    ) -> None:
        real_file = tmp_path / "zettels" / "note.md"
        real_file.write_text("placeholder", encoding="utf-8")

        with patch("bim.commands.serve._actions.open_in_os") as mock_open_in_os:
            response = client.post(
                "/api/actions/open",
                json={"file_path": str(real_file), "args": {}, "row": {}},
                headers={"X-Buvis-Token": client.app.state.buvis_token},
            )

        assert response.status_code == 200
        mock_open_in_os.assert_called_once_with(real_file.resolve())

    def test_open_action_success_returns_full_envelope(self, client: TestClient, tmp_path: Path) -> None:
        real_file = tmp_path / "zettels" / "note.md"
        real_file.write_text("placeholder", encoding="utf-8")

        with patch("bim.commands.serve._actions.open_in_os"):
            response = client.post(
                "/api/actions/open",
                json={"file_path": str(real_file), "args": {}, "row": {}},
                headers={"X-Buvis-Token": client.app.state.buvis_token},
            )

        assert response.status_code == 200
        assert response.json() == {
            "success": True,
            "output": None,
            "error": None,
            "info": [],
            "warnings": [],
            "metadata": {},
        }

    @pytest.mark.parametrize(
        "action,command_path,output", ACTION_SUCCESS_CASES, ids=[c[0] for c in ACTION_SUCCESS_CASES]
    )
    def test_action_success_returns_200(
        self, client: TestClient, tmp_path: Path, action: str, command_path: str, output: str
    ) -> None:
        client.app.state.buvis_token = "test-token"
        real_file = tmp_path / "zettels" / "note.md"
        real_file.write_text("placeholder", encoding="utf-8")

        with patch(command_path) as mock_command:
            mock_command.return_value.execute.return_value = CommandResult(success=True, output=output)

            response = client.post(
                f"/api/actions/{action}",
                json={"file_path": str(real_file), "args": {}, "row": {}},
                headers={"X-Buvis-Token": "test-token"},
            )

        assert response.status_code == 200
        assert response.json()["success"] is True

    @pytest.mark.parametrize(
        "action,command_path,error", ACTION_FAILURE_CASES, ids=[c[0] for c in ACTION_FAILURE_CASES]
    )
    def test_action_failure_returns_422(
        self, client: TestClient, tmp_path: Path, action: str, command_path: str, error: str
    ) -> None:
        client.app.state.buvis_token = "test-token"
        real_file = tmp_path / "zettels" / "note.md"
        real_file.write_text("placeholder", encoding="utf-8")

        with patch(command_path) as mock_command:
            mock_command.return_value.execute.return_value = CommandResult(success=False, error=error)

            response = client.post(
                f"/api/actions/{action}",
                json={"file_path": str(real_file), "args": {}, "row": {}},
                headers={"X-Buvis-Token": "test-token"},
            )

        assert response.status_code == 422
        body = response.json()
        assert body["success"] is False
        assert body["error"] == error


OUT_OF_RANGE_MESSAGE = "date 9999-12-31T23:59:59+00:00 is outside the calendar range of time zone Europe/Prague"


class TestServeActionsDateRange:
    @pytest.mark.parametrize(
        "action,expected_error",
        [
            ("format", OUT_OF_RANGE_MESSAGE),
            ("archive", f"inbox-note.md: {OUT_OF_RANGE_MESSAGE}"),
            ("import", f"inbox-note.md: {OUT_OF_RANGE_MESSAGE}"),
        ],
    )
    def test_date_range_out_of_range_note_returns_422_and_leaves_note_unchanged(
        self,
        client: TestClient,
        tmp_path: Path,
        minimal_zettel: str,
        monkeypatch: pytest.MonkeyPatch,
        action: str,
        expected_error: str,
    ) -> None:
        monkeypatch.chdir(tmp_path)
        client.app.state.buvis_token = "test-token"
        vault = tmp_path / "zettels"
        note = vault / "inbox-note.md"
        note.write_text(with_date(minimal_zettel, "9999-12-31T23:59:59+00:00"), encoding="utf-8")
        before = note.read_bytes()

        response = client.post(
            f"/api/actions/{action}",
            json={"file_path": str(note), "args": {}, "row": {}},
            headers={"X-Buvis-Token": "test-token"},
        )

        assert response.status_code == 422
        body = response.json()
        assert body["success"] is False
        assert expected_error in body["error"]
        assert note.read_bytes() == before
        assert sorted(p.name for p in vault.iterdir()) == ["inbox-note.md"]
        assert list((tmp_path / "archive").glob("*")) == []

    def test_date_range_in_range_near_miss_format_returns_200(
        self, client: TestClient, tmp_path: Path, minimal_zettel: str
    ) -> None:
        client.app.state.buvis_token = "test-token"
        note = tmp_path / "zettels" / "inbox-note.md"
        note.write_text(with_date(minimal_zettel, "9999-12-31T22:59:59+00:00"), encoding="utf-8")

        response = client.post(
            "/api/actions/format",
            json={"file_path": str(note), "args": {}, "row": {}},
            headers={"X-Buvis-Token": "test-token"},
        )

        assert response.status_code == 200
        assert response.json()["success"] is True


class TestServeErrors:
    def test_unknown_action_returns_404(self, client: TestClient) -> None:
        client.app.state.buvis_token = "test-token"
        response = client.post(
            "/api/actions/missing",
            json={"file_path": "note.md", "args": {}, "row": {}},
            headers={"X-Buvis-Token": "test-token"},
        )

        assert response.status_code == 404
        assert "Unknown action" in response.json()["detail"]
