"""Tests for the ``bim tx ingest`` live qualification runner (``tools/lib/qualify_bim_tx.py``).

The offline tests drive the runner's pieces with a ``RecordingBackend`` and a local stdlib
HTTP server; every vault lives under ``tmp_path``. The live test calls real models and runs
only with ``BUVIS_BIM_TX_LIVE=1``.
"""

from __future__ import annotations

import importlib.util
import json
import os
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.state import load_records, state_file
from bim.commands.tx.shared.validator import validate_tiromex
from bim.shared.llm.base import BackendError, LLMRequest

from tests.tools.bim.tx.fixtures.ingest import (
    ACCEPTED_ID,
    ACCEPTED_TITLE,
    CONFLICT_CASE_NAMES,
    CONFLICT_SOURCES,
    REJECTED_ID,
    REJECTED_TITLE,
    TIROMEX_REL,
    citing,
    commit_file,
    conflict_vault_notes,
    git,
    git_env,
    tiromex_concept,
)

if TYPE_CHECKING:
    from tests.tools.bim.tx.conftest import TxVault

REPO = Path(__file__).resolve().parents[4]
RUNNER = REPO / "tools" / "lib" / "qualify_bim_tx.py"
FIXTURES = REPO / "tests" / "tools" / "bim" / "tx" / "fixtures" / "ingest.py"
IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
# Captured at collection, before the autouse fixtures isolate HOME: the live runner needs the real one.
HOST_ENV = dict(os.environ)
NEW_ID = "20260302100000"
OTHER_ID = "20260302110000"
MIRROR = "mirror:git/x.md"
OTHER_MIRROR = "mirror:git/other.md"
TIMESTAMP = "2026-11-30T10:00:00+00:00"
MISMATCH = "observed ('supersede',) expected ('refine',)"


def _link(note_id: str, title: str) -> str:
    return f"[[{TIROMEX_REL}/{note_id}|{title}]]"


ACCEPTED_LINK = _link(ACCEPTED_ID, ACCEPTED_TITLE)
REJECTED_LINK = _link(REJECTED_ID, REJECTED_TITLE)


