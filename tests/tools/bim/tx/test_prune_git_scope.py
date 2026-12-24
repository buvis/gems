"""Git scope of ``bim tx`` prune: broken HEAD, historical notes by location, changed graph notes, final re-scan.

A prune must never leave a committed or staged link dangling. It refuses when HEAD cannot be read
as a commit (an unborn HEAD is no failure), when a committed or staged concept or index note
outside the tiromex folder still links the candidate, when a graph note that is deleted or edited
without a commit still relates to the candidate in HEAD, and when a backlink lands during any graph
rebuild inside prune. Every vault and git repository lives under ``tmp_path``.
"""

from __future__ import annotations

import datetime as dt
import shutil
import subprocess
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.shared import prune as prune_module
from bim.commands.tx.shared.graph import TxGraph
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.prune import (
    PruneCandidate,
    PruneOutcome,
    build_reference_index,
    find_candidates,
    prune,
)
from bim.shared.git_commit import GitIdentity

from tests.tools.bim.tx.fixtures.ingest import commit_file, git, git_env, head, init_git_vault, init_repo

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
IDENTITY = GitIdentity(name="Tess Prune", email="tess@example.org")
PREFIX = "notes/tiromex"
U_ID = "20260411145302"
V_ID = "20260411145303"
K_ID = "20260411145310"
OUT_ID = "20260411145320"
U = f"{PREFIX}/{U_ID}.md"
V = f"{PREFIX}/{V_ID}.md"
K = f"{PREFIX}/{K_ID}.md"
OUTSIDE_NOTE = f"notes/other/{OUT_ID}.md"
JOURNAL = "notes/journal/private.md"
LATE = "notes/journal/late.md"
NOW = dt.datetime(2026, 6, 1, tzinfo=dt.timezone.utc)
LINK = f"See [[{U_ID}]].\n"
NEAR_ID = f"{U_ID}0"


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


def _linking_concept(note_id: str, target: str) -> str:
    """An evergreen concept note that relates to ``target`` (no relation when empty)."""
    return _concept(note_id, "evergreen", back=f"- contradicts:: [[{PREFIX}/{target}|K]]" if target else "")


def _linking_index(note_id: str, target: str) -> str:
    """An index note whose members block lists ``target`` (empty block when empty)."""
    members = f"- [[{PREFIX}/{target}|Knowledge]]\n" if target else ""
    return (
        f'---\nid: {note_id}\ntitle: "§ Topic"\ndate: {_date(note_id)}\n'
        "tags: []\ntype: index\npublish: false\nprocessed: false\n---\n"
        "\n# § Topic\n\nNotes on the topic.\n\n<!-- tx:members -->\n" + members + "<!-- /tx:members -->\n"
    )


KINDS = pytest.mark.parametrize("make", [_linking_concept, _linking_index], ids=["concept", "index"])


def _head_only(top: Path, rel: str, linked: str, unlinked: str) -> None:
    """``rel`` links in HEAD; the index and the work tree hold the unlinked text."""
    commit_file(top, rel, linked, "feat: linking note")
    (top / rel).write_text(unlinked, encoding="utf-8")
    git(top, "add", "--", rel)


def _index_only(top: Path, rel: str, linked: str, unlinked: str) -> None:
    """``rel`` is committed unlinked, links only in the index, and the work tree dropped the link."""
    commit_file(top, rel, unlinked, "feat: note")
    (top / rel).write_text(linked, encoding="utf-8")
    git(top, "add", "--", rel)
    (top / rel).write_text(unlinked, encoding="utf-8")


PLACEMENTS = pytest.mark.parametrize("place", [_head_only, _index_only], ids=["head-only", "index-only"])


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
    """A committed vault holding two idle fleeting candidates, U and V."""
    tx_notes.write(_concept(U_ID), U_ID)
    tx_notes.write(_concept(V_ID), V_ID)
    return init_git_vault(tx_vault.root)


@pytest.fixture
def candidate(top: Path, paths: TiromexPaths) -> PruneCandidate:
    found = find_candidates(TxGraph.build(paths), window_days=30, now=NOW)
    assert [c.path for c in found] == [U, V]
    return found[0]


def _offered(paths: TiromexPaths) -> list[str]:
    return [c.path for c in find_candidates(TxGraph.build(paths), window_days=30, now=NOW)]


