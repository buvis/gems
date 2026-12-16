"""The MOC sync of ``bim tx`` maintenance: index members blocks follow the concepts' parent links.

``plan_moc_sync`` compares each index note's ``<!-- tx:members -->`` block with the
concepts whose ``parent`` link points at the index; ``reconciled_text`` rewrites only
the span between the markers. Every vault lives under ``tmp_path``.
"""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.shared.format import parents
from bim.commands.tx.shared.graph import TxGraph
from bim.commands.tx.shared.moc_sync import MocDrift, plan_moc_sync, reconciled_text
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex

if TYPE_CHECKING:
    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

PREFIX = "notes/tiromex"
OPEN = "<!-- tx:members -->"
CLOSE = "<!-- /tx:members -->"
BEFORE = "\n# § Epistemology\n\nNotes on  what\tknowledge is.  \n\n"
AFTER = "\n\nClosing prose stays  here.\n"
EPI = f"{PREFIX}/epistemology.md"
EPI_OLD = f"{PREFIX}/epistemology-old.md"
ETHICS = f"{PREFIX}/ethics.md"
STALE = f"{PREFIX}/stale.md"
ALPHA = f"{PREFIX}/alpha.md"
ALPHABET = f"{PREFIX}/alphabet.md"
BETA = f"{PREFIX}/beta.md"
DELTA = f"{PREFIX}/delta.md"
KAPPA = f"{PREFIX}/kappa.md"
MULTI = f"{PREFIX}/multi.md"
TOPIC = f"{PREFIX}/topic.md"
OTHER_ALPHA = "notes/other/alpha.md"
GONE = f"{PREFIX}/gone.md"
BACK = "\n---\n\n- parent:: [[notes/tiromex/root|§ Root]]\n- source:: mirror:books/x.md\n"


def _front(note_id: str, title: str, note_type: str) -> str:
    date = f"{note_id[0:4]}-{note_id[4:6]}-{note_id[6:8]}T{note_id[8:10]}:{note_id[10:12]}:{note_id[12:14]}+02:00"
    return (
        "---\n"
        f"id: {note_id}\n"
        f'title: "{title}"\n'
        f"date: {date}\n"
        "tags: []\n"
        f"type: {note_type}\n"
        "publish: false\n"
        "processed: false\n"
        "---\n"
    )


def _rows(rows: list[tuple[str, str]]) -> str:
    return "".join(f"- [[{PREFIX}/{stem}|{title}]]\n" for stem, title in rows)


def _block(rows: list[tuple[str, str]]) -> str:
    return f"{OPEN}\n{_rows(rows)}{CLOSE}"


def _index(note_id: str, block: str) -> str:
    """An index note: prose with odd spacing, then ``block``, then more prose."""
    return _front(note_id, "§ Epistemology", "index") + BEFORE + block + AFTER


def _expected(note_id: str, lines: str) -> str:
    return _index(note_id, f"{OPEN}\n{lines}{CLOSE}")


def _with_parent(text: str, stem: str) -> str:
    """Append a ``parent`` backmatter link to a note that has no backmatter."""
    return text + f"\n---\n\n- parent:: [[{PREFIX}/{stem}|§ Epistemology]]\n"


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


@pytest.fixture
def graph(tx_notes: TxNoteBuilder, paths: TiromexPaths) -> TxGraph:
    """Three drifting indexes, one in sync, and near-miss parents that are not members."""
    tx_notes.write(tx_notes.concept("20260411145301", "Zeno holds", parent_id="epistemology"), "alpha")
    tx_notes.write(tx_notes.concept("20260411145302", "Beta | follows", parent_id="epistemology"), "beta")
    tx_notes.write(tx_notes.concept("20260411145303", "Gamma rules", parent_id="ethics"), "gamma")
    tx_notes.write(tx_notes.concept("20260411145304", "Delta drifts", parent_id="epistemology-old"), "delta")
    tx_notes.write(tx_notes.concept("20260411145305", "Epsilon", parent_id="sub/epistemology"), "epsilon")
    tx_notes.write(_with_parent(tx_notes.plain(), "epistemology"), "shopping")
    tx_notes.write(_with_parent(tx_notes.run(), "epistemology"), "run")
    tx_notes.write(_index("20260411140000", _block([("alpha", "Old alpha"), ("alphabet", "Alphabet")])), "epistemology")
    tx_notes.write(_index("20260411140001", _block([])), "epistemology-old")
    tx_notes.write(_index("20260411140002", _block([("gamma", "Gamma rules")])), "ethics")
    tx_notes.write(_index("20260411140003", _block([("alpha", "Zeno holds")])), "stale")
    return TxGraph.build(paths)


