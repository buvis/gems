"""The prune sweep of ``bim tx`` maintenance: candidates and the reference scan outside the graph.

``find_candidates`` is a pure predicate over the ``TxGraph``: fleeting, unlinked, uncorroborated
concepts idle beyond the window. ``external_inbound`` scans every ``*.md`` file of the git
work-tree that is not a concept or index note of the tiromex folder for a link to the candidate;
``ReferenceIndex`` answers the same question from one pre-built scan. Every vault and git
repository lives under ``tmp_path``, and git never sees the host's config.
"""

from __future__ import annotations

import datetime as dt
import os
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.shared.graph import TxGraph
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.prune import PruneCandidate, build_reference_index, external_inbound, find_candidates

from tests.tools.bim.tx.fixtures.ingest import git_env, init_git_vault

if TYPE_CHECKING:
    from pathlib import Path

    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
PREFIX = "notes/tiromex"
T_ID = "20260411145301"  # dated 2026-04-11T12:53:01Z
U_ID = "20260420090000"  # dated 2026-04-20T07:00:00Z
K_ID = "20260411145302"
T = f"{PREFIX}/{T_ID}.md"
U = f"{PREFIX}/{U_ID}.md"
K = f"{PREFIX}/{K_ID}.md"
NOBODY = f"{PREFIX}/20260411145309.md"
NOW = dt.datetime(2026, 6, 1, tzinfo=dt.timezone.utc)
T_ANCHOR = dt.datetime(2026, 4, 11, 12, 53, 1, tzinfo=dt.timezone.utc)
FLEETING = "assent: tentative\nlifecycle: fleeting\n"
EVERGREEN = "assent: tentative\nlifecycle: evergreen\n"


def _date(note_id: str) -> str:
    return f"{note_id[0:4]}-{note_id[4:6]}-{note_id[6:8]}T{note_id[8:10]}:{note_id[10:12]}:{note_id[12:14]}+02:00"


def _concept(
    note_id: str, title: str = "Knowledge", *, extra: str = FLEETING, back: tuple[str, ...] = (), body: str = "A claim."
) -> str:
    """A concept note dated by its id, with a parent link and extra backmatter lines."""
    lines = [f"- parent:: [[{PREFIX}/20260411140000|§ Epistemology]]", *back]
    return (
        "---\n"
        f"id: {note_id}\n"
        f'title: "{title}"\n'
        f"date: {_date(note_id)}\n"
        "tags: []\ntype: note\npublish: false\nprocessed: false\n"
        "concept-type: thesis\n"
        f"{extra}"
        "---\n"
        f"\n# {title}\n\n{body}\n\n---\n\n" + "\n".join(lines) + "\n"
    )


def _reason(days: int, window: int) -> str:
    return f"fleeting, unlinked, uncorroborated, idle {days}d (window {window}d)"


@pytest.fixture(autouse=True)
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in git_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    for name in IDENTITY_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


