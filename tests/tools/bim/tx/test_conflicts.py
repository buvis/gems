"""Tests for note handles, conflict and corroboration links, and MOC member blocks (PRD 00153).

The vault comes from ``conftest.py``; the conflict baseline is the klyreon conflict vault
rebuilt as tiromex notes in ``fixtures/ingest.py``. No test reads the private vault.
"""

from __future__ import annotations

import copy
import dataclasses
import datetime as dt
import re
from typing import TYPE_CHECKING, Any

import pytest
from bim.commands.tx.shared.conflicts import (
    LinkPlan,
    TargetError,
    apply_links,
    handle_path,
    note_handle,
    require_claim,
    resolve_target,
)
from bim.commands.tx.shared.format import (
    MEMBERS_CLOSE,
    MEMBERS_OPEN,
    NoteKind,
    TxNote,
    WikiLink,
    as_datetime,
    h1_titles,
    parse_links,
    parse_note,
)
from bim.commands.tx.shared.moc import MocTarget, MocWrite, fill_member_blocks, moc_key, resolve_mocs
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.payload import IngestPayload
from bim.commands.tx.shared.render import IdAllocator, RenderedNote, link_for, render_draft
from bim.commands.tx.shared.staging import read_snapshots
from bim.commands.tx.shared.validator import validate_note

from tests.tools.bim.tx.fixtures.ingest import (
    ACCEPTED_ID,
    ACCEPTED_TITLE,
    EPISTEMICS_ID,
    EPISTEMICS_TITLE,
    REJECTED_ID,
    REJECTED_TITLE,
    accepted_note,
    conflict_payload,
    conflict_vault_notes,
    tiromex_concept,
)

if TYPE_CHECKING:
    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

FOLDER = "notes/tiromex"
START = dt.datetime(2026, 11, 29, 14, 30, 0, tzinfo=dt.UTC)
NOW = dt.datetime(2026, 12, 1, 9, 15, 0, tzinfo=dt.timezone(dt.timedelta(hours=1)))
ACCEPTED = f"{FOLDER}/{ACCEPTED_ID}.md"
REJECTED = f"{FOLDER}/{REJECTED_ID}.md"
EPISTEMICS = f"{FOLDER}/{EPISTEMICS_ID}.md"
NEW0_ID = "20261129143000"
NEW1_ID = "20261129143001"
NEW0 = f"{FOLDER}/{NEW0_ID}.md"
NEW1 = f"{FOLDER}/{NEW1_ID}.md"
ACCEPTED_LINK = WikiLink(f"{FOLDER}/{ACCEPTED_ID}", ACCEPTED_TITLE)
EPISTEMICS_LINK = WikiLink(f"{FOLDER}/{EPISTEMICS_ID}", EPISTEMICS_TITLE)
DEFAULT_RATIONALE = "aporia: both sides defensible"
REJECTED_TAIL = ": target already rejected; dropped, corroborates the existing rejection"


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


@pytest.fixture
def conflict_vault(tx_notes: TxNoteBuilder) -> None:
    for stem, text in conflict_vault_notes().items():
        tx_notes.write(text, stem)


def _concepts(paths: TiromexPaths) -> dict[str, TxNote]:
    snapshots, _ = read_snapshots(paths)
    return {rel: snap.note for rel, snap in snapshots.items() if snap.note.kind is NoteKind.CONCEPT}


def _render(paths: TiromexPaths, payload: IngestPayload) -> list[RenderedNote]:
    allocator = IdAllocator(paths, START)
    return [
        render_draft(
            draft,
            paths=paths,
            allocator=allocator,
            citation="mirror:articles/2026-05/conflict.md",
            parents=[link_for(EPISTEMICS, EPISTEMICS_TITLE)],
            max_body_lines=40,
            warnings=[],
        )
        for draft in payload.notes
    ]


def _plan(
    paths: TiromexPaths, raw: dict[str, Any], provenance: set[str] | None = None
) -> tuple[list[RenderedNote], LinkPlan]:
    payload = IngestPayload.model_validate(raw)
    new = _render(paths, payload)
    plan = apply_links(payload, new, paths=paths, concepts=_concepts(paths), provenance=provenance or set(), now=NOW)
    return new, plan