EXPECTED = [
    MocDrift(moc_path=EPI_OLD, desired=(DELTA,), added=(DELTA,), removed=()),
    MocDrift(moc_path=EPI, desired=(ALPHA, BETA), added=(BETA,), removed=(ALPHABET,)),
    MocDrift(moc_path=STALE, desired=(), added=(), removed=(ALPHA,)),
]


class TestPlanMocSync:
    def test_plan_moc_sync_reports_every_drifting_index_sorted_by_moc_path(self, graph: TxGraph) -> None:
        assert set(graph.indexes) == {EPI, EPI_OLD, ETHICS, STALE}

        assert plan_moc_sync(graph) == EXPECTED

    def test_plan_moc_sync_sorts_by_moc_path_whatever_the_index_order(self, graph: TxGraph) -> None:
        reversed_graph = TxGraph(
            concepts=dict(reversed(list(graph.concepts.items()))),
            indexes=dict(reversed(list(graph.indexes.items()))),
            all_notes=graph.all_notes,
            unparsed=graph.unparsed,
        )

        assert plan_moc_sync(reversed_graph) == EXPECTED

    def test_plan_moc_sync_desired_holds_only_concepts_whose_parent_is_the_index(self, graph: TxGraph) -> None:
        drifts = {drift.moc_path: drift for drift in plan_moc_sync(graph)}

        assert drifts[EPI].desired == (ALPHA, BETA)
        assert f"{PREFIX}/shopping.md" not in drifts[EPI].desired  # a plain note with a parent link
        assert f"{PREFIX}/run.md" not in drifts[EPI].desired  # a run note with a parent link
        assert DELTA not in drifts[EPI].desired  # parent epistemology-old shares the prefix
        assert f"{PREFIX}/epsilon.md" not in drifts[EPI].desired  # parent sub/epistemology shares the suffix
        assert drifts[EPI_OLD].desired == (DELTA,)

    def test_plan_moc_sync_skips_an_index_whose_block_matches(self, graph: TxGraph) -> None:
        assert ETHICS not in {drift.moc_path for drift in plan_moc_sync(graph)}

    def test_plan_moc_sync_of_an_empty_folder_is_empty(self, paths: TiromexPaths) -> None:
        assert plan_moc_sync(TxGraph.build(paths)) == []

    def test_plan_moc_sync_ignores_member_order_and_repeats(self, tx_notes: TxNoteBuilder, paths: TiromexPaths) -> None:
        tx_notes.write(tx_notes.concept("20260411145301", "Zeno holds", parent_id="epistemology"), "alpha")
        tx_notes.write(tx_notes.concept("20260411145302", "Beta follows", parent_id="epistemology"), "beta")
        rows = [("beta", "Beta follows"), ("alpha", "Zeno holds"), ("alpha", "Old alpha")]
        tx_notes.write(_index("20260411140000", _block(rows)), "epistemology")

        assert plan_moc_sync(TxGraph.build(paths)) == []


MALFORMED = {
    "no markers": "",
    "two open markers": f"{OPEN}\n{OPEN}\n{_rows([('alpha', 'Zeno holds')])}{CLOSE}",
    "two close markers": f"{OPEN}\n{_rows([('alpha', 'Zeno holds')])}{CLOSE}\n{CLOSE}",
    "close before open": f"{CLOSE}\n{_rows([('alpha', 'Zeno holds')])}{OPEN}",
    "open marker only": f"{OPEN}\n{_rows([('alpha', 'Zeno holds')])}",
}


