"""Tests for the qualification runner rules added after the first live run (PRD 00153 task 10).

``observed_shapes`` takes the baseline notes to count, ``CASE_TARGETS`` narrows the
rejected-target case to the rejected note, and a failed ingest keeps its per-source reasons.
Every vault lives under ``tmp_path``; no real model is called.
"""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.shared.llm.base import BackendError, LLMRequest

from tests.tools.bim.tx.fixtures.ingest import (
    ACCEPTED_ID,
    ACCEPTED_TITLE,
    REJECTED_ID,
    REJECTED_TITLE,
    TIROMEX_REL,
    citing,
    conflict_vault_notes,
    git_env,
    tiromex_concept,
)

if TYPE_CHECKING:
    from tests.tools.bim.tx.conftest import TxVault

REPO = Path(__file__).resolve().parents[4]
RUNNER = REPO / "tools" / "lib" / "qualify_bim_tx.py"
IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
NEW_ID = "20260302100000"
MIRROR = "mirror:git/x.md"
ACCEPTED_LINK = f"[[{TIROMEX_REL}/{ACCEPTED_ID}|{ACCEPTED_TITLE}]]"
REJECTED_LINK = f"[[{TIROMEX_REL}/{REJECTED_ID}|{REJECTED_TITLE}]]"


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


@pytest.fixture
def two_link_paths(tx_vault: TxVault) -> TiromexPaths:
    """The baseline plus one note citing MIRROR: aporia to the accepted note, supersede to the rejected one."""
    for note_id, text in conflict_vault_notes().items():
        (tx_vault.folder / f"{note_id}.md").write_text(text, encoding="utf-8")
    relations = {"contradicts": ACCEPTED_LINK, "supersedes": REJECTED_LINK}
    text = tiromex_concept(
        NEW_ID,
        f"New thesis {NEW_ID}",
        assent="tentative",
        claims=[("c1", "A new claim.")],
        citation=MIRROR,
        processed=False,
        relations=relations,
    )
    (tx_vault.folder / f"{NEW_ID}.md").write_text(text, encoding="utf-8")
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


class TestObservedShapesTargets:
    @pytest.mark.parametrize(
        ("targets", "expected"),
        [
            (frozenset({ACCEPTED_ID}), ("aporia",)),
            (frozenset({REJECTED_ID}), ("supersede",)),
            (None, ("aporia", "supersede")),
            (frozenset({ACCEPTED_ID, REJECTED_ID}), ("aporia", "supersede")),
            (frozenset(), ()),
        ],
        ids=["accepted-only", "rejected-only", "none-means-both", "both-named", "empty-counts-nothing"],
    )
    def test_only_links_to_the_target_notes_count(
        self,
        qual: ModuleType,
        fx: ModuleType,
        two_link_paths: TiromexPaths,
        targets: frozenset[str] | None,
        expected: tuple[str, ...],
    ) -> None:
        assert qual.observed_shapes(two_link_paths, MIRROR, fx, targets=targets) == expected

    def test_omitted_targets_count_both_baseline_notes(
        self, qual: ModuleType, fx: ModuleType, two_link_paths: TiromexPaths
    ) -> None:
        assert qual.observed_shapes(two_link_paths, MIRROR, fx) == ("aporia", "supersede")


def _accepted_aporia_reply(fx: ModuleType) -> dict[str, object]:
    """The rejected-target reply plus an aporia conflict on the accepted note (the live Claude reading)."""
    base = fx.conflict_payload("conflict-rejected-target")
    (rejected_row,) = base["conflicts"]
    aporia_row = {
        **rejected_row,
        "target": {"to": ACCEPTED_ID, "claim": "c1"},
        "shape": "aporia",
        "rationale": "No claim is ever certain, against the accepted thesis.",
    }
    return {"notes": base["notes"], "conflicts": [aporia_row, rejected_row]}