def _links(reference: dict[str, Any], key: str) -> list[WikiLink]:
    return parse_links(reference.get(key))


def _doubt(claim: str, rationale: str, to: str, target_claim: str) -> dict[str, Any]:
    return {"mode": "disagreement", "claim": claim, "rationale": rationale, "target": {"to": to, "claim": target_claim}}


def _two_theses() -> dict[str, Any]:
    """The aporia-doubt case with a second thesis draft (claim ``c1``) as new note 1."""
    raw = conflict_payload("conflict-aporia-doubt")
    second = copy.deepcopy(raw["notes"][0])
    second["title"] = "Certainty needs a knower who can doubt"
    raw["notes"].append(second)
    return raw


def _line(kind: str, new_id: str, target_id: str, tail: str = "") -> re.Pattern[str]:
    return re.compile(rf"{kind} \S*{new_id}\S* -> \S*{target_id}\S*{re.escape(tail)}")


class TestNoteHandles:
    def test_note_handle_is_the_folder_relative_path_without_md(self, tx_vault: TxVault, paths: TiromexPaths) -> None:
        (tx_vault.zettelkasten / "inbox").mkdir()
        other = resolve_tiromex(tx_vault.zettelkasten, "inbox")

        assert note_handle(paths, f"{FOLDER}/20261129143000.md") == "20261129143000"
        assert note_handle(paths, f"{FOLDER}/sub/20261129143001.md") == "sub/20261129143001"
        assert note_handle(other, "notes/inbox/20261129143002.md") == "20261129143002"

    @pytest.mark.parametrize(
        "vault_rel", ["notes/inbox/20261129143000.md", "notes/tiromex2/20261129143000.md", "20261129143000.md"]
    )
    def test_note_handle_refuses_a_path_outside_the_folder(self, paths: TiromexPaths, vault_rel: str) -> None:
        # TargetError is a ValueError, so either one says "this path has no handle".
        with pytest.raises(ValueError):
            note_handle(paths, vault_rel)

    @pytest.mark.parametrize("handle", ["20261129143000", "sub/20261129143001", "20261129143000.mdx"])
    def test_handle_path_inverts_note_handle(self, tx_vault: TxVault, paths: TiromexPaths, handle: str) -> None:
        (tx_vault.zettelkasten / "inbox").mkdir()
        other = resolve_tiromex(tx_vault.zettelkasten, "inbox")

        assert handle_path(paths, handle) == f"{FOLDER}/{handle}.md"
        assert note_handle(paths, handle_path(paths, handle)) == handle
        assert handle_path(other, handle) == f"notes/inbox/{handle}.md"

    @pytest.mark.parametrize(
        "handle",
        ["", "/etc/passwd", "../escape", "sub/../../escape", "20261129\x00143000", "20261129143000.md"],
        ids=["empty", "absolute", "parent", "nested-parent", "nul", "md-suffix"],
    )
    def test_handle_path_rejects_unsafe_handles(self, paths: TiromexPaths, handle: str) -> None:
        with pytest.raises(TargetError):
            handle_path(paths, handle)