def _prune(top: Path, paths: TiromexPaths, candidate: PruneCandidate) -> PruneOutcome:
    return prune(top, paths, candidate, window_days=30, now=NOW, identity=IDENTITY)


def _prune_u(top: Path, paths: TiromexPaths) -> PruneOutcome:
    return _prune(top, paths, PruneCandidate(path=U, reason="fleeting, unlinked, uncorroborated"))


def _commits(top: Path) -> int:
    return int(git(top, "rev-list", "--count", "HEAD").stdout.strip())


def _assert_refused(outcome: PruneOutcome, top: Path) -> None:
    assert outcome.path == U
    assert outcome.sha is None
    assert isinstance(outcome.skipped, str)
    assert outcome.skipped.strip()
    assert (top / U).exists()


def _assert_protected(outcome: PruneOutcome, top: Path, head_before: str) -> None:
    _assert_refused(outcome, top)
    assert head(top) == head_before


def _assert_deleted(outcome: PruneOutcome, top: Path) -> None:
    assert outcome == PruneOutcome(path=U, sha=head(top), skipped=None)
    assert not (top / U).exists()


def _lists(found: list[str], rel: str) -> bool:
    return any(entry.endswith(rel) for entry in found)


def _head_only_journal_backlink(top: Path) -> None:
    """A plain journal note linked U in HEAD; it left the index and the work tree."""
    commit_file(top, JOURNAL, LINK, "feat: journal link")
    git(top, "rm", "-q", "--cached", "--", JOURNAL)
    (top / JOURNAL).unlink()


BROKEN_IDS = pytest.mark.parametrize(
    "malformed", ["not a commit id", "deadbeef" * 4 + "dead"], ids=["garbage-text", "truncated-id"]
)


def _break_head(top: Path, malformed: str) -> Path:
    """Write a malformed id into the current branch ref: HEAD stays on that branch but cannot resolve."""
    branch = git(top, "symbolic-ref", "--short", "HEAD").stdout.strip()
    ref = top / ".git" / "refs" / "heads" / branch
    assert ref.is_file()
    ref.write_text(f"{malformed}\n", encoding="utf-8")
    with pytest.raises(subprocess.CalledProcessError) as probe:
        git(top, "rev-parse", "--verify", "-q", "HEAD")
    assert probe.value.stdout == ""
    # Not unborn: HEAD still names the branch and the branch ref file exists.
    assert git(top, "symbolic-ref", "-q", "--no-recurse", "HEAD").stdout.strip() == f"refs/heads/{branch}"
    assert ref.is_file()
    return ref


class TestBrokenHeadFailsClosed:
    @BROKEN_IDS
    def test_refuses_when_head_is_malformed_and_the_backlink_lives_only_in_head(
        self, top: Path, paths: TiromexPaths, candidate: PruneCandidate, malformed: str
    ) -> None:
        _head_only_journal_backlink(top)
        ref = _break_head(top, malformed)
        ref_before = ref.read_text(encoding="utf-8")

        outcome = _prune(top, paths, candidate)

        _assert_refused(outcome, top)
        assert "unreadable" in (outcome.skipped or "").lower()
        assert ref.read_text(encoding="utf-8") == ref_before

    @BROKEN_IDS
    def test_refuses_when_head_is_malformed_even_with_no_backlink_anywhere(
        self, top: Path, paths: TiromexPaths, candidate: PruneCandidate, malformed: str
    ) -> None:
        ref = _break_head(top, malformed)
        ref_before = ref.read_text(encoding="utf-8")

        outcome = _prune(top, paths, candidate)

        _assert_refused(outcome, top)
        assert "unreadable" in (outcome.skipped or "").lower()
        assert ref.read_text(encoding="utf-8") == ref_before

    def test_refuses_with_a_healthy_head_holding_the_head_only_backlink(
        self, top: Path, paths: TiromexPaths, candidate: PruneCandidate
    ) -> None:
        _head_only_journal_backlink(top)
        head_before = head(top)

        outcome = _prune(top, paths, candidate)

        _assert_protected(outcome, top, head_before)
        assert "unreadable" not in (outcome.skipped or "").lower()

    @pytest.mark.parametrize("staged", [False, True], ids=["untracked", "staged"])
    def test_unborn_head_gets_no_unreadable_git_refusal(
        self, tx_notes: TxNoteBuilder, tx_vault: TxVault, paths: TiromexPaths, staged: bool
    ) -> None:
        tx_notes.write(_concept(U_ID), U_ID)
        root = init_repo(tx_vault.root)
        if staged:
            git(root, "add", "--", U)
        [found] = find_candidates(TxGraph.build(paths), window_days=30, now=NOW)

        outcome = _prune(root, paths, found)

        assert outcome.path == U
        assert (outcome.sha is None) != (outcome.skipped is None)
        if outcome.skipped is None:
            assert outcome.sha == head(root)
            assert not (root / U).exists()
        else:
            assert "unreadable" not in outcome.skipped.lower()


