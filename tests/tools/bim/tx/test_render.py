"""Tests for the strict ingest payload and note rendering (PRD 00153).

The vault comes from ``conftest.py``; no test reads the private vault.
"""

from __future__ import annotations

import copy
import datetime as dt
import json
from typing import TYPE_CHECKING, Any

import pytest
from bim.commands.tx.shared.format import (
    TxNote,
    WikiLink,
    as_datetime,
    format_links,
    h1_titles,
    parse_note,
)
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.payload import (
    ConflictEntry,
    ConflictShape,
    CorroborationEntry,
    IngestPayload,
    NoteDraft,
    NoteEdit,
)
from bim.commands.tx.shared.render import (
    IdAllocator,
    RenderedNote,
    RenderError,
    link_for,
    render_draft,
    render_edit,
    validate_final,
)
from bim.commands.tx.shared.validator import validate_note
from bim.shared.llm.base import require_strict_schema, wire_schema
from pydantic import ValidationError

if TYPE_CHECKING:
    from pathlib import Path

    from tests.tools.bim.tx.conftest import TxNoteBuilder, TxVault

PLUS_1 = dt.timezone(dt.timedelta(hours=1))
PLUS_530 = dt.timezone(dt.timedelta(hours=5, minutes=30))
START = dt.datetime(2026, 11, 29, 15, 30, 0, 123456, tzinfo=PLUS_1)
CITATION = "mirror:git/sources/knowledge.md"
EXISTING_ID = "20260411145300"


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


def _folder_rel(paths: TiromexPaths) -> str:
    return paths.folder.relative_to(paths.vault_root).as_posix()


def _parents(paths: TiromexPaths) -> list[WikiLink]:
    prefix = _folder_rel(paths)
    return [
        link_for(f"{prefix}/20260411140000.md", "§ Epistemology"),
        link_for(f"{prefix}/20260411140100.md", "§ Belief"),
    ]


def _draft(overrides: dict[str, Any] | None = None) -> NoteDraft:
    data: dict[str, Any] = {
        "title": "Knowledge is justified belief",
        "concept-type": "thesis",
        "claims": [{"id": "c1", "statement": "Knowledge needs justification"}],
        "mocs": ["Epistemology"],
        "body": "Belief needs reasons.",
    }
    return NoteDraft.model_validate({**data, **(overrides or {})})


def _render(
    paths: TiromexPaths,
    draft: NoteDraft,
    *,
    allocator: IdAllocator | None = None,
    citation: str = CITATION,
    parents: list[WikiLink] | None = None,
    max_body_lines: int = 60,
    warnings: list[str] | None = None,
) -> RenderedNote:
    return render_draft(
        draft,
        paths=paths,
        allocator=IdAllocator(paths, START) if allocator is None else allocator,
        citation=citation,
        parents=_parents(paths) if parents is None else parents,
        max_body_lines=max_body_lines,
        warnings=[] if warnings is None else warnings,
    )


def _clean(rendered: RenderedNote) -> TxNote:
    note = parse_note(rendered.text(), rendered.path)
    assert validate_note(note) == []
    return note