@pytest.fixture(scope="module")
def qual() -> Iterator[ModuleType]:
    if not RUNNER.is_file():
        pytest.fail(f"qualification runner missing: {RUNNER}")
    spec = importlib.util.spec_from_file_location("qualify_bim_tx", RUNNER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["qualify_bim_tx"] = module
    try:
        spec.loader.exec_module(module)
        yield module
    finally:
        sys.modules.pop("qualify_bim_tx", None)


@pytest.fixture(scope="module")
def fx(qual: ModuleType) -> ModuleType:
    return qual.load_fixtures(REPO)


@pytest.fixture(autouse=True)
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in git_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    for name in IDENTITY_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def work(tmp_path: Path) -> Path:
    path = tmp_path.resolve() / "work"
    path.mkdir()
    return path


def _paths(work: Path) -> TiromexPaths:
    return resolve_tiromex(work / "vault" / "notes", "tiromex")


def _citation(case: str) -> str:
    return f"mirror:git/{case}.md"


def _files(root: Path) -> list[Path]:
    return [path for path in root.rglob("*") if path.is_file()]


def _concept_text(note_id: str, relations: dict[str, str], citation: str, assent: str = "tentative") -> str:
    return tiromex_concept(
        note_id,
        f"New thesis {note_id}",
        assent=assent,
        claims=[("c1", f"A new claim from {note_id}.")],
        citation=citation,
        processed=False,
        relations=relations,
    )


def _mismatch(observed: tuple[str, ...], expected: tuple[str, ...]) -> tuple[str, str]:
    return f"observed {observed!r}", f"expected {expected!r}"


class TestRunCase:
    @pytest.mark.parametrize("case", CONFLICT_CASE_NAMES)
    def test_expected_reply_passes_and_commits_a_valid_note_in_an_isolated_state_home(
        self,
        qual: ModuleType,
        fx: ModuleType,
        case: str,
        work: Path,
        tx_vault: TxVault,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        ceiling_before = os.environ["GIT_CEILING_DIRECTORIES"]
        started = time.time()

        result = qual.run_case(fx, fx.RecordingBackend([fx.conflict_payload(case)]), case, work)

        assert result == qual.CaseResult(case=case, passed=True, detail="ok")
        paths = _paths(work)
        top = work / "vault"
        notes = citing(paths, _citation(case))
        assert notes
        for handle in notes:
            rel = f"{TIROMEX_REL}/{handle}.md"
            assert git(top, "ls-files", "--", rel).stdout.strip() == rel
        assert git(top, "status", "--porcelain").stdout == ""
        assert validate_tiromex(paths, max_body_lines=60) == []
        source = work / "mirror" / f"{case}.md"
        assert source.read_bytes() == CONFLICT_SOURCES[case].encode("utf-8")
        assert source.stat().st_mtime <= started - 3000
        assert os.environ["XDG_STATE_HOME"] == str(tx_vault.state_home)
        assert os.environ["GIT_CEILING_DIRECTORIES"] == ceiling_before
        assert _files(tx_vault.state_home) == []
        monkeypatch.setenv("XDG_STATE_HOME", str(work / "state"))
        assert state_file(paths).is_relative_to(work / "state")
        assert state_file(paths).is_file()
        assert _citation(case) in load_records(paths)

    def test_unset_state_home_stays_unset_after_the_call(
        self, qual: ModuleType, fx: ModuleType, work: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("XDG_STATE_HOME")

        backend = fx.RecordingBackend([fx.conflict_payload("conflict-refine")])

        result = qual.run_case(fx, backend, "conflict-refine", work)

        assert result.passed, result.detail
        assert "XDG_STATE_HOME" not in os.environ
        assert _files(work / "state")

    @pytest.mark.parametrize(
        ("case", "reply_case"),
        [
            ("conflict-refine", "conflict-supersede"),
            ("conflict-supersede", "conflict-refine"),
            ("conflict-rejected-target", "conflict-aporia-doubt"),
        ],
    )
    def test_reply_of_another_shape_fails_naming_observed_and_expected(
        self, qual: ModuleType, fx: ModuleType, work: Path, case: str, reply_case: str
    ) -> None:
        result = qual.run_case(fx, fx.RecordingBackend([fx.conflict_payload(reply_case)]), case, work)

        assert result.case == case
        assert not result.passed
        observed, expected = _mismatch(qual.EXPECTED_SHAPES[reply_case], qual.EXPECTED_SHAPES[case])
        assert observed in result.detail
        assert expected in result.detail
        assert citing(_paths(work), _citation(case))

    def test_two_different_mismatches_give_different_details(
        self, qual: ModuleType, fx: ModuleType, work: Path
    ) -> None:
        first, second = work / "first", work / "second"
        first.mkdir()
        second.mkdir()

        supersede_reply = fx.RecordingBackend([fx.conflict_payload("conflict-supersede")])
        aporia_reply = fx.RecordingBackend([fx.conflict_payload("conflict-aporia-doubt")])

        supersede = qual.run_case(fx, supersede_reply, "conflict-refine", first)
        aporia = qual.run_case(fx, aporia_reply, "conflict-refine", second)

        assert not supersede.passed
        assert not aporia.passed
        assert supersede.detail != aporia.detail
        assert _mismatch(("supersede",), ("refine",))[0] in supersede.detail
        assert _mismatch(("aporia",), ("refine",))[0] in aporia.detail

    def test_doubled_conflict_link_of_the_expected_shape_fails(
        self, qual: ModuleType, fx: ModuleType, work: Path
    ) -> None:
        case = "conflict-refine"
        base = fx.conflict_payload(case)
        (note,) = base["notes"]
        (row,) = base["conflicts"]
        second = fx.draft("Certainty holds only for one observer", "Certainty is relative to one observer.")
        payload = {"notes": [note, second], "conflicts": [row, {**row, "new-note": 1}]}

        result = qual.run_case(fx, fx.RecordingBackend([payload]), case, work)

        assert qual.observed_shapes(_paths(work), _citation(case), fx) == ("refine", "refine")
        assert result.case == case
        assert not result.passed
        observed, expected = _mismatch(("refine", "refine"), ("refine",))
        assert observed in result.detail
        assert expected in result.detail

    def test_failed_ingest_fails_the_case_even_with_a_committed_citing_note(
        self, qual: ModuleType, fx: ModuleType, work: Path
    ) -> None:
        case = "conflict-refine"
        rel = f"{TIROMEX_REL}/{NEW_ID}.md"

        def commit_then_fail(request: LLMRequest) -> dict[str, object]:
            text = _concept_text(NEW_ID, {"narrower-than": ACCEPTED_LINK}, _citation(case))
            commit_file(work / "vault", rel, text, "a note the ingest did not write")
            raise BackendError("exit", "model crashed", backend="recording")

        result = qual.run_case(fx, fx.RecordingBackend(commit_then_fail), case, work)

        top = work / "vault"
        assert list(citing(_paths(work), _citation(case))) == [NEW_ID]
        assert git(top, "ls-tree", "--name-only", "HEAD", "--", rel).stdout.strip() == rel
        assert git(top, "status", "--porcelain").stdout == ""
        assert validate_tiromex(_paths(work), max_body_lines=60) == []
        assert qual.observed_shapes(_paths(work), _citation(case), fx) == qual.EXPECTED_SHAPES[case]
        assert result.case == case
        assert not result.passed
        assert result.detail != "ok"

    @pytest.mark.parametrize("staged", [False, True], ids=["untracked", "staged-not-committed"])
    def test_citing_note_that_is_not_committed_fails_the_case(
        self, qual: ModuleType, fx: ModuleType, work: Path, staged: bool
    ) -> None:
        case = "conflict-refine"
        rel = f"{TIROMEX_REL}/{NEW_ID}.md"
        top = work / "vault"

        def write_behind_the_ingest(request: LLMRequest) -> dict[str, object]:
            (top / rel).write_text(_concept_text(NEW_ID, {"narrower-than": ACCEPTED_LINK}, _citation(case)), "utf-8")
            if staged:
                git(top, "add", "--", rel)
            return {"notes": []}

        result = qual.run_case(fx, fx.RecordingBackend(write_behind_the_ingest), case, work)

        assert list(citing(_paths(work), _citation(case))) == [NEW_ID]
        assert git(top, "ls-tree", "--name-only", "HEAD", "--", rel).stdout == ""
        assert validate_tiromex(_paths(work), max_body_lines=60) == []
        assert qual.observed_shapes(_paths(work), _citation(case), fx) == qual.EXPECTED_SHAPES[case]
        assert result.case == case
        assert not result.passed
        assert result.detail != "ok"

    def test_invalid_note_in_the_vault_fails_the_case_naming_validation(
        self, qual: ModuleType, fx: ModuleType, work: Path
    ) -> None:
        case = "conflict-refine"

        def commit_invalid_then_reply(request: LLMRequest) -> dict[str, object]:
            text = _concept_text(OTHER_ID, {}, OTHER_MIRROR, assent="bogus")
            commit_file(work / "vault", f"{TIROMEX_REL}/{OTHER_ID}.md", text, "an invalid note")
            return fx.conflict_payload(case)

        result = qual.run_case(fx, fx.RecordingBackend(commit_invalid_then_reply), case, work)

        top = work / "vault"
        assert validate_tiromex(_paths(work), max_body_lines=60) != []
        assert qual.observed_shapes(_paths(work), _citation(case), fx) == qual.EXPECTED_SHAPES[case]
        assert git(top, "status", "--porcelain").stdout == ""
        assert result.case == case
        assert not result.passed
        assert "valid" in result.detail.lower()

    def test_backend_error_fails_the_case_without_raising(
        self, qual: ModuleType, fx: ModuleType, work: Path, tx_vault: TxVault
    ) -> None:
        def fail(request: LLMRequest) -> dict[str, object]:
            raise BackendError("exit", "model crashed", backend="recording")

        result = qual.run_case(fx, fx.RecordingBackend(fail), "conflict-refine", work)

        assert result.case == "conflict-refine"
        assert not result.passed
        assert result.detail
        assert result.detail != "ok"
        assert citing(_paths(work), _citation("conflict-refine")) == {}
        assert os.environ["XDG_STATE_HOME"] == str(tx_vault.state_home)

    @pytest.mark.parametrize("case", ["conflict-rejected-target", "conflict-refine"])
    def test_reply_that_commits_no_note_fails_the_case(
        self, qual: ModuleType, fx: ModuleType, work: Path, tx_vault: TxVault, case: str
    ) -> None:
        result = qual.run_case(fx, fx.RecordingBackend([{"notes": []}]), case, work)

        assert result.case == case
        assert not result.passed
        assert result.detail
        assert result.detail != "ok"
        assert citing(_paths(work), _citation(case)) == {}
        assert os.environ["XDG_STATE_HOME"] == str(tx_vault.state_home)


@pytest.fixture
def shape_paths(tx_vault: TxVault) -> TiromexPaths:
    for note_id, text in conflict_vault_notes().items():
        (tx_vault.folder / f"{note_id}.md").write_text(text, encoding="utf-8")
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


def _new_note(paths: TiromexPaths, note_id: str, relations: dict[str, str], citation: str = MIRROR) -> None:
    (paths.folder / f"{note_id}.md").write_text(_concept_text(note_id, relations, citation), encoding="utf-8")


class TestObservedShapes:
    @pytest.mark.parametrize(
        ("relation", "target", "shape"),
        [
            ("narrower-than", ACCEPTED_LINK, "refine"),
            ("supersedes", ACCEPTED_LINK, "supersede"),
            ("contradicts", ACCEPTED_LINK, "aporia"),
            ("contradicts", REJECTED_LINK, "aporia"),
            ("narrower-than", REJECTED_LINK, "refine"),
        ],
        ids=["refine-accepted", "supersede-accepted", "aporia-accepted", "aporia-rejected", "refine-rejected"],
    )
    def test_conflict_link_to_a_baseline_note_maps_to_its_shape(
        self, qual: ModuleType, fx: ModuleType, shape_paths: TiromexPaths, relation: str, target: str, shape: str
    ) -> None:
        _new_note(shape_paths, NEW_ID, {relation: target})

        assert qual.observed_shapes(shape_paths, MIRROR, fx) == (shape,)

    def test_supports_link_to_the_accepted_note_is_not_a_conflict_shape(
        self, qual: ModuleType, fx: ModuleType, shape_paths: TiromexPaths
    ) -> None:
        _new_note(shape_paths, NEW_ID, {"supports": ACCEPTED_LINK})

        assert qual.observed_shapes(shape_paths, MIRROR, fx) == ()

    def test_conflict_link_to_a_non_baseline_note_is_not_counted(
        self, qual: ModuleType, fx: ModuleType, shape_paths: TiromexPaths
    ) -> None:
        _new_note(shape_paths, OTHER_ID, {}, citation=OTHER_MIRROR)
        _new_note(shape_paths, NEW_ID, {"contradicts": _link(OTHER_ID, f"New thesis {OTHER_ID}")})

        assert qual.observed_shapes(shape_paths, MIRROR, fx) == ()

    def test_only_notes_citing_the_given_source_count(
        self, qual: ModuleType, fx: ModuleType, shape_paths: TiromexPaths
    ) -> None:
        _new_note(shape_paths, OTHER_ID, {"contradicts": ACCEPTED_LINK}, citation=OTHER_MIRROR)

        assert qual.observed_shapes(shape_paths, MIRROR, fx) == ()
        assert qual.observed_shapes(shape_paths, OTHER_MIRROR, fx) == ("aporia",)

    def test_two_links_on_one_note_give_two_sorted_entries(
        self, qual: ModuleType, fx: ModuleType, shape_paths: TiromexPaths
    ) -> None:
        _new_note(shape_paths, NEW_ID, {"supersedes": ACCEPTED_LINK, "contradicts": REJECTED_LINK})

        assert qual.observed_shapes(shape_paths, MIRROR, fx) == ("aporia", "supersede")

    def test_same_shape_on_two_notes_gives_one_entry_per_link(
        self, qual: ModuleType, fx: ModuleType, shape_paths: TiromexPaths
    ) -> None:
        _new_note(shape_paths, NEW_ID, {"narrower-than": ACCEPTED_LINK})
        _new_note(shape_paths, OTHER_ID, {"narrower-than": ACCEPTED_LINK})

        assert qual.observed_shapes(shape_paths, MIRROR, fx) == ("refine", "refine")

    def test_no_note_citing_the_source_gives_no_shapes(
        self, qual: ModuleType, fx: ModuleType, shape_paths: TiromexPaths
    ) -> None:
        assert qual.observed_shapes(shape_paths, MIRROR, fx) == ()


@dataclass(frozen=True)
class FakeLlama:
    endpoint: str
    seen: list[str]


Routes = dict[str, tuple[int, object]]


@pytest.fixture
def llama_server(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[[Routes], FakeLlama]]:
    for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    servers: list[ThreadingHTTPServer] = []

    def start(routes: Routes) -> FakeLlama:
        seen: list[str] = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                seen.append(self.path)
                status, body = routes.get(self.path, (404, {"error": "not found"}))
                data = json.dumps(body).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args: object) -> None:
                return None

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return FakeLlama(f"http://127.0.0.1:{server.server_address[1]}", seen)

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def _models(*ids: str) -> tuple[int, object]:
    return 200, {"object": "list", "data": [{"id": model_id, "object": "model"} for model_id in ids]}


class TestProbeLlamacpp:
    @pytest.mark.parametrize(
        ("ids", "build"),
        [(("qwen3-8b", "other-model"), "b5432-abc"), (("gemma-3-27b",), "b6001-def")],
    )
    def test_returns_first_model_id_and_build_info(
        self, qual: ModuleType, llama_server: Callable[[Routes], FakeLlama], ids: tuple[str, ...], build: str
    ) -> None:
        server = llama_server({"/v1/models": _models(*ids), "/props": (200, {"build_info": build})})

        assert qual.probe_llamacpp(server.endpoint) == (ids[0], build)
        assert "/v1/models" in server.seen

    @pytest.mark.parametrize(
        "props",
        [(200, {"total_slots": 1}), (404, {"error": "not found"})],
        ids=["props-without-build-info", "props-404"],
    )
    def test_missing_build_info_reads_not_reported(
        self, qual: ModuleType, llama_server: Callable[[Routes], FakeLlama], props: tuple[int, object]
    ) -> None:
        server = llama_server({"/v1/models": _models("qwen3-8b"), "/props": props})

        assert qual.probe_llamacpp(server.endpoint) == ("qwen3-8b", "not reported")

    def test_empty_model_list_raises_qualify_error(
        self, qual: ModuleType, llama_server: Callable[[Routes], FakeLlama]
    ) -> None:
        server = llama_server({"/v1/models": _models(), "/props": (200, {"build_info": "b1"})})

        with pytest.raises(qual.QualifyError):
            qual.probe_llamacpp(server.endpoint)

    @pytest.mark.parametrize(
        "models",
        [(500, {"object": "list", "data": [{"id": "qwen3-8b", "object": "model"}]}), (404, {"error": "not found"})],
        ids=["models-500-with-a-model-body", "models-404"],
    )
    def test_http_error_from_the_model_list_raises_qualify_error(
        self, qual: ModuleType, llama_server: Callable[[Routes], FakeLlama], models: tuple[int, object]
    ) -> None:
        server = llama_server({"/v1/models": models, "/props": (200, {"build_info": "b1"})})

        with pytest.raises(qual.QualifyError):
            qual.probe_llamacpp(server.endpoint)
        assert "/v1/models" in server.seen

    def test_closed_port_raises_qualify_error(self, qual: ModuleType) -> None:
        with pytest.raises(qual.QualifyError):
            qual.probe_llamacpp(_closed_endpoint())


def _closed_endpoint() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return f"http://127.0.0.1:{port}"


def _run(qual: ModuleType, number: int, failing: str | None = None) -> object:
    cases = tuple(
        qual.CaseResult(case=case, passed=case != failing, detail="ok" if case != failing else MISMATCH)
        for case in CONFLICT_CASE_NAMES
    )
    return qual.RunResult(run=number, cases=cases)


def _provider(
    qual: ModuleType,
    provider: str,
    *,
    runs: int = 3,
    failing_run: int | None = None,
    error: str | None = None,
) -> object:
    model, version, settings = {
        "claude": ("sonnet", "2.1.0 (Claude Code)", {"timeout": "600", "model": "sonnet"}),
        "llamacpp": ("qwen3-8b", "b5432-abc", {"endpoint": "http://127.0.0.1:8080"}),
    }[provider]
    return qual.ProviderResult(
        provider=provider,
        model=model,
        version=version,
        settings=settings,
        runs=tuple(_run(qual, n, "conflict-refine" if n == failing_run else None) for n in range(1, runs + 1)),
        error=error,
    )


class TestVerdicts:
    def test_run_passes_only_when_every_case_passed(self, qual: ModuleType) -> None:
        assert _run(qual, 1).passed is True
        assert _run(qual, 1, failing="conflict-refine").passed is False

    def test_empty_run_does_not_pass(self, qual: ModuleType) -> None:
        assert qual.RunResult(run=1, cases=()).passed is False

    def test_provider_passes_with_three_passing_runs(self, qual: ModuleType) -> None:
        assert _provider(qual, "claude").passed is True

    @pytest.mark.parametrize(
        "kwargs",
        [{"runs": 2}, {"runs": 4}, {"runs": 0}, {"failing_run": 3}, {"error": "claude CLI not found"}],
        ids=["two-runs", "four-runs", "no-runs", "one-run-failed", "error-set"],
    )
    def test_provider_does_not_pass(self, qual: ModuleType, kwargs: dict[str, object]) -> None:
        assert _provider(qual, "llamacpp", **kwargs).passed is False


def _sections(report: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in report.splitlines():
        if line.startswith("## "):
            current = sections.setdefault(line[3:], [])
        elif current is not None:
            current.append(line)
    return sections


ALL_OK = ", ".join(f"{case}=ok" for case in CONFLICT_CASE_NAMES)


class TestRenderReport:
    def test_both_providers_passing_reports_pass_with_every_pinned_line(self, qual: ModuleType) -> None:
        report = qual.render_report([_provider(qual, "claude"), _provider(qual, "llamacpp")], timestamp=TIMESTAMP)

        lines = report.splitlines()
        assert lines[0] == "# 00153 bim tx backend qualification"
        assert f"Generated: {TIMESTAMP}" in lines
        assert "Result: PASS" in lines
        assert "Result: FAIL" not in lines
        sections = _sections(report)
        assert set(sections) == {"claude", "llamacpp"}
        claude, llamacpp = sections["claude"], sections["llamacpp"]
        assert "- model: sonnet" in claude
        assert "- version: 2.1.0 (Claude Code)" in claude
        assert '- settings: {"model": "sonnet", "timeout": "600"}' in claude
        assert "- model: qwen3-8b" in llamacpp
        assert "- version: b5432-abc" in llamacpp
        assert '- settings: {"endpoint": "http://127.0.0.1:8080"}' in llamacpp
        for section in (claude, llamacpp):
            assert "- runs passed: 3/3" in section
            for n in (1, 2, 3):
                assert f"- run {n}: {ALL_OK}" in section
            assert not any(line.startswith("- error:") for line in section)

    def test_failed_run_reports_fail_with_the_case_detail(self, qual: ModuleType) -> None:
        results = [_provider(qual, "claude"), _provider(qual, "llamacpp", failing_run=2)]

        report = qual.render_report(results, timestamp=TIMESTAMP)

        assert "Result: FAIL" in report.splitlines()
        llamacpp = _sections(report)["llamacpp"]
        assert "- runs passed: 2/3" in llamacpp
        assert (
            "- run 2: conflict-aporia-doubt=ok, conflict-refine=FAIL (observed ('supersede',) expected ('refine',)), "
            "conflict-supersede=ok, conflict-rejected-target=ok, conflict-aporia-note=ok"
        ) in llamacpp
        assert f"- run 1: {ALL_OK}" in llamacpp

    def test_missing_provider_reports_fail(self, qual: ModuleType) -> None:
        report = qual.render_report([_provider(qual, "claude")], timestamp=TIMESTAMP)

        assert "Result: FAIL" in report.splitlines()
        assert "Result: PASS" not in report.splitlines()

    @pytest.mark.parametrize(
        ("first", "second"),
        [("claude", "claude"), ("llamacpp", "llamacpp"), ("claude", "ollama"), ("ollama", "llamacpp")],
        ids=["two-claude", "two-llamacpp", "claude-and-ollama", "ollama-and-llamacpp"],
    )
    def test_two_passing_results_without_both_required_providers_report_fail(
        self, qual: ModuleType, first: str, second: str
    ) -> None:
        base = {"claude": "claude", "llamacpp": "llamacpp", "ollama": "llamacpp"}
        results = [replace(_provider(qual, base[name]), provider=name) for name in (first, second)]
        assert all(result.passed for result in results)

        report = qual.render_report(results, timestamp=TIMESTAMP)

        assert "Result: FAIL" in report.splitlines()
        assert "Result: PASS" not in report.splitlines()

    def test_provider_error_is_reported_and_fails(self, qual: ModuleType) -> None:
        results = [_provider(qual, "claude"), _provider(qual, "llamacpp", runs=0, error="llama.cpp unreachable")]

        report = qual.render_report(results, timestamp=TIMESTAMP)

        assert "Result: FAIL" in report.splitlines()
        llamacpp = _sections(report)["llamacpp"]
        assert "- error: llama.cpp unreachable" in llamacpp
        assert "- runs passed: 0/3" in llamacpp


@pytest.fixture
def no_claude(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Hide the claude CLI: PATH holds one empty directory; no proxy can answer for llama.cpp."""
    for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))


def _assert_unprobed(section: list[str]) -> None:
    errors = [line for line in section if line.startswith("- error: ")]
    assert len(errors) == 1
    assert errors[0] != "- error: "
    assert "- runs passed: 0/3" in section


@pytest.mark.usefixtures("no_claude")
class TestMainOffline:
    def test_no_reachable_provider_exits_1_with_a_fail_report_naming_both(
        self, qual: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(qual, "LLAMACPP_ENDPOINT", _closed_endpoint())
        target = tmp_path / "r.md"

        assert qual.main(["--report", str(target)]) == 1

        report = target.read_text(encoding="utf-8")
        assert report.splitlines()[0] == "# 00153 bim tx backend qualification"
        assert "Result: FAIL" in report.splitlines()
        assert "Result: PASS" not in report.splitlines()
        sections = _sections(report)
        assert set(sections) == {"claude", "llamacpp"}
        _assert_unprobed(sections["claude"])
        _assert_unprobed(sections["llamacpp"])

    def test_main_probes_the_configured_llamacpp_endpoint(
        self,
        qual: ModuleType,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        llama_server: Callable[[Routes], FakeLlama],
    ) -> None:
        server = llama_server({"/v1/models": (500, {"error": "loading model"})})
        monkeypatch.setattr(qual, "LLAMACPP_ENDPOINT", server.endpoint)
        target = tmp_path / "r.md"

        assert qual.main(["--report", str(target)]) == 1

        assert "/v1/models" in server.seen
        report = target.read_text(encoding="utf-8")
        assert "Result: FAIL" in report.splitlines()
        sections = _sections(report)
        _assert_unprobed(sections["llamacpp"])
        _assert_unprobed(sections["claude"])


class TestPinnedContract:
    def test_three_runs_and_one_expected_shape_entry_per_case(self, qual: ModuleType) -> None:
        assert qual.RUNS == 3
        assert tuple(qual.EXPECTED_SHAPES) == CONFLICT_CASE_NAMES
        assert tuple(CONFLICT_SOURCES) == CONFLICT_CASE_NAMES

    def test_load_fixtures_loads_the_ingest_fixture_module_by_path(self, fx: ModuleType) -> None:
        assert Path(fx.__file__).resolve() == FIXTURES
        assert fx.CONFLICT_CASE_NAMES == CONFLICT_CASE_NAMES
        assert fx.CONFLICT_SOURCES == CONFLICT_SOURCES


@pytest.mark.skipif(
    os.environ.get("BUVIS_BIM_TX_LIVE") != "1",
    reason="live qualification calls Claude and llama.cpp; set BUVIS_BIM_TX_LIVE=1 to run it",
)
def test_live_runner_qualifies_both_providers(tmp_path: Path) -> None:
    report = tmp_path / "report.md"

    completed = subprocess.run(
        [sys.executable, str(RUNNER), "--report", str(report)],
        cwd=REPO,
        env=HOST_ENV,
        capture_output=True,
        text=True,
        timeout=3600,
        check=False,
    )

    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "Result: PASS" in report.read_text(encoding="utf-8").splitlines()