class TestOutsideConceptOrIndexHistory:
    @KINDS
    @PLACEMENTS
    def test_refuses_while_an_outside_concept_or_index_note_links_the_candidate_in_head_or_the_index(
        self,
        top: Path,
        paths: TiromexPaths,
        candidate: PruneCandidate,
        make: Callable[[str, str], str],
        place: Callable[[Path, str, str, str], None],
    ) -> None:
        place(top, OUTSIDE_NOTE, make(OUT_ID, U_ID), make(OUT_ID, ""))
        head_before = head(top)

        committed = build_reference_index(top, paths, committed=True)
        work_tree = build_reference_index(top, paths)
        outcome = _prune(top, paths, candidate)

        assert _lists(committed.external_inbound(U), OUTSIDE_NOTE)
        assert not _lists(committed.external_inbound(V), OUTSIDE_NOTE)
        assert not _lists(work_tree.external_inbound(U), OUTSIDE_NOTE)
        _assert_protected(outcome, top, head_before)

    @KINDS
    @PLACEMENTS
    def test_deletes_candidate_when_the_outside_note_history_only_nears_the_id(
        self,
        top: Path,
        paths: TiromexPaths,
        candidate: PruneCandidate,
        make: Callable[[str, str], str],
        place: Callable[[Path, str, str, str], None],
    ) -> None:
        place(top, OUTSIDE_NOTE, make(OUT_ID, NEAR_ID), make(OUT_ID, ""))

        found = build_reference_index(top, paths, committed=True).external_inbound(U)
        outcome = _prune(top, paths, candidate)

        assert found == []
        _assert_deleted(outcome, top)

    @KINDS
    def test_scanner_does_not_count_an_unchanged_in_folder_concept_or_index_note_as_outside(
        self, top: Path, paths: TiromexPaths, make: Callable[[str, str], str]
    ) -> None:
        commit_file(top, K, make(K_ID, U_ID), "feat: in-folder link")

        found = build_reference_index(top, paths, committed=True).external_inbound(U)
        outcome = _prune_u(top, paths)

        assert not _lists(found, K)
        assert outcome.path == U
        if outcome.sha is None:
            assert (top / U).exists()
        else:
            assert U_ID not in git(top, "show", f"HEAD:{K}").stdout

    def test_refuses_candidate_related_by_an_unchanged_in_folder_concept(self, top: Path, paths: TiromexPaths) -> None:
        commit_file(top, K, _linking_concept(K_ID, U_ID), "feat: in-folder relation")
        head_before = head(top)

        outcome = _prune_u(top, paths)

        assert U not in _offered(paths)
        _assert_protected(outcome, top, head_before)


def _rm_work_tree(top: Path) -> None:
    (top / K).unlink()


def _drop_relation_work_tree(top: Path) -> None:
    (top / K).write_text(_linking_concept(K_ID, ""), encoding="utf-8")


def _git_rm(top: Path) -> None:
    git(top, "rm", "-q", "--", K)


CHANGES = pytest.mark.parametrize(
    "change", [_rm_work_tree, _drop_relation_work_tree, _git_rm], ids=["rm", "relation-dropped", "git-rm"]
)


def _commit_folder(top: Path) -> None:
    git(top, "add", "-A", "--", PREFIX)
    git(top, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "chore: commit graph change")