class TestIngestPayload:
    @staticmethod
    def _data() -> dict[str, Any]:
        return {
            "notes": [
                {
                    "title": "Knowledge is justified belief",
                    "concept-type": "thesis",
                    "claims": [{"id": "c1", "statement": "Knowledge needs justification"}],
                    "mocs": ["Epistemology"],
                    "body": "Belief needs reasons.",
                },
                {
                    "title": "Is knowledge definable",
                    "concept-type": "aporia",
                    "doubts": [
                        {"mode": "disagreement", "rationale": "Gettier", "target": {"to": "h-9", "claim": "c4"}},
                    ],
                    "mocs": ["§ Belief"],
                    "body": "The question stays open.",
                },
            ],
            "edits": [
                {
                    "target": "h-1",
                    "title": "Belief is a state",
                    "concept-type": "observation",
                    "claims": [{"id": "c2", "statement": "Belief is a mental state"}],
                    "body": "A state, not an act.",
                }
            ],
            "conflicts": [
                {"new-note": 0, "new-claim": "c1", "target": {"to": "h-2", "claim": "c5"}, "shape": "refine"},
            ],
            "corroborations": [{"new-note": 1, "target": {"to": "h-3"}, "rationale": "same point"}],
        }

    def test_strict_schema_check_passes_and_the_wire_schema_uses_aliases(self) -> None:
        require_strict_schema(IngestPayload)

        assert {"concept-type", "mocs"} <= set(wire_schema(NoteDraft)["properties"])
        assert "concept_type" not in wire_schema(NoteDraft)["properties"]
        assert "concept-type" in wire_schema(NoteEdit)["properties"]
        assert {"new-note", "new-claim"} <= set(wire_schema(ConflictEntry)["properties"])
        assert "new_note" not in wire_schema(ConflictEntry)["properties"]

    @pytest.mark.parametrize(
        ("section", "concept_type", "claims"),
        [
            ("notes", "thesis", []),
            ("notes", "argument", []),
            ("notes", "aporia", [{"id": "c9", "statement": "x"}]),
            ("notes", "question", [{"id": f"c{n}", "statement": "x"} for n in range(4)]),
            ("edits", "observation", []),
            ("edits", "aporia", [{"id": "c9", "statement": "x"}]),
        ],
    )
    def test_payload_rejects_a_claims_list_the_validator_would_reject(
        self, section: str, concept_type: str, claims: list[dict[str, str]]
    ) -> None:
        data = self._data()
        data[section][0] = {**data[section][0], "concept-type": concept_type, "claims": claims}
        with pytest.raises(ValidationError):
            IngestPayload.model_validate(data)

    def test_wire_schema_requires_claims_on_a_claim_bearing_note(self) -> None:
        # A grammar-constrained backend follows the wire schema, so the rule must live there.
        defs = wire_schema(IngestPayload)["$defs"]
        bearing = defs["BearingNoteDraft"]
        assert "claims" in bearing["required"]
        assert bearing["properties"]["claims"]["minItems"] == 1
        assert defs["AporiaNoteDraft"]["properties"]["claims"]["maxItems"] == 0

    def test_wire_schema_has_no_discriminator_keyword(self) -> None:
        # The Claude CLI's strict --json-schema check rejects the "discriminator" keyword.
        assert '"discriminator"' not in json.dumps(wire_schema(IngestPayload))
        assert "new-note" in wire_schema(CorroborationEntry)["properties"]

    def test_valid_payload_parses_aliases_and_defaults(self) -> None:
        payload = IngestPayload.model_validate(self._data())

        assert [note.concept_type for note in payload.notes] == ["thesis", "aporia"]
        assert payload.notes[0].type == "note"
        assert payload.notes[1].claims == []
        assert payload.notes[1].doubts[0].claim is None
        assert payload.notes[1].doubts[0].target is not None
        assert payload.notes[1].doubts[0].target.to == "h-9"
        assert payload.edits[0].target == "h-1"
        assert payload.edits[0].concept_type == "observation"
        assert payload.conflicts[0].new_note == 0
        assert payload.conflicts[0].new_claim == "c1"
        assert payload.conflicts[0].shape is ConflictShape.REFINE
        assert payload.conflicts[0].rationale == ""
        assert payload.corroborations[0].new_note == 1
        assert payload.corroborations[0].target.claim is None
        assert IngestPayload.model_validate({}) == IngestPayload()

    def test_fields_also_populate_by_name(self) -> None:
        draft = NoteDraft(title="T", concept_type="question", mocs=["M"], body="b")
        entry = ConflictEntry(new_note=2, new_claim="c1", target={"to": "h-1"}, shape="supersede")

        assert draft.concept_type == "question"
        assert entry.new_note == 2
        assert entry.shape is ConflictShape.SUPERSEDE

    @pytest.mark.parametrize("shape", ["aporia", "refine", "supersede"])
    def test_each_conflict_shape_is_accepted(self, shape: str) -> None:
        data = self._data()
        data["conflicts"][0]["shape"] = shape

        assert IngestPayload.model_validate(data).conflicts[0].shape is ConflictShape(shape)

    @pytest.mark.parametrize(
        "mutate",
        [
            lambda d: d.update(junk=1),
            lambda d: d["notes"][0].update(junk=1),
            lambda d: d["notes"][0]["claims"][0].update(junk=1),
            lambda d: d["notes"][1]["doubts"][0].update(junk=1),
            lambda d: d["notes"][1]["doubts"][0]["target"].update(junk=1),
            lambda d: d["edits"][0].update(junk=1),
            lambda d: d["conflicts"][0]["target"].update(junk=1),
            lambda d: d["corroborations"][0].update(junk=1),
            lambda d: d["conflicts"][0].update(shape="contradicts"),
            lambda d: d["notes"][0].update(mocs=[]),
            lambda d: d["notes"][0].update(title=""),
            lambda d: d["notes"][0].update(body=""),
            lambda d: d["notes"][0].pop("concept-type"),
            lambda d: d["notes"][0]["claims"][0].update(id=""),
            lambda d: d["notes"][1]["doubts"][0].update(rationale=""),
            lambda d: d["edits"][0].update(target=""),
            lambda d: d["conflicts"][0]["target"].update(to=""),
            lambda d: d["notes"][0]["claims"][0].update(statement=""),
            lambda d: d["notes"][1]["doubts"][0]["target"].update(to=""),
            lambda d: d["edits"][0].update(title=""),
            lambda d: d["edits"][0].update(body=""),
        ],
        ids=[
            "top-extra",
            "note-extra",
            "claim-extra",
            "doubt-extra",
            "doubt-target-extra",
            "edit-extra",
            "link-target-extra",
            "corroboration-extra",
            "unknown-shape",
            "no-mocs",
            "empty-title",
            "empty-body",
            "no-concept-type",
            "empty-claim-id",
            "empty-rationale",
            "empty-edit-target",
            "empty-link-target",
            "empty-claim-statement",
            "empty-doubt-target",
            "empty-edit-title",
            "empty-edit-body",
        ],
    )
    def test_extra_keys_and_empty_required_values_are_rejected(self, mutate: Any) -> None:
        data = self._data()
        mutate(data)

        with pytest.raises(ValidationError):
            IngestPayload.model_validate(data)

    @pytest.mark.parametrize("key", ["conflicts", "corroborations"])
    @pytest.mark.parametrize(("index", "valid"), [(1, True), (0, True), (2, False), (-1, False)])
    def test_new_note_must_index_a_note_of_the_payload(self, key: str, index: int, valid: bool) -> None:
        data = self._data()
        data[key][0]["new-note"] = index

        if valid:
            assert getattr(IngestPayload.model_validate(data), key)[0].new_note == index
        else:
            with pytest.raises(ValidationError):
                IngestPayload.model_validate(data)

    @pytest.mark.parametrize("key", ["conflicts", "corroborations"])
    def test_new_note_is_rejected_when_the_payload_has_no_notes(self, key: str) -> None:
        entries = self._data()[key]
        entries[0]["new-note"] = 0

        with pytest.raises(ValidationError):
            IngestPayload.model_validate({"notes": [], key: entries})

    @pytest.mark.parametrize("key", ["conflicts", "corroborations"])
    @pytest.mark.parametrize(
        ("note_count", "index", "valid"), [(1, 1, False), (1, 0, True), (3, 2, True), (3, 3, False)]
    )
    def test_new_note_bound_follows_the_number_of_notes(
        self, key: str, note_count: int, index: int, valid: bool
    ) -> None:
        data = self._data()
        note = data["notes"][0]
        data["notes"] = [{**copy.deepcopy(note), "title": f"Note {number}"} for number in range(note_count)]
        data["corroborations" if key == "conflicts" else "conflicts"][0]["new-note"] = 0  # keep the other list valid
        data[key][0]["new-note"] = index

        if valid:
            assert getattr(IngestPayload.model_validate(data), key)[0].new_note == index
        else:
            with pytest.raises(ValidationError):
                IngestPayload.model_validate(data)

    @pytest.mark.parametrize(
        ("targets", "valid"),
        [(["h-1", "h-11"], True), (["h-1", "h-1"], False), (["h-1", "h-2", "h-1"], False), ([], True)],
    )
    def test_edit_targets_must_be_unique(self, targets: list[str], valid: bool) -> None:
        data = self._data()
        data["edits"] = [{**copy.deepcopy(data["edits"][0]), "target": target} for target in targets]

        if valid:
            assert [edit.target for edit in IngestPayload.model_validate(data).edits] == targets
        else:
            with pytest.raises(ValidationError):
                IngestPayload.model_validate(data)