@pytest.mark.usefixtures("conflict_vault")
class TestResolveTarget:
    def test_returns_the_concept_note_the_handle_names(self, tx_notes: TxNoteBuilder, paths: TiromexPaths) -> None:
        nested = tiromex_concept(
            "20260301094000", "Nested thesis", assent="tentative", claims=[("c1", "Nested.")], citation="mirror:a/n.md"
        )
        tx_notes.write(nested, "20260301094000", tx_notes.vault.folder / "sub")
        concepts = _concepts(paths)

        assert resolve_target(paths, ACCEPTED_ID, concepts) == concepts[ACCEPTED]
        assert resolve_target(paths, REJECTED_ID, concepts).data.metadata["title"] == REJECTED_TITLE
        assert resolve_target(paths, "sub/20260301094000", concepts).path == f"{FOLDER}/sub/20260301094000.md"

    @pytest.mark.parametrize(
        "handle",
        [
            "../escape",
            "20260301095000",
            "20260301096000",
            "20260301099999",
            "2026030109000",
            "20260301097000",
            EPISTEMICS_ID,
        ],
        ids=["outside-folder", "symlink-inside", "symlink-outside", "missing", "id-prefix", "plain-note", "index-note"],
    )
    def test_rejects_targets_that_are_not_safe_concept_notes(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths, handle: str
    ) -> None:
        folder = tx_notes.vault.folder
        escape = tx_notes.write(accepted_note(), "escape", folder.parent)
        (folder / "20260301095000.md").symlink_to(folder / f"{ACCEPTED_ID}.md")
        (folder / "20260301096000.md").symlink_to(escape)
        tx_notes.write(tx_notes.plain("20260301097000"), "20260301097000")
        concepts = _concepts(paths)
        # Pretend every unsafe file was read as a concept at its own path, so only the path checks can refuse it.
        for rel in ("notes/escape.md", f"{FOLDER}/20260301095000.md", f"{FOLDER}/20260301096000.md"):
            concepts[rel] = dataclasses.replace(concepts[ACCEPTED], path=rel)

        with pytest.raises(TargetError):
            resolve_target(paths, handle, concepts)


class TestRequireClaim:
    def test_passes_none_and_exactly_the_claim_ids_on_the_note(self) -> None:
        text = tiromex_concept(
            ACCEPTED_ID, ACCEPTED_TITLE, assent="accepted", claims=[("k7", "One."), ("c1", "Two.")], citation="m:a"
        )
        note = parse_note(text, ACCEPTED)
        only_c1 = parse_note(accepted_note(), ACCEPTED)

        assert require_claim(note, None, what="conflict target") is None
        assert require_claim(note, "k7", what="conflict target") is None
        assert require_claim(note, "c1", what="doubt target") is None
        assert require_claim(only_c1, "c1", what="new claim") is None
        with pytest.raises(TargetError):
            require_claim(only_c1, "c2", what="conflict target")

    def test_date_only_claim_id_matches_its_date_text(self) -> None:
        # export-claims shows an unquoted date-only id as 2026-04-12, so a target names it that way.
        text = tiromex_concept(
            ACCEPTED_ID, ACCEPTED_TITLE, assent="accepted", claims=[("2026-04-12", "One.")], citation="m:a"
        )

        assert require_claim(parse_note(text, ACCEPTED), "2026-04-12", what="doubt target") is None

    @pytest.mark.parametrize(
        ("claim", "what"),
        [("c3", "conflict target"), ("c", "doubt target"), ("c12", "new claim"), ("C1", "conflict target")],
    )
    def test_unknown_claim_id_raises_naming_the_note(self, claim: str, what: str) -> None:
        text = tiromex_concept(
            REJECTED_ID, REJECTED_TITLE, assent="rejected", claims=[("c1", "One."), ("c2", "Two.")], citation="m:a"
        )
        note = parse_note(text, REJECTED)

        with pytest.raises(TargetError) as caught:
            require_claim(note, claim, what=what)
        assert str(caught.value) == f"{what}: claim {claim!r} is not on {REJECTED}"

    def test_note_without_claims_accepts_only_none(self) -> None:
        text = tiromex_concept(ACCEPTED_ID, ACCEPTED_TITLE, assent="accepted", claims=[], citation="m:a")
        note = parse_note(text, ACCEPTED)

        require_claim(note, None, what="doubt target")
        with pytest.raises(TargetError):
            require_claim(note, "c1", what="doubt target")