class TestFindCandidates:
    def test_find_candidates_returns_idle_fleeting_unlinked_notes_with_the_exact_reason(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        tx_notes.write(_concept(T_ID), T_ID)
        tx_notes.write(_concept(U_ID, "Later"), U_ID)
        tx_notes.write(_concept(K_ID, "Kept", extra=EVERGREEN), K_ID)
        tx_notes.write(tx_notes.index(members=[(T_ID, "Knowledge"), (U_ID, "Later")]), "20260411140000")
        graph = TxGraph.build(paths)

        assert find_candidates(graph, window_days=30, now=NOW) == [
            PruneCandidate(path=T, reason="fleeting, unlinked, uncorroborated, idle 50d (window 30d)"),
            PruneCandidate(path=U, reason="fleeting, unlinked, uncorroborated, idle 41d (window 30d)"),
        ]
        assert find_candidates(graph, window_days=45, now=NOW) == [PruneCandidate(path=T, reason=_reason(50, 45))]
        later = NOW + dt.timedelta(days=10)
        assert find_candidates(graph, window_days=45, now=later) == [
            PruneCandidate(path=T, reason=_reason(60, 45)),
            PruneCandidate(path=U, reason=_reason(51, 45)),
        ]
        assert find_candidates(graph, window_days=60, now=NOW) == []

    def test_find_candidates_of_an_empty_folder_is_empty(self, paths: TiromexPaths) -> None:
        assert find_candidates(TxGraph.build(paths), window_days=30, now=NOW) == []

    def test_find_candidates_exactly_at_the_window_is_not_a_candidate(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        tx_notes.write(_concept(T_ID), T_ID)
        graph = TxGraph.build(paths)

        assert find_candidates(graph, window_days=30, now=T_ANCHOR + dt.timedelta(days=30)) == []
        just_after = T_ANCHOR + dt.timedelta(days=30, seconds=1)
        assert find_candidates(graph, window_days=30, now=just_after) == [PruneCandidate(T, _reason(30, 30))]

    def test_find_candidates_sorts_by_path_whatever_the_graph_order(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        tx_notes.write(_concept(T_ID), T_ID)
        tx_notes.write(_concept(U_ID, "Later"), U_ID)
        graph = TxGraph.build(paths)
        reversed_graph = TxGraph(
            concepts=dict(reversed(list(graph.concepts.items()))),
            indexes=graph.indexes,
            all_notes=dict(reversed(list(graph.all_notes.items()))),
            unparsed=graph.unparsed,
        )

        assert [c.path for c in find_candidates(reversed_graph, window_days=30, now=NOW)] == [T, U]


_NO_DATE = _concept(T_ID).replace(f"date: {_date(T_ID)}\n", "")
EXCLUDED = {
    "lifecycle literature": _concept(T_ID, extra="assent: tentative\nlifecycle: literature\n"),
    "lifecycle fleeting-old": _concept(T_ID, extra="assent: tentative\nlifecycle: fleeting-old\n"),
    "lifecycle missing": _concept(T_ID, extra="assent: tentative\n"),
    "assent rejected": _concept(T_ID, extra="assent: rejected\nlifecycle: fleeting\n"),
    "delivered-as set": _concept(T_ID, extra=FLEETING + 'delivered-as: "[[notes/other/essay|Essay]]"\n'),
    "outbound relation": _concept(T_ID, back=(f"- contradicts:: [[{PREFIX}/{K_ID}|Kept]]",)),
    "no updated and no date": _NO_DATE,
}
KEPT = {
    "assent tentative": _concept(T_ID),
    "assent accepted": _concept(T_ID, extra="assent: accepted\nlifecycle: fleeting\n"),
    "delivered-as empty": _concept(T_ID, extra=FLEETING + 'delivered-as: ""\n'),
    "only a parent link and a source": _concept(T_ID, back=("- source:: mirror:books/x.md",)),
    "no date but updated": _NO_DATE.replace(FLEETING, FLEETING + "updated: 2026-04-11T12:53:01+00:00\n"),
}


class TestFindCandidatesExclusions:
    @pytest.mark.parametrize("text", list(EXCLUDED.values()), ids=list(EXCLUDED))
    def test_find_candidates_excludes_a_note_failing_one_condition(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths, text: str
    ) -> None:
        tx_notes.write(text, T_ID)

        assert find_candidates(TxGraph.build(paths), window_days=30, now=NOW) == []

    @pytest.mark.parametrize("text", list(KEPT.values()), ids=list(KEPT))
    def test_find_candidates_keeps_a_note_of_the_same_shape_that_meets_every_condition(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths, text: str
    ) -> None:
        tx_notes.write(text, T_ID)

        assert find_candidates(TxGraph.build(paths), window_days=30, now=NOW) == [PruneCandidate(T, _reason(50, 30))]

    def test_find_candidates_skips_a_note_with_an_inbound_relation_but_not_a_near_miss(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        near = (f"- supports:: [[{PREFIX}/{U_ID}-old|Old]], [[notes/other/{U_ID}|Other]]",)
        back = (f"- contradicts:: [[{PREFIX}/{T_ID}|Knowledge]]", *near)
        tx_notes.write(_concept(T_ID), T_ID)
        tx_notes.write(_concept(U_ID, "Later"), U_ID)
        tx_notes.write(_concept(K_ID, "Kept", extra=EVERGREEN, back=back), K_ID)

        assert find_candidates(TxGraph.build(paths), window_days=30, now=NOW) == [PruneCandidate(U, _reason(41, 30))]

    def test_find_candidates_anchor_prefers_updated_over_date(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        recent_update = _concept(T_ID, extra=FLEETING + "updated: 2026-05-25T00:00:00+00:00\n")
        old_update = _concept(U_ID, "Later", extra=FLEETING + "updated: 2026-04-01T00:00:00+00:00\n")
        tx_notes.write(recent_update, T_ID)
        tx_notes.write(old_update.replace(f"date: {_date(U_ID)}", "date: 2026-05-28T00:00:00+00:00"), U_ID)

        assert find_candidates(TxGraph.build(paths), window_days=30, now=NOW) == [PruneCandidate(U, _reason(61, 30))]

    def test_find_candidates_is_pure_and_ignores_body_links_and_index_members(
        self, tx_notes: TxNoteBuilder, tx_vault: TxVault, paths: TiromexPaths
    ) -> None:
        tx_notes.write(_concept(T_ID), T_ID)
        tx_notes.write(tx_notes.plain().replace("Buy bread.", f"See [[{T_ID}]]."), "shopping")
        tx_notes.write(tx_notes.index(members=[(T_ID, "Knowledge")]), "20260411140000")
        tx_notes.write(f"See [[{PREFIX}/{T_ID}]].\n", "journal", folder=tx_vault.zettelkasten / "journal")

        assert find_candidates(TxGraph.build(paths), window_days=30, now=NOW) == [PruneCandidate(T, _reason(50, 30))]


RUN_LINKS = {
    "run-id": f"[[{T_ID}]]",
    "run-title": f"[[{PREFIX}/{T_ID}|Knowledge]]",
    "run-heading": f"[[{PREFIX}/{T_ID}#Claims]]",
    "run-suffix": f"[[{PREFIX}/{T_ID}.md]]",
    "run-zk": f"[[tiromex/{T_ID}]]",
}
RUN_NEAR = (
    f"Mentions {T_ID} bare. [[notes/other/{T_ID}]] [[{PREFIX}/{T_ID}-old]] [[tiromex/sub/{T_ID}]] [[{T_ID[:-1]}]]"
)
T_REFERRERS = sorted(
    [
        "inbox.md",
        "notes/journal/bare.md",
        "notes/journal/run-combo.md",
        "notes/other/concept.md",
        "notes/other/index.md",  # an index note outside the folder is scanned
        *(f"{PREFIX}/{stem}.md" for stem in RUN_LINKS),
        f"{PREFIX}/plain-bare.md",  # a bare id in a PLAIN note inside the folder counts
        f"{PREFIX}/shopping.md",
    ]
)
K_REFERRERS = ["notes/journal/near.md"]


def _run(tx_notes: TxNoteBuilder, note_id: str, body: str) -> str:
    return tx_notes.run(note_id, "Run").replace("Processed one source.", body)


@pytest.fixture
def refs(tx_notes: TxNoteBuilder, tx_vault: TxVault, tmp_path: Path) -> Path:
    """A git vault whose files reference ``T`` (and once ``K``) in every counted and uncounted way."""
    journal, other = tx_vault.zettelkasten / "journal", tx_vault.zettelkasten / "other"
    tx_notes.write(_concept(T_ID), T_ID)
    tx_notes.write(_concept(K_ID, "Kept", extra=EVERGREEN, body=f"See [[{T_ID}]] and {T_ID}."), K_ID)
    tx_notes.write(tx_notes.index(members=[(T_ID, "Knowledge")]), "20260411140000")
    tx_notes.write(tx_notes.plain().replace("Buy bread.", f"See [[{T_ID}]]."), "shopping")
    for offset, (stem, link) in enumerate(RUN_LINKS.items()):
        tx_notes.write(_run(tx_notes, f"2026041115000{offset}", f"Linked {link}."), stem)
    tx_notes.write(_run(tx_notes, "20260411150009", RUN_NEAR), "run-near")
    tx_notes.write(tx_notes.plain("20260411160001").replace("Buy bread.", f"Mentions {T_ID}."), "plain-bare")
    top = init_git_vault(tx_vault.root)
    tx_notes.write(_run(tx_notes, "20260411151000", f"[[tiromex/{T_ID}.md#Claims|c]]"), "run-combo", folder=journal)
    tx_notes.write(_run(tx_notes, "20260411151001", f"Mentions {T_ID} bare only."), "run-bare", folder=journal)
    tx_notes.write(tx_notes.index("20260411170001", "§ Elsewhere", members=[(T_ID, "K")]), "index", folder=other)
    tx_notes.write(f"Talked about {T_ID} today.\n", "bare", folder=journal)
    tx_notes.write(f"Not 2{T_ID}, not {T_ID}2, not {T_ID[:-1]}; but {K_ID}.\n", "near", folder=journal)
    tx_notes.write(_concept("20260411170000", "Elsewhere", body=f"See [[{T_ID}|it]]."), "concept", folder=other)
    tx_notes.write(f"See [[{T_ID}]].\n", "inbox", folder=top)
    (journal / "linked.txt").write_text(f"See [[{T_ID}]].\n", encoding="utf-8")
    tx_notes.write(f"See [[{T_ID}]].\n", "linked", folder=top / ".git" / "info")
    tx_notes.write(f"See [[{T_ID}]].\n", "outside-top", folder=tmp_path)
    return top


class TestExternalInbound:
    def test_prune_external_inbound_finds_every_counted_reference_and_no_other(
        self, refs: Path, paths: TiromexPaths
    ) -> None:
        assert sorted(external_inbound(refs, paths, T)) == T_REFERRERS

    def test_prune_external_inbound_answers_per_target(self, refs: Path, paths: TiromexPaths) -> None:
        assert sorted(external_inbound(refs, paths, K)) == K_REFERRERS
        assert external_inbound(refs, paths, NOBODY) == []

    def test_prune_external_inbound_of_a_vault_without_references_is_empty(
        self, tx_notes: TxNoteBuilder, tx_vault: TxVault, paths: TiromexPaths
    ) -> None:
        tx_notes.write(_concept(T_ID), T_ID)
        top = init_git_vault(tx_vault.root)

        assert external_inbound(top, paths, T) == []

    @pytest.mark.skipif(os.name != "posix" or os.geteuid() == 0, reason="needs a non-root POSIX user")
    def test_prune_external_inbound_counts_an_unreadable_file_as_a_reference_candidate_protected(
        self, tx_notes: TxNoteBuilder, tx_vault: TxVault, paths: TiromexPaths
    ) -> None:
        tx_notes.write(_concept(T_ID), T_ID)
        top = init_git_vault(tx_vault.root)
        journal = tx_vault.zettelkasten / "journal"
        tx_notes.write("Nothing here.\n", "open", folder=journal)
        locked = tx_notes.write("Nothing here.\n", "locked", folder=journal)
        locked.chmod(0)
        try:
            assert external_inbound(top, paths, T) == ["notes/journal/locked.md"]
            assert build_reference_index(top, paths).external_inbound(T) == ["notes/journal/locked.md"]
        finally:
            locked.chmod(0o644)


class TestReferenceIndex:
    def test_prune_reference_index_answers_from_one_scan_without_file_io(self, refs: Path, paths: TiromexPaths) -> None:
        index = build_reference_index(refs, paths)
        for rel in {*T_REFERRERS, *K_REFERRERS}:
            (refs / rel).unlink()

        assert sorted(index.external_inbound(T)) == T_REFERRERS
        assert sorted(index.external_inbound(K)) == K_REFERRERS
        assert index.external_inbound(NOBODY) == []
        assert external_inbound(refs, paths, T) == []  # the fresh rescan sees the deletions