class TestIdAllocator:
    @pytest.mark.parametrize(
        ("start", "note_id", "created"),
        [
            (START, "20261129143000", dt.datetime(2026, 11, 29, 14, 30, 0, tzinfo=dt.UTC)),
            (
                dt.datetime(2027, 3, 5, 8, 0, 59, 999999, tzinfo=PLUS_530),
                "20270305023059",
                dt.datetime(2027, 3, 5, 2, 30, 59, tzinfo=dt.UTC),
            ),
        ],
    )
    def test_ids_are_the_utc_digits_of_start_without_microseconds(
        self, paths: TiromexPaths, start: dt.datetime, note_id: str, created: dt.datetime
    ) -> None:
        got_id, got_created = IdAllocator(paths, start).next()

        assert got_id == note_id
        assert got_created == created
        assert got_created.utcoffset() == dt.timedelta(0)
        assert got_created.microsecond == 0
        assert got_created.isoformat().endswith("+00:00")

    def test_an_id_reserved_this_run_bumps_one_second(self, paths: TiromexPaths) -> None:
        start = dt.datetime(2027, 3, 5, 8, 0, 59, tzinfo=PLUS_530)
        allocator = IdAllocator(paths, start)

        ids = [allocator.next()[0] for _ in range(3)]

        assert ids == ["20270305023059", "20270305023100", "20270305023101"]
        assert IdAllocator(paths, start).next()[0] == "20270305023059"

    def test_an_existing_id_file_anywhere_under_the_folder_bumps_one_second(
        self, tmp_path: Path, tx_vault: TxVault, paths: TiromexPaths
    ) -> None:
        nested = tx_vault.folder / "sub" / "deep"
        nested.mkdir(parents=True)
        (nested / "20261129143000.md").write_text("x", encoding="utf-8")
        (tx_vault.folder / "20261129143002.md").write_text("x", encoding="utf-8")
        for near_miss in ("20261129143001.md.bak", "20261129143001-draft.md", "x20261129143001.md"):
            (tx_vault.folder / near_miss).write_text("x", encoding="utf-8")
        (tx_vault.zettelkasten / "20261129143001.md").write_text("x", encoding="utf-8")
        allocator = IdAllocator(paths, START)

        first, created = allocator.next()
        second, _ = allocator.next()

        assert (first, second) == ("20261129143001", "20261129143003")
        assert created == dt.datetime(2026, 11, 29, 14, 30, 1, tzinfo=dt.UTC)
        other_zettelkasten = tmp_path.resolve() / "vault2" / "notes"
        (other_zettelkasten / "tiromex").mkdir(parents=True)
        other = resolve_tiromex(other_zettelkasten, "tiromex")
        assert IdAllocator(other, START).next()[0] == "20261129143000"

    def test_consecutive_existing_ids_bump_until_a_free_second(self, tx_vault: TxVault, paths: TiromexPaths) -> None:
        for stem in ("20261129143000", "20261129143001", "20261129143003"):
            (tx_vault.folder / f"{stem}.md").write_text("x", encoding="utf-8")
        allocator = IdAllocator(paths, START)

        first, created = allocator.next()
        second, _ = allocator.next()

        assert (first, second) == ("20261129143002", "20261129143004")
        assert created == dt.datetime(2026, 11, 29, 14, 30, 2, tzinfo=dt.UTC)


