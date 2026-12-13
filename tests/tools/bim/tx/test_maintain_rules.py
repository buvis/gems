"""The maintenance rules of ``bim tx``: lifecycle and assent planners over the derived graph.

``plan_lifecycle`` and ``plan_assent`` read one note and the ``TxGraph`` of the tiromex
folder and propose at most one ``Transition`` each. ``set_front_matter_field`` rewrites
one front matter line and leaves every other byte alone. Every vault lives under
``tmp_path``; the graph is built from real notes, never mocked.
"""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.shared.graph import TxGraph
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.rules import (
    CORROBORATION_THRESHOLD,
    Transition,
    plan_assent,
    plan_lifecycle,
    set_front_matter_field,
)

if TYPE_CHECKING:
    from bim.commands.tx.shared.format import TxNote

    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

PREFIX = "notes/tiromex"
PARENT = "epistemology"
SRC_X = "mirror:books/x.md"
SRC_Y = "mirror:books/y.md"
SRC_Z = "mirror:books/z.md"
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
    lifecycle: str | None = "fleeting",
    assent: str | None = "tentative",
    links: list[tuple[str, str]] | None = None,
    sources: list[str] | None = None,
    doubts: list[tuple[str, str | None]] | None = None,
    parent: str = PARENT,
) -> str:
    """A concept note; ``lifecycle``/``assent`` are raw YAML values, ``None`` leaves the key out."""
    extra = "concept-type: thesis\n"
    if assent is not None:
        extra += f"assent: {assent}\n"
    if lifecycle is not None:
        extra += f"lifecycle: {lifecycle}\n"
    if doubts:
        extra += _doubts(doubts)
    back = [f"- parent:: [[{PREFIX}/{parent}|§ Epistemology]]"]
    if sources:
        back.append(f"- source:: {', '.join(sources)}")
    back += _relation_lines(links or [])
    body = "\n# Concept\n\nA claim.\n\n---\n\n"
    return _front(note_id, f"Concept {note_id}", "note", extra) + body + "\n".join(back) + "\n"


def _supports(*stems: str) -> list[tuple[str, str]]:
    return [("supports", stem) for stem in stems]


def _note(graph: TxGraph, stem: str) -> TxNote:
    return graph.concepts[_rel(stem)].note


def _expect(result: Transition | None, path: str, field: str, old: str, new: str) -> None:
    assert result is not None
    assert result == Transition(path=path, field=field, old=old, new=new, reason=result.reason)
    assert isinstance(result.reason, str)
    assert result.reason.strip()


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


