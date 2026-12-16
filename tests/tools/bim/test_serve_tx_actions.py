from __future__ import annotations

import asyncio
import importlib
import inspect
import os
import subprocess
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx2")

import bim.dependencies
from bim.dependencies import build_tx_command, get_tiromex_paths, get_tx_backend
from bim.settings import BimSettings
from bim.shared.llm import LLMConfigError
from buvis.pybase.result import CommandResult
from starlette.testclient import TestClient

TOKEN = "test-token"
VERBS = ["status", "validate", "ingest", "maintain"]
TX_CLASSES = {
    "status": ("bim.commands.tx.status", "CommandTxStatus"),
    "validate": ("bim.commands.tx.validate", "CommandTxValidate"),
    "ingest": ("bim.commands.tx.ingest", "CommandTxIngest"),
    "maintain": ("bim.commands.tx.maintain", "CommandTxMaintain"),
}
# (verb, args) that run each command for real on the vault fixture.
REAL_CASES = [
    ("status", {}),
    ("validate", {}),
    ("maintain", {"dry_run": True}),
    ("ingest", {"dry_run": True}),
]
NOT_LOADED = CommandResult(success=False, error="bim settings are not loaded").to_dict()
FOLDERS = {"tiromex": ("20260411150000", "Run 2026-04-11"), "tx-journal": ("20260512090000", "Run 2026-05-12")}


@dataclass(frozen=True)
class Vault:
    root: Path
    zettelkasten: Path
    mirror: Path


@dataclass
class Built:
    """Every construction of one tx command class and the thread each ``execute`` ran on."""

    result: CommandResult
    calls: list[dict[str, Any]] = field(default_factory=list)
    threads: list[int] = field(default_factory=list)


def _run_note(note_id: str, title: str) -> str:
    stamp = f"{note_id[0:4]}-{note_id[4:6]}-{note_id[6:8]}T{note_id[8:10]}:{note_id[10:12]}:{note_id[12:14]}+02:00"
    return (
        f'---\nid: {note_id}\ntitle: "{title}"\ndate: {stamp}\ntags: []\ntype: tx-run\n'
        f"publish: false\nprocessed: false\n---\n\n# {title}\n\nProcessed one source.\n"
    )