class TestLinkFor:
    @pytest.mark.parametrize(
        ("note_path", "title", "target"),
        [
            ("notes/tiromex/20261129143000.md", "§ Epistemology", "notes/tiromex/20261129143000"),
            ("notes/tiromex/sub/a.md.md", "Twice", "notes/tiromex/sub/a.md"),
            ("notes/tiromex/amd", "No suffix", "notes/tiromex/amd"),
        ],
    )
    def test_link_target_drops_one_md_suffix_and_keeps_the_title(self, note_path: str, title: str, target: str) -> None:
        assert link_for(note_path, title) == WikiLink(target=target, title=title)


class TestRenderDraft:
    @pytest.mark.parametrize(
        ("start", "overrides", "citation", "note_id", "created"),
        [
            (
                START,
                {"claims": [{"id": "c1", "statement": "S one"}, {"id": "c2", "statement": "S two"}]},
                CITATION,
                "20261129143000",
                dt.datetime(2026, 11, 29, 14, 30, tzinfo=dt.UTC),
            ),
            (
                dt.datetime(2027, 3, 5, 8, 0, 59, tzinfo=PLUS_530),
                {
                    "title": "Doubt is a method",
                    "type": "definition",
                    "concept-type": "observation",
                    "claims": [{"id": "c7", "statement": "Doubt guides inquiry"}],
                    "body": "Doubt starts the search.\n\nIt does not end it.",
                },
                "mirror:scans/2027/doubt.md",
                "20270305023059",
                dt.datetime(2027, 3, 5, 2, 30, 59, tzinfo=dt.UTC),
            ),
        ],
    )
    def test_draft_renders_a_valid_new_concept_note(
        self,
        paths: TiromexPaths,
        start: dt.datetime,
        overrides: dict[str, Any],
        citation: str,
        note_id: str,
        created: dt.datetime,
    ) -> None:
        draft = _draft(overrides)
        rendered = _render(paths, draft, allocator=IdAllocator(paths, start), citation=citation)
        meta = rendered.data.metadata

        assert rendered.path == f"{_folder_rel(paths)}/{note_id}.md"
        assert str(meta["id"]) == note_id
        assert meta["title"] == draft.title
        assert as_datetime(meta["date"]) == created
        assert created.isoformat() in rendered.text()
        assert (meta["type"], meta["concept-type"]) == (draft.type, draft.concept_type)
        assert (meta["publish"], meta["processed"]) == (False, False)
        assert (meta["assent"], meta["lifecycle"]) == ("tentative", "fleeting")
        assert meta["claims"] == [{"id": c.id, "statement": c.statement} for c in draft.claims]
        assert "doubts" not in meta
        assert rendered.data.reference == {"parent": format_links(_parents(paths)), "source": citation}
        assert rendered.data.sections == [(f"# {draft.title}", draft.body)]
        note = _clean(rendered)
        assert note.data.metadata["date"] == created
        assert note.data.metadata["date"].utcoffset() == dt.timedelta(0)

    def test_doubts_render_as_mappings_with_target_only_when_set(self, paths: TiromexPaths) -> None:
        doubts = [
            {"mode": "regress", "rationale": "Each reason needs a reason."},
            {"mode": "disagreement", "claim": "c1", "rationale": "Gettier", "target": {"to": "h-4", "claim": "c9"}},
            {"mode": "assumption", "claim": "c1", "rationale": "Assumes", "target": {"to": "h-5"}},
        ]
        rendered = _render(paths, _draft({"concept-type": "argument", "doubts": doubts}))

        assert rendered.data.metadata["doubts"] == [
            {"mode": "regress", "claim": None, "rationale": "Each reason needs a reason."},
            {"mode": "disagreement", "claim": "c1", "rationale": "Gettier", "target": {"to": "h-4", "claim": "c9"}},
            {"mode": "assumption", "claim": "c1", "rationale": "Assumes", "target": {"to": "h-5", "claim": None}},
        ]
        _clean(rendered)

    def test_a_draft_without_claims_writes_no_claims_key(self, paths: TiromexPaths) -> None:
        rendered = _render(paths, _draft({"concept-type": "aporia", "claims": []}))

        assert "claims" not in rendered.data.metadata
        assert "doubts" not in rendered.data.metadata
        _clean(rendered)

    def test_forbidden_and_colon_tags_are_dropped_with_a_warning(self, paths: TiromexPaths) -> None:
        tags = ["epistemology", "person", "area:work", "booking", "book", "personal"]
        warnings = ["earlier warning"]

        rendered = _render(paths, _draft({"tags": tags}), warnings=warnings)

        assert rendered.data.metadata["tags"] == ["epistemology", "booking", "personal"]
        assert warnings == [
            "earlier warning",
            f"dropped tag person on {rendered.path}",
            f"dropped tag area:work on {rendered.path}",
            f"dropped tag book on {rendered.path}",
        ]
        _clean(rendered)

    def test_clean_tags_add_no_warning(self, paths: TiromexPaths) -> None:
        warnings: list[str] = []

        rendered = _render(paths, _draft({"tags": []}), warnings=warnings)
        rendered_books = _render(paths, _draft({"tags": ["books"]}), warnings=warnings)

        assert rendered.data.metadata.get("tags", []) == []
        assert rendered_books.data.metadata["tags"] == ["books"]
        assert warnings == []

    def test_the_id_comes_from_the_passed_allocator(self, paths: TiromexPaths) -> None:
        allocator = IdAllocator(paths, START)
        assert allocator.next()[0] == "20261129143000"

        first = _render(paths, _draft(), allocator=allocator)
        second = _render(paths, _draft({"title": "Second"}), allocator=allocator)

        assert first.path == f"{_folder_rel(paths)}/20261129143001.md"
        assert second.path == f"{_folder_rel(paths)}/20261129143002.md"

    @pytest.mark.parametrize(
        ("rule", "overrides", "kwargs"),
        [
            ("claims-required", {"claims": []}, {}),
            ("aporia-no-claims", {"concept-type": "aporia"}, {}),
            ("h1-exactly-one", {"body": "Belief needs reasons.\n\n# Second heading\n\nMore."}, {}),
            ("h1-exactly-one", {"body": "# Another heading\n\nBelief needs reasons."}, {}),
            ("empty-body", {"body": "# Knowledge is justified belief"}, {}),
            ("orphan-concept", {}, {"parents": []}),
            ("source-shape", {}, {"citation": "not-a-citation"}),
            ("oversized-body", {"body": "one\ntwo\nthree"}, {"max_body_lines": 2}),
        ],
    )
    def test_a_draft_failing_a_validator_rule_raises_naming_the_rule(
        self, paths: TiromexPaths, rule: str, overrides: dict[str, Any], kwargs: dict[str, Any]
    ) -> None:
        with pytest.raises(RenderError) as caught:
            _render(paths, _draft(overrides), **kwargs)

        assert rule in str(caught.value)

    def test_max_body_lines_reaches_validation(self, paths: TiromexPaths) -> None:
        draft = _draft({"body": "one\ntwo\nthree"})

        with pytest.raises(RenderError) as caught:
            _render(paths, draft, max_body_lines=2)

        assert "exceeds max 2" in str(caught.value)
        _clean(_render(paths, draft, max_body_lines=10))

    @pytest.mark.parametrize("lead", ["# Knowledge is justified belief\n\n", "\n#   Knowledge is justified belief  \n"])
    def test_a_leading_h1_that_repeats_the_title_is_dropped(self, paths: TiromexPaths, lead: str) -> None:
        # Render writes the title H1 itself; a model that repeats it would fail h1-exactly-one.
        rendered = _render(paths, _draft({"body": lead + "Belief needs reasons."}))

        assert rendered.data.sections == [("# Knowledge is justified belief", "Belief needs reasons.")]
        _clean(rendered)

    @pytest.mark.parametrize(
        ("overrides", "valid"),
        [
            ({"concept-type": "theory"}, False),
            ({"concept-type": "example"}, True),
            ({"type": "wiki-article"}, False),
            ({"type": "index"}, False),
            ({"type": "procedure"}, True),
            ({"concept-type": "argument", "doubts": [{"mode": "skeptic", "rationale": "x"}]}, False),
            ({"concept-type": "argument", "doubts": [{"mode": "circular", "rationale": "x"}]}, True),
        ],
    )
    def test_values_outside_the_closed_vocabularies_are_refused(
        self, paths: TiromexPaths, overrides: dict[str, Any], valid: bool
    ) -> None:
        if valid:
            _clean(_render(paths, _draft(overrides)))
        else:
            # Refused by the payload model or at render time; both raise a ValueError subclass.
            with pytest.raises(ValueError):
                _render(paths, _draft(overrides))