class TestMocMalformedBlocks:
    @pytest.mark.parametrize("block", list(MALFORMED.values()), ids=list(MALFORMED))
    def test_moc_sync_leaves_a_missing_or_malformed_block_alone(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths, block: str
    ) -> None:
        tx_notes.write(tx_notes.concept("20260411145301", "Zeno holds", parent_id="broken"), "alpha")
        tx_notes.write(tx_notes.concept("20260411145302", "Beta follows", parent_id="fine"), "beta")
        tx_notes.write(_index("20260411140000", block), "broken")
        tx_notes.write(_index("20260411140001", _block([])), "fine")
        graph = TxGraph.build(paths)
        broken = f"{PREFIX}/broken.md"
        fine = f"{PREFIX}/fine.md"
        drift = MocDrift(moc_path=broken, desired=(ALPHA,), added=(ALPHA,), removed=())

        assert plan_moc_sync(graph) == [MocDrift(moc_path=fine, desired=(BETA,), added=(BETA,), removed=())]
        same_shape = MocDrift(moc_path=fine, desired=(ALPHA,), added=(ALPHA,), removed=())
        assert reconciled_text(graph.indexes[broken], drift, graph) is None
        assert reconciled_text(graph.indexes[fine], same_shape, graph) == _expected(
            "20260411140001", f"- [[{PREFIX}/alpha|Zeno holds]]\n"
        )