@pytest.fixture
def vault(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Vault:
    """A git vault ``vault/notes`` with two tiromex folders and a mirror with two old sources."""
    for name in list(os.environ):
        if name.upper().startswith("BUVIS_BIM_"):
            monkeypatch.delenv(name, raising=False)
    base = tmp_path.resolve()
    for name, var in (("home", "HOME"), ("state", "XDG_STATE_HOME"), ("config", "BUVIS_CONFIG_DIR")):
        (base / name).mkdir()
        monkeypatch.setenv(var, str(base / name))
    root = base / "vault"
    zettelkasten = root / "notes"
    for folder, (note_id, title) in FOLDERS.items():
        (zettelkasten / folder).mkdir(parents=True)
        (zettelkasten / folder / f"{note_id}.md").write_text(_run_note(note_id, title), encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    mirror = base / "mirror-git"
    for repo in ("alpha", "beta"):
        source = mirror / repo / f"{repo}-source.md"
        source.parent.mkdir(parents=True)
        source.write_text(f"# {repo}\n", encoding="utf-8")
        os.utime(source, (1_600_000_000, 1_600_000_000))
    return Vault(root=root, zettelkasten=zettelkasten, mirror=mirror)


def _command_backend(*, unattended: bool) -> dict[str, Any]:
    return {"kind": "command", "argv": ["/bin/false"], "unattended": unattended}


def _settings(vault: Vault, **extra: Any) -> BimSettings:
    values: dict[str, Any] = {
        "path_zettelkasten": str(vault.zettelkasten),
        "mirrors": {"git": str(vault.mirror)},
        "tx": {"backend": "alpha"},
        "llm": {"alpha": _command_backend(unattended=True)},
    }
    return BimSettings(**{**values, **extra})


@contextmanager
def _serve(vault: Vault, **create_kwargs: Any) -> Iterator[TestClient]:
    from bim.commands.serve._app import create_app

    with (
        patch("bim.commands.serve._app.start_watcher", new_callable=AsyncMock),
        patch("bim.commands.serve._app.stop_watcher", new_callable=AsyncMock),
    ):
        app = create_app(default_directory=str(vault.zettelkasten), archive_directory="archive", **create_kwargs)
        with TestClient(app, base_url="http://127.0.0.1") as client:
            client.app.state.buvis_token = TOKEN
            yield client


def _post(
    client: TestClient, verb: str, args: dict[str, Any] | None = None, *, file_path: str = "", **extra: Any
) -> Any:
    headers = extra.pop("headers", {"X-Buvis-Token": TOKEN})
    body = {"file_path": file_path, "args": args or {}, "row": extra.pop("row", {})}
    return client.post(f"/api/actions/tx_{verb}", json=body, headers=headers)


def _record(monkeypatch: pytest.MonkeyPatch, verb: str, result: CommandResult | None = None) -> Built:
    """Replace a tx command class with a subclass that records its arguments and returns a canned result."""
    module_name, class_name = TX_CLASSES[verb]
    module = importlib.import_module(module_name)
    real: Any = getattr(module, class_name)
    signature = inspect.signature(real)
    built = Built(result=result or CommandResult(success=True, output=f"recorded {verb}"))

    class Recording(real):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            bound = signature.bind(*args, **kwargs)
            bound.apply_defaults()
            built.calls.append(dict(bound.arguments))
            super().__init__(*args, **kwargs)

        def execute(self) -> CommandResult:
            built.threads.append(threading.get_ident())
            return built.result

    monkeypatch.setattr(module, class_name, Recording)
    monkeypatch.setattr(bim.dependencies, class_name, Recording, raising=False)
    return built


def _record_all(monkeypatch: pytest.MonkeyPatch) -> dict[str, Built]:
    return {verb: _record(monkeypatch, verb) for verb in VERBS}


@dataclass(frozen=True)
class FakeBackend:
    name: str


def _fake_backends(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Replace the tx backend builder so no LLM backend is ever built; return the names asked for."""
    asked: list[str] = []

    def fake(settings: BimSettings, name: str | None = None) -> FakeBackend:
        chosen = name or settings.tx.backend
        asked.append(chosen)
        return FakeBackend(chosen)

    monkeypatch.setattr(bim.dependencies, "get_tx_backend", fake)
    return asked


def _vault_snapshot(vault: Vault) -> dict[str, bytes]:
    return {
        str(p.relative_to(vault.root)): p.read_bytes()
        for p in vault.root.rglob("*")
        if p.is_file() and ".git" not in p.relative_to(vault.root).parts
    }


class TestTxQuerySpec:
    def test_query_list_includes_the_bundled_tx_spec_beside_inbox(self, vault: Vault) -> None:
        from bim.commands.serve._routes import BUNDLED_QUERY_DIR

        with _serve(vault, bim_settings=_settings(vault)) as client:
            queries = client.get("/api/queries").json()["queries"]

        assert Path(queries["tx"]).resolve() == (BUNDLED_QUERY_DIR / "tx.yaml").resolve()
        assert "inbox" in queries
        assert "tx_status" not in queries

    def test_tx_spec_declares_the_four_tx_actions_with_their_own_handlers_at_scope_both(self, vault: Vault) -> None:
        from bim.commands.serve._actions import ACTION_HANDLERS

        with _serve(vault, bim_settings=_settings(vault)) as client:
            response = client.get("/api/queries/tx")

        assert response.status_code == 200
        spec = response.json()
        actions = {a["name"]: a for a in spec["actions"]}
        assert len(spec["actions"]) == 4
        assert {name: (a["handler"], a["scope"]) for name, a in actions.items()} == {
            f"tx_{verb}": (f"tx_{verb}", "both") for verb in VERBS
        }
        for action in actions.values():
            assert isinstance(action["label"], str) and action["label"].strip()
            assert action["handler"] in ACTION_HANDLERS
        for verb in ("ingest", "maintain"):
            confirm = actions[f"tx_{verb}"]["confirm"]
            assert isinstance(confirm, str) and confirm.strip()
        assert spec["dashboard"]["title"].strip()
        assert "file_path" in [c["field"] for c in spec["columns"]]

    def test_tx_spec_executes_on_a_vault(self, vault: Vault) -> None:
        with _serve(vault, bim_settings=_settings(vault)) as client:
            response = client.post("/api/queries/tx/exec", headers={"X-Buvis-Token": TOKEN})

        assert response.status_code == 200
        body = response.json()
        assert body["count"] == len(body["rows"])
        assert sorted(a["name"] for a in body["actions"]) == sorted(f"tx_{verb}" for verb in VERBS)


class TestTxActionsRunTheCommands:
    @pytest.mark.parametrize("folder", list(FOLDERS))
    @pytest.mark.parametrize(("verb", "args"), REAL_CASES, ids=[c[0] for c in REAL_CASES])
    def test_tx_action_returns_the_same_envelope_as_build_tx_command(
        self, vault: Vault, verb: str, args: dict[str, Any], folder: str
    ) -> None:
        settings = _settings(vault, tiromex_folder=folder)

        with _serve(vault, bim_settings=settings) as client:
            response = _post(client, verb, args)
        command = build_tx_command(verb, settings, args)
        assert not isinstance(command, CommandResult)
        expected = command.execute().to_dict()

        assert expected["success"] is True
        assert response.status_code == 200
        assert response.json() == expected
        assert set(response.json()) == set(CommandResult(success=True).to_dict())

    @pytest.mark.parametrize("folder", list(FOLDERS))
    def test_tx_status_prints_the_dashboard_of_the_configured_folder_only(self, vault: Vault, folder: str) -> None:
        other = next(name for name in FOLDERS if name != folder)

        with _serve(vault, bim_settings=_settings(vault, tiromex_folder=folder)) as client:
            body = _post(client, "status").json()

        assert body["success"] is True
        assert str(vault.zettelkasten / folder) in body["output"]
        assert str(vault.zettelkasten / other) not in body["output"]

    def test_tx_maintain_dry_run_writes_nothing_in_the_vault(self, vault: Vault) -> None:
        before = _vault_snapshot(vault)

        with _serve(vault, bim_settings=_settings(vault)) as client:
            response = _post(client, "maintain", {"dry_run": True})

        assert response.status_code == 200
        assert response.json()["metadata"]["dry_run"] is True
        assert _vault_snapshot(vault) == before

    @pytest.mark.parametrize("with_mirror", [True, False], ids=["two-sources", "no-mirror"])
    def test_tx_ingest_dry_run_lists_the_selection_and_writes_nothing(self, vault: Vault, with_mirror: bool) -> None:
        settings = _settings(vault, mirrors={"git": str(vault.mirror)} if with_mirror else {})
        before = _vault_snapshot(vault)

        with _serve(vault, bim_settings=settings) as client:
            response = _post(client, "ingest", {"dry_run": True})

        body = response.json()
        assert response.status_code == 200
        assert body["success"] is True
        output = body["output"] or ""
        assert ("alpha-source.md" in output, "beta-source.md" in output) == (with_mirror, with_mirror)
        assert _vault_snapshot(vault) == before

    @pytest.mark.parametrize("verb", VERBS)
    def test_tx_handler_awaits_run_in_threadpool_with_the_command_execute(self, vault: Vault, verb: str) -> None:
        from bim.commands.serve import _actions

        handler = getattr(_actions, f"handle_tx_{verb}")
        real = getattr(importlib.import_module(TX_CLASSES[verb][0]), TX_CLASSES[verb][1])
        pooled = CommandResult(success=True, output=f"pooled {verb}", metadata={"verb": verb})
        state = SimpleNamespace(bim_settings=_settings(vault))
        args = {"dry_run": True} if verb in {"ingest", "maintain"} else {}

        with patch("bim.commands.serve._actions.run_in_threadpool", new_callable=AsyncMock) as pool:
            pool.return_value = pooled
            result = asyncio.run(handler("/etc", args, state))

        assert _actions.ACTION_HANDLERS[f"tx_{verb}"] is handler
        assert result == pooled.to_dict()
        pool.assert_awaited_once()
        bound = pool.await_args.args[0]
        assert bound.__name__ == "execute"
        assert isinstance(bound.__self__, real)

    @pytest.mark.parametrize("verb", VERBS)
    def test_tx_handler_runs_the_command_off_the_event_loop_thread(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch, verb: str
    ) -> None:
        from bim.commands.serve._actions import ACTION_HANDLERS

        built = _record(monkeypatch, verb)
        state = SimpleNamespace(bim_settings=_settings(vault))

        async def call() -> tuple[dict[str, Any], int]:
            return await ACTION_HANDLERS[f"tx_{verb}"]("", {"dry_run": True}, state), threading.get_ident()

        result, loop_thread = asyncio.run(call())

        assert result == built.result.to_dict()
        assert len(built.calls) == 1
        assert len(built.threads) == 1
        assert built.threads[0] != loop_thread


class TestTxActionArgs:
    LLM = {"alpha": _command_backend(unattended=True)}

    @pytest.mark.parametrize(
        ("verb", "args"),
        [
            ("maintain", {"dry_run": "yes"}),
            ("maintain", {"dry_run": 1}),
            ("ingest", {"dry_run": 0}),
            ("ingest", {"backend": 5}),
            ("ingest", {"backend": ["alpha"]}),
            ("ingest", {"backend": "alph"}),
            ("ingest", {"backend": "alphas"}),
            ("ingest", {"backend": "claude-cli"}),
            ("ingest", {"max_sources": 0}),
            ("ingest", {"max_sources": 101}),
            ("ingest", {"max_sources": True}),
            ("ingest", {"max_sources": "3"}),
            ("ingest", {"max_sources": 2.0}),
            ("ingest", {"dry_run": True, "max_sources": 101}),
        ],
    )
    def test_bad_args_return_a_failed_result_and_construct_nothing(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch, verb: str, args: dict[str, Any]
    ) -> None:
        built, asked = _record_all(monkeypatch), _fake_backends(monkeypatch)
        settings = _settings(vault)

        with _serve(vault, bim_settings=settings) as client:
            response = _post(client, verb, args)

        body = response.json()
        assert response.status_code == 422
        assert body["success"] is False
        assert isinstance(body["error"], str) and body["error"].strip()
        assert body == build_tx_command(verb, settings, args).to_dict()
        assert asked == []
        assert all(b.calls == [] for b in built.values())

    @pytest.mark.parametrize("max_sources", [1, 100, 7])
    def test_max_sources_in_range_reaches_the_ingest_limits(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch, max_sources: int
    ) -> None:
        built = _record(monkeypatch, "ingest")

        with _serve(vault, bim_settings=_settings(vault)) as client:
            response = _post(client, "ingest", {"dry_run": True, "max_sources": max_sources})

        assert response.status_code == 200
        assert response.json() == built.result.to_dict()
        [call] = built.calls
        assert call["limits"].max_sources == max_sources

    @pytest.mark.parametrize(("backend", "llm"), [("alpha", LLM), ("claude", LLM), ("beta", {"beta": LLM["alpha"]})])
    def test_backend_name_reaches_the_tx_backend_builder(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch, backend: str, llm: dict[str, Any]
    ) -> None:
        built, asked = _record(monkeypatch, "ingest"), _fake_backends(monkeypatch)

        with _serve(vault, bim_settings=_settings(vault, llm=llm)) as client:
            response = _post(client, "ingest", {"backend": backend})

        assert response.status_code == 200
        assert asked == [backend]
        [call] = built.calls
        assert call["backend"] == FakeBackend(backend)
        assert call["dry_run"] is False

    @pytest.mark.parametrize("dry_run", [True, False])
    @pytest.mark.parametrize("verb", ["maintain", "ingest"])
    def test_dry_run_reaches_maintain_and_ingest(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch, verb: str, dry_run: bool
    ) -> None:
        built = _record(monkeypatch, verb)
        _fake_backends(monkeypatch)

        with _serve(vault, bim_settings=_settings(vault)) as client:
            response = _post(client, verb, {"dry_run": dry_run})

        assert response.status_code == 200
        [call] = built.calls
        assert call["dry_run"] is dry_run

    def test_backend_template_is_resolved_from_the_row_before_validation(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        built, asked = _record(monkeypatch, "ingest"), _fake_backends(monkeypatch)

        with _serve(vault, bim_settings=_settings(vault)) as client:
            response = _post(client, "ingest", {"backend": "{engine}"}, row={"engine": "alpha"})

        assert response.status_code == 200
        assert asked == ["alpha"]
        assert len(built.calls) == 1

    @pytest.mark.parametrize("verb", VERBS)
    def test_unknown_and_root_choosing_keys_are_ignored(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch, verb: str
    ) -> None:
        built = _record_all(monkeypatch)
        _fake_backends(monkeypatch)
        settings = _settings(vault)
        args = {"dry_run": True, "path": "/etc", "root": "/", "tiromex_folder": "../evil", "timeout": 0}
        args |= {"json": "x", "colour": "red"}

        with _serve(vault, bim_settings=settings) as client:
            response = _post(client, verb, args)

        assert response.status_code == 200
        assert response.json() == built[verb].result.to_dict()
        [call] = built[verb].calls
        assert call["paths"] == get_tiromex_paths(settings)
        assert all(b.calls == [] for name, b in built.items() if name != verb)


class TestTxActionFailures:
    @pytest.mark.parametrize("unattended", [False, True])
    def test_unsafe_generic_backend_becomes_a_failed_result_not_an_exception(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch, unattended: bool
    ) -> None:
        built = _record(monkeypatch, "ingest")
        settings = _settings(vault, llm={"cli": _command_backend(unattended=unattended)})

        with _serve(vault, bim_settings=settings) as client:
            response = _post(client, "ingest", {"backend": "cli"})

        if unattended:
            assert response.status_code == 200
            assert len(built.calls) == 1
            return
        with pytest.raises(LLMConfigError) as raised:
            get_tx_backend(settings, "cli")
        assert response.status_code == 422
        assert response.json() == CommandResult(success=False, error=str(raised.value)).to_dict()
        assert built.calls == []

    @pytest.mark.parametrize("folder", ["../tiromex", "a/b"])
    @pytest.mark.parametrize("verb", VERBS)
    def test_bad_tiromex_folder_setting_becomes_a_failed_result(self, vault: Vault, verb: str, folder: str) -> None:
        settings = _settings(vault, tiromex_folder=folder)
        args = {"dry_run": True} if verb in {"ingest", "maintain"} else {}
        with pytest.raises(ValueError) as raised:
            get_tiromex_paths(settings)

        with _serve(vault, bim_settings=settings) as client:
            response = _post(client, verb, args)

        assert response.status_code == 422
        assert response.json() == CommandResult(success=False, error=str(raised.value)).to_dict()


class TestTxActionsSettings:
    def test_create_app_keeps_the_passed_settings_object(self, vault: Vault) -> None:
        from bim.commands.serve._security import AppState

        settings = _settings(vault)

        with _serve(vault, bim_settings=settings) as client:
            assert client.app.state.bim_settings is settings
        assert AppState(default_directory="x", archive_directory=None).bim_settings is None
        assert AppState(default_directory="x", archive_directory=None, bim_settings=settings).bim_settings is settings

    def test_create_app_without_settings_loads_the_server_config(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("BUVIS_BIM_PATH_ZETTELKASTEN", str(vault.zettelkasten))
        monkeypatch.setenv("BUVIS_BIM_TIROMEX_FOLDER", "tx-journal")

        with _serve(vault) as client:
            loaded = client.app.state.bim_settings
            body = _post(client, "status").json()

        assert isinstance(loaded, BimSettings)
        assert (loaded.path_zettelkasten, loaded.tiromex_folder) == (str(vault.zettelkasten), "tx-journal")
        assert body["success"] is True
        assert str(vault.zettelkasten / "tx-journal") in body["output"]

    def test_failed_config_load_leaves_no_settings_and_every_tx_action_refuses(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        built = _record_all(monkeypatch)
        monkeypatch.setenv("BUVIS_BIM_ID_NAIVE_TIMEZONE", "Mars/Olympus_Mons")
        config_file = Path(os.environ["BUVIS_CONFIG_DIR"]) / "buvis-bim.yaml"
        config_file.write_text("id_naive_timezone: Mars/Olympus_Mons\n", encoding="utf-8")

        with _serve(vault) as client:
            assert client.app.state.bim_settings is None
            responses = {verb: _post(client, verb, {"dry_run": True}) for verb in VERBS}

        for response in responses.values():
            assert response.status_code == 422
            assert response.json() == NOT_LOADED
        assert all(b.calls == [] for b in built.values())

    @pytest.mark.parametrize("state", [SimpleNamespace(), SimpleNamespace(bim_settings=None)], ids=["absent", "none"])
    @pytest.mark.parametrize("verb", VERBS)
    def test_tx_handler_without_settings_returns_not_loaded_and_builds_nothing(
        self, monkeypatch: pytest.MonkeyPatch, verb: str, state: SimpleNamespace
    ) -> None:
        from bim.commands.serve._actions import ACTION_HANDLERS

        built = _record_all(monkeypatch)

        result = asyncio.run(ACTION_HANDLERS[f"tx_{verb}"]("note.md", {"dry_run": True}, state))

        assert result == NOT_LOADED
        assert all(b.calls == [] for b in built.values())

    @pytest.mark.parametrize("verb", ["status", "validate"])
    @pytest.mark.parametrize("file_path", ["/etc/passwd", "../../x", "OUTSIDE", ""])
    def test_file_path_is_ignored_and_never_selects_the_root(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch, verb: str, file_path: str
    ) -> None:
        built = _record(monkeypatch, verb)
        settings = _settings(vault, tiromex_folder="tx-journal")
        if file_path == "OUTSIDE":
            file_path = str(vault.root.parent / "elsewhere" / "tiromex" / "n.md")

        with _serve(vault, bim_settings=settings) as client:
            response = _post(client, verb, file_path=file_path)

        assert response.status_code == 200
        assert response.json() == built.result.to_dict()
        [call] = built.calls
        assert call["paths"] == get_tiromex_paths(settings)


class TestTxActionsSecurity:
    @pytest.mark.parametrize(
        "headers", [{}, {"X-Buvis-Token": "test-tokenX"}, {"X-Buvis-Token": "test-toke"}], ids=["none", "long", "short"]
    )
    @pytest.mark.parametrize("verb", VERBS)
    def test_tx_action_without_the_right_token_returns_401(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch, verb: str, headers: dict[str, str]
    ) -> None:
        built = _record_all(monkeypatch)

        with _serve(vault, bim_settings=_settings(vault)) as client:
            response = _post(client, verb, {"dry_run": True}, headers=headers)

        assert response.status_code == 401
        assert all(b.calls == [] for b in built.values())

    @pytest.mark.parametrize("name", ["tx_statu", "tx_statuses", "tx", "tx_schedule"])
    def test_near_miss_tx_action_name_is_still_unknown(self, vault: Vault, name: str) -> None:
        with _serve(vault, bim_settings=_settings(vault)) as client:
            response = client.post(
                f"/api/actions/{name}",
                json={"file_path": "", "args": {}, "row": {}},
                headers={"X-Buvis-Token": TOKEN},
            )

        assert response.status_code == 404
        assert "Unknown action" in response.json()["detail"]

    def test_patch_action_still_rejects_a_path_outside_the_vault(self, vault: Vault) -> None:
        with (
            _serve(vault, bim_settings=_settings(vault)) as client,
            patch("bim.commands.serve._actions.get_repo") as mock_get_repo,
        ):
            response = client.post(
                "/api/actions/patch",
                json={"file_path": "/etc/passwd", "args": {}, "row": {}},
                headers={"X-Buvis-Token": TOKEN},
            )

        assert response.status_code == 403
        mock_get_repo.assert_not_called()
