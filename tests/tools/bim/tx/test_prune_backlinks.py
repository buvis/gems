"""Backlink protection of ``bim tx`` prune: late outside links, committed state, wikilink parsing.

A fleeting candidate is deleted only when no note references it. Notes outside the tiromex folder
protect it too: a link that lands after the first scan, a link still present in HEAD or the index
while the working copy dropped it, and a valid link that follows an unfinished ``[[`` all count.
Every vault and git repository lives under ``tmp_path``.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.shared import prune as prune_module
from bim.commands.tx.shared.graph import TxGraph
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.prune import PruneCandidate, PruneOutcome, external_inbound, find_candidates, prune
from bim.shared.git_commit import GitIdentity

from tests.tools.bim.tx.fixtures.ingest import commit_file, git, git_env, head, init_git_vault

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
IDENTITY = GitIdentity(name="Tess Prune", email="tess@example.org")
PREFIX = "notes/tiromex"
T_ID = "20260411145301"
OTHER_ID = "20260411145399"
T = f"{PREFIX}/{T_ID}.md"
OUTSIDE = "notes/journal/private.md"
LATE = "notes/journal/late.md"
RUN = f"{PREFIX}/run.md"
NOW = dt.datetime(2026, 6, 1, tzinfo=dt.timezone.utc)
FLEETING = "assent: tentative\nlifecycle: fleeting\n"
LINK = f"See [[{T_ID}]].\n"
NO_LINK = "Nothing to see.\n"


def _concept(note_id: str) -> str:
    date = f"{note_id[0:4]}-{note_id[4:6]}-{note_id[6:8]}T{note_id[8:10]}:{note_id[10:12]}:{note_id[12:14]}+02:00"
    return (
        "---\n"
        f"id: {note_id}\n"
        'title: "Knowledge"\n'
        f"date: {date}\n"
        "tags: []\ntype: note\npublish: false\nprocessed: false\n"
        "concept-type: thesis\n"
        f"{FLEETING}"
        "---\n"
        "\n# Knowledge\n\nA claim.\n"
    )


def _run_note(body: str) -> str:
    front = "---\nid: 20260411160000\ntitle: Run\ndate: 2026-04-11T16:00:00+02:00\ntags: []\ntype: tx-run\n---\n"
    return front + f"\n# Run\n\n{body}\n"


@pytest.fixture(autouse=True)
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in git_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    for name in IDENTITY_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


@pytest.fixture
def top(tx_notes: TxNoteBuilder, tx_vault: TxVault) -> Path:
    """A committed vault holding only the idle fleeting candidate T."""
    tx_notes.write(_concept(T_ID), T_ID)
    return init_git_vault(tx_vault.root)


@pytest.fixture
def candidate(top: Path, paths: TiromexPaths) -> PruneCandidate:
    found = find_candidates(TxGraph.build(paths), window_days=30, now=NOW)
    assert [c.path for c in found] == [T]
    return found[0]


def _prune(top: Path, paths: TiromexPaths, candidate: PruneCandidate) -> PruneOutcome:
    return prune(top, paths, candidate, window_days=30, now=NOW, identity=IDENTITY)


def _write(top: Path, rel: str, text: str) -> None:
    (top / rel).parent.mkdir(parents=True, exist_ok=True)
    (top / rel).write_text(text, encoding="utf-8")


def _assert_protected(outcome: PruneOutcome, top: Path, head_before: str) -> None:
    assert outcome.path == T
    assert outcome.sha is None
    assert isinstance(outcome.skipped, str)
    assert outcome.skipped.strip()
    assert (top / T).exists()
    assert head(top) == head_before


def _land_after_first_scan(monkeypatch: pytest.MonkeyPatch, land: Callable[[], None]) -> list[bool]:
    """Run ``land`` once, right after the first reference scan returns (any entry point)."""
    landed: list[bool] = []
    depth = [0]

    def wrap(real: Callable[..., object]) -> Callable[..., object]:
        def wrapper(*args: object, **kwargs: object) -> object:
            depth[0] += 1
            try:
                return real(*args, **kwargs)
            finally:
                depth[0] -= 1
                if depth[0] == 0 and not landed:
                    landed.append(True)
                    land()

        return wrapper

    monkeypatch.setattr(prune_module, "external_inbound", wrap(prune_module.external_inbound))
    monkeypatch.setattr(prune_module, "build_reference_index", wrap(prune_module.build_reference_index))
    return landed


class TestLateOutsideLink:
    def test_skips_candidate_when_outside_link_appears_before_deletion(
        self, top: Path, paths: TiromexPaths, candidate: PruneCandidate, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        landed = _land_after_first_scan(monkeypatch, lambda: commit_file(top, LATE, LINK, "feat: late link"))

        outcome = _prune(top, paths, candidate)

        assert landed == [True]
        _assert_protected(outcome, top, head(top))
        assert git(top, "log", "-1", "--format=%s").stdout.strip() == "feat: late link"
        assert git(top, "ls-tree", "--name-only", "HEAD", "--", T).stdout.strip() == T

    def test_skips_candidate_when_uncommitted_outside_link_appears_before_deletion(
        self, top: Path, paths: TiromexPaths, candidate: PruneCandidate, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        landed = _land_after_first_scan(monkeypatch, lambda: _write(top, LATE, LINK))
        head_before = head(top)

        outcome = _prune(top, paths, candidate)

        assert landed == [True]
        _assert_protected(outcome, top, head_before)
        assert (top / LATE).read_text(encoding="utf-8") == LINK

    def test_deletes_candidate_when_late_outside_note_does_not_link_it(
        self, top: Path, paths: TiromexPaths, candidate: PruneCandidate, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        near_miss = f"See [[{OTHER_ID}]] and [[{T_ID}0]].\n"
        landed = _land_after_first_scan(monkeypatch, lambda: commit_file(top, LATE, near_miss, "feat: late note"))

        outcome = _prune(top, paths, candidate)

        assert landed == [True]
        assert outcome == PruneOutcome(path=T, sha=head(top), skipped=None)
        assert not (top / T).exists()


class TestCommittedOutsideLink:
    def test_keeps_candidate_when_working_copy_removed_a_link_committed_in_head(
        self, top: Path, paths: TiromexPaths, candidate: PruneCandidate
    ) -> None:
        commit_file(top, OUTSIDE, LINK, "feat: link")
        _write(top, OUTSIDE, NO_LINK)
        head_before = head(top)

        outcome = _prune(top, paths, candidate)

        _assert_protected(outcome, top, head_before)
        assert (top / OUTSIDE).read_text(encoding="utf-8") == NO_LINK

    def test_keeps_candidate_when_the_index_removed_a_link_committed_in_head(
        self, top: Path, paths: TiromexPaths, candidate: PruneCandidate
    ) -> None:
        commit_file(top, OUTSIDE, LINK, "feat: link")
        _write(top, OUTSIDE, NO_LINK)
        git(top, "add", OUTSIDE)
        head_before = head(top)

        outcome = _prune(top, paths, candidate)

        _assert_protected(outcome, top, head_before)
        assert git(top, "show", f":{OUTSIDE}").stdout == NO_LINK

    def test_keeps_candidate_when_only_the_index_holds_the_link(
        self, top: Path, paths: TiromexPaths, candidate: PruneCandidate
    ) -> None:
        commit_file(top, OUTSIDE, NO_LINK, "feat: note")
        _write(top, OUTSIDE, LINK)
        git(top, "add", OUTSIDE)
        _write(top, OUTSIDE, NO_LINK)
        head_before = head(top)

        outcome = _prune(top, paths, candidate)

        _assert_protected(outcome, top, head_before)
        assert git(top, "show", f":{OUTSIDE}").stdout == LINK

    def test_deletes_candidate_when_no_outside_note_links_it_anywhere(
        self, top: Path, paths: TiromexPaths, candidate: PruneCandidate
    ) -> None:
        commit_file(top, OUTSIDE, f"See [[{OTHER_ID}]].\n", "feat: note")
        commit_file(top, OUTSIDE, NO_LINK, "feat: edit")
        _write(top, OUTSIDE, NO_LINK + "More.\n")

        outcome = _prune(top, paths, candidate)

        assert outcome == PruneOutcome(path=T, sha=head(top), skipped=None)
        assert not (top / T).exists()
        assert git(top, "ls-tree", "--name-only", "HEAD", "--", T).stdout == ""


class TestWikilinkWithOpenBrackets:
    @pytest.mark.parametrize(
        "text",
        [
            f"[[unfinished and then [[{T_ID}]] here.\n",
            f"[[unfinished\nSee [[{T_ID}]] here.\n",
            f"[[a [[{T_ID}]]\n",
        ],
        ids=["same line", "next line", "short prefix"],
    )
    def test_finds_the_valid_link_after_an_unfinished_opening_bracket(
        self, top: Path, paths: TiromexPaths, text: str
    ) -> None:
        commit_file(top, OUTSIDE, text, "feat: broken link")

        found = external_inbound(top, paths, T)

        assert len(found) == 1
        assert found[0].endswith(OUTSIDE)

    def test_protects_candidate_from_a_tx_run_note_with_an_unfinished_bracket_before_the_link(
        self, top: Path, paths: TiromexPaths, candidate: PruneCandidate
    ) -> None:
        commit_file(top, RUN, _run_note(f"[[unfinished\n[[{T_ID}]]"), "feat: run")
        head_before = head(top)

        outcome = _prune(top, paths, candidate)

        _assert_protected(outcome, top, head_before)

    @pytest.mark.parametrize(
        "text",
        [
            f"[[{T_ID}\n]]\n",
            f"[[unfinished\n{T_ID}]]\n",
            f"[[{OTHER_ID}]] and [[{T_ID}0]] and [[0{T_ID}]]\n",
            "[[unfinished\n",
        ],
        ids=["break inside link", "break before id", "near-miss ids", "no link"],
    )
    def test_ignores_captures_that_span_a_line_break_or_name_another_note(
        self, top: Path, paths: TiromexPaths, text: str
    ) -> None:
        commit_file(top, OUTSIDE, text, "feat: not a link")

        assert external_inbound(top, paths, T) == []

    def test_does_not_let_a_capture_contain_an_opening_bracket(self, top: Path, paths: TiromexPaths) -> None:
        commit_file(top, OUTSIDE, f"[[{T_ID} [[x]]\n", "feat: nested open")

        assert external_inbound(top, paths, T) == []