class TestReconciledText:
    def test_moc_reconciled_text_rewrites_only_the_member_span(self, graph: TxGraph) -> None:
        drifts = {drift.moc_path: drift for drift in plan_moc_sync(graph)}

        text = reconciled_text(graph.indexes[EPI], drifts[EPI], graph)

        assert text == _expected(
            "20260411140000", f"- [[{PREFIX}/alpha|Zeno holds]]\n- [[{PREFIX}/beta|Beta  follows]]\n"
        )
        assert reconciled_text(graph.indexes[EPI_OLD], drifts[EPI_OLD], graph) == _expected(
            "20260411140001", f"- [[{PREFIX}/delta|Delta drifts]]\n"
        )

    def test_moc_reconciled_text_empties_a_stale_block(self, graph: TxGraph) -> None:
        drift = next(drift for drift in plan_moc_sync(graph) if drift.moc_path == STALE)

        assert reconciled_text(graph.indexes[STALE], drift, graph) == _expected("20260411140003", "")

    def test_moc_reconciled_text_reads_the_snapshot_and_the_titles_of_the_given_graph(
        self, graph: TxGraph, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        drift = next(drift for drift in plan_moc_sync(graph) if drift.moc_path == EPI)
        tx_notes.write(tx_notes.concept("20260411145301", "Zeno revised", parent_id="epistemology"), "alpha")
        tx_notes.write(_front("20260411140000", "§ Epistemology", "index") + "\nOther prose.\n", "epistemology")
        later = TxGraph.build(paths)

        text = reconciled_text(graph.indexes[EPI], drift, later)

        assert text == _expected(
            "20260411140000", f"- [[{PREFIX}/alpha|Zeno revised]]\n- [[{PREFIX}/beta|Beta  follows]]\n"
        )

    def test_moc_reconcile_is_idempotent(self, graph: TxGraph, paths: TiromexPaths) -> None:
        for drift in plan_moc_sync(graph):
            text = reconciled_text(graph.indexes[drift.moc_path], drift, graph)
            assert text is not None
            (paths.vault_root / drift.moc_path).write_text(text, encoding="utf-8")
        again = TxGraph.build(paths)

        assert plan_moc_sync(again) == []
        same = MocDrift(moc_path=EPI, desired=(ALPHA, BETA), added=(), removed=())
        assert reconciled_text(again.indexes[EPI], same, again) == again.indexes[EPI].raw.decode("utf-8")

    def test_moc_reconciled_text_drops_a_member_missing_from_desired(self, graph: TxGraph) -> None:
        drift = MocDrift(moc_path=EPI, desired=(BETA,), added=(BETA,), removed=(ALPHA, ALPHABET))

        text = reconciled_text(graph.indexes[EPI], drift, graph)

        assert text == _expected("20260411140000", f"- [[{PREFIX}/beta|Beta  follows]]\n")
        assert ALPHA in {drift.moc_path: drift for drift in plan_moc_sync(graph)}[EPI].desired

    def test_moc_drift_is_a_frozen_slotted_record(self) -> None:
        drift = MocDrift(moc_path=EPI, desired=(ALPHA,), added=(ALPHA,), removed=())
        field = "moc_path"

        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(drift, field, STALE)
        assert drift.moc_path == EPI
        assert not hasattr(drift, "__dict__")


@pytest.fixture
def wide(tx_notes: TxNoteBuilder, paths: TiromexPaths) -> TxGraph:
    """Several members to add and remove, a two-parent concept, an index child and an index backmatter."""
    one = f"- parent:: [[{PREFIX}/epistemology|§ Epistemology]]"
    multi = tx_notes.concept("20260411145305", "Multi parent", parent_id="epistemology")
    tx_notes.write(multi.replace(one, one + f", [[{PREFIX}/ethics|§ Ethics]]"), "multi")
    tx_notes.write(tx_notes.concept("20260411145309", "Zeno late id", parent_id="epistemology"), "alpha")
    tx_notes.write(tx_notes.concept("20260411145302", "Kappa kept", parent_id="epistemology"), "kappa")
    tx_notes.write(tx_notes.concept("20260411145301", "Beta early id", parent_id="epistemology"), "beta")
    rows = f"- [[{PREFIX}/gone|Gone]]\n- [[{PREFIX}/kappa|Kappa kept]]\n- [[notes/other/alpha|Alpha elsewhere]]\n"
    tx_notes.write(_index("20260411140000", f"{OPEN}\n{rows}{CLOSE}") + BACK, "epistemology")
    tx_notes.write(_index("20260411140001", _block([])), "ethics")
    tx_notes.write(_with_parent(_index("20260411140002", _block([])), "epistemology"), "topic")
    return TxGraph.build(paths)


class TestMocWideBlocks:
    def test_moc_plan_sorts_desired_added_and_removed_by_path(self, wide: TxGraph) -> None:
        assert plan_moc_sync(wide) == [
            MocDrift(
                moc_path=EPI,
                desired=(ALPHA, BETA, KAPPA, MULTI),
                added=(ALPHA, BETA, MULTI),
                removed=(OTHER_ALPHA, GONE),
            ),
            MocDrift(moc_path=ETHICS, desired=(MULTI,), added=(MULTI,), removed=()),
        ]

    def test_moc_plan_counts_every_parent_link_of_a_concept(self, wide: TxGraph) -> None:
        assert len(parents(wide.concepts[MULTI].note.data)) == 2
        drifts = {drift.moc_path: drift for drift in plan_moc_sync(wide)}

        assert MULTI in drifts[EPI].desired
        assert MULTI in drifts[ETHICS].desired

    def test_moc_plan_does_not_count_an_index_with_a_parent_link(self, wide: TxGraph) -> None:
        assert [link.target for link in parents(wide.indexes[TOPIC].note.data)] == [f"{PREFIX}/epistemology"]
        drifts = {drift.moc_path: drift for drift in plan_moc_sync(wide)}

        assert TOPIC not in drifts[EPI].desired
        assert TOPIC not in drifts  # its own empty block has no member concepts

    def test_moc_plan_reads_a_same_stem_row_in_another_folder_as_a_different_note(self, wide: TxGraph) -> None:
        drift = {drift.moc_path: drift for drift in plan_moc_sync(wide)}[EPI]

        assert OTHER_ALPHA in drift.removed
        assert ALPHA in drift.added

    def test_moc_reconciled_text_keeps_the_backmatter_after_the_block(self, wide: TxGraph) -> None:
        drift = {drift.moc_path: drift for drift in plan_moc_sync(wide)}[EPI]
        lines = (
            f"- [[{PREFIX}/alpha|Zeno late id]]\n- [[{PREFIX}/beta|Beta early id]]\n"
            f"- [[{PREFIX}/kappa|Kappa kept]]\n- [[{PREFIX}/multi|Multi parent]]\n"
        )

        assert reconciled_text(wide.indexes[EPI], drift, wide) == _expected("20260411140000", lines) + BACK