class TestLifecycleFleeting:
    @pytest.fixture
    def graph(self, tx_notes: TxNoteBuilder, paths: TiromexPaths) -> TxGraph:
        gamma_links = [("exemplifies", "beta"), ("exemplifies", "hotel")]
        tx_notes.write(_concept("20260411145301", sources=[SRC_X], links=_supports("lone")), "alpha")
        tx_notes.write(_concept("20260411145302", sources=[SRC_Y]), "beta")
        tx_notes.write(_concept("20260411145303", links=gamma_links), "gamma")
        tx_notes.write(_concept("20260411145304", sources=[SRC_X], links=_supports("beta")), "foxtrot")
        tx_notes.write(_concept("20260411145305"), "lone")
        tx_notes.write(_concept("20260411145306", sources=[SRC_W]), "delta")
        tx_notes.write(_concept("20260411145307", sources=[SRC_Z], parent="delta"), "kid")
        tx_notes.write(_concept("20260411145308", sources=[SRC_V], links=[("see-also", "lone")]), "echo")
        tx_notes.write(_concept("20260411145309", sources=[SRC_Z]), "hotel")
        tx_notes.write(_concept("20260411145310", sources=[SRC_W], links=[("exemplifies", "lone")]), "india")
        juliet = _concept("20260411145311", links=_supports("lone"))  # mentions a source but has no source key
        tx_notes.write(juliet.replace("A claim.", f"A claim from {SRC_X}."), "juliet")
        return TxGraph.build(paths)

    def test_rules_lifecycle_promotes_fleeting_with_a_source_and_an_outbound_relation(self, graph: TxGraph) -> None:
        _expect(plan_lifecycle(_note(graph, "alpha"), graph), _rel("alpha"), "lifecycle", "fleeting", "literature")
        _expect(plan_lifecycle(_note(graph, "foxtrot"), graph), _rel("foxtrot"), "lifecycle", "fleeting", "literature")
        # an outbound relation other than supports, and no inbound link at all
        assert graph.inbound(_rel("india")) == []
        _expect(plan_lifecycle(_note(graph, "india"), graph), _rel("india"), "lifecycle", "fleeting", "literature")

    def test_rules_lifecycle_promotes_fleeting_with_a_source_and_only_an_inbound_relation(self, graph: TxGraph) -> None:
        assert graph.outbound_count(_rel("hotel")) == 0
        _expect(plan_lifecycle(_note(graph, "hotel"), graph), _rel("hotel"), "lifecycle", "fleeting", "literature")
        # two corroborating sources still lift fleeting one step only, to literature
        assert len(graph.corroborating_sources(_rel("beta"), include_own=True)) == 2
        _expect(plan_lifecycle(_note(graph, "beta"), graph), _rel("beta"), "lifecycle", "fleeting", "literature")

    def test_rules_lifecycle_keeps_fleeting_with_a_source_but_only_parent_links(self, graph: TxGraph) -> None:
        assert plan_lifecycle(_note(graph, "kid"), graph) is None  # links out to its parent only
        assert plan_lifecycle(_note(graph, "delta"), graph) is None  # linked to as a parent only

    def test_rules_lifecycle_keeps_fleeting_with_relations_but_no_source(self, graph: TxGraph) -> None:
        assert plan_lifecycle(_note(graph, "lone"), graph) is None  # inbound relation, no source
        assert plan_lifecycle(_note(graph, "gamma"), graph) is None  # outbound relations, no source
        assert SRC_X in _note(graph, "juliet").body
        assert plan_lifecycle(_note(graph, "juliet"), graph) is None  # source text in the body is not a source

    def test_rules_lifecycle_ignores_links_that_are_not_relations(self, graph: TxGraph) -> None:
        assert plan_lifecycle(_note(graph, "echo"), graph) is None  # see-also is not a relation


class TestLifecycleLiterature:
    @pytest.fixture
    def graph(self, tx_notes: TxNoteBuilder, paths: TiromexPaths) -> TxGraph:
        lit = "literature"
        tx_notes.write(_concept("20260411145301", lifecycle=lit, sources=[SRC_X], links=_supports("bare")), "one")
        tx_notes.write(_concept("20260411145302", lifecycle=lit, sources=[SRC_X, SRC_Y]), "two-own")
        tx_notes.write(_concept("20260411145303", lifecycle=lit, sources=[SRC_X]), "two-sup")
        tx_notes.write(_concept("20260411145304", lifecycle=lit, sources=[SRC_X]), "three")
        tx_notes.write(_concept("20260411145305", lifecycle=lit, sources=[SRC_X]), "same")
        tx_notes.write(_concept("20260411145306", lifecycle=lit, sources=[SRC_X]), "exemp")
        tx_notes.write(_concept("20260411145307", lifecycle=lit), "bare")
        tx_notes.write(_concept("20260411145308", lifecycle=lit), "nosrc")
        sup_y = _supports("two-sup", "three", "nosrc")
        tx_notes.write(_concept("20260411145309", sources=[SRC_Y], links=sup_y), "sup-y")
        tx_notes.write(_concept("20260411145310", sources=[SRC_Z], links=_supports("three", "nosrc")), "sup-z")
        tx_notes.write(_concept("20260411145311", sources=[SRC_X], links=_supports("same")), "sup-x")
        tx_notes.write(_concept("20260411145312", sources=[SRC_Y], links=[("exemplifies", "exemp")]), "ex-y")
        return TxGraph.build(paths)

    def test_rules_lifecycle_promotes_literature_to_evergreen_at_two_or_more_sources(self, graph: TxGraph) -> None:
        assert CORROBORATION_THRESHOLD == 2
        for stem in ("two-own", "two-sup", "three", "nosrc"):
            _expect(plan_lifecycle(_note(graph, stem), graph), _rel(stem), "lifecycle", "literature", "evergreen")

    def test_rules_lifecycle_keeps_literature_below_two_distinct_sources(self, graph: TxGraph) -> None:
        assert plan_lifecycle(_note(graph, "one"), graph) is None  # one source, relation present
        assert plan_lifecycle(_note(graph, "same"), graph) is None  # supporter repeats the own source
        assert plan_lifecycle(_note(graph, "exemp"), graph) is None  # exemplifies is not supports
        assert plan_lifecycle(_note(graph, "bare"), graph) is None  # supporter X only, no own source


