"""``run_maintain`` reports no prune candidate that a committed or staged reference still protects.

The detection index must see references in HEAD and in the git index, not only in the work tree,
so the maintenance report and the dry run agree with what execution refuses. Every vault and git
repository lives under ``tmp_path``, and git never sees the host's config.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.sweep import MaintainResult, run_maintain
from bim.shared.git_commit import GitIdentity

from tests.tools.bim.tx.fixtures.ingest import commit_file, git, git_env, head, init_git_vault

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
IDENTITY = GitIdentity(name="Tess Sweep", email="tess@example.org")
PREFIX = "notes/tiromex"
T_ID = "20260411145301"
U_ID = "20260411145302"
T = f"{PREFIX}/{T_ID}.md"
U = f"{PREFIX}/{U_ID}.md"
OUTSIDE = "notes/journal/private.md"
NOW = dt.datetime(2026, 6, 1, tzinfo=dt.timezone.utc)
LINK = f"See [[{T_ID}]].\n"
NEAR_MISS = f"See [[20260411145399]] and [[{T_ID}0]] and [[0{T_ID}]] and 9{T_ID}.\n"
UNLINKED = "No link any more.\n"


def _concept(note_id: str) -> str:
    date = f"{note_id[0:4]}-{note_id[4:6]}-{note_id[6:8]}T{note_id[8:10]}:{note_id[10:12]}:{note_id[12:14]}+02:00"
    return (
        f'---\nid: {note_id}\ntitle: "Knowledge"\ndate: {date}\n'
        "tags: []\ntype: note\npublish: false\nprocessed: false\n"
        "concept-type: thesis\nassent: tentative\nlifecycle: fleeting\n"
        "---\n\n# Knowledge\n\nA claim.\n"
    )


def _sweep(paths: TiromexPaths, top: Path, *, pruning_enabled: bool, dry_run: bool) -> MaintainResult:
    return run_maintain(
        paths,
        top,
        identity=IDENTITY,
        now=NOW,
        max_body_lines=60,
        prune_window_days=30,
        pruning_enabled=pruning_enabled,
        dry_run=dry_run,
    )


def _committed_link(top: Path, text: str) -> None:
    """The outside note holds ``text`` in HEAD, then the work tree drops it."""
    commit_file(top, OUTSIDE, text, "feat: outside note")
    (top / OUTSIDE).write_text(UNLINKED, encoding="utf-8")


def _staged_link(top: Path, text: str) -> None:
    """The outside note is committed clean, then holds ``text`` only in the index."""
    commit_file(top, OUTSIDE, "Committed note.\n", "feat: outside note")
    (top / OUTSIDE).write_text(text, encoding="utf-8")
    git(top, "add", "--", OUTSIDE)
    (top / OUTSIDE).write_text(UNLINKED, encoding="utf-8")


PLACEMENTS = pytest.mark.parametrize("place", [_committed_link, _staged_link], ids=["head", "index"])
MODES = pytest.mark.parametrize(
    ("pruning_enabled", "dry_run"), [(False, False), (True, True)], ids=["report", "dry-run"]
)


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
    """A committed vault holding two idle fleeting candidates: T and the never-referenced U."""
    tx_notes.write(_concept(T_ID), T_ID)
    tx_notes.write(_concept(U_ID), U_ID)
    return init_git_vault(tx_vault.root)


class TestProtectedByCommittedOrStagedReference:
    @PLACEMENTS
    @MODES
    def test_sweep_does_not_report_a_candidate_referenced_only_in_head_or_the_index(
        self,
        paths: TiromexPaths,
        top: Path,
        place: Callable[[Path, str], None],
        pruning_enabled: bool,
        dry_run: bool,
    ) -> None:
        place(top, LINK)
        head_before = head(top)

        result = _sweep(paths, top, pruning_enabled=pruning_enabled, dry_run=dry_run)

        assert [c.path for c in result.prune_candidates] == [U]
        assert result.pruned == []
        assert (top / T).exists()
        assert (top / U).exists()
        assert head(top) == head_before

    @PLACEMENTS
    def test_sweep_with_pruning_enabled_deletes_the_unreferenced_candidate_and_keeps_the_protected_one(
        self, paths: TiromexPaths, top: Path, place: Callable[[Path, str], None]
    ) -> None:
        place(top, LINK)

        result = _sweep(paths, top, pruning_enabled=True, dry_run=False)

        assert result.pruned == [U]
        assert (top / T).exists()
        assert not (top / U).exists()


class TestUnreferencedCandidate:
    @PLACEMENTS
    @MODES
    def test_sweep_reports_both_candidates_when_the_history_only_nears_the_id(
        self,
        paths: TiromexPaths,
        top: Path,
        place: Callable[[Path, str], None],
        pruning_enabled: bool,
        dry_run: bool,
    ) -> None:
        place(top, NEAR_MISS)

        result = _sweep(paths, top, pruning_enabled=pruning_enabled, dry_run=dry_run)

        assert [c.path for c in result.prune_candidates] == [T, U]
        assert result.pruned == []
        assert (top / T).exists()

    @MODES
    def test_sweep_reports_both_candidates_when_nothing_references_them(
        self, paths: TiromexPaths, top: Path, pruning_enabled: bool, dry_run: bool
    ) -> None:
        commit_file(top, OUTSIDE, "Committed note.\n", "feat: outside note")

        result = _sweep(paths, top, pruning_enabled=pruning_enabled, dry_run=dry_run)

        assert [c.path for c in result.prune_candidates] == [T, U]
        assert result.pruned == []

    @PLACEMENTS
    def test_sweep_with_pruning_enabled_deletes_a_candidate_the_history_only_nears(
        self, paths: TiromexPaths, top: Path, place: Callable[[Path, str], None]
    ) -> None:
        place(top, NEAR_MISS)

        result = _sweep(paths, top, pruning_enabled=True, dry_run=False)

        assert result.pruned == [T, U]
        assert not (top / T).exists()
        assert not (top / U).exists()
