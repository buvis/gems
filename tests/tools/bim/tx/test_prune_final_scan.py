"""Final-scan races and historical blob classification of ``bim tx`` prune.

Events that land while the final outside scan reads Git must still protect the candidate: an
unstaged backlink written during the blob reads, and a relation added to a tiromex note during the
scan. A committed plain note that links the candidate keeps protecting it after the working copy
turned that path into an uncommitted concept note. Every vault and git repository lives under
``tmp_path``.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.shared import prune as prune_module
from bim.commands.tx.shared.graph import TxGraph
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.prune import PruneCandidate, PruneOutcome, find_candidates, prune
from bim.shared.git_commit import GitIdentity

from tests.tools.bim.tx.fixtures.ingest import commit_file, git_env, head, init_git_vault

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
IDENTITY = GitIdentity(name="Tess Prune", email="tess@example.org")
PREFIX = "notes/tiromex"
T_ID = "20260411145301"
OTHER_ID = "20260411145399"
OPPONENT_ID = "20260411145306"
LINKER_ID = "20260411170000"
T = f"{PREFIX}/{T_ID}.md"
OPPONENT = f"{PREFIX}/{OPPONENT_ID}.md"
OUTSIDE = "notes/journal/private.md"
LATE = "notes/journal/late.md"
PLAIN_IN_FOLDER = f"{PREFIX}/{LINKER_ID}.md"
NOW = dt.datetime(2026, 6, 1, tzinfo=dt.timezone.utc)
LINK = f"See [[{T_ID}]].\n"
NEAR_MISS = f"See [[{OTHER_ID}]] and [[{T_ID}0]] and [[0{T_ID}]].\n"


def _date(note_id: str) -> str:
    return f"{note_id[0:4]}-{note_id[4:6]}-{note_id[6:8]}T{note_id[8:10]}:{note_id[10:12]}:{note_id[12:14]}+02:00"


def _concept(note_id: str, lifecycle: str = "fleeting", back: str = "") -> str:
    tail = f"\n---\n\n{back}\n" if back else ""
    return (
        f'---\nid: {note_id}\ntitle: "Knowledge"\ndate: {_date(note_id)}\n'
        "tags: []\ntype: note\npublish: false\nprocessed: false\n"
        f"concept-type: thesis\nassent: tentative\nlifecycle: {lifecycle}\n"
        "---\n\n# Knowledge\n\nA claim.\n" + tail
    )


def _plain(body: str) -> str:
    front = f"---\nid: {LINKER_ID}\ntitle: Plain\ndate: {_date(LINKER_ID)}\ntags: []\ntype: note\n---\n"
    return front + f"\n# Plain\n\n{body}"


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


def _assert_protected(outcome: PruneOutcome, top: Path, head_before: str) -> None:
    assert outcome.path == T
    assert outcome.sha is None
    assert isinstance(outcome.skipped, str)
    assert outcome.skipped.strip()
    assert (top / T).exists()
    assert head(top) == head_before


def _assert_deleted(outcome: PruneOutcome, top: Path) -> None:
    assert outcome == PruneOutcome(path=T, sha=head(top), skipped=None)
    assert not (top / T).exists()


@pytest.fixture
def after_final_git_reads(monkeypatch: pytest.MonkeyPatch) -> Callable[[Path, str], Callable[[], bool]]:
    """Write a file once, right after the second (final) read of committed texts returned.

    The returned probe says whether the final scan ran and the write happened.
    """

    def install(target: Path, text: str) -> Callable[[], bool]:
        real = prune_module._committed_texts
        calls = [0]

        def wrapper(top: Path) -> list[tuple[str, str]]:
            found = real(top)
            calls[0] += 1
            if calls[0] == 2:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
            return found

        monkeypatch.setattr(prune_module, "_committed_texts", wrapper)
        return lambda: calls[0] >= 2

    return install


class TestBacklinkDuringFinalBlobScan:
    def test_skips_candidate_when_unstaged_backlink_lands_during_the_final_blob_reads(
        self,
        top: Path,
        paths: TiromexPaths,
        candidate: PruneCandidate,
        after_final_git_reads: Callable[[Path, str], Callable[[], bool]],
    ) -> None:
        commit_file(top, OUTSIDE, "Committed note.\n", "feat: note")
        injected = after_final_git_reads(top / LATE, LINK)
        head_before = head(top)

        outcome = _prune(top, paths, candidate)

        assert injected()
        _assert_protected(outcome, top, head_before)
        assert (top / LATE).read_text(encoding="utf-8") == LINK

    def test_deletes_candidate_when_the_note_written_during_the_final_blob_reads_only_nears_the_id(
        self,
        top: Path,
        paths: TiromexPaths,
        candidate: PruneCandidate,
        after_final_git_reads: Callable[[Path, str], Callable[[], bool]],
    ) -> None:
        commit_file(top, OUTSIDE, "Committed note.\n", "feat: note")
        injected = after_final_git_reads(top / LATE, NEAR_MISS)

        outcome = _prune(top, paths, candidate)

        assert injected()
        _assert_deleted(outcome, top)


class TestRelationDuringSecondOutsideScan:
    def test_skips_candidate_when_a_tiromex_note_relates_to_it_during_the_second_scan(
        self,
        top: Path,
        paths: TiromexPaths,
        candidate: PruneCandidate,
        after_final_git_reads: Callable[[Path, str], Callable[[], bool]],
    ) -> None:
        text = _concept(OPPONENT_ID, "evergreen", back=f"- contradicts:: [[{PREFIX}/{T_ID}|K]]")
        injected = after_final_git_reads(top / OPPONENT, text)
        head_before = head(top)

        outcome = _prune(top, paths, candidate)

        assert injected()
        _assert_protected(outcome, top, head_before)
        assert (top / OPPONENT).read_text(encoding="utf-8") == text

    def test_deletes_candidate_when_the_tiromex_note_added_during_the_second_scan_relates_to_another_note(
        self,
        top: Path,
        paths: TiromexPaths,
        candidate: PruneCandidate,
        after_final_git_reads: Callable[[Path, str], Callable[[], bool]],
    ) -> None:
        text = _concept(OPPONENT_ID, "evergreen", back=f"- contradicts:: [[{PREFIX}/{T_ID}0|K]]")
        injected = after_final_git_reads(top / OPPONENT, text)

        outcome = _prune(top, paths, candidate)

        assert injected()
        _assert_deleted(outcome, top)


class TestHistoricalBlobKind:
    def test_keeps_candidate_when_a_committed_plain_backlink_became_an_uncommitted_concept(
        self, top: Path, paths: TiromexPaths, candidate: PruneCandidate
    ) -> None:
        commit_file(top, PLAIN_IN_FOLDER, _plain(LINK), "feat: plain link")
        (top / PLAIN_IN_FOLDER).write_text(_concept(LINKER_ID, "evergreen"), encoding="utf-8")
        head_before = head(top)

        outcome = _prune(top, paths, candidate)

        _assert_protected(outcome, top, head_before)

    def test_deletes_candidate_when_the_committed_plain_note_only_nears_the_id(
        self, top: Path, paths: TiromexPaths, candidate: PruneCandidate
    ) -> None:
        commit_file(top, PLAIN_IN_FOLDER, _plain(NEAR_MISS), "feat: plain near miss")
        (top / PLAIN_IN_FOLDER).write_text(_concept(LINKER_ID, "evergreen"), encoding="utf-8")

        outcome = _prune(top, paths, candidate)

        _assert_deleted(outcome, top)