class TestLifecycleOtherValues:
    @pytest.fixture
    def graph(self, tx_notes: TxNoteBuilder, paths: TiromexPaths) -> TxGraph:
        both = [SRC_X, SRC_Y]
        out = _supports("control")
        tx_notes.write(_concept("20260411145301", lifecycle="evergreen", sources=both, links=out), "ever")
        tx_notes.write(_concept("20260411145302", lifecycle=None, sources=both, links=out), "missing")
        tx_notes.write(_concept("20260411145303", lifecycle="[fleeting]", sources=both, links=out), "listy")
        tx_notes.write(_concept("20260411145304", lifecycle="3", sources=both, links=out), "number")
        tx_notes.write(_concept("20260411145305", lifecycle="Fleeting", sources=both, links=out), "capital")
        tx_notes.write(_concept("20260411145306", sources=[SRC_X], links=_supports("ever")), "control")
        return TxGraph.build(paths)

    def test_rules_lifecycle_ignores_evergreen_missing_and_non_string_values(self, graph: TxGraph) -> None:
        _expect(plan_lifecycle(_note(graph, "control"), graph), _rel("control"), "lifecycle", "fleeting", "literature")
        for stem in ("ever", "missing", "listy", "number", "capital"):
            assert _rel(stem) in graph.concepts
            assert plan_lifecycle(_note(graph, stem), graph) is None, stem


class TestAssent:
    @pytest.fixture
    def graph(self, tx_notes: TxNoteBuilder, paths: TiromexPaths) -> TxGraph:
        both = ["acc2", "acc3", "noown", "ownd", "ind", "regress", "acc", "rej", "unk", "miss", "capital", "listy"]
        tx_notes.write(_concept("20260411145319", assent="Tentative", sources=[SRC_X]), "capital")
        tx_notes.write(_concept("20260411145320", assent="[tentative]", sources=[SRC_X]), "listy")
        tx_notes.write(_concept("20260411145301", sources=[SRC_X]), "acc2")
        tx_notes.write(_concept("20260411145302", sources=[SRC_X]), "acc3")
        tx_notes.write(_concept("20260411145303"), "noown")
        tx_notes.write(_concept("20260411145304", sources=[SRC_X]), "one")
        tx_notes.write(_concept("20260411145305", sources=[SRC_X]), "same")
        tx_notes.write(_concept("20260411145306", sources=[SRC_X]), "lone")
        tx_notes.write(_concept("20260411145307", sources=[SRC_X], doubts=[("disagreement", None)]), "ownd")
        tx_notes.write(_concept("20260411145308", sources=[SRC_X]), "ind")
        tx_notes.write(_concept("20260411145309", sources=[SRC_X], doubts=[("regress", None)]), "regress")
        tx_notes.write(_concept("20260411145310", assent="accepted", sources=[SRC_X]), "acc")
        tx_notes.write(_concept("20260411145311", assent="rejected", sources=[SRC_X]), "rej")
        tx_notes.write(_concept("20260411145312", assent="unknown", sources=[SRC_X]), "unk")
        tx_notes.write(_concept("20260411145313", assent=None, sources=[SRC_X]), "miss")
        tx_notes.write(_concept("20260411145314", sources=[SRC_Y], links=_supports(*both, "one", "same")), "sup-y")
        tx_notes.write(_concept("20260411145315", sources=[SRC_Z], links=_supports(*both)), "sup-z")
        tx_notes.write(_concept("20260411145316", sources=[SRC_W], links=_supports("acc3")), "sup-w")
        tx_notes.write(_concept("20260411145317", sources=[SRC_X], links=_supports("same")), "sup-x")
        tx_notes.write(_concept("20260411145318", doubts=[("disagreement", _rel("ind"))]), "doubter")
        return TxGraph.build(paths)

    def test_rules_assent_accepts_tentative_at_two_non_own_sources(self, graph: TxGraph) -> None:
        for stem in ("acc2", "acc3", "noown"):
            _expect(plan_assent(_note(graph, stem), graph), _rel(stem), "assent", "tentative", "accepted")

    def test_rules_assent_keeps_tentative_below_two_non_own_sources(self, graph: TxGraph) -> None:
        assert plan_assent(_note(graph, "one"), graph) is None  # one non-own source
        # own X plus supporters X and Y: two sources with the own one, one without it
        assert graph.corroborating_sources(_rel("same"), include_own=True) == {SRC_X, SRC_Y}
        assert plan_assent(_note(graph, "same"), graph) is None
        assert plan_assent(_note(graph, "lone"), graph) is None  # no supporters

    def test_rules_assent_open_disagreement_blocks_acceptance(self, graph: TxGraph) -> None:
        assert plan_assent(_note(graph, "ownd"), graph) is None  # own disagreement doubt
        assert plan_assent(_note(graph, "ind"), graph) is None  # incoming disagreement doubt
        _expect(plan_assent(_note(graph, "regress"), graph), _rel("regress"), "assent", "tentative", "accepted")

    def test_rules_assent_ignores_non_tentative_assent(self, graph: TxGraph) -> None:
        for stem in ("acc", "rej", "unk", "miss", "capital", "listy"):
            assert _rel(stem) in graph.concepts
            assert len(graph.corroborating_sources(_rel(stem), include_own=False)) == 2
            assert plan_assent(_note(graph, stem), graph) is None, stem