class TestChangedGraphNoteKeepsCommittedRelation:
    @CHANGES
    def test_refuses_while_the_uncommitted_graph_note_still_relates_to_the_candidate_in_head(
        self, top: Path, paths: TiromexPaths, change: Callable[[Path], None]
    ) -> None:
        commit_file(top, K, _linking_concept(K_ID, U_ID), "feat: relation")
        change(top)
        head_before = head(top)
        commits_before = _commits(top)

        committed = build_reference_index(top, paths, committed=True)
        offered = _offered(paths)
        outcome = _prune_u(top, paths)

        assert _lists(committed.external_inbound(U), K) or U not in offered
        assert not _lists(committed.external_inbound(V), K)
        _assert_protected(outcome, top, head_before)
        assert _commits(top) == commits_before

    @CHANGES
    def test_deletes_candidate_once_the_graph_note_change_is_committed(
        self, top: Path, paths: TiromexPaths, change: Callable[[Path], None]
    ) -> None:
        commit_file(top, K, _linking_concept(K_ID, U_ID), "feat: relation")
        change(top)
        _commit_folder(top)

        found = build_reference_index(top, paths, committed=True).external_inbound(U)
        offered = _offered(paths)
        outcome = _prune_u(top, paths)

        assert not _lists(found, K)
        assert U in offered
        _assert_deleted(outcome, top)

    def test_deletes_candidate_when_a_clean_in_folder_concept_only_nears_the_id(
        self, top: Path, paths: TiromexPaths
    ) -> None:
        commit_file(top, K, _linking_concept(K_ID, NEAR_ID), "feat: near relation")

        found = build_reference_index(top, paths, committed=True).external_inbound(U)
        outcome = _prune_u(top, paths)

        assert found == []
        _assert_deleted(outcome, top)


@pytest.fixture
def backlink_after_build(monkeypatch: pytest.MonkeyPatch) -> Callable[[Path, int | None], list[int]]:
    """Wrap ``TxGraph.build`` as prune sees it; after the k-th call returns, write an unstaged backlink.

    With ``k`` None the wrapper only counts. The returned list grows by one entry per build call.
    """
    real = prune_module.TxGraph.build

    def install(top: Path, k: int | None) -> list[int]:
        calls: list[int] = []

        def wrapper(*args: object, **kwargs: object) -> TxGraph:
            graph = real(*args, **kwargs)
            calls.append(len(calls) + 1)
            if len(calls) == k:
                target = top / LATE
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(LINK, encoding="utf-8")
            return graph

        monkeypatch.setattr(prune_module.TxGraph, "build", staticmethod(wrapper))
        return calls

    return install


def _restore(top: Path, pristine: Path) -> None:
    """Replace the vault (work tree and .git) with the pristine copy."""
    shutil.rmtree(top)
    shutil.copytree(pristine, top, symlinks=True)


class TestFinalRescanAfterGraphRebuild:
    def test_refuses_when_a_backlink_lands_after_any_graph_build_including_the_last(
        self,
        top: Path,
        paths: TiromexPaths,
        candidate: PruneCandidate,
        backlink_after_build: Callable[[Path, int | None], list[int]],
        tmp_path_factory: pytest.TempPathFactory,
    ) -> None:
        pristine = tmp_path_factory.mktemp("pristine") / "vault"
        shutil.copytree(top, pristine, symlinks=True)
        commits_before = _commits(top)
        counted = backlink_after_build(top, None)
        _prune(top, paths, candidate)
        total = len(counted)
        failures: list[str] = []
        for k in range(1, total + 1):
            _restore(top, pristine)
            calls = backlink_after_build(top, k)
            outcome = _prune(top, paths, candidate)
            last = " (the last graph build)" if k == total else ""
            if len(calls) < k or not (top / LATE).is_file():
                failures.append(f"k={k}{last}: hook never fired, {len(calls)} builds")
            elif outcome.skipped is None or not (top / U).exists() or _commits(top) != commits_before:
                failures.append(f"k={k}{last}: prune went ahead: {outcome}")

        assert total >= 1
        assert failures == [], f"backlink after build k of N={total} not caught: {failures}"

    def test_deletes_candidate_when_no_backlink_lands_during_the_builds(
        self, top: Path, paths: TiromexPaths, candidate: PruneCandidate
    ) -> None:
        commits_before = _commits(top)

        outcome = _prune(top, paths, candidate)

        _assert_deleted(outcome, top)
        assert _commits(top) == commits_before + 1
        assert not (top / LATE).exists()
