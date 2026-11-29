"""CLI tests for ``bim tx ingest``: backend resolution, option values and adapter smoke runs.

Every test runs the real ``bim`` Click group through ``CliRunner`` against the scratch vault
from ``conftest.py``, made a git repository under ``tmp_path``. Backends are stub scripts
under ``tmp_path`` (the ``command`` kind) or a faked ``requests.post`` (the HTTP kinds);
no test reaches a model or the network.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
import requests
from bim.cli import cli
from bim.commands.tx.shared.lock import tx_lock
from bim.commands.tx.shared.paths import resolve_tiromex
from bim.commands.tx.shared.payload import IngestPayload
from bim.commands.tx.shared.state import load_records
from bim.commands.tx.shared.validator import validate_tiromex
from bim.settings import BimSettings
from bim.shared.llm.base import wire_schema
from bim.shared.llm.claude import ClaudeBackend
from click.testing import CliRunner, Result

from tests.tools.bim.tx.fixtures.ingest import (
    IngestBed,
    citing,
    draft,
    git,
    git_env,
    head,
    make_ingest_bed,
    write_source,
)

if TYPE_CHECKING:
    from tests.tools.bim.tx.conftest import TxVault

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
END = "\n<<END-OF-REQUEST>>\n"
SCHEMA_JSON = json.dumps(wire_schema(IngestPayload))


@pytest.fixture(autouse=True)
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in git_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    for name in IDENTITY_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def bed(tmp_path: Path, tx_vault: TxVault) -> IngestBed:
    return make_ingest_bed(resolve_tiromex(tx_vault.zettelkasten, "tiromex"), tmp_path.resolve() / "mirror-git")


def invoke(*args: str) -> Result:
    """Run ``bim <args>`` in process."""
    return CliRunner().invoke(cli, list(args), catch_exceptions=False)


def flat(text: str) -> str:
    """Drop all whitespace, so Rich line wrapping cannot hide a match."""
    return "".join(text.split())


def configure(vault: TxVault, bed: IngestBed, llm: dict[str, Any] | None = None, **extra: Any) -> None:
    """Write ``buvis-bim.yaml`` (JSON is valid YAML) with the bed's mirror root and ``llm`` entries."""
    config: dict[str, Any] = {"mirrors": {"git": str(bed.mirror), **extra.pop("mirrors", {})}, **extra}
    if llm is not None:
        config["llm"] = llm
    (vault.config_dir / "buvis-bim.yaml").write_text(json.dumps(config), encoding="utf-8")


def settled(bed: IngestBed, rel: str, text: str, *, age: float = 3600) -> str:
    """Write a mirror source ``age`` seconds old (default: past the settle window); return its citation."""
    write_source(bed.mirror, rel, text, time.time() - age)
    return f"mirror:git/{rel}"


