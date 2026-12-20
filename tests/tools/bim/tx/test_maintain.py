"""The maintenance sweep of ``bim tx``: the derived read-only graph over the tiromex notes.

``TxGraph.build`` reads every note in the tiromex folder once and answers the
questions the maintenance rules ask: inbound and outbound relation links, own and
corroborating sources, supporters and open disagreements. Every vault lives under
``tmp_path``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import bim.commands.tx.shared.sweep as sweep_module
import pytest
from bim.commands.tx.shared.graph import InboundLink, TxGraph
from bim.commands.tx.shared.moc_sync import MocDrift, reconciled_text
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.staging import ApplyError, read_snapshots
from bim.shared.git_commit import GitCommitError

from tests.tools.bim.tx.fixtures.ingest import git, git_env, head, init_git_vault
from tests.tools.bim.tx.test_sweep import (
    EVERGREEN,
    SRC_X,
    SRC_Y,
    SRC_Z,
    concept_text,
    log_since,
    mentions,
    meta,
    moves,
    sweep,
)

if TYPE_CHECKING:
    from pathlib import Path

    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

PREFIX = "notes/tiromex"
PARENT = "epistemology"
SRC_W = "mirror:books/w.md"
SRC_V = "mirror:books/v.md"


def _rel(stem: str) -> str:
    return f"{PREFIX}/{stem}.md"


def _front(note_id: str, title: str, note_type: str, extra: str = "") -> str:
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
        f"{extra}"
        "---\n"
    )


def _doubts(doubts: list[tuple[str, str | None]]) -> str:
    """A ``doubts:`` front matter list; an entry with a ``to`` path gets a ``target``."""
    return "doubts:\n" + "".join(
        f"  - mode: {mode}\n" + (f"    target: {{to: {to}}}\n" if to else "") for mode, to in doubts
    )


def _relation_lines(links: list[tuple[str, str]]) -> list[str]:
    """One backmatter line per relation, its links joined with ``", "``; a target is a stem or a full target."""
    grouped: dict[str, list[str]] = {}
    for rel, target in links:
        full = target if "/" in target else f"{PREFIX}/{target}"
        grouped.setdefault(rel, []).append(f"[[{full}|{target}]]")
    return [f"- {rel}:: {', '.join(items)}" for rel, items in grouped.items()]


def _concept(
    note_id: str,
    *,
    links: list[tuple[str, str]] | None = None,
    sources: list[str] | None = None,
    doubts: list[tuple[str, str | None]] | None = None,
    parent: str = PARENT,
) -> str:
    """A concept note with a parent link, relation links, ``source`` backmatter and ``doubts`` entries."""
    extra = "concept-type: thesis\nassent: tentative\nlifecycle: fleeting\n"
    if doubts:
        extra += _doubts(doubts)
    back = [f"- parent:: [[{PREFIX}/{parent}|§ Epistemology]]"]
    if sources:
        back.append(f"- source:: {', '.join(sources)}")
    back += _relation_lines(links or [])
    body = "\n# Concept\n\nA claim.\n\n---\n\n"
    return _front(note_id, f"Concept {note_id}", "note", extra) + body + "\n".join(back) + "\n"


def _with_relations(text: str, links: list[tuple[str, str]], sources: list[str] | None = None) -> str:
    """Append a backmatter of ``source`` and relation links to a note that has none."""
    back = [f"- source:: {', '.join(sources)}"] if sources else []
    return text + "\n---\n\n" + "\n".join(back + _relation_lines(links)) + "\n"


def _front_no_title(note_id: str, note_type: str, extra: str = "") -> str:
    """Front matter with no ``title`` field at all."""
    date = f"{note_id[0:4]}-{note_id[4:6]}-{note_id[6:8]}T{note_id[8:10]}:{note_id[10:12]}:{note_id[12:14]}+02:00"
    return (
        f"---\nid: {note_id}\ndate: {date}\ntags: []\ntype: {note_type}\npublish: false\nprocessed: false\n{extra}---\n"
    )


def _concept_no_title(note_id: str, *, parent: str = PARENT) -> str:
    """A concept note shaped like ``_concept`` but missing its ``title`` field."""
    extra = "concept-type: thesis\nassent: tentative\nlifecycle: fleeting\n"
    back = [f"- parent:: [[{PREFIX}/{parent}|§ Epistemology]]"]
    body = "\n# Concept\n\nA claim.\n\n---\n\n"
    return _front_no_title(note_id, "note", extra) + body + "\n".join(back) + "\n"


def _inject_doubts(text: str, extra: str, doubts: list[tuple[str, str | None]]) -> str:
    """Insert a ``doubts:`` block right after the note's known front-matter ``extra`` lines."""
    assert text.count(extra) == 1
    return text.replace(extra, extra + _doubts(doubts), 1)


IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")


@pytest.fixture(autouse=True)
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in git_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    for name in IDENTITY_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


class TestGraphBuild:
    def test_graph_build_classifies_concepts_indexes_and_all_notes(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        tx_notes.write(_concept("20260411145301"), "alpha")
        tx_notes.write(_concept("20260411145302"), "alphabet")
        tx_notes.write(tx_notes.index("20260411140000", "§ Epistemology"), PARENT)
        tx_notes.write(tx_notes.index("20260411140001", "§ Ethics"), "ethics")
        tx_notes.write(tx_notes.run(), "run")
        tx_notes.write(tx_notes.plain(), "shopping")
        tx_notes.write("no front matter here\n", "broken")

        graph = TxGraph.build(paths)

        assert set(graph.concepts) == {_rel("alpha"), _rel("alphabet")}
        assert set(graph.indexes) == {_rel(PARENT), _rel("ethics")}
        assert set(graph.all_notes) == {
            _rel("alpha"),
            _rel("alphabet"),
            _rel(PARENT),
            _rel("ethics"),
            _rel("run"),
            _rel("shopping"),
        }
        assert graph.concepts[_rel("alphabet")].note.path == _rel("alphabet")
        assert graph.indexes[_rel("ethics")].note.path == _rel("ethics")
        assert graph.all_notes[_rel("run")].raw == (paths.folder / "run.md").read_bytes()
        assert len(graph.unparsed) == 1
        assert _rel("broken") in graph.unparsed[0]
        assert graph.unparsed == read_snapshots(paths)[1]

    def test_graph_build_of_an_empty_folder_is_empty(self, paths: TiromexPaths) -> None:
        graph = TxGraph.build(paths)

        assert graph.concepts == {}
        assert graph.indexes == {}
        assert graph.all_notes == {}
        assert graph.unparsed == []

    def test_graph_build_reads_the_folder_of_the_given_paths(self, tx_vault: TxVault, tx_notes: TxNoteBuilder) -> None:
        other = tx_vault.zettelkasten / "other"
        tx_notes.write(_concept("20260411145301"), "alpha")
        tx_notes.write(_concept("20260411145302"), "beta", folder=other)
        tx_notes.write("no front matter here\n", "broken", folder=other)

        graph = TxGraph.build(resolve_tiromex(tx_vault.zettelkasten, "other"))

        assert set(graph.concepts) == {"notes/other/beta.md"}
        assert set(graph.all_notes) == {"notes/other/beta.md"}
        assert len(graph.unparsed) == 1
        assert "notes/other/broken.md" in graph.unparsed[0]


class TestGraphLinks:
    @pytest.fixture
    def graph(self, tx_notes: TxNoteBuilder, paths: TiromexPaths) -> TxGraph:
        gamma_links = [
            ("supports", "alpha"),
            ("supports", "alphabet"),
            ("contradicts", "alpha"),
            ("causes", "archive/notes/tiromex/alpha"),
            ("see-also", "alpha"),  # not a Relation: neither outbound nor inbound
        ]
        ethics = tx_notes.index("20260411140001", "§ Ethics")
        tx_notes.write(tx_notes.index("20260411140000", "§ Epistemology"), PARENT)
        tx_notes.write(_concept("20260411145301"), "alpha")
        tx_notes.write(_concept("20260411145302", links=[("supports", "alpha")]), "alphabet")
        tx_notes.write(_concept("20260411145303", links=gamma_links), "gamma")
        tx_notes.write(_concept("20260411145304", parent="alpha"), "delta")
        tx_notes.write(_with_relations(ethics, [("exemplifies", "alpha")]), "ethics")
        tx_notes.write(_with_relations(tx_notes.plain(), [("defines", "alpha")]), "shopping")
        return TxGraph.build(paths)

    def test_graph_inbound_holds_relation_links_from_concepts_indexes_and_plain_notes(self, graph: TxGraph) -> None:
        inbound = sorted(graph.inbound(_rel("alpha")), key=lambda link: (link.source, link.rel))

        assert inbound == [
            InboundLink(source=_rel("alphabet"), rel="supports"),
            InboundLink(source=_rel("ethics"), rel="exemplifies"),
            InboundLink(source=_rel("gamma"), rel="contradicts"),
            InboundLink(source=_rel("gamma"), rel="supports"),
            InboundLink(source=_rel("shopping"), rel="defines"),
        ]
        assert all(link.rel != "see-also" for link in inbound)

    def test_graph_inbound_does_not_confuse_a_near_miss_path(self, graph: TxGraph) -> None:
        assert graph.inbound(_rel("alphabet")) == [InboundLink(source=_rel("gamma"), rel="supports")]
        assert graph.inbound("archive/notes/tiromex/alpha.md") == [InboundLink(source=_rel("gamma"), rel="causes")]

    def test_graph_inbound_ignores_parent_links(self, graph: TxGraph) -> None:
        assert graph.inbound(_rel(PARENT)) == []
        assert graph.inbound(_rel("delta")) == []

    def test_graph_outbound_count_counts_relation_links_only(self, graph: TxGraph) -> None:
        assert b"- see-also:: [[notes/tiromex/alpha|" in graph.all_notes[_rel("gamma")].raw
        assert graph.outbound_count(_rel("gamma")) == 4
        assert graph.outbound_count(_rel("alphabet")) == 1
        assert graph.outbound_count(_rel("alpha")) == 0
        assert graph.outbound_count(_rel("delta")) == 0


class TestGraphSources:
    @pytest.fixture
    def graph(self, tx_notes: TxNoteBuilder, paths: TiromexPaths) -> TxGraph:
        ethics = tx_notes.index("20260411140001", "§ Ethics")
        tx_notes.write(_concept("20260411145301", sources=[SRC_X]), "alpha")
        tx_notes.write(_concept("20260411145302", sources=[SRC_X, SRC_Y], links=[("supports", "alpha")]), "beta")
        tx_notes.write(_concept("20260411145303", sources=[SRC_Z], links=[("supports", "alpha")]), "gamma")
        tx_notes.write(_concept("20260411145304", sources=[SRC_W], links=[("contradicts", "alpha")]), "delta")
        tx_notes.write(_concept("20260411145305", sources=[SRC_W], links=[("supports", "alphabet")]), "epsilon")
        tx_notes.write(_concept("20260411145306", sources=[SRC_Y]), "alphabet")
        tx_notes.write(_concept("20260411145307", sources=[SRC_Y], links=[("supports", "zeta")]), "eta")
        tx_notes.write(_concept("20260411145308", sources=[SRC_Y]), "zeta")
        tx_notes.write(_concept("20260411145309"), "lone")
        tx_notes.write(_concept("20260411145310", sources=[SRC_V], links=[("exemplifies", "alpha")]), "theta")
        tx_notes.write(_with_relations(ethics, [("supports", "alpha")], sources=[SRC_V]), "ethics")
        tx_notes.write(_with_relations(tx_notes.plain(), [("supports", "alpha")], sources=[SRC_V]), "shopping")
        return TxGraph.build(paths)

    def test_graph_own_sources_are_the_notes_source_values(self, graph: TxGraph) -> None:
        assert graph.own_sources(_rel("beta")) == {SRC_X, SRC_Y}
        assert graph.own_sources(_rel("alpha")) == {SRC_X}
        assert graph.own_sources(_rel("lone")) == set()

    def test_graph_supporters_are_concepts_with_a_supports_link_to_the_path(self, graph: TxGraph) -> None:
        assert sorted(graph.supporters(_rel("alpha"))) == [_rel("beta"), _rel("gamma")]
        assert _rel("theta") not in graph.supporters(_rel("alpha"))  # exemplifies is not supports
        assert graph.supporters(_rel("alphabet")) == [_rel("epsilon")]
        assert graph.supporters(_rel("lone")) == []

    def test_graph_corroborating_sources_include_own_unions_own_and_supporter_sources(self, graph: TxGraph) -> None:
        assert graph.corroborating_sources(_rel("alpha"), include_own=True) == {SRC_X, SRC_Y, SRC_Z}
        assert SRC_V not in graph.corroborating_sources(_rel("alpha"), include_own=True)  # non-concept supporters
        assert graph.corroborating_sources(_rel("alphabet"), include_own=True) == {SRC_Y, SRC_W}
        assert graph.corroborating_sources(_rel("lone"), include_own=True) == set()

    def test_graph_corroborating_sources_without_own_drop_the_notes_own_sources(self, graph: TxGraph) -> None:
        assert graph.corroborating_sources(_rel("alpha"), include_own=False) == {SRC_Y, SRC_Z}
        assert graph.corroborating_sources(_rel("alphabet"), include_own=False) == {SRC_W}
        assert graph.corroborating_sources(_rel("lone"), include_own=False) == set()

    def test_graph_same_source_supporter_adds_nothing_without_own(self, graph: TxGraph) -> None:
        assert graph.corroborating_sources(_rel("zeta"), include_own=False) == set()
        assert graph.corroborating_sources(_rel("zeta"), include_own=True) == {SRC_Y}


class TestGraphDisagreements:
    @pytest.fixture
    def graph(self, tx_notes: TxNoteBuilder, paths: TiromexPaths) -> TxGraph:
        charlie_doubts: list[tuple[str, str | None]] = [("regress", None), ("disagreement", _rel("bravo"))]
        plain = _front("20260411160000", "Shopping list", "note", _doubts([("disagreement", _rel("hotel"))]))
        india_doubts: list[tuple[str, str | None]] = [
            ("disagreement", "notes/other/bravo-2.md"),
            ("disagreement", "archive/notes/tiromex/bravo-2.md"),
        ]
        juliet_body = "A disagreement remains between the two readings."
        tx_notes.write(_concept("20260411145301", doubts=[("disagreement", None)]), "alpha")
        tx_notes.write(_concept("20260411145302"), "bravo")
        tx_notes.write(_concept("20260411145303"), "bravo-2")
        tx_notes.write(_concept("20260411145304", doubts=charlie_doubts), "charlie")
        tx_notes.write(_concept("20260411145305", doubts=[("regress", None)]), "delta")
        tx_notes.write(_concept("20260411145306", doubts=[("context-relative", _rel("delta"))]), "echo")
        tx_notes.write(_concept("20260411145307"), "foxtrot")
        tx_notes.write(_concept("20260411145308", doubts=[("disagreement", f"{PREFIX}/foxtrot")]), "golf")
        tx_notes.write(_concept("20260411145309"), "hotel")
        tx_notes.write(plain + "\n# Shopping list\n\nBuy bread.\n", "shopping")
        tx_notes.write(_concept("20260411145310", doubts=india_doubts), "india")
        juliet = _concept("20260411145311", doubts=[("regress", None)]).replace("A claim.", juliet_body)
        tx_notes.write(juliet, "juliet")
        return TxGraph.build(paths)

    def test_graph_open_disagreements_true_for_an_own_disagreement_doubt(self, graph: TxGraph) -> None:
        assert graph.open_disagreements(_rel("alpha")) is True
        assert graph.open_disagreements(_rel("charlie")) is True

    def test_graph_open_disagreements_true_for_an_incoming_disagreement_doubt(self, graph: TxGraph) -> None:
        assert graph.open_disagreements(_rel("bravo")) is True

    def test_graph_open_disagreements_does_not_confuse_a_near_miss_path(self, graph: TxGraph) -> None:
        assert graph.open_disagreements(_rel("bravo-2")) is False  # same file name under another folder
        assert graph.open_disagreements(_rel("india")) is True

    def test_graph_open_disagreements_ignores_other_doubt_modes(self, graph: TxGraph) -> None:
        assert graph.open_disagreements(_rel("delta")) is False
        assert graph.open_disagreements(_rel("echo")) is False

    def test_graph_open_disagreements_reads_the_doubt_mode_not_the_note_text(self, graph: TxGraph) -> None:
        assert b"disagreement" in graph.all_notes[_rel("juliet")].raw
        assert graph.open_disagreements(_rel("juliet")) is False

    def test_graph_open_disagreements_compares_target_to_without_link_resolution(self, graph: TxGraph) -> None:
        assert graph.open_disagreements(_rel("foxtrot")) is False

    def test_graph_open_disagreements_ignores_doubts_of_non_concept_notes(self, graph: TxGraph) -> None:
        assert graph.all_notes[_rel("shopping")].note.kind.value == "plain"
        assert graph.open_disagreements(_rel("hotel")) is False
        assert graph.open_disagreements(_rel("shopping")) is False


class TestSweepApplyFailureRecovery:
    """Regression for sweep.py:110: one failed apply must not abort the whole sweep."""

    @pytest.mark.parametrize(
        ("exc_cls", "message"),
        [(ApplyError, "apply broke for alpha"), (GitCommitError, "git broke for alpha")],
        ids=["apply-error", "git-commit-error"],
    )
    def test_sweep_continues_past_a_failed_step_and_still_lands_the_other_steps(
        self,
        paths: TiromexPaths,
        tx_vault: TxVault,
        tx_notes: TxNoteBuilder,
        monkeypatch: pytest.MonkeyPatch,
        exc_cls: type[Exception],
        message: str,
    ) -> None:
        links = [("exemplifies", "anchor")]
        tx_notes.write(concept_text("20260411145301", sources=[SRC_X, SRC_Y], links=links), "alpha")
        tx_notes.write(concept_text("20260411145302", sources=[SRC_X, SRC_Y], links=links), "echo")
        tx_notes.write(concept_text("20260411145303"), "anchor")
        top = init_git_vault(tx_vault.root)
        base = head(top)
        real_apply_and_commit = sweep_module.apply_and_commit

        def flaky(write_set: object, *, subject: str, **kwargs: object) -> str:
            if _rel("alpha") in subject:
                raise exc_cls(message)
            return real_apply_and_commit(write_set, subject=subject, **kwargs)

        monkeypatch.setattr(sweep_module, "apply_and_commit", flaky)

        result = sweep(paths, top)

        assert mentions(result.warnings, _rel("alpha"))
        assert any(message in warning for warning in result.warnings)
        assert (_rel("echo"), "lifecycle", "fleeting", "literature") in moves(result)
        assert (_rel("alpha"), "lifecycle", "fleeting", "literature") not in moves(result)
        assert meta(paths, "alpha")["lifecycle"] == "fleeting"
        assert len(log_since(top, base)) >= 1


class TestDirtyConcepts:
    @pytest.mark.parametrize("staged", [False, True], ids=["unstaged", "staged"])
    def test_sweep_preserves_pending_edits_to_a_concept_that_qualifies_for_a_transition(
        self, paths: TiromexPaths, tx_vault: TxVault, tx_notes: TxNoteBuilder, staged: bool
    ) -> None:
        links = [("exemplifies", "anchor")]
        concept = tx_notes.write(concept_text("20260411145301", sources=[SRC_X, SRC_Y], links=links), "alpha")
        tx_notes.write(concept_text("20260411145302", sources=[SRC_X, SRC_Y], links=links), "echo")
        tx_notes.write(concept_text("20260411145303"), "anchor")
        top = init_git_vault(tx_vault.root)
        updated = concept.read_bytes().replace(b"A claim.\n", b"My pending edit.\n", 1)
        concept.write_bytes(updated)
        if staged:
            git(top, "add", "--", _rel("alpha"))
        index_before = git(top, "ls-files", "-s", "--", _rel("alpha")).stdout
        committed_before = git(top, "show", f"HEAD:{_rel('alpha')}").stdout

        preview = sweep(paths, top, dry_run=True)
        result = sweep(paths, top)

        transition = (_rel("alpha"), "lifecycle", "fleeting", "literature")
        assert transition not in moves(preview)
        assert transition not in moves(result)
        assert any(_rel("alpha") in warning and "uncommitted changes" in warning for warning in result.warnings)
        assert (_rel("echo"), "lifecycle", "fleeting", "literature") in moves(result)
        assert concept.read_bytes() == updated
        assert git(top, "ls-files", "-s", "--", _rel("alpha")).stdout == index_before
        assert git(top, "show", f"HEAD:{_rel('alpha')}").stdout == committed_before


class TestSweepAssentSettlesAgainstPostPruneGraph:
    """Regression for sweep.py:204: assent must settle against the post-prune graph within one invocation."""

    def test_sweep_grants_assent_in_the_same_run_that_prunes_the_objecting_note(
        self, paths: TiromexPaths, tx_vault: TxVault, tx_notes: TxNoteBuilder
    ) -> None:
        objector_extra = "concept-type: thesis\nassent: tentative\nlifecycle: fleeting\n"
        tx_notes.write(concept_text("20260411145301", lifecycle=EVERGREEN, sources=[SRC_X]), "focal")
        tx_notes.write(
            concept_text("20260411145302", lifecycle=EVERGREEN, sources=[SRC_Y], links=[("supports", "focal")]),
            "corroborator-one",
        )
        tx_notes.write(
            concept_text("20260411145303", lifecycle=EVERGREEN, sources=[SRC_Z], links=[("supports", "focal")]),
            "corroborator-two",
        )
        objector = _inject_doubts(concept_text("20260411145311"), objector_extra, [("disagreement", _rel("focal"))])
        tx_notes.write(objector, "idle-objector")
        top = init_git_vault(tx_vault.root)

        result = sweep(paths, top, prune_window_days=5, pruning_enabled=True)

        assert (_rel("focal"), "assent", "tentative", "accepted") in moves(result)
        assert meta(paths, "focal")["assent"] == "accepted"
        assert _rel("idle-objector") in result.pruned


class TestMocSyncGuardsMissingTitle:
    """Regression for moc_sync.py:67: a member note with no title must not crash reconciliation."""

    def test_reconciled_text_includes_every_desired_member_when_each_has_a_title(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        tx_notes.write(_concept("20260411145301"), "alpha")
        tx_notes.write(_concept("20260411145302"), "beta")
        tx_notes.write(tx_notes.index("20260411140000", "§ Epistemology"), PARENT)
        graph = TxGraph.build(paths)
        snapshot = graph.indexes[_rel(PARENT)]
        drift = MocDrift(moc_path=_rel(PARENT), desired=(_rel("alpha"), _rel("beta")), added=(), removed=())

        text = reconciled_text(snapshot, drift, graph)

        assert text is not None
        assert f"[[{_rel('alpha').removesuffix('.md')}|" in text
        assert f"[[{_rel('beta').removesuffix('.md')}|" in text

    def test_reconciled_text_keeps_a_desired_member_with_no_title_using_its_stem(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        tx_notes.write(_concept("20260411145301"), "alpha")
        tx_notes.write(_concept("20260411145302"), "alpha-extra")  # near miss: shares the "alpha" prefix, has a title
        tx_notes.write(_concept_no_title("20260411145303"), "alpha-blank")  # same shape, no title
        tx_notes.write(tx_notes.index("20260411140000", "§ Epistemology"), PARENT)
        graph = TxGraph.build(paths)
        snapshot = graph.indexes[_rel(PARENT)]
        desired = (_rel("alpha"), _rel("alpha-blank"), _rel("alpha-extra"))
        drift = MocDrift(moc_path=_rel(PARENT), desired=desired, added=(), removed=())

        text = reconciled_text(snapshot, drift, graph)

        assert text is not None
        assert f"[[{_rel('alpha').removesuffix('.md')}|" in text
        assert f"[[{_rel('alpha-extra').removesuffix('.md')}|" in text
        assert f"[[{_rel('alpha-blank').removesuffix('.md')}|alpha-blank]]" in text

    def test_reconciled_text_keeps_the_sole_desired_member_when_it_has_no_title(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        tx_notes.write(_concept_no_title("20260411145303"), "alpha-blank")
        tx_notes.write(tx_notes.index("20260411140000", "§ Epistemology"), PARENT)
        graph = TxGraph.build(paths)
        snapshot = graph.indexes[_rel(PARENT)]
        drift = MocDrift(moc_path=_rel(PARENT), desired=(_rel("alpha-blank"),), added=(), removed=())

        text = reconciled_text(snapshot, drift, graph)

        assert text is not None
        assert f"[[{_rel('alpha-blank').removesuffix('.md')}|alpha-blank]]" in text