class TestCaseTargets:
    def test_only_the_rejected_target_case_is_narrowed_to_the_rejected_note(self, qual: ModuleType) -> None:
        assert qual.CASE_TARGETS == {"conflict-rejected-target": "rejected"}

    def test_rejected_target_case_ignores_a_conflict_on_the_accepted_note(
        self, qual: ModuleType, fx: ModuleType, work: Path
    ) -> None:
        case = "conflict-rejected-target"

        result = qual.run_case(fx, fx.RecordingBackend([_accepted_aporia_reply(fx)]), case, work)

        assert result == qual.CaseResult(case=case, passed=True, detail="ok")
        paths, citation = _paths(work), _citation(case)
        assert citing(paths, citation)
        assert qual.observed_shapes(paths, citation, fx) == ("aporia",)
        assert qual.observed_shapes(paths, citation, fx, targets=frozenset({REJECTED_ID})) == ()

    @pytest.mark.parametrize(
        ("case", "expected"),
        [("conflict-refine", ("refine",)), ("conflict-supersede", ("supersede",))],
    )
    def test_unmapped_case_counts_a_conflict_on_the_accepted_note(
        self, qual: ModuleType, fx: ModuleType, work: Path, case: str, expected: tuple[str, ...]
    ) -> None:
        result = qual.run_case(fx, fx.RecordingBackend([_accepted_aporia_reply(fx)]), case, work)

        assert result.case == case
        assert not result.passed
        assert f"observed {('aporia',)!r}" in result.detail
        assert f"expected {expected!r}" in result.detail


class TestIngestFailureDetail:
    @pytest.mark.parametrize("token", ["tok-7f3a", "tok-91c2"])
    def test_failed_ingest_detail_carries_each_failed_source_reason(
        self, qual: ModuleType, fx: ModuleType, work: Path, token: str
    ) -> None:
        case = "conflict-refine"

        def refuse(request: LLMRequest) -> dict[str, object]:
            raise BackendError("exit", f"model said no {token}", backend="recording")

        result = qual.run_case(fx, fx.RecordingBackend(refuse), case, work)

        assert result.case == case
        assert not result.passed
        assert result.detail.startswith("ingest failed: ")
        assert token in result.detail
        assert f"{_citation(case)}: " in result.detail
        assert citing(_paths(work), _citation(case)) == {}


def _passing_runs(qual: ModuleType, fx: ModuleType) -> tuple[object, ...]:
    cases = tuple(qual.CaseResult(case=case, passed=True, detail="ok") for case in fx.CONFLICT_CASE_NAMES)
    return tuple(qual.RunResult(run=n, cases=cases) for n in range(1, qual.RUNS + 1))


class TestRecordedIdentity:
    def test_claude_is_qualified_on_a_full_model_id_not_an_alias(self, qual: ModuleType) -> None:
        assert qual.QUAL_CLAUDE_MODEL.startswith("claude-")

    def test_report_records_the_run_limits(self, qual: ModuleType) -> None:
        report = qual.render_report([], timestamp="2026-12-09T00:00:00+00:00")

        limits = qual.LIMITS
        assert (
            f'Limits: {{"max_body_lines": {limits.max_body_lines}, "max_sources": {limits.max_sources}, '
            f'"settle_minutes": {limits.settle_minutes}, "timeout_seconds": {limits.timeout_seconds}}}'
        ) in report.splitlines()

    @pytest.mark.parametrize(
        ("after", "swapped"), [("model-b", True), ("model-a", False)], ids=["swapped", "unchanged"]
    )
    def test_a_model_swap_during_the_runs_fails_the_llamacpp_provider(
        self, qual: ModuleType, fx: ModuleType, monkeypatch: pytest.MonkeyPatch, after: str, swapped: bool
    ) -> None:
        probes = iter([("model-a", "b1"), (after, "b1")])
        monkeypatch.setattr(qual, "probe_llamacpp", lambda endpoint: next(probes))
        monkeypatch.setattr(qual, "run_provider", lambda fixtures, backend: _passing_runs(qual, fx))

        result = qual.qualify_llamacpp(fx, "http://127.0.0.1:1")

        assert result.passed is not swapped
        if swapped:
            assert result.error is not None
            assert "model-a" in result.error
            assert "model-b" in result.error