@pytest.mark.usefixtures("conflict_vault")
class TestConflictShapes:
    def test_aporia_links_and_doubts_both_sides_and_reopens_the_target(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        tx_notes.write(accepted_note(doubts=[("circular", "c1", "Old doubt.")]), ACCEPTED_ID)
        raw = conflict_payload("conflict-aporia-doubt")
        raw["notes"][0]["claims"].append({"id": "k7", "statement": "A second claim."})
        raw["notes"][0]["doubts"] = [{"mode": "regress", "claim": "k7", "rationale": "Own doubt."}]
        raw["conflicts"][0]["new-claim"] = "k7"
        rationale = raw["conflicts"][0]["rationale"]

        new, plan = _plan(paths, raw)

        new_title = new[0].data.metadata["title"]
        assert _links(new[0].data.reference, "contradicts") == [ACCEPTED_LINK]
        assert new[0].data.metadata["doubts"] == [
            {"mode": "regress", "claim": "k7", "rationale": "Own doubt."},
            _doubt("k7", rationale, ACCEPTED, "c1"),
        ]
        assert set(plan.edits) == {ACCEPTED}
        edited = plan.edits[ACCEPTED]
        assert _links(edited.reference, "contradicts") == [WikiLink(f"{FOLDER}/{NEW0_ID}", new_title)]
        assert edited.metadata["doubts"] == [
            {"mode": "circular", "claim": "c1", "rationale": "Old doubt."},
            _doubt("c1", rationale, NEW0, "k7"),
        ]
        assert as_datetime(edited.metadata["updated"]) == NOW
        assert edited.metadata["processed"] is False
        assert "reviewed" not in edited.metadata
        assert edited.metadata["assent"] == "accepted"
        assert _links(edited.reference, "parent") == [EPISTEMICS_LINK]
        assert edited.reference["source"] == "mirror:articles/2026-03/article-certainty.md"

    def test_aporia_note_case_defaults_the_rationale_and_keeps_links_on_their_own_new_note(
        self, paths: TiromexPaths
    ) -> None:
        raw = conflict_payload("conflict-aporia-note")
        raw["conflicts"][0]["rationale"] = ""
        raw["corroborations"] = [{"new-note": 1, "target": {"to": ACCEPTED_ID}}]

        new, plan = _plan(paths, raw)

        assert _links(new[0].data.reference, "contradicts") == [ACCEPTED_LINK]
        assert _links(new[0].data.reference, "supports") == []
        assert _links(new[1].data.reference, "supports") == [ACCEPTED_LINK]
        assert _links(new[1].data.reference, "contradicts") == []
        assert "doubts" not in new[1].data.metadata
        assert new[0].data.metadata["doubts"] == [_doubt("c1", DEFAULT_RATIONALE, ACCEPTED, "c1")]
        assert plan.edits[ACCEPTED].metadata["doubts"] == [_doubt("c1", DEFAULT_RATIONALE, NEW0, "c1")]

    def test_aporia_merges_into_an_existing_relation_without_duplicates(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        raw = conflict_payload("conflict-aporia-doubt")
        title = raw["notes"][0]["title"]
        prior = f"[[{FOLDER}/{REJECTED_ID}|{REJECTED_TITLE}]], [[{FOLDER}/{NEW0_ID}|{title}]]"
        tx_notes.write(accepted_note(relations={"contradicts": prior}), ACCEPTED_ID)

        new, plan = _plan(paths, raw)

        assert new[0].data.metadata["title"] == title
        assert _links(plan.edits[ACCEPTED].reference, "contradicts") == [
            WikiLink(f"{FOLDER}/{REJECTED_ID}", REJECTED_TITLE),
            WikiLink(f"{FOLDER}/{NEW0_ID}", title),
        ]

    def test_two_aporias_on_one_target_keep_both_edits(self, paths: TiromexPaths) -> None:
        raw = _two_theses()
        raw["conflicts"].append({**raw["conflicts"][0], "new-note": 1, "rationale": "Second rationale."})
        first = raw["conflicts"][0]["rationale"]

        new, plan = _plan(paths, raw)

        assert set(plan.edits) == {ACCEPTED}
        edited = plan.edits[ACCEPTED]
        assert _links(edited.reference, "contradicts") == [
            WikiLink(f"{FOLDER}/{NEW0_ID}", new[0].data.metadata["title"]),
            WikiLink(f"{FOLDER}/{NEW1_ID}", new[1].data.metadata["title"]),
        ]
        assert edited.metadata["doubts"] == [
            _doubt("c1", first, NEW0, "c1"),
            _doubt("c1", "Second rationale.", NEW1, "c1"),
        ]
        assert as_datetime(edited.metadata["updated"]) == NOW
        assert edited.metadata["processed"] is False

    def test_conflict_rows_act_on_the_new_note_they_name(self, paths: TiromexPaths) -> None:
        raw = _two_theses()
        rationale = raw["conflicts"][0]["rationale"]
        raw["conflicts"][0]["new-note"] = 1
        raw["conflicts"].append({**raw["conflicts"][0], "target": {"to": REJECTED_ID}, "shape": "refine"})

        new, plan = _plan(paths, raw)

        assert _links(new[1].data.reference, "contradicts") == [ACCEPTED_LINK]
        assert new[1].data.metadata["doubts"] == [_doubt("c1", rationale, ACCEPTED, "c1")]
        assert _links(new[0].data.reference, "contradicts") == []
        assert "doubts" not in new[0].data.metadata
        edited = plan.edits[ACCEPTED]
        assert _links(edited.reference, "contradicts") == [
            WikiLink(f"{FOLDER}/{NEW1_ID}", new[1].data.metadata["title"])
        ]
        assert edited.metadata["doubts"] == [_doubt("c1", rationale, NEW1, "c1")]
        assert len(plan.lines) == 1
        assert _line("conflict", NEW1_ID, REJECTED_ID, REJECTED_TAIL).fullmatch(plan.lines[0])

    def test_refine_links_the_new_note_only(self, paths: TiromexPaths) -> None:
        new, plan = _plan(paths, conflict_payload("conflict-refine"))

        assert _links(new[0].data.reference, "narrower-than") == [ACCEPTED_LINK]
        assert _links(new[0].data.reference, "contradicts") == []
        assert "doubts" not in new[0].data.metadata
        assert plan.edits == {}

    def test_supersede_links_the_new_note_and_only_rejects_the_target(self, paths: TiromexPaths) -> None:
        fresh = parse_note((paths.vault_root / ACCEPTED).read_text(encoding="utf-8"), ACCEPTED).data

        new, plan = _plan(paths, conflict_payload("conflict-supersede"))

        assert _links(new[0].data.reference, "supersedes") == [ACCEPTED_LINK]
        assert "doubts" not in new[0].data.metadata
        assert set(plan.edits) == {ACCEPTED}
        assert plan.edits[ACCEPTED].metadata == {**fresh.metadata, "assent": "rejected"}
        assert plan.edits[ACCEPTED].reference == fresh.reference

    def test_corroboration_adds_one_supports_link_on_the_new_note_only(self, paths: TiromexPaths) -> None:
        raw = conflict_payload("conflict-refine")
        raw["conflicts"] = []
        raw["corroborations"] = [
            {"new-note": 0, "target": {"to": ACCEPTED_ID, "claim": "c1"}},
            {"new-note": 0, "target": {"to": ACCEPTED_ID}},
        ]

        new, plan = _plan(paths, raw)

        assert _links(new[0].data.reference, "supports") == [ACCEPTED_LINK]
        assert _links(new[0].data.reference, "parent") == [EPISTEMICS_LINK]
        assert plan.edits == {}
        assert plan.lines == []

    def test_empty_payload_plans_nothing(self, paths: TiromexPaths) -> None:
        assert _plan(paths, {})[1] == LinkPlan(edits={}, lines=[])


@pytest.mark.usefixtures("conflict_vault")
class TestDroppedRows:
    @pytest.mark.parametrize("shape", ["aporia", "refine", "supersede"])
    def test_conflict_with_a_rejected_target_is_dropped_with_its_line(self, paths: TiromexPaths, shape: str) -> None:
        raw = conflict_payload("conflict-rejected-target")
        raw["conflicts"][0]["shape"] = shape

        new, plan = _plan(paths, raw)

        assert plan.edits == {}
        assert len(plan.lines) == 1
        assert _line("conflict", NEW0_ID, REJECTED_ID, REJECTED_TAIL).fullmatch(plan.lines[0])
        for relation in ("contradicts", "narrower-than", "supersedes"):
            assert _links(new[0].data.reference, relation) == []
        assert "doubts" not in new[0].data.metadata

    def test_same_source_rows_are_dropped_with_lines_in_payload_order(self, paths: TiromexPaths) -> None:
        raw = conflict_payload("conflict-rejected-target")
        raw["conflicts"].append({"new-note": 0, "target": {"to": ACCEPTED_ID}, "shape": "aporia"})
        # A provenance path is dropped before resolve_target, so even a missing note never raises.
        raw["corroborations"] = [{"new-note": 0, "target": {"to": "20260301099999", "claim": "c7"}}]

        new, plan = _plan(paths, raw, provenance={ACCEPTED, f"{FOLDER}/20260301099999.md"})

        assert plan.edits == {}
        assert len(plan.lines) == 3
        assert _line("conflict", NEW0_ID, REJECTED_ID, REJECTED_TAIL).fullmatch(plan.lines[0])
        assert _line("same-source match ignored:", NEW0_ID, ACCEPTED_ID).fullmatch(plan.lines[1])
        assert _line("same-source match ignored:", NEW0_ID, "20260301099999").fullmatch(plan.lines[2])
        assert _links(new[0].data.reference, "contradicts") == []
        assert _links(new[0].data.reference, "supports") == []

    def test_provenance_near_misses_do_not_drop_the_row(self, paths: TiromexPaths) -> None:
        provenance = {f"{FOLDER}/sub/{ACCEPTED_ID}.md", f"{FOLDER}/{ACCEPTED_ID[:-1]}.md", f"{ACCEPTED_ID}.md"}

        new, plan = _plan(paths, conflict_payload("conflict-refine"), provenance=provenance)

        assert _links(new[0].data.reference, "narrower-than") == [ACCEPTED_LINK]
        assert plan.lines == []


@pytest.mark.usefixtures("conflict_vault")
class TestBadTargetsFailTheSource:
    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("to", "../escape"),
            ("to", "20260301099999"),
            ("to", EPISTEMICS_ID),
            ("claim", "c9"),
            ("claim", "c2"),
            ("new-claim", "c9"),
            ("new-claim", "c2"),
            ("corroboration-to", "20260301099999"),
            ("corroboration-claim", "c9"),
            ("corroboration-claim", "c2"),
        ],
        ids=[
            "outside",
            "missing",
            "index-note",
            "target-claim",
            "target-claim-c2",
            "new-claim",
            "new-claim-c2",
            "corr-missing",
            "corr-claim",
            "corr-claim-c2",
        ],
    )
    def test_bad_target_raises_target_error(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths, field: str, value: str
    ) -> None:
        tx_notes.write(accepted_note(), "escape", tx_notes.vault.folder.parent)
        raw = conflict_payload("conflict-aporia-doubt")
        conflict = raw["conflicts"][0]
        if field == "new-claim":
            conflict["new-claim"] = value
        elif field in ("to", "claim"):
            conflict["target"][field] = value
        else:
            raw["conflicts"] = []
            target = {"to": ACCEPTED_ID, "claim": "c1", field.removeprefix("corroboration-"): value}
            raw["corroborations"] = [{"new-note": 0, "target": target}]
        payload = IngestPayload.model_validate(raw)
        new = _render(paths, payload)

        with pytest.raises(TargetError):
            apply_links(payload, new, paths=paths, concepts=_concepts(paths), provenance=set(), now=NOW)