def _existing_text(tx_notes: TxNoteBuilder) -> str:
    text = tx_notes.concept(
        EXISTING_ID,
        claims=[("c1", "Knowledge needs justification"), ("c2", "Belief is necessary for knowledge")],
        backmatter=[f"- supports:: [[{tx_notes.prefix}/20260411150500|Gettier cases]]", "- source:: mirror:git/a.md"],
    )
    extra = (
        "lifecycle: literature\n"
        "reviewed: 2026-04-12T09:00:00+02:00\n"
        "mood: calm\n"
        "doubts:\n"
        "  - mode: regress\n"
        "    claim: c1\n"
        '    rationale: "Each reason needs a reason."\n'
    )
    return (
        text.replace("type: note\n", "type: procedure\n")
        .replace("processed: false\n", "processed: true\n")
        .replace("assent: tentative\n", "assent: accepted\n")
        .replace("lifecycle: fleeting\n", extra)
    )


def _existing(tx_notes: TxNoteBuilder) -> TxNote:
    note = parse_note(_existing_text(tx_notes), f"{tx_notes.prefix}/{EXISTING_ID}.md")
    assert validate_note(note) == []
    return note


def _edit(overrides: dict[str, Any] | None = None) -> NoteEdit:
    data: dict[str, Any] = {
        "target": "h-1",
        "title": "Knowledge is warranted belief",
        "concept-type": "argument",
        "claims": [{"id": "c1", "statement": "Knowledge needs warrant"}, {"id": "c3", "statement": "Warrant varies"}],
        "tags": ["epistemology", "gettier"],
        "body": "Warrant replaces justification.",
    }
    return NoteEdit.model_validate({**data, **(overrides or {})})


