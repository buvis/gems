"""Qualify the real LLM providers for ``bim tx ingest`` (PRD 00153).

Usage: ``uv run python tools/lib/qualify_bim_tx.py [--report PATH]``.

Each provider (the Claude CLI and a llama.cpp HTTP server) gets ``RUNS`` consecutive runs.
One run ingests every conflict fixture source, each into its own fresh git vault under a
temp directory with an isolated ``XDG_STATE_HOME``. A run passes when every source is
committed, the tiromex folder validates, and each case shows exactly its expected conflict
shapes. The report records versions, model ids, backend settings and every run; the exit
code is 1 when a provider is missing or any run fails. A missing provider is a failure.
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from bim.commands.tx.ingest import CommandTxIngest, IngestLimits
from bim.commands.tx.shared.format import Relation, relations
from bim.commands.tx.shared.paths import resolve_tiromex
from bim.commands.tx.shared.validator import validate_tiromex
from bim.shared.git_commit import GitIdentity
from bim.shared.llm import ClaudeBackendSettings, HttpBackendSettings, LLMConfigError, build_registry
from buvis.pybase.filesystem import atomic_write_text

if TYPE_CHECKING:
    from types import ModuleType

    from bim.commands.tx.shared.paths import TiromexPaths
    from bim.shared.llm import Backend

RUNS = 3
QUAL_CLAUDE_MODEL = "claude-sonnet-5-5"  # a full id: an alias like "sonnet" moves under the report
LLAMACPP_ENDPOINT = "http://127.0.0.1:8080"
EXPECTED_SHAPES: dict[str, tuple[str, ...]] = {
    "conflict-aporia-doubt": ("aporia",),
    "conflict-refine": ("refine",),
    "conflict-supersede": ("supersede",),
    "conflict-rejected-target": (),
    "conflict-aporia-note": ("aporia",),
}
# A case listed here counts only the links to that baseline note. The rejected-target source
# contradicts the accepted thesis too, so a link there is a fair reading; the case tests the drop.
CASE_TARGETS: dict[str, str] = {"conflict-rejected-target": "rejected"}

REPO = Path(__file__).resolve().parents[2]
FIXTURES_REL = Path("tests") / "tools" / "bim" / "tx" / "fixtures" / "ingest.py"
DEFAULT_REPORT = REPO / "docs" / "dev" / "project-management" / "reviews" / "00153-bim-tx-backends.md"
REQUIRED_PROVIDERS = frozenset({"claude", "llamacpp"})
LIMITS = IngestLimits(max_sources=10, timeout_seconds=600, max_body_lines=60, settle_minutes=10)
IDENTITY = GitIdentity(name="bim-tx", email="bim-tx@localhost")
SOURCE_AGE_SECONDS = 3600
HTTP_TIMEOUT_SECONDS = 10
CLAUDE_VERSION_TIMEOUT_SECONDS = 60
NOT_REPORTED = "not reported"
UNKNOWN = "unknown"
STATE_VAR = "XDG_STATE_HOME"
OK = "ok"
_SHAPE_OF = {
    Relation.NARROWER_THAN.value: "refine",
    Relation.SUPERSEDES.value: "supersede",
    Relation.CONTRADICTS.value: "aporia",
}


class QualifyError(Exception):
    """A provider cannot be reached or reports no model."""


@dataclass(frozen=True)
class CaseResult:
    """The verdict on one conflict case: ``detail`` is ``"ok"`` or the reason it failed."""

    case: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class RunResult:
    """One run (1-based) over every conflict case."""

    run: int
    cases: tuple[CaseResult, ...]

    @property
    def passed(self) -> bool:
        """True when the run has cases and every one passed."""
        return bool(self.cases) and all(case.passed for case in self.cases)


@dataclass(frozen=True)
class ProviderResult:
    """Everything recorded about one provider: its identity, settings and runs."""

    provider: str
    model: str
    version: str
    settings: dict[str, str]
    runs: tuple[RunResult, ...]
    error: str | None = None

    @property
    def passed(self) -> bool:
        """True when the provider was reached and all ``RUNS`` runs passed."""
        return self.error is None and len(self.runs) == RUNS and all(run.passed for run in self.runs)


def load_fixtures(repo: Path) -> ModuleType:
    """Load ``<repo>/tests/tools/bim/tx/fixtures/ingest.py`` by file path."""
    path = repo / FIXTURES_REL
    name = "qualify_bim_tx_ingest_fixtures"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise QualifyError(f"cannot load the ingest fixtures: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # the module defines dataclasses, which look themselves up here
    spec.loader.exec_module(module)
    return module


def observed_shapes(
    paths: TiromexPaths, citation: str, fixtures: ModuleType, *, targets: frozenset[str] | None = None
) -> tuple[str, ...]:
    """Sorted conflict shapes of the links that notes citing ``citation`` carry to the baseline notes.

    ``targets`` names the baseline note ids that count; ``None`` means both.
    """
    folder_rel = paths.folder.relative_to(paths.vault_root).as_posix()
    ids = frozenset({fixtures.ACCEPTED_ID, fixtures.REJECTED_ID}) if targets is None else targets
    baseline = {f"{folder_rel}/{note_id}" for note_id in ids}
    shapes = [
        _SHAPE_OF[relation]
        for snapshot in fixtures.citing(paths, citation).values()
        for relation, link in relations(snapshot.note.data)
        if relation in _SHAPE_OF and link.target.removesuffix(".md") in baseline
    ]
    return tuple(sorted(shapes))


def _commit_problem(fixtures: ModuleType, top: Path, paths: TiromexPaths, citation: str) -> str | None:
    """Return why the notes citing ``citation`` are not all committed, or ``None``."""
    notes = fixtures.citing(paths, citation)
    if not notes:
        return f"no note cites {citation}"
    folder_rel = paths.folder.relative_to(paths.vault_root).as_posix()
    for handle in notes:
        rel = f"{folder_rel}/{handle}.md"
        if fixtures.git(top, "ls-tree", "--name-only", "HEAD", "--", rel).stdout.strip() != rel:
            return f"note citing {citation} is not committed: {rel}"
    status = fixtures.git(top, "status", "--porcelain").stdout
    if status:
        return f"vault work tree is not clean after the ingest: {status.splitlines()[0].strip()}"
    return None


def _check_case(fixtures: ModuleType, backend: Backend, case: str, workdir: Path) -> CaseResult:
    zettelkasten = workdir / "vault" / "notes"
    zettelkasten.mkdir(parents=True)
    paths = resolve_tiromex(zettelkasten, "tiromex")
    bed = fixtures.make_ingest_bed(paths, workdir / "mirror")
    fixtures.write_source(bed.mirror, f"{case}.md", fixtures.CONFLICT_SOURCES[case], time.time() - SOURCE_AGE_SECONDS)
    citation = f"mirror:git/{case}.md"
    command = CommandTxIngest(bed.paths, bed.mirrors, backend=backend, identity=IDENTITY, limits=LIMITS)
    result = command.execute()
    if not result.success:
        reasons = "; ".join(str(line) for line in result.metadata.get("failed", []))
        return CaseResult(case=case, passed=False, detail=f"ingest failed: {result.error}; {reasons}")
    if citation not in result.metadata.get("committed", []):
        return CaseResult(case=case, passed=False, detail=f"source not committed: {citation}")
    problem = _commit_problem(fixtures, bed.top, paths, citation)
    if problem is not None:
        return CaseResult(case=case, passed=False, detail=problem)
    diagnostics = validate_tiromex(paths, max_body_lines=LIMITS.max_body_lines)
    if diagnostics:
        first = diagnostics[0]
        where = f"{first.path}: {first.rule}: {first.message}"
        detail = f"validation failed: {len(diagnostics)} diagnostic(s), first {where}"
        return CaseResult(case=case, passed=False, detail=detail)
    targets = frozenset({fixtures.REJECTED_ID}) if CASE_TARGETS.get(case) == "rejected" else None
    observed, expected = observed_shapes(paths, citation, fixtures, targets=targets), EXPECTED_SHAPES[case]
    if observed != expected:
        detail = f"conflict shapes observed {observed!r} expected {expected!r}"
        return CaseResult(case=case, passed=False, detail=detail)
    return CaseResult(case=case, passed=True, detail=OK)


def run_case(fixtures: ModuleType, backend: Backend, case: str, workdir: Path) -> CaseResult:
    """Ingest one conflict source into a fresh vault under ``workdir`` and judge the outcome.

    The ingest runs with ``XDG_STATE_HOME=workdir/state`` and the fixture git environment;
    the previous environment comes back afterwards. A failure never raises: it returns
    ``passed=False`` with the reason in ``detail``.
    """
    overrides = {STATE_VAR: str(workdir / "state"), **fixtures.git_env(workdir)}
    saved = {name: os.environ.get(name) for name in overrides}
    try:
        os.environ.update(overrides)
        return _check_case(fixtures, backend, case, workdir)
    except Exception as exc:  # any crash of one case is that case's verdict, not the runner's
        return CaseResult(case=case, passed=False, detail=f"{type(exc).__name__}: {exc}")
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def _run_once(fixtures: ModuleType, backend: Backend, number: int) -> RunResult:
    root = Path(tempfile.mkdtemp(prefix="qualify-bim-tx-")).resolve()
    try:
        cases: list[CaseResult] = []
        for case in fixtures.CONFLICT_CASE_NAMES:
            workdir = root / case
            workdir.mkdir()
            cases.append(run_case(fixtures, backend, case, workdir))
        return RunResult(run=number, cases=tuple(cases))
    finally:
        shutil.rmtree(root, ignore_errors=True)


def run_provider(fixtures: ModuleType, backend: Backend) -> tuple[RunResult, ...]:
    """Run ``RUNS`` consecutive runs against one backend."""
    return tuple(_run_once(fixtures, backend, number) for number in range(1, RUNS + 1))


def _get_json(url: str) -> object:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # a local server needs no proxy
    with opener.open(url, timeout=HTTP_TIMEOUT_SECONDS) as response:
        return json.loads(response.read().decode("utf-8"))


def _build_info(endpoint: str) -> str:
    try:
        props = _get_json(f"{endpoint}/props")
    except (OSError, ValueError):
        return NOT_REPORTED
    build = props.get("build_info") if isinstance(props, dict) else None
    return build if isinstance(build, str) and build else NOT_REPORTED


def probe_llamacpp(endpoint: str) -> tuple[str, str]:
    """Return ``(model id, build info)`` of the llama.cpp server at ``endpoint``.

    Raises:
        QualifyError: ``/v1/models`` is unreachable, fails, or lists no model.
    """
    try:
        listing = _get_json(f"{endpoint}/v1/models")
    except (OSError, ValueError) as exc:  # URLError and HTTPError are OSErrors
        raise QualifyError(f"llama.cpp model list unavailable at {endpoint}: {exc}") from exc
    data = listing.get("data") if isinstance(listing, dict) else None
    first = data[0] if isinstance(data, list) and data else None
    model = first.get("id") if isinstance(first, dict) else None
    if not isinstance(model, str) or not model:
        raise QualifyError(f"llama.cpp at {endpoint} reports no model")
    return model, _build_info(endpoint)


def probe_claude() -> str:
    """Return the ``claude --version`` output.

    Raises:
        QualifyError: The CLI is missing or the version call fails.
    """
    exe = shutil.which("claude")
    if exe is None:
        raise QualifyError("claude CLI not found on PATH")
    try:
        done = subprocess.run(
            [exe, "--version"], capture_output=True, text=True, timeout=CLAUDE_VERSION_TIMEOUT_SECONDS, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise QualifyError(f"claude --version failed: {exc}") from exc
    version = done.stdout.strip()
    if done.returncode != 0 or not version:
        raise QualifyError(f"claude --version exited {done.returncode}: {done.stderr.strip()}")
    return version


def _recorded(settings: ClaudeBackendSettings | HttpBackendSettings) -> dict[str, str]:
    return {key: str(value) for key, value in settings.model_dump(exclude_none=True).items()}


def _build_backend(name: str, settings: ClaudeBackendSettings | HttpBackendSettings) -> Backend:
    try:
        return build_registry({name: settings}).get(name, unattended=True)
    except LLMConfigError as exc:
        raise QualifyError(f"cannot build the {name} backend: {exc}") from exc


def qualify_claude(fixtures: ModuleType) -> ProviderResult:
    """Probe and run the Claude CLI provider with ``QUAL_CLAUDE_MODEL``."""
    settings = ClaudeBackendSettings(kind="claude", model=QUAL_CLAUDE_MODEL)
    recorded = _recorded(settings)
    try:
        version = probe_claude()
        backend = _build_backend("claude", settings)
    except QualifyError as exc:
        return ProviderResult("claude", QUAL_CLAUDE_MODEL, UNKNOWN, recorded, (), error=str(exc))
    return ProviderResult("claude", QUAL_CLAUDE_MODEL, version, recorded, run_provider(fixtures, backend))


def qualify_llamacpp(fixtures: ModuleType, endpoint: str) -> ProviderResult:
    """Probe and run the llama.cpp provider at ``endpoint`` with the first model it lists.

    The model is probed again after the runs; a different model fails the provider.
    """
    try:
        model, build = probe_llamacpp(endpoint)
        settings = HttpBackendSettings(kind="llamacpp", endpoint=endpoint, model=model)
        backend = _build_backend("llamacpp", settings)
    except QualifyError as exc:
        recorded = {"kind": "llamacpp", "endpoint": endpoint}
        return ProviderResult("llamacpp", UNKNOWN, UNKNOWN, recorded, (), error=str(exc))
    runs = run_provider(fixtures, backend)
    # ponytail: a probe before and after the runs; a swap and swap-back between cases goes unseen
    try:
        after, _ = probe_llamacpp(endpoint)
    except QualifyError as exc:
        return ProviderResult("llamacpp", model, build, _recorded(settings), runs, error=f"after the runs: {exc}")
    error = None if after == model else f"model changed during the runs: {model} -> {after}"
    return ProviderResult("llamacpp", model, build, _recorded(settings), runs, error=error)


def _all_passed(results: list[ProviderResult]) -> bool:
    present = {result.provider for result in results}
    return REQUIRED_PROVIDERS <= present and all(result.passed for result in results)


def _run_line(run: RunResult) -> str:
    parts = [f"{case.case}={OK}" if case.passed else f"{case.case}=FAIL ({case.detail})" for case in run.cases]
    return f"- run {run.run}: {', '.join(parts)}"


def _section(result: ProviderResult) -> list[str]:
    lines = [
        f"## {result.provider}",
        "",
        f"- model: {result.model}",
        f"- version: {result.version}",
        f"- settings: {json.dumps(result.settings, sort_keys=True)}",
    ]
    if result.error is not None:
        lines.append(f"- error: {result.error}")
    lines.append(f"- runs passed: {sum(run.passed for run in result.runs)}/{RUNS}")
    lines.extend(_run_line(run) for run in result.runs)
    return [*lines, ""]


def render_report(results: list[ProviderResult], *, timestamp: str) -> str:
    """Render the qualification report as markdown."""
    lines = [
        "# 00153 bim tx backend qualification",
        "",
        f"Generated: {timestamp}",
        f"Result: {'PASS' if _all_passed(results) else 'FAIL'}",
        f"Limits: {json.dumps(dataclasses.asdict(LIMITS), sort_keys=True)}",
        "",
    ]
    for result in results:
        lines.extend(_section(result))
    return "\n".join(lines)


def _summary(result: ProviderResult) -> str:
    verdict = "PASS" if result.passed else "FAIL"
    passed = sum(run.passed for run in result.runs)
    tail = f" - {result.error}" if result.error is not None else ""
    return f"{result.provider}: {verdict} ({passed}/{RUNS} runs passed){tail}"


def main(argv: list[str] | None = None) -> int:
    """Qualify both providers, write the report, return 0 only when everything passed."""
    parser = argparse.ArgumentParser(description="Qualify the bim tx ingest LLM providers.")
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT, help="report file to write")
    args = parser.parse_args(argv)
    report: Path = args.report
    report.parent.mkdir(parents=True, exist_ok=True)
    # A run that dies before the end must not leave an earlier PASS report behind.
    atomic_write_text(report, "# 00153 bim tx backend qualification\n\nResult: FAIL (incomplete run)\n")
    fixtures = load_fixtures(REPO)
    results = [qualify_claude(fixtures), qualify_llamacpp(fixtures, LLAMACPP_ENDPOINT)]
    timestamp = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    atomic_write_text(report, render_report(results, timestamp=timestamp))
    for result in results:
        print(_summary(result))
    print(f"report: {report}")
    return 0 if _all_passed(results) else 1


if __name__ == "__main__":
    sys.exit(main())