class TestPlannersTogether:
    def test_rules_planners_never_propose_rejected_processed_or_updated(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        ever = "evergreen"
        out = _supports("tent", "dis", "rej")
        tx_notes.write(_concept("20260411145301", sources=[SRC_X], links=_supports("lit")), "fleet")
        tx_notes.write(_concept("20260411145302", lifecycle="literature", sources=[SRC_Y]), "lit")
        tx_notes.write(_concept("20260411145303", lifecycle=ever), "tent")
        tx_notes.write(_concept("20260411145304", lifecycle=ever, doubts=[("disagreement", None)]), "dis")
        tx_notes.write(_concept("20260411145305", lifecycle=ever, assent="rejected"), "rej")
        tx_notes.write(_concept("20260411145306", lifecycle=ever, assent="accepted", sources=[SRC_Y], links=out), "y")
        tx_notes.write(_concept("20260411145307", lifecycle=ever, assent="accepted", sources=[SRC_Z], links=out), "z")
        graph = TxGraph.build(paths)

        found = [
            transition
            for snapshot in graph.concepts.values()
            for transition in (plan_lifecycle(snapshot.note, graph), plan_assent(snapshot.note, graph))
            if transition is not None
        ]

        assert sorted((t.path, t.field, t.old, t.new) for t in found) == [
            (_rel("fleet"), "lifecycle", "fleeting", "literature"),
            (_rel("lit"), "lifecycle", "literature", "evergreen"),
            (_rel("tent"), "assent", "tentative", "accepted"),
        ]

    def test_rules_planners_read_the_graph_they_are_given(self, tx_notes: TxNoteBuilder, paths: TiromexPaths) -> None:
        tx_notes.write(_concept("20260411145301", lifecycle="literature", sources=[SRC_X]), "alpha")
        before = TxGraph.build(paths)
        note = _note(before, "alpha")
        tx_notes.write(_concept("20260411145302", sources=[SRC_Y], links=_supports("alpha")), "sup-y")
        tx_notes.write(_concept("20260411145303", sources=[SRC_Z], links=_supports("alpha")), "sup-z")
        after = TxGraph.build(paths)

        assert plan_lifecycle(note, before) is None
        assert plan_assent(note, before) is None
        _expect(plan_lifecycle(note, after), _rel("alpha"), "lifecycle", "literature", "evergreen")
        _expect(plan_assent(note, after), _rel("alpha"), "assent", "tentative", "accepted")

    @pytest.mark.parametrize("attribute", ["new", "reason"])
    def test_rules_transition_is_a_frozen_slotted_record(self, attribute: str) -> None:
        first = Transition(path=_rel("alpha"), field="lifecycle", old="fleeting", new="literature", reason="r1")
        second = Transition(path=_rel("beta"), field="assent", old="tentative", new="accepted", reason="r2")

        for transition in (first, second):
            assert not hasattr(transition, "__dict__")
            with pytest.raises(dataclasses.FrozenInstanceError):
                setattr(transition, attribute, "rejected")
        assert (first.new, first.reason) == ("literature", "r1")
        assert (second.path, second.field, second.old, second.new, second.reason) == (
            _rel("beta"),
            "assent",
            "tentative",
            "accepted",
            "r2",
        )

    def test_rules_transition_path_is_the_notes_own_path(self, tx_vault: TxVault, tx_notes: TxNoteBuilder) -> None:
        other = tx_vault.zettelkasten / "other"
        tx_notes.write(_concept("20260411145301", sources=[SRC_X], links=_supports("notes/other/beta")), "alpha", other)
        tx_notes.write(_concept("20260411145302"), "beta", folder=other)
        graph = TxGraph.build(resolve_tiromex(tx_vault.zettelkasten, "other"))

        note = graph.concepts["notes/other/alpha.md"].note

        _expect(plan_lifecycle(note, graph), "notes/other/alpha.md", "lifecycle", "fleeting", "literature")


BODY = "\n# Concept über\n\nA claim.  \n\n---\n\n- source:: mirror:books/x.md"  # no final newline


def _raw(fields: str, body: str = BODY) -> str:
    return '---\nid: 20260411145301\ntitle: "Concept"  \n' + fields + "type: note\n---\n" + body


class TestSetFrontMatterField:
    def test_rules_set_field_replaces_only_the_matching_line(self) -> None:
        raw = _raw("lifecycle: fleeting\nassent: tentative\n")

        assert set_front_matter_field(raw, "lifecycle", "fleeting", "literature") == _raw(
            "lifecycle: literature\nassent: tentative\n"
        )
        assert set_front_matter_field(raw, "assent", "tentative", "accepted") == _raw(
            "lifecycle: fleeting\nassent: accepted\n"
        )

    @pytest.mark.parametrize("quoted", ['"fleeting"', "'fleeting'"])
    def test_rules_set_field_tolerates_a_quoted_value(self, quoted: str) -> None:
        raw = _raw(f"lifecycle: {quoted}\nassent: tentative\n")

        assert set_front_matter_field(raw, "lifecycle", "fleeting", "evergreen") == _raw(
            "lifecycle: evergreen\nassent: tentative\n"
        )

    def test_rules_set_field_leaves_similarly_named_fields_alone(self) -> None:
        raw = _raw("lifecycle-note: fleeting\nlifecycle: fleeting\nmy-lifecycle: fleeting\n")
        only_similar = _raw("lifecycle-note: fleeting\nmy-lifecycle: fleeting\n")

        assert set_front_matter_field(raw, "lifecycle", "fleeting", "literature") == _raw(
            "lifecycle-note: fleeting\nlifecycle: literature\nmy-lifecycle: fleeting\n"
        )
        assert set_front_matter_field(only_similar, "lifecycle", "fleeting", "literature") is None

    @pytest.mark.parametrize(
        "raw",
        [
            pytest.param(_raw("assent: tentative\n"), id="absent"),
            pytest.param(_raw("lifecycle: literature\n"), id="different-old"),
            pytest.param(_raw("lifecycle: fleetingly\n"), id="old-is-a-prefix"),
            pytest.param(_raw("lifecycle: fleeting\nlifecycle: fleeting\n"), id="duplicated"),
            pytest.param(_raw("lifecycle: fleeting\nlifecycle: literature\n"), id="duplicated-key-other-value"),
            pytest.param(_raw("lifecycle: \"fleeting'\n"), id="mismatched-quotes"),
            pytest.param(_raw('lifecycle: "fleeting\n'), id="half-quoted"),
            pytest.param(_raw("lifecycle: FLEETING\n"), id="different-value-case"),
            pytest.param(_raw("Lifecycle: fleeting\n"), id="different-key-case"),
            pytest.param(_raw("lifecycle : fleeting\n"), id="space-before-colon"),
            pytest.param("---\nlifecycle: fleeting\n", id="unclosed"),
            pytest.param(_raw("lifecycle: [fleeting]\n"), id="flow-list"),
            pytest.param(_raw("lifecycle:\n  - fleeting\n"), id="block-list"),
            pytest.param(_raw("claims:\n  - id: c1\n    lifecycle: fleeting\n"), id="nested"),
            pytest.param(_raw("assent: tentative\n", BODY + "\nlifecycle: fleeting\n"), id="body-only"),
            pytest.param("lifecycle: fleeting\n", id="no-front-matter"),
            pytest.param("", id="empty"),
        ],
    )
    def test_rules_set_field_returns_none_without_one_plain_front_matter_line(self, raw: str) -> None:
        assert set_front_matter_field(raw, "lifecycle", "fleeting", "literature") is None