class TestRenderEdit:
    @pytest.mark.parametrize(
        ("overrides", "now"),
        [
            ({}, dt.datetime(2026, 11, 29, 16, 45, 0, tzinfo=PLUS_1)),
            (
                {
                    "title": "Knowledge is true belief",
                    "concept-type": "observation",
                    "claims": [{"id": "c2", "statement": "Truth anchors belief"}],
                    "tags": [],
                    "body": "Truth is the anchor.\n\nBelief follows it.",
                },
                dt.datetime(2027, 1, 2, 3, 4, 5, tzinfo=dt.UTC),
            ),
        ],
    )
    def test_edit_replaces_its_fields_and_keeps_every_other_key(
        self, tx_notes: TxNoteBuilder, overrides: dict[str, Any], now: dt.datetime
    ) -> None:
        original = _existing(tx_notes)
        edit = _edit(overrides)

        rendered = render_edit(edit, _existing(tx_notes), now=now, max_body_lines=60, referenced_claims=frozenset())
        meta = rendered.data.metadata

        assert rendered.path == original.path
        assert (meta["title"], meta["concept-type"], meta["tags"]) == (edit.title, edit.concept_type, edit.tags)
        assert meta["claims"] == [{"id": c.id, "statement": c.statement} for c in edit.claims]
        assert as_datetime(meta["updated"]) == now
        assert now.isoformat() in rendered.text()
        assert meta["processed"] is False
        assert "reviewed" not in meta
        for key in ("id", "date", "type", "publish", "assent", "lifecycle", "doubts", "mood"):
            assert meta[key] == original.data.metadata[key], key
        assert (meta["type"], meta["assent"], meta["lifecycle"], meta["mood"]) == (
            "procedure",
            "accepted",
            "literature",
            "calm",
        )
        assert rendered.data.reference == original.data.reference
        assert rendered.data.sections == [(f"# {edit.title}", edit.body)]
        note = _clean(rendered)
        assert h1_titles(note.body) == [edit.title]
        assert edit.body.splitlines()[0] in note.body
        assert "The claim holds for ordinary cases." not in note.body

    @pytest.mark.parametrize(
        ("referenced", "claim_ids", "allowed"),
        [
            ({"c2"}, ["c1", "c3"], False),
            ({"c1", "c2"}, ["c2"], False),
            ({"c1", "c2"}, ["c1", "c3"], False),
            ({"c22", "c3"}, ["c1", "c3"], True),
            ({"c1", "c2"}, ["c1", "c2"], True),
            (set(), ["c1"], True),
        ],
    )
    def test_dropping_a_referenced_claim_id_is_refused(
        self, tx_notes: TxNoteBuilder, referenced: set[str], claim_ids: list[str], allowed: bool
    ) -> None:
        edit = _edit({"claims": [{"id": claim_id, "statement": f"Restated {claim_id}"} for claim_id in claim_ids]})
        now = dt.datetime(2026, 11, 29, 16, 45, 0, tzinfo=PLUS_1)

        def run() -> RenderedNote:
            return render_edit(
                edit, _existing(tx_notes), now=now, max_body_lines=60, referenced_claims=frozenset(referenced)
            )

        if allowed:
            assert [claim["id"] for claim in run().data.metadata["claims"]] == claim_ids
        else:
            with pytest.raises(RenderError):
                run()

    def test_edit_drops_forbidden_and_colon_tags(self, tx_notes: TxNoteBuilder) -> None:
        edit = _edit({"tags": ["epistemology", "person", "area:work", "booking", "book", "personal"]})
        now = dt.datetime(2026, 11, 29, 16, 45, 0, tzinfo=PLUS_1)

        rendered = render_edit(edit, _existing(tx_notes), now=now, max_body_lines=60, referenced_claims=frozenset())

        assert rendered.data.metadata["tags"] == ["epistemology", "booking", "personal"]
        _clean(rendered)

    @pytest.mark.parametrize(
        ("rule", "overrides", "max_body_lines"),
        [
            ("oversized-body", {"body": "one\ntwo\nthree"}, 2),
            ("claims-required", {"concept-type": "thesis", "claims": []}, 60),
        ],
    )
    def test_an_edit_failing_a_validator_rule_raises_naming_the_rule(
        self, tx_notes: TxNoteBuilder, rule: str, overrides: dict[str, Any], max_body_lines: int
    ) -> None:
        now = dt.datetime(2026, 11, 29, 16, 45, 0, tzinfo=PLUS_1)

        with pytest.raises(RenderError) as caught:
            render_edit(
                _edit(overrides),
                _existing(tx_notes),
                now=now,
                max_body_lines=max_body_lines,
                referenced_claims=frozenset(),
            )

        assert rule in str(caught.value)

    def test_edit_max_body_lines_reaches_validation(self, tx_notes: TxNoteBuilder) -> None:
        edit = _edit({"body": "one\ntwo\nthree"})
        now = dt.datetime(2026, 11, 29, 16, 45, 0, tzinfo=PLUS_1)

        with pytest.raises(RenderError) as caught:
            render_edit(edit, _existing(tx_notes), now=now, max_body_lines=2, referenced_claims=frozenset())

        assert "exceeds max 2" in str(caught.value)
        _clean(render_edit(edit, _existing(tx_notes), now=now, max_body_lines=10, referenced_claims=frozenset()))

    def test_edit_drops_a_leading_h1_that_repeats_the_title(self, tx_notes: TxNoteBuilder) -> None:
        edit = _edit({"body": "# Knowledge is warranted belief\n\nWarrant replaces justification."})
        now = dt.datetime(2026, 11, 29, 16, 45, 0, tzinfo=PLUS_1)

        rendered = render_edit(edit, _existing(tx_notes), now=now, max_body_lines=60, referenced_claims=frozenset())

        assert rendered.data.sections == [("# Knowledge is warranted belief", "Warrant replaces justification.")]
        _clean(rendered)