def stub_backend(tmp_path: Path, name: str, reply: dict[str, Any], *, exit_code: int = 0) -> dict[str, Any]:
    """Write an executable script that logs its stdin and prints ``reply``; return its ``llm`` entry."""
    script = tmp_path / "bin" / name
    script.parent.mkdir(parents=True, exist_ok=True)
    log = tmp_path / "calls" / f"{name}.log"
    script.write_text(
        f"#!{sys.executable}\n"
        "import pathlib, sys\n"
        f"log = pathlib.Path({str(log)!r})\n"
        "log.parent.mkdir(parents=True, exist_ok=True)\n"
        "with log.open('a', encoding='utf-8') as handle:\n"
        f"    handle.write(sys.stdin.read() + {END!r})\n"
        f"sys.stdout.write({json.dumps(reply)!r})\n"
        f"sys.exit({exit_code})\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    return {"kind": "command", "argv": [str(script)], "unattended": True}


def backend_calls(tmp_path: Path, name: str) -> list[str]:
    """Every request text the stub ``name`` received, in call order."""
    log = tmp_path / "calls" / f"{name}.log"
    if not log.exists():
        return []
    return log.read_text(encoding="utf-8").split(END)[:-1]


def state_files(vault: TxVault) -> list[Path]:
    return sorted(vault.state_home.rglob("sources-*.json"))


def _reply(title: str) -> dict[str, Any]:
    return {"notes": [draft(title, f"{title} is what the source argues.")]}


def _titles(bed: IngestBed, citation: str) -> list[str]:
    return sorted(snap.note.data.metadata["title"] for snap in citing(bed.paths, citation).values())


class _Response:
    status_code = 200

    def __init__(self, data: bytes) -> None:
        self.headers: dict[str, str] = {}
        self._data = data

    def raise_for_status(self) -> None:
        return None

    def iter_content(self, chunk_size: int) -> list[bytes]:
        return [self._data]

    def close(self) -> None:
        return None


class FakeTransport:
    """Stands in for ``requests.post``: records each call and answers with a chat envelope."""

    def __init__(self, kind: str, payload: dict[str, Any]) -> None:
        self.kind = kind
        self.payload = payload
        self.calls: list[dict[str, Any]] = []

    def post(self, url: str, **kwargs: Any) -> _Response:
        self.calls.append({"url": url, "body": kwargs["json"], "timeout": kwargs["timeout"]})
        content = json.dumps(self.payload)
        message = {"role": "assistant", "content": content}
        envelope = {"message": message} if self.kind == "ollama" else {"choices": [{"message": message}]}
        return _Response(json.dumps(envelope).encode())


def _http_entry(kind: str) -> dict[str, Any]:
    return {"kind": kind, "endpoint": "http://127.0.0.1:9/", "model": f"model-{kind}"}


class TestIngestCliHelp:
    def test_cli_tx_help_lists_ingest_and_ingest_help_lists_its_options(self) -> None:
        group = invoke("tx", "--help")
        command = invoke("tx", "ingest", "--help")

        assert group.exit_code == 0
        listed = [line.split()[0] for line in group.stdout.splitlines() if line.startswith("  ") and line.split()]
        assert "ingest" in listed
        assert command.exit_code == 0
        for option in ("--backend", "--max-sources", "--timeout", "--dry-run", "PATH"):
            assert option in command.stdout


class TestIngestCliBackend:
    @pytest.mark.parametrize(
        ("args", "setting", "chosen"),
        [
            (["--backend", "beta"], None, "beta"),
            (["--backend", "alpha"], "beta", "alpha"),
            ([], "beta", "beta"),
            ([], "alpha", "alpha"),
        ],
    )
    def test_cli_backend_option_wins_and_the_tx_backend_setting_is_the_default(
        self,
        tmp_path: Path,
        tx_vault: TxVault,
        bed: IngestBed,
        monkeypatch: pytest.MonkeyPatch,
        args: list[str],
        setting: str | None,
        chosen: str,
    ) -> None:
        llm = {name: stub_backend(tmp_path, name, _reply(f"Drafted by {name}")) for name in ("alpha", "beta")}
        configure(tx_vault, bed, llm)
        if setting is not None:
            monkeypatch.setenv("BUVIS_BIM_TX__BACKEND", setting)
        citation = settled(bed, "a.md", "Alpha source.\n")

        result = invoke("tx", "ingest", *args)

        assert result.exit_code == 0, result.output
        other = "beta" if chosen == "alpha" else "alpha"
        assert len(backend_calls(tmp_path, chosen)) == 1
        assert backend_calls(tmp_path, other) == []
        assert _titles(bed, citation) == [f"Drafted by {chosen}"]

    @pytest.mark.parametrize(("unattended", "refused"), [(False, True), (True, False)])
    def test_cli_command_backend_runs_only_with_its_unattended_opt_in(
        self, tmp_path: Path, tx_vault: TxVault, bed: IngestBed, unattended: bool, refused: bool
    ) -> None:
        entry = {**stub_backend(tmp_path, "stub", _reply("Opted in")), "unattended": unattended}
        configure(tx_vault, bed, {"stub": entry})
        citation = settled(bed, "a.md", "Alpha source.\n")
        base = head(bed.top)

        result = invoke("tx", "ingest", "--backend", "stub")

        if refused:
            assert result.exit_code == 1
            assert flat("cannot run unattended") in flat(result.output)
            assert backend_calls(tmp_path, "stub") == []
            assert head(bed.top) == base
            assert state_files(tx_vault) == []
        else:
            assert result.exit_code == 0, result.output
            assert len(backend_calls(tmp_path, "stub")) == 1
            assert _titles(bed, citation) == ["Opted in"]

    @pytest.mark.parametrize(
        ("args", "pinned", "known"),
        [
            ([], False, True),
            (["--backend", "claude"], False, True),
            (["--backend", "claude"], True, True),
            ([], True, True),
            (["--backend", "codex"], False, False),
        ],
    )
    def test_cli_claude_needs_no_llm_entry_but_other_names_do(
        self,
        tmp_path: Path,
        tx_vault: TxVault,
        bed: IngestBed,
        monkeypatch: pytest.MonkeyPatch,
        args: list[str],
        pinned: bool,
        known: bool,
    ) -> None:
        seen: list[tuple[str, list[str]]] = []

        def fake_complete(
            backend: ClaudeBackend, request: Any, schema: Any, *, timeout: float, model: str | None = None
        ) -> Any:
            seen.append((backend.name, backend.argv(schema, model)))
            return schema.model_validate(_reply("Drafted by claude"))

        monkeypatch.setattr(ClaudeBackend, "complete", fake_complete)
        llm = {"stub": stub_backend(tmp_path, "stub", _reply("Drafted by stub"))}
        if pinned:
            llm["claude"] = {"kind": "claude", "model": "claude-pinned-model"}
        configure(tx_vault, bed, llm)
        citation = settled(bed, "a.md", "Alpha source.\n")

        result = invoke("tx", "ingest", *args)

        assert backend_calls(tmp_path, "stub") == []
        if not known:
            assert result.exit_code == 1
            assert flat("unknown LLM backend 'codex'") in flat(result.output)
            assert seen == []
            return
        assert result.exit_code == 0, result.output
        ((name, argv),) = seen
        assert name == "claude"
        model = argv[argv.index("--model") + 1] if "--model" in argv else None
        assert model == ("claude-pinned-model" if pinned else None)
        assert _titles(bed, citation) == ["Drafted by claude"]

    @pytest.mark.parametrize("setting", ["alpha", "beta"])
    def test_cli_get_tx_backend_defaults_to_the_tx_backend_setting_and_a_name_overrides_it(
        self, tmp_path: Path, tx_vault: TxVault, setting: str
    ) -> None:
        from bim.dependencies import get_tx_backend

        llm = {name: stub_backend(tmp_path, name, {"notes": []}) for name in ("alpha", "beta")}
        settings = BimSettings(llm=llm, tx={"backend": setting})
        other = "beta" if setting == "alpha" else "alpha"

        assert get_tx_backend(settings).name == setting
        assert get_tx_backend(settings, other).name == other


class TestIngestCliLimits:
    @pytest.mark.parametrize(
        ("args", "setting", "taken"),
        [
            (["--max-sources", "1"], None, 1),
            ([], "1", 1),
            (["--max-sources", "2"], "1", 2),
            ([], None, 2),
        ],
    )
    def test_cli_max_sources_caps_the_run_and_defaults_to_the_setting(
        self,
        tmp_path: Path,
        tx_vault: TxVault,
        bed: IngestBed,
        monkeypatch: pytest.MonkeyPatch,
        args: list[str],
        setting: str | None,
        taken: int,
    ) -> None:
        configure(tx_vault, bed, {"stub": stub_backend(tmp_path, "stub", {"notes": []})})
        if setting is not None:
            monkeypatch.setenv("BUVIS_BIM_TX__MAX_SOURCES_PER_RUN", setting)
        alpha = settled(bed, "a.md", "Alpha source.\n")
        beta = settled(bed, "b.md", "Beta source.\n")

        result = invoke("tx", "ingest", "--backend", "stub", *args)

        assert result.exit_code == 0, result.output
        assert len(backend_calls(tmp_path, "stub")) == taken
        assert set(load_records(bed.paths)) == ({alpha} if taken == 1 else {alpha, beta})
        output = flat(result.output)
        assert flat(f"committed: {alpha}") in output
        assert (flat(f"deferred: {beta}") in output) is (taken == 1)
        assert (flat(f"committed: {beta}") in output) is (taken == 2)

    @pytest.mark.parametrize(
        ("args", "setting", "seconds"),
        [(["--timeout", "7"], None, 7), ([], "44", 44), (["--timeout", "7"], "44", 7), ([], None, 900)],
    )
    def test_cli_timeout_reaches_the_backend_and_defaults_to_the_setting(
        self,
        tx_vault: TxVault,
        bed: IngestBed,
        monkeypatch: pytest.MonkeyPatch,
        args: list[str],
        setting: str | None,
        seconds: int,
    ) -> None:
        transport = FakeTransport("openai", {"notes": []})
        monkeypatch.setattr(requests, "post", transport.post)
        configure(tx_vault, bed, {"local": _http_entry("openai")})
        if setting is not None:
            monkeypatch.setenv("BUVIS_BIM_TX__SOURCE_TIMEOUT_SECONDS", setting)
        settled(bed, "a.md", "Alpha source.\n")

        result = invoke("tx", "ingest", "--backend", "local", *args)

        assert result.exit_code == 0, result.output
        assert [call["timeout"] for call in transport.calls] == [seconds]


class TestIngestCliPathAndResult:
    def test_cli_explicit_path_ingests_only_that_source(
        self, tmp_path: Path, tx_vault: TxVault, bed: IngestBed
    ) -> None:
        configure(tx_vault, bed, {"stub": stub_backend(tmp_path, "stub", _reply("Beta only"))})
        alpha = settled(bed, "a.md", "ALPHA-TEXT.\n")
        beta = settled(bed, "b.md", "BETA-TEXT.\n")

        result = invoke("tx", "ingest", "--backend", "stub", str(bed.mirror / "b.md"))

        assert result.exit_code == 0, result.output
        (request,) = backend_calls(tmp_path, "stub")
        assert "BETA-TEXT" in request
        assert "ALPHA-TEXT" not in request
        assert set(load_records(bed.paths)) == {beta}
        assert citing(bed.paths, alpha) == {}

    @pytest.mark.parametrize(("exit_code", "ok"), [(3, False), (0, True)])
    def test_cli_exit_code_follows_the_result(
        self, tmp_path: Path, tx_vault: TxVault, bed: IngestBed, exit_code: int, ok: bool
    ) -> None:
        stub = stub_backend(tmp_path, "stub", _reply("Lands when the stub succeeds"), exit_code=exit_code)
        configure(tx_vault, bed, {"stub": stub})
        alpha = settled(bed, "a.md", "Alpha source.\n")
        beta = settled(bed, "b.md", "Beta source.\n")

        result = invoke("tx", "ingest", "--backend", "stub")

        output = flat(result.output)
        assert len(backend_calls(tmp_path, "stub")) == 2
        if ok:
            assert result.exit_code == 0, result.output
            assert flat(f"committed: {alpha}") in output
            assert flat(f"committed: {beta}") in output
            assert "failed" not in output
        else:
            assert result.exit_code == 1
            assert flat("2 source(s) failed") in output
            assert flat(f"failed: {alpha}") in output
            assert flat(f"failed: {beta}") in output
            assert load_records(bed.paths) == {}

    def test_cli_held_lock_is_reported_as_a_warning_and_does_no_work(
        self, tmp_path: Path, tx_vault: TxVault, bed: IngestBed
    ) -> None:
        configure(tx_vault, bed, {"stub": stub_backend(tmp_path, "stub", _reply("Never drafted"))})
        settled(bed, "a.md", "Alpha source.\n")
        base = head(bed.top)

        with tx_lock(bed.paths):
            result = invoke("tx", "ingest", "--backend", "stub")

        assert result.exit_code == 0, result.output
        assert flat("another bim tx run holds the lock") in flat(result.output)
        assert backend_calls(tmp_path, "stub") == []
        assert head(bed.top) == base
        assert state_files(tx_vault) == []

    def test_cli_dry_run_with_a_path_lists_only_that_source(
        self, tmp_path: Path, tx_vault: TxVault, bed: IngestBed
    ) -> None:
        configure(tx_vault, bed, {"stub": stub_backend(tmp_path, "stub", _reply("Never drafted"))})
        alpha = settled(bed, "a.md", "Alpha source.\n")
        beta = settled(bed, "b.md", "Beta source.\n")

        result = invoke("tx", "ingest", "--dry-run", str(bed.mirror / "b.md"))

        assert result.exit_code == 0, result.output
        output = flat(result.stdout)
        assert flat(f"would ingest: {beta}") in output
        assert flat(alpha) not in output
        assert backend_calls(tmp_path, "stub") == []
        assert state_files(tx_vault) == []

    @pytest.mark.parametrize(
        ("settle", "ingested", "settling"),
        [(None, ["a.md"], ["fresh.md"]), ("0", ["a.md", "fresh.md"], []), ("120", [], ["a.md", "fresh.md"])],
    )
    def test_cli_dry_run_follows_the_settle_window_setting(
        self,
        tmp_path: Path,
        tx_vault: TxVault,
        bed: IngestBed,
        monkeypatch: pytest.MonkeyPatch,
        settle: str | None,
        ingested: list[str],
        settling: list[str],
    ) -> None:
        configure(tx_vault, bed, {"stub": stub_backend(tmp_path, "stub", _reply("Never drafted"))})
        if settle is not None:
            monkeypatch.setenv("BUVIS_BIM_TX__MIRROR_SETTLE_MINUTES", settle)
        settled(bed, "a.md", "Alpha source.\n")
        settled(bed, "fresh.md", "Fresh source.\n", age=60)

        result = invoke("tx", "ingest", "--dry-run")

        assert result.exit_code == 0, result.output
        output = flat(result.stdout)
        for rel in ("a.md", "fresh.md"):
            assert (flat(f"would ingest: mirror:git/{rel}") in output) is (rel in ingested)
            assert (flat(f"settling: mirror:git/{rel}") in output) is (rel in settling)
        assert backend_calls(tmp_path, "stub") == []


class TestIngestCliAdapterSmoke:
    @pytest.mark.parametrize(("name", "email"), [("Cli Tess", "cli@example.org"), ("Ada Tx", "ada@vault.test")])
    def test_cli_command_backend_ingests_a_source_and_receives_the_strict_schema(
        self, tmp_path: Path, tx_vault: TxVault, bed: IngestBed, monkeypatch: pytest.MonkeyPatch, name: str, email: str
    ) -> None:
        configure(tx_vault, bed, {"stub": stub_backend(tmp_path, "stub", _reply("Commands can draft notes"))})
        monkeypatch.setenv("BUVIS_BIM_TX__GIT_IDENTITY_NAME", name)
        monkeypatch.setenv("BUVIS_BIM_TX__GIT_IDENTITY_EMAIL", email)
        citation = settled(bed, "a.md", "SMOKE-SOURCE-TEXT about evidence.\n")
        base = head(bed.top)

        result = invoke("tx", "ingest", "--backend", "stub")

        assert result.exit_code == 0, result.output
        assert flat(f"committed: {citation}") in flat(result.output)
        (request,) = backend_calls(tmp_path, "stub")
        assert SCHEMA_JSON in request
        assert citation in request
        assert "SMOKE-SOURCE-TEXT" in request
        assert _titles(bed, citation) == ["Commands can draft notes"]
        assert validate_tiromex(bed.paths, max_body_lines=60) == []
        authors = git(bed.top, "log", "--format=%an|%ae", f"{base}..HEAD").stdout.splitlines()
        assert authors == [f"{name}|{email}"]

    @pytest.mark.parametrize("kind", ["ollama", "openai"])
    def test_cli_http_backend_ingests_a_source_and_receives_the_strict_schema(
        self, tx_vault: TxVault, bed: IngestBed, monkeypatch: pytest.MonkeyPatch, kind: str
    ) -> None:
        transport = FakeTransport(kind, _reply(f"Drafted over {kind}"))
        monkeypatch.setattr(requests, "post", transport.post)
        configure(tx_vault, bed, {"near": _http_entry("openai"), kind: _http_entry(kind)})
        citation = settled(bed, "a.md", "HTTP-SOURCE-TEXT about frames.\n")

        result = invoke("tx", "ingest", "--backend", kind)

        assert result.exit_code == 0, result.output
        (call,) = transport.calls
        path = "/api/chat" if kind == "ollama" else "/v1/chat/completions"
        assert call["url"] == f"http://127.0.0.1:9{path}"
        body = call["body"]
        assert body["model"] == f"model-{kind}"
        prompt = body["messages"][-1]["content"]
        assert SCHEMA_JSON in prompt
        assert citation in prompt
        assert "HTTP-SOURCE-TEXT" in prompt
        if kind == "openai":
            assert body["response_format"]["json_schema"]["schema"] == wire_schema(IngestPayload)
        else:
            assert body["format"] == "json"
        assert _titles(bed, citation) == [f"Drafted over {kind}"]

    @pytest.mark.parametrize(("limit", "fits"), [("1", False), ("40", True)])
    def test_cli_max_zettel_body_lines_setting_bounds_the_drafted_body(
        self, tmp_path: Path, tx_vault: TxVault, bed: IngestBed, monkeypatch: pytest.MonkeyPatch, limit: str, fits: bool
    ) -> None:
        long_body = {**draft("Long bodies need room", "Bodies can run long."), "body": "One.\n\nTwo.\n\nThree.\n"}
        configure(tx_vault, bed, {"stub": stub_backend(tmp_path, "stub", {"notes": [long_body]})})
        monkeypatch.setenv("BUVIS_BIM_TX__MAX_ZETTEL_BODY_LINES", limit)
        citation = settled(bed, "a.md", "Alpha source.\n")

        result = invoke("tx", "ingest", "--backend", "stub")

        assert backend_calls(tmp_path, "stub") != []
        output = flat(result.output)
        if fits:
            assert result.exit_code == 0, result.output
            assert flat(f"committed: {citation}") in output
            assert _titles(bed, citation) == ["Long bodies need room"]
            return
        assert result.exit_code == 1
        assert flat(f"failed: {citation}") in output
        assert flat("exceeds max") in output
        assert citing(bed.paths, citation) == {}
        assert load_records(bed.paths) == {}


class TestStatusCliSources:
    @pytest.mark.parametrize(
        ("settle", "line"),
        [
            (None, "sources: 2 pending, 1 settling, 0 moves, 0 ambiguous (not on host: books)"),
            ("0", "sources: 3 pending, 0 settling, 0 moves, 0 ambiguous (not on host: books)"),
            ("120", "sources: 0 pending, 3 settling, 0 moves, 0 ambiguous (not on host: books)"),
        ],
    )
    def test_cli_status_reads_mirror_roots_and_settle_window_from_config(
        self, tx_vault: TxVault, bed: IngestBed, monkeypatch: pytest.MonkeyPatch, settle: str | None, line: str
    ) -> None:
        configure(tx_vault, bed, mirrors={"books": None})
        if settle is not None:
            monkeypatch.setenv("BUVIS_BIM_TX__MIRROR_SETTLE_MINUTES", settle)
        settled(bed, "a.md", "Alpha source.\n")
        settled(bed, "b.md", "Beta source.\n")
        settled(bed, "c.md", "Fresh source.\n", age=60)

        result = invoke("tx", "status")

        assert result.exit_code == 0, result.output
        lines = result.stdout.splitlines()
        assert len(lines) == 10
        assert lines[9] == line
        assert state_files(tx_vault) == []
