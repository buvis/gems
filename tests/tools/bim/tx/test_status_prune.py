"""The ``bim tx status`` prune count comes from the shared ``find_candidates`` predicate.

The dashboard counts candidates before the backlink check: a link from outside the
tiromex folder does not lower the count, a relation link from inside the folder does.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import bim.commands.tx.status as status_module
import pytest
from bim.commands.tx.shared.graph import TxGraph
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.prune import find_candidates
from bim.commands.tx.status import CommandTxStatus

from tests.tools.bim.tx.test_new_status import (
    A_ID,
    B_ID,
    C_ID,
    D_ID,
    E_ID,
    F_ID,
    G_ID,
    H_ID,
    NO_FRONT_MATTER,
    NOW,
    STATUS_KEYS,
    FakeGit,
    _concept,
    _link,
    _pairs,
)

if TYPE_CHECKING:
    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

AT_WINDOW = "2027-05-02T12:00:00+00:00"  # exactly 30 days before NOW
PAST_WINDOW = "2027-05-02T11:59:59+00:00"  # one second more than 30 days before NOW
TWO_DAYS_BEFORE = "2027-05-30T12:00:00+00:00"
TEN_DAYS_BEFORE = "2027-05-22T12:00:00+00:00"
PLAIN_ID = "20260420170000"
OUTSIDE_PLAIN_ID = "20260421180000"
PRUNE_LINE = 6


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


@pytest.fixture
def git(monkeypatch: pytest.MonkeyPatch) -> FakeGit:
    fake = FakeGit()
    monkeypatch.setattr("bim.commands.tx.status.subprocess.run", fake)
    return fake


@pytest.fixture
def mixed_vault(tx_vault: TxVault, tx_notes: TxNoteBuilder) -> TxVault:
    """A and B are idle candidates; C links out, F is linked to, D rejected, E delivered, H evergreen, G fresh."""
    _concept(tx_notes, A_ID)
    _concept(tx_notes, B_ID)
    _concept(tx_notes, C_ID, backmatter=[_link("supports", F_ID), _link("supports", A_ID[:-1])])
    _concept(tx_notes, D_ID, assent="rejected")
    _concept(tx_notes, E_ID, extra="delivered-as: essay-2026\n")
    _concept(tx_notes, F_ID)
    _concept(tx_notes, G_ID, extra=f"updated: {AT_WINDOW}\n")
    _concept(tx_notes, H_ID, lifecycle="evergreen")
    tx_notes.write(NO_FRONT_MATTER, "broken")
    return tx_vault


def _status(paths: TiromexPaths, **kwargs: Any) -> tuple[int, list[str], list[str]]:
    result = CommandTxStatus(paths, **kwargs).execute()
    assert result.success is True
    return result.metadata["prune_candidates"], result.output.splitlines(), list(result.warnings)


def _shared_count(paths: TiromexPaths, window: int, now: datetime = NOW) -> int:
    return len(find_candidates(TxGraph.build(paths), window_days=window, now=now))


class TestStatusPruneCount:
    @pytest.mark.parametrize(("window", "expected"), [(30, 2), (29, 3), (500, 0)])
    def test_status_prune_count_equals_the_shared_candidates(
        self, paths: TiromexPaths, mixed_vault: TxVault, git: FakeGit, window: int, expected: int
    ) -> None:
        count, lines, warnings = _status(paths, prune_window_days=window, now=NOW)

        assert count == expected
        assert count == _shared_count(paths, window)
        assert lines[PRUNE_LINE] == f"prune candidates: {expected} before backlink check (deletion report-only)"
        assert len([warning for warning in warnings if "notes/tiromex/broken.md" in warning]) == 1

    @pytest.mark.parametrize(
        ("updated", "expected"),
        [(AT_WINDOW, 0), (PAST_WINDOW, 1)],
        ids=["exactly-at-window", "one-second-past"],
    )
    def test_status_prune_counts_only_strictly_past_the_window(
        self, paths: TiromexPaths, tx_notes: TxNoteBuilder, git: FakeGit, updated: str, expected: int
    ) -> None:
        _concept(tx_notes, A_ID, extra=f"updated: {updated}\n")

        count, lines, _ = _status(paths, prune_window_days=30, now=NOW)

        assert count == expected
        assert count == _shared_count(paths, 30)
        assert lines[PRUNE_LINE] == f"prune candidates: {expected} before backlink check (deletion report-only)"

    @pytest.mark.parametrize(("days_later", "expected"), [(0, 2), (1, 3)])
    def test_status_prune_now_reaches_the_count(
        self, paths: TiromexPaths, mixed_vault: TxVault, git: FakeGit, days_later: int, expected: int
    ) -> None:
        now = NOW + timedelta(days=days_later)

        count, lines, _ = _status(paths, prune_window_days=30, now=now)

        assert count == expected
        assert count == _shared_count(paths, 30, now)
        assert lines[PRUNE_LINE] == f"prune candidates: {expected} before backlink check (deletion report-only)"

    @pytest.mark.parametrize(("window", "expected"), [(0, 2), (1, 2), (7, 1), (365, 0)])
    def test_status_prune_small_windows_reach_the_count(
        self, paths: TiromexPaths, tx_notes: TxNoteBuilder, git: FakeGit, window: int, expected: int
    ) -> None:
        _concept(tx_notes, A_ID, extra=f"updated: {TWO_DAYS_BEFORE}\n")
        _concept(tx_notes, B_ID, extra=f"updated: {TEN_DAYS_BEFORE}\n")

        count, lines, _ = _status(paths, prune_window_days=window, now=NOW)

        assert count == expected
        assert count == _shared_count(paths, window)
        assert lines[PRUNE_LINE] == f"prune candidates: {expected} before backlink check (deletion report-only)"

    def test_status_prune_counts_every_idle_candidate(
        self, paths: TiromexPaths, tx_notes: TxNoteBuilder, git: FakeGit
    ) -> None:
        for note_id in (A_ID, B_ID, C_ID, D_ID, E_ID, F_ID):
            _concept(tx_notes, note_id)

        count, lines, _ = _status(paths, prune_window_days=30, now=NOW)

        assert count == 6
        assert count == _shared_count(paths, 30)
        assert lines[PRUNE_LINE] == "prune candidates: 6 before backlink check (deletion report-only)"

    def test_status_prune_without_now_uses_the_real_clock(
        self, paths: TiromexPaths, tx_notes: TxNoteBuilder, git: FakeGit
    ) -> None:
        real_now = datetime.now(UTC)
        _concept(tx_notes, A_ID, extra=f"updated: {(real_now - timedelta(days=1)).isoformat()}\n")
        _concept(tx_notes, B_ID, extra=f"updated: {(real_now - timedelta(days=100)).isoformat()}\n")

        count, lines, _ = _status(paths, prune_window_days=30)

        assert count == 1
        assert count == _shared_count(paths, 30, datetime.now(UTC))
        assert lines[PRUNE_LINE] == "prune candidates: 1 before backlink check (deletion report-only)"

    @pytest.mark.parametrize("pruning_enabled", [True, False])
    def test_status_prune_empty_folder_counts_zero(
        self, paths: TiromexPaths, git: FakeGit, pruning_enabled: bool
    ) -> None:
        mode = "enabled" if pruning_enabled else "report-only"

        count, lines, warnings = _status(paths, prune_window_days=30, pruning_enabled=pruning_enabled, now=NOW)

        assert count == 0
        assert lines[PRUNE_LINE] == f"prune candidates: 0 before backlink check (deletion {mode})"
        assert warnings == []


class TestStatusPruneBacklinks:
    def test_status_prune_ignores_links_from_outside_the_folder(
        self, paths: TiromexPaths, tx_vault: TxVault, tx_notes: TxNoteBuilder, git: FakeGit
    ) -> None:
        _concept(tx_notes, A_ID)
        _concept(tx_notes, B_ID, backmatter=[_link("supports", A_ID)], folder=tx_vault.zettelkasten / "other")
        (tx_vault.root / "readme.md").write_text(f"See [[notes/tiromex/{A_ID}]] and {A_ID}.\n", encoding="utf-8")

        count, lines, _ = _status(paths, prune_window_days=30, now=NOW)

        assert count == 1
        assert count == _shared_count(paths, 30)
        assert lines[PRUNE_LINE] == "prune candidates: 1 before backlink check (deletion report-only)"

    def test_status_prune_ignores_plain_notes_naming_the_candidate(
        self, paths: TiromexPaths, tx_vault: TxVault, tx_notes: TxNoteBuilder, git: FakeGit
    ) -> None:
        _concept(tx_notes, A_ID)
        mention = f"Buy bread.\n\nSee [[notes/tiromex/{A_ID}]] and {A_ID}.\n"
        tx_notes.write(tx_notes.plain(PLAIN_ID).replace("Buy bread.\n", mention), PLAIN_ID)
        outside = tx_notes.plain(OUTSIDE_PLAIN_ID).replace("Buy bread.\n", mention)
        tx_notes.write(outside, OUTSIDE_PLAIN_ID, tx_vault.zettelkasten / "other")

        count, lines, _ = _status(paths, prune_window_days=30, now=NOW)

        assert count == 1
        assert count == _shared_count(paths, 30)
        assert lines[1] == "notes: 2 (concept: 1, index: 0, runs: 0, plain: 1)"
        assert lines[PRUNE_LINE] == "prune candidates: 1 before backlink check (deletion report-only)"

    def test_status_prune_drops_a_note_linked_from_inside_the_folder(
        self, paths: TiromexPaths, tx_notes: TxNoteBuilder, git: FakeGit
    ) -> None:
        _concept(tx_notes, A_ID)
        _concept(tx_notes, B_ID, backmatter=[_link("supports", A_ID)])

        count, lines, _ = _status(paths, prune_window_days=30, now=NOW)

        assert count == 0
        assert count == _shared_count(paths, 30)
        assert lines[PRUNE_LINE] == "prune candidates: 0 before backlink check (deletion report-only)"


class TestStatusPruneDashboard:
    @pytest.mark.parametrize(("pruning_enabled", "mode"), [(True, "enabled"), (False, "report-only")])
    def test_status_prune_keeps_every_other_line_and_key(
        self, paths: TiromexPaths, mixed_vault: TxVault, git: FakeGit, pruning_enabled: bool, mode: str
    ) -> None:
        result = CommandTxStatus(paths, prune_window_days=30, pruning_enabled=pruning_enabled, now=NOW).execute()

        lines = result.output.splitlines()
        assert len(lines) == 10
        assert lines[0] == f"tiromex: {paths.folder}"
        assert lines[1] == "notes: 8 (concept: 8, index: 0, runs: 0, plain: 0)"
        assert _pairs(lines[2], "lifecycle: ") == {"fleeting": 7, "evergreen": 1}
        assert _pairs(lines[3], "assent: ") == {"tentative": 7, "rejected": 1}
        assert lines[4] == "mean links/note: 0.25"
        assert lines[5] == "aporia notes: 0  open disagreement doubts: 0"
        assert lines[6] == f"prune candidates: 2 before backlink check (deletion {mode})"
        assert lines[7] == "git: tracked"
        assert lines[8] == "maintenance: never run (stale)"
        assert lines[9] == "sources: no mirror roots configured"
        assert set(result.metadata) == STATUS_KEYS
        assert result.metadata["prune_candidates"] == 2
        assert result.metadata["pruning_enabled"] is pruning_enabled


class TestStatusPruneModule:
    @pytest.mark.parametrize("name", ["_corroboration", "_is_prune_candidate"])
    def test_status_prune_private_predicates_are_gone(self, name: str) -> None:
        assert not hasattr(status_module, name)
        assert hasattr(status_module, "CommandTxStatus")