class TestValidateFinal:
    @pytest.mark.parametrize("max_body_lines", [60, 2])
    def test_a_valid_final_text_passes(self, tx_notes: TxNoteBuilder, max_body_lines: int) -> None:
        path = f"{tx_notes.prefix}/{EXISTING_ID}.md"

        assert validate_final(tx_notes.concept(), path, max_body_lines=max_body_lines) is None
        assert validate_final(_existing_text(tx_notes), path, max_body_lines=max_body_lines) is None

    @pytest.mark.parametrize(
        ("rule", "backmatter", "stem", "max_body_lines"),
        [
            ("id-filename-mismatch", [], "20260411145301", 60),
            ("link-shape", ["- supports:: [[{prefix}/20260411150500.md|Gettier cases]]"], EXISTING_ID, 60),
            ("oversized-body", [], EXISTING_ID, 1),
        ],
    )
    def test_a_final_text_failing_a_rule_raises_naming_the_rule(
        self, tx_notes: TxNoteBuilder, rule: str, backmatter: list[str], stem: str, max_body_lines: int
    ) -> None:
        text = tx_notes.concept(backmatter=[line.format(prefix=tx_notes.prefix) for line in backmatter])

        with pytest.raises(RenderError) as caught:
            validate_final(text, f"{tx_notes.prefix}/{stem}.md", max_body_lines=max_body_lines)

        assert rule in str(caught.value)

    @pytest.mark.parametrize(
        ("rule", "old", "new"),
        [
            ("h1-title-mismatch", "\n# Knowledge is justified belief\n", "\n# Knowledge is mere belief\n"),
            ("publish-true", "publish: false\n", "publish: true\n"),
            ("forbidden-tag", "tags: []\n", "tags: [person]\n"),
            ("orphan-concept", "- parent:: [[{prefix}/20260411140000|§ Epistemology]]\n", ""),
            ("source-shape", "- source:: mirror:git/a.md", "- source:: not-a-citation"),
        ],
    )
    def test_a_final_text_breaking_a_note_rule_raises_naming_the_rule(
        self, tx_notes: TxNoteBuilder, rule: str, old: str, new: str
    ) -> None:
        path = f"{tx_notes.prefix}/{EXISTING_ID}.md"
        text = tx_notes.concept(backmatter=["- source:: mirror:git/a.md"])
        validate_final(text, path, max_body_lines=60)
        old = old.format(prefix=tx_notes.prefix)
        assert old in text

        with pytest.raises(RenderError) as caught:
            validate_final(text.replace(old, new), path, max_body_lines=60)

        assert rule in str(caught.value)
