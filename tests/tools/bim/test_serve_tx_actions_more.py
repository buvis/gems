from __future__ import annotations

import asyncio
import importlib
import json
import os
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx2")

from bim.dependencies import get_mirror_roots, get_tiromex_paths
from buvis.pybase.result import CommandResult

from tests.tools.bim.test_serve_tx_actions import (
    FOLDERS,
    TX_CLASSES,
    VERBS,
    Vault,
    _fake_backends,
    _make_vault,
    _post,
    _record,
    _record_all,
    _run_note,
    _serve,
    _settings,
)

# (verb, args) for every way a handler runs its command, real runs included.
OFF_LOOP_CASES = [
    ("status", {}),
    ("validate", {}),
    ("maintain", {"dry_run": True}),
    ("maintain", {"dry_run": False}),
    ("ingest", {"dry_run": True}),
    ("ingest", {"dry_run": False}),
]
OFF_LOOP_IDS = [f"{verb}-{args.get('dry_run', '-')}" for verb, args in OFF_LOOP_CASES]
TX = {"backend": "alpha", "source_timeout_seconds": 77, "max_sources_per_run": 9}


@pytest.fixture
def vault(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Vault:
    return _make_vault(tmp_path, monkeypatch)


def _roots(mirrors: Any) -> dict[str, Path | None]:
    """A comparable view of a ``MirrorRoots`` (it has no ``__eq__``)."""
    return {name: mirrors.root_path(name) for name in mirrors.names()}


def _elsewhere(vault: Vault) -> Path:
    """A second vault-like tree outside the configured one, holding a tiromex note."""
    other = vault.root.parent / "elsewhere"
    note = other / "tiromex" / "n.md"
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(_run_note("20260601080000", "Hostile run"), encoding="utf-8")
    return other


def _ignored_args(case: str, vault: Vault) -> dict[str, Any]:
    if case == "unknown":
        return {"path": "/etc", "root": "/", "tiromex_folder": "../evil", "timeout": 0, "json": "x", "colour": "red"}
    other = _elsewhere(vault)
    return {
        "path": str(other / "tiromex" / "n.md"),
        "timeout": 5,
        "tiromex_folder": "tiromex",
        "path_zettelkasten": str(other),
        "mirrors": {"evil": str(other)},
    }


def _assert_configured_roots(verb: str, call: dict[str, Any], settings: Any) -> None:
    assert call["paths"] == get_tiromex_paths(settings)
    if verb in {"status", "ingest"}:
        assert _roots(call["mirrors"]) == _roots(get_mirror_roots(settings))


class TestTxActionsOffTheLoop:
    @pytest.mark.parametrize(("verb", "args"), OFF_LOOP_CASES, ids=OFF_LOOP_IDS)
    def test_tx_handler_awaits_run_in_threadpool_with_the_command_execute(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch, verb: str, args: dict[str, Any]
    ) -> None:
        from bim.commands.serve import _actions

        asked = _fake_backends(monkeypatch)
        handler = getattr(_actions, f"handle_tx_{verb}")
        real = getattr(importlib.import_module(TX_CLASSES[verb][0]), TX_CLASSES[verb][1])
        pooled = CommandResult(success=True, output=f"pooled {verb}", metadata={"args": dict(args)})
        state = SimpleNamespace(bim_settings=_settings(vault))

        with patch("bim.commands.serve._actions.run_in_threadpool", new_callable=AsyncMock) as pool:
            pool.return_value = pooled
            result = asyncio.run(handler("/etc", args, state))

        assert _actions.ACTION_HANDLERS[f"tx_{verb}"] is handler
        assert result == pooled.to_dict()
        pool.assert_awaited_once()
        bound = pool.await_args.args[0]
        assert bound.__name__ == "execute"
        assert isinstance(bound.__self__, real)
        assert asked == (["alpha"] if (verb, args.get("dry_run")) == ("ingest", False) else [])

    @pytest.mark.parametrize(("verb", "args"), OFF_LOOP_CASES, ids=OFF_LOOP_IDS)
    def test_tx_handler_runs_the_command_off_the_event_loop_thread(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch, verb: str, args: dict[str, Any]
    ) -> None:
        from bim.commands.serve._actions import ACTION_HANDLERS

        built = _record(monkeypatch, verb)
        _fake_backends(monkeypatch)
        state = SimpleNamespace(bim_settings=_settings(vault))

        async def call() -> tuple[dict[str, Any], int]:
            return await ACTION_HANDLERS[f"tx_{verb}"]("", args, state), threading.get_ident()

        result, loop_thread = asyncio.run(call())

        assert result == built.result.to_dict()
        [construction] = built.calls
        assert len(built.threads) == 1
        assert built.threads[0] != loop_thread
        if "dry_run" in args:
            assert construction["dry_run"] is args["dry_run"]


class TestTxActionsIgnoreRootChoosingInput:
    @pytest.mark.parametrize("case", ["unknown", "root-choosing"])
    @pytest.mark.parametrize("verb", VERBS)
    def test_unknown_and_root_choosing_keys_are_ignored(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch, verb: str, case: str
    ) -> None:
        built = _record_all(monkeypatch)
        _fake_backends(monkeypatch)
        settings = _settings(vault, tiromex_folder="tx-journal", tx=TX)
        args = {"dry_run": True, **_ignored_args(case, vault)}

        with _serve(vault, bim_settings=settings) as client:
            response = _post(client, verb, args)

        assert response.status_code == 200
        assert response.json() == built[verb].result.to_dict()
        [call] = built[verb].calls
        _assert_configured_roots(verb, call, settings)
        if verb == "ingest":
            assert call["path"] is None
            assert call["limits"].timeout_seconds == settings.tx.source_timeout_seconds == 77
            assert call["limits"].max_sources == settings.tx.max_sources_per_run == 9
        assert all(b.calls == [] for name, b in built.items() if name != verb)

    @pytest.mark.parametrize("file_path", ["/etc/passwd", "../../x", "OUTSIDE_MD", ""])
    @pytest.mark.parametrize("verb", VERBS)
    def test_file_path_is_ignored_and_never_selects_the_root(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch, verb: str, file_path: str
    ) -> None:
        built = _record(monkeypatch, verb)
        settings = _settings(vault, tiromex_folder="tx-journal")
        if file_path == "OUTSIDE_MD":
            file_path = str(_elsewhere(vault) / "tiromex" / "n.md")

        with _serve(vault, bim_settings=settings) as client:
            response = _post(client, verb, {"dry_run": True}, file_path=file_path)

        assert response.status_code == 200
        assert response.json() == built.result.to_dict()
        [call] = built.calls
        _assert_configured_roots(verb, call, settings)


class TestTxActionsLazyConfigFile:
    @pytest.mark.parametrize("folder", list(FOLDERS))
    def test_create_app_without_settings_loads_the_config_file(self, vault: Vault, folder: str) -> None:
        config = {"path_zettelkasten": str(vault.zettelkasten), "tiromex_folder": folder}
        config_file = Path(os.environ["BUVIS_CONFIG_DIR"]) / "buvis-bim.yaml"
        config_file.write_text(json.dumps(config), encoding="utf-8")
        other = next(name for name in FOLDERS if name != folder)

        with _serve(vault) as client:
            loaded = client.app.state.bim_settings
            body = _post(client, "status").json()

        assert (loaded.path_zettelkasten, loaded.tiromex_folder) == (str(vault.zettelkasten), folder)
        assert body["success"] is True
        assert str(vault.zettelkasten / folder) in body["output"]
        assert str(vault.zettelkasten / other) not in body["output"]


class TestTxActionsHostAndOrigin:
    @pytest.mark.parametrize("host", ["evil.example", "127.0.0.1.evil.example", "localhost.evil.example"])
    def test_tx_action_with_a_foreign_host_returns_400_and_builds_nothing(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch, host: str
    ) -> None:
        built = _record_all(monkeypatch)

        with _serve(vault, bim_settings=_settings(vault)) as client:
            response = _post(client, "status", headers={"Host": host, "X-Buvis-Token": "test-token"})

        assert response.status_code == 400
        assert all(b.calls == [] for b in built.values())

    @pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
    def test_tx_action_with_a_loopback_host_runs(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch, host: str
    ) -> None:
        built = _record(monkeypatch, "status")

        with _serve(vault, bim_settings=_settings(vault)) as client:
            response = _post(client, "status", headers={"Host": host, "X-Buvis-Token": "test-token"})

        assert response.status_code == 200
        assert len(built.calls) == 1

    @pytest.mark.parametrize(
        "headers",
        [
            {"Origin": "http://evil.example"},
            {"Origin": "null"},
            {"Origin": "https://127.0.0.1"},
            {"Sec-Fetch-Site": "cross-site"},
        ],
        ids=["evil-origin", "null-origin", "https-origin", "cross-site-fetch"],
    )
    def test_remote_browser_auth_rejects_a_cross_origin_tx_mutation(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch, headers: dict[str, str]
    ) -> None:
        built = _record_all(monkeypatch)

        with _serve(vault, token=None, host="0.0.0.0", bim_settings=_settings(vault)) as client:
            client.auth = ("bim", client.app.state.buvis_token)
            response = _post(client, "maintain", {"dry_run": True}, headers={"X-Buvis-Token": "", **headers})

        assert response.status_code == 403
        assert all(b.calls == [] for b in built.values())

    def test_remote_browser_auth_allows_a_same_origin_tx_mutation(
        self, vault: Vault, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        built = _record(monkeypatch, "maintain")

        with _serve(vault, token=None, host="0.0.0.0", bim_settings=_settings(vault)) as client:
            client.auth = ("bim", client.app.state.buvis_token)
            headers = {"X-Buvis-Token": "", "Origin": "http://127.0.0.1"}
            response = _post(client, "maintain", {"dry_run": True}, headers=headers)

        assert response.status_code == 200
        [call] = built.calls
        assert call["dry_run"] is True