class TestMocKey:
    @pytest.mark.parametrize(
        ("name", "key"),
        [
            ("§ Epistemics", "epistemics"),
            ("Epistemics ", "epistemics"),
            ("§Straße", "strasse"),
            ("§ Epistemics 2", "epistemics 2"),
            ("Epistemics §", "epistemics §"),
        ],
    )
    def test_strips_a_leading_section_sign_and_whitespace_and_casefolds(self, name: str, key: str) -> None:
        assert moc_key(name) == key


@pytest.mark.usefixtures("conflict_vault")
class TestResolveMocs:
    def test_maps_names_to_the_first_matching_index_note_or_allocates_new_ones(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        tx_notes.write(tx_notes.index("20260301085000", "§ epistemics", members=[]), "20260301085000")
        tx_notes.write(tx_notes.index("20260301070000", "§ Epistemics 2", members=[]), "20260301070000")
        snapshots, _ = read_snapshots(paths)
        index_notes = [snap.note for snap in reversed(snapshots.values()) if snap.note.kind is NoteKind.INDEX]
        allocator = IdAllocator(paths, START)
        names = ["Epistemics", "§ epistemics", "Ethics", "§ Logic", "Ethics"]

        targets = resolve_mocs(names, index_notes, paths=paths, allocator=allocator)

        assert targets == {
            "epistemics": MocTarget("epistemics", EPISTEMICS, EPISTEMICS_TITLE, None),
            "ethics": MocTarget("ethics", NEW0, "§ Ethics", START),
            "logic": MocTarget("logic", NEW1, "§ Logic", START + dt.timedelta(seconds=1)),
        }
        assert allocator.next()[0] == "20261129143002"
        in_path_order = sorted(index_notes, key=lambda note: note.path)
        assert resolve_mocs(names, in_path_order, paths=paths, allocator=IdAllocator(paths, START)) == targets

    def test_no_index_notes_makes_every_name_new_and_no_names_take_no_id(self, paths: TiromexPaths) -> None:
        allocator = IdAllocator(paths, START)

        assert resolve_mocs([], [], paths=paths, allocator=allocator) == {}
        assert resolve_mocs(["Epistemics"], [], paths=paths, allocator=allocator) == {
            "epistemics": MocTarget("epistemics", NEW0, "§ Epistemics", START)
        }


def _block_links(text: str) -> list[WikiLink]:
    assert text.count(MEMBERS_OPEN) == 1
    assert text.count(MEMBERS_CLOSE) == 1
    return parse_links(text.split(MEMBERS_OPEN)[1].split(MEMBERS_CLOSE)[0])


def _index_text(prose: str, backmatter: str = "") -> str:
    return (
        f'---\nid: {EPISTEMICS_ID}\ntitle: "{EPISTEMICS_TITLE}"\ndate: 2026-03-01T08:00:00+00:00\ntags: []\n'
        f"type: index\npublish: false\nprocessed: false\n---\n\n# {EPISTEMICS_TITLE}\n\n{prose}{backmatter}"
    )


EXISTING = MocTarget("epistemics", EPISTEMICS, EPISTEMICS_TITLE, None)
DUTY = WikiLink(f"{FOLDER}/20261129143005", "Duty binds")
VIRTUE = WikiLink(f"{FOLDER}/20261129143006", "Virtue is a habit")
BACKMATTER = "\n---\n\n- parent:: [[notes/tiromex/20260301070000|§ Philosophy]]\n"


class TestFillMemberBlocks:
    def test_new_target_gets_a_full_index_note(self, paths: TiromexPaths) -> None:
        target = MocTarget("ethics", NEW0, "§ Ethics", START)

        writes = fill_member_blocks({"ethics": target}, {"ethics": [DUTY, VIRTUE]}, read_snapshots(paths)[0])

        assert [(write.path, write.created) for write in writes] == [(NEW0, True)]
        assert writes[0].new_text is not None
        note = parse_note(writes[0].new_text, NEW0)
        assert note.kind is NoteKind.INDEX
        assert note.data.metadata["title"] == "§ Ethics"
        assert str(note.data.metadata["id"]) == NEW0_ID
        assert as_datetime(note.data.metadata["date"]) == target.created
        assert note.data.metadata["tags"] == []
        assert note.data.metadata["publish"] is False
        assert note.data.metadata["processed"] is False
        assert h1_titles(note.body) == ["§ Ethics"]
        assert _block_links(writes[0].new_text) == [DUTY, VIRTUE]
        assert validate_note(note) == []

    def test_existing_block_appends_unlinked_members_and_keeps_prose_bytes(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        prose = (
            f"Poznámky o vědění,  s mezerami. \t\nSee [[{DUTY.target}|{DUTY.title}]] first.\n\n"
            f"{MEMBERS_OPEN}\n- [[{FOLDER}/{ACCEPTED_ID}|Old title]]\n{MEMBERS_CLOSE}\n\nAfter the block   \n"
        )
        raw = _index_text(prose, BACKMATTER)
        file = tx_notes.write(raw, EPISTEMICS_ID)
        snapshots = read_snapshots(paths)[0]
        # The disk moves on after the snapshot; the block edit must start from the snapshot bytes.
        file.write_text(tx_notes.index(EPISTEMICS_ID, EPISTEMICS_TITLE), encoding="utf-8")
        members = [WikiLink(f"{FOLDER}/{ACCEPTED_ID}", "New title"), DUTY, VIRTUE]

        writes = fill_member_blocks({"epistemics": EXISTING}, {"epistemics": members}, snapshots)

        assert [(write.path, write.created) for write in writes] == [(EPISTEMICS, False)]
        text = writes[0].new_text
        assert text is not None
        assert text.split(MEMBERS_OPEN)[0] == raw.split(MEMBERS_OPEN)[0]
        assert text.split(MEMBERS_CLOSE)[1] == raw.split(MEMBERS_CLOSE)[1]
        assert _block_links(text) == [WikiLink(f"{FOLDER}/{ACCEPTED_ID}", "Old title"), DUTY, VIRTUE]

    def test_missing_block_goes_before_the_backmatter_separator(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        raw = _index_text("Prose  here. \n----\n--- not a rule\n", BACKMATTER)
        tx_notes.write(raw, EPISTEMICS_ID)
        cut = raw.index(BACKMATTER) + 1
        head, tail = raw[:cut], raw[cut:]

        writes = fill_member_blocks({"epistemics": EXISTING}, {"epistemics": [DUTY]}, read_snapshots(paths)[0])

        text = writes[0].new_text
        assert text is not None
        assert text.startswith(head)
        assert text.endswith(tail)
        assert MEMBERS_OPEN in text[len(head) : len(text) - len(tail)]
        assert _block_links(text) == [DUTY]

    def test_missing_block_and_backmatter_appends_the_block_at_the_end(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths
    ) -> None:
        raw = _index_text("Only prose, no block.  \n")
        tx_notes.write(raw, EPISTEMICS_ID)

        writes = fill_member_blocks({"epistemics": EXISTING}, {"epistemics": [VIRTUE, DUTY]}, read_snapshots(paths)[0])

        text = writes[0].new_text
        assert text is not None
        assert text.startswith(raw)
        assert _block_links(text[len(raw) :]) == [VIRTUE, DUTY]

    @pytest.mark.parametrize(
        "block",
        [
            f"{MEMBERS_OPEN}\n- [[a|A]]\n{MEMBERS_OPEN}\n{MEMBERS_CLOSE}\n",
            f"{MEMBERS_CLOSE}\n- [[a|A]]\n{MEMBERS_OPEN}\n",
            f"{MEMBERS_OPEN}\n- [[a|A]]\n",
            f"- [[a|A]]\n{MEMBERS_CLOSE}\n",
            f"{MEMBERS_OPEN}\n{MEMBERS_CLOSE}\n{MEMBERS_OPEN}\n{MEMBERS_CLOSE}\n",
        ],
        ids=["two-opens", "close-first", "open-only", "close-only", "two-blocks"],
    )
    def test_malformed_block_skips_only_that_write(
        self, tx_notes: TxNoteBuilder, paths: TiromexPaths, block: str
    ) -> None:
        tx_notes.write(_index_text(f"Prose.\n\n{block}"), EPISTEMICS_ID)
        targets = {"epistemics": EXISTING, "ethics": MocTarget("ethics", NEW0, "§ Ethics", START)}

        writes = fill_member_blocks(targets, {"epistemics": [DUTY], "ethics": [VIRTUE]}, read_snapshots(paths)[0])

        by_path = {write.path: write for write in writes}
        assert set(by_path) == {EPISTEMICS, NEW0}
        assert by_path[EPISTEMICS] == MocWrite(EPISTEMICS, None, False)
        assert by_path[NEW0].new_text is not None
        assert _block_links(by_path[NEW0].new_text) == [VIRTUE]
