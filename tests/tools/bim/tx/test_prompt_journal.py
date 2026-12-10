"""Tests for the shipped ingest prompt, the voice file and the tx-run journal note (PRD 00153).

The vault and the state home come from ``conftest.py``; no test reads the private vault.
"""

from __future__ import annotations

import datetime as dt
import json
import string
from importlib import resources
from typing import TYPE_CHECKING

import pytest
from bim.commands.tx.prompts import (
    DEFAULT_VOICE,
    MAX_PROMPT_BYTES,
    STARTER_MARKER,
    PromptTooLargeError,
    assemble_prompt,
    load_voice,
)
from bim.commands.tx.shared.format import TX_RUN_TYPE, NoteKind, as_datetime, h1_titles, parse_note
from bim.commands.tx.shared.journal import RUNS_DIR, RunJournal
from bim.commands.tx.shared.paths import TiromexPaths, resolve_tiromex
from bim.commands.tx.shared.payload import IngestPayload
from bim.commands.tx.shared.validator import validate_note
from bim.shared.llm.base import wire_schema

if TYPE_CHECKING:
    from tests.tools.bim.tx.conftest import TxVault

PLACEHOLDERS = {"voice", "max_body_lines", "claim_set", "own_notes", "citation", "source_text", "response_schema"}
LISTS = (
    "committed",
    "failed",
    "moved",
    "deferred",
    "ambiguous",
    "skipped",
    "notes_created",
    "notes_edited",
    "conflicts",
    "corroborations",
    "mocs",
    "recovered",
)
WORK_LISTS = ("committed", "failed", "moved", "skipped", "recovered")
FOLDER_REL = "notes/tiromex"
UTC = dt.timezone.utc
CREATED = dt.datetime(2027, 5, 1, 10, 30, 15, tzinfo=UTC)
FULL = {name: [f"mirror:git/{name}/a.md", f"mirror:git/{name}/b.md"] for name in LISTS}


@pytest.fixture
def paths(tx_vault: TxVault) -> TiromexPaths:
    return resolve_tiromex(tx_vault.zettelkasten, "tiromex")


def _texts(tag: str) -> dict[str, str]:
    claims = [{"note": f"n-{tag}-1", "id": "c1", "statement": f"Claim {tag} holds"}]
    own = [{"note": f"n-{tag}-2", "title": f"Own {tag}", "concept-type": "thesis", "claims": [], "body": f"Body {tag}"}]
    return {
        "source_text": f"Source body {tag}: knowledge needs more than belief.",
        "citation": f"mirror:git/{tag}/source.md",
        "claim_set": json.dumps({"claims": claims}),
        "own_notes": json.dumps(own),
        "voice": f"Write plainly, voice {tag}.",
    }


def _prompt(texts: dict[str, str], max_body_lines: int = 37) -> str:
    return assemble_prompt(
        source_text=texts["source_text"],
        citation=texts["citation"],
        claim_set=texts["claim_set"],
        own_notes=texts["own_notes"],
        voice=texts["voice"],
        max_body_lines=max_body_lines,
    )


def _write_voice(paths: TiromexPaths, text: str) -> None:
    (paths.folder / "voice.md").write_text(text, encoding="utf-8")


def _journal(created: dt.datetime = CREATED, **lists: list[str]) -> RunJournal:
    note_id = created.astimezone(UTC).strftime("%Y%m%d%H%M%S")
    values = {name: list(lists.get(name, [])) for name in LISTS}
    return RunJournal(note_id=note_id, created=created, path=f"{FOLDER_REL}/{RUNS_DIR}/{note_id}.md", **values)


def _sections(body: str) -> list[tuple[str, list[str]]]:
    """Split a journal body into (H2 heading, stripped non-blank lines under it) pairs, in order."""
    sections: list[tuple[str, list[str]]] = []
    for line in body.splitlines():
        if line.startswith("## "):
            sections.append((line[3:].strip(), []))
        elif sections and line.strip():
            sections[-1][1].append(line.strip())
    return sections


class TestTemplate:
    def test_template_ships_in_the_package_with_exactly_the_seven_placeholders(self) -> None:
        template = resources.files("bim.commands.tx.prompts").joinpath("ingest.md").read_text(encoding="utf-8")

        fields = {name for _, name, _, _ in string.Formatter().parse(template) if name is not None}

        assert fields == PLACEHOLDERS
        for word in ("tiromex", "mocs", "edits", "aporia", "thesis", "argument", "observation", "person", "book"):
            assert word in template
        lines = [line.lower() for line in template.splitlines()]
        assert any("person" in line and "book" in line and "emit" in line for line in lines)

    def test_template_says_bim_writes_the_title_heading(self) -> None:
        # Render adds "# <title>"; a body with its own H1 fails h1-exactly-one.
        template = resources.files("bim.commands.tx.prompts").joinpath("ingest.md").read_text(encoding="utf-8")

        assert "bim writes the title as the note's only `#` heading" in " ".join(template.split())


class TestAssemblePrompt:
    @pytest.mark.parametrize(
        ("tag", "other", "lines", "other_lines"), [("alpha", "beta", 37, 58), ("beta", "alpha", 58, 37)]
    )
    def test_fills_every_placeholder_with_its_own_input(
        self, tag: str, other: str, lines: int, other_lines: int
    ) -> None:
        given = _texts(tag)
        unused = _texts(other)

        prompt = _prompt(given, lines)

        for key, value in given.items():
            assert prompt.count(value) == 1, key
            assert unused[key] not in prompt
        assert str(lines) in prompt
        assert str(other_lines) not in prompt
        assert prompt.count(json.dumps(wire_schema(IngestPayload))) == 1
        for name in PLACEHOLDERS:
            assert "{" + name + "}" not in prompt

    def test_braces_in_every_input_survive_verbatim(self) -> None:
        texts = {
            "source_text": "def f():\n    return {'a': {x}} {voice} {{double}} {0} }{ {citation} {own_notes}\n",
            "voice": "Use {curly} sparingly, never {}. Quote {source_text} and {claim_set} as is.",
            "citation": "mirror:git/{voice}/{source_text}.md",
            "claim_set": json.dumps({"claims": [{"note": "n-1", "id": "c1", "statement": "{own_notes} {citation}"}]}),
            "own_notes": json.dumps([{"note": "n-2", "title": "{voice}", "claims": [], "body": "{source_text} {{x}}"}]),
        }

        prompt = _prompt(texts)

        for key, value in texts.items():
            assert prompt.count(value) == 1, key

    @pytest.mark.parametrize("char", ["a", "é"], ids=["ascii", "two-byte"])
    def test_prompt_at_the_byte_limit_passes_and_one_char_over_raises(self, char: str) -> None:
        texts = _texts("alpha")
        empty = len(_prompt({**texts, "source_text": ""}).encode("utf-8"))
        step = len(_prompt({**texts, "source_text": char}).encode("utf-8")) - empty
        fit = (MAX_PROMPT_BYTES - empty) // step

        at_limit = _prompt({**texts, "source_text": char * fit})
        with pytest.raises(PromptTooLargeError):
            _prompt({**texts, "source_text": char * (fit + 1)})

        assert MAX_PROMPT_BYTES == 2_000_000
        assert step == len(char.encode("utf-8"))
        assert MAX_PROMPT_BYTES - step < len(at_limit.encode("utf-8")) <= MAX_PROMPT_BYTES
        assert issubclass(PromptTooLargeError, ValueError)


class TestLoadVoice:
    @pytest.mark.parametrize(
        "text",
        ["Write like a careful lab notebook.\nPrefer verbs.\n", "Plain words. Describe the voice every concept.\n"],
        ids=["plain", "partial-marker"],
    )
    def test_plain_voice_file_is_used_without_warning(self, paths: TiromexPaths, text: str) -> None:
        _write_voice(paths, text)

        voice, warning = load_voice(paths)

        assert voice.strip() == text.strip()
        assert warning is None

    @pytest.mark.parametrize(
        ("heading", "body"),
        [
            ("House voice", "Short sentences. Name the claim first.\n\n## Citing\n\nCite sparingly."),
            ("Tone", "Dry, exact, second person.\n\n## Rhythm\n\nVary sentence length."),
        ],
    )
    def test_front_matter_voice_uses_the_body_without_its_h1(
        self, paths: TiromexPaths, heading: str, body: str
    ) -> None:
        _write_voice(paths, f"---\ntitle: {heading}\ntype: note\n---\n\n# {heading}\n\n{body}\n")

        voice, warning = load_voice(paths)

        assert voice.strip() == body
        assert f"# {heading}" not in voice
        assert "title:" not in voice
        assert warning is None

    def test_missing_voice_file_falls_back_to_the_default_with_a_warning(self, paths: TiromexPaths) -> None:
        (paths.folder / "voice.md").unlink(missing_ok=True)

        voice, warning = load_voice(paths)

        assert voice == DEFAULT_VOICE
        assert isinstance(warning, str)
        assert warning.strip()

    @pytest.mark.parametrize(
        "text",
        [
            "",
            "  \n\n",
            f"{STARTER_MARKER}: tone, sentence length, person.\n",
            f"---\ntitle: Voice\n---\n\n# Voice\n\n{STARTER_MARKER}: tone, sentence length.\n",
            "---\ntitle: Voice\n---\n\n# Voice\n",
        ],
        ids=["empty", "blank", "starter", "starter-front-matter", "h1-only"],
    )
    def test_empty_or_starter_voice_falls_back_to_the_default_with_a_warning(
        self, paths: TiromexPaths, text: str
    ) -> None:
        _write_voice(paths, text)

        voice, warning = load_voice(paths)

        assert voice == DEFAULT_VOICE
        assert DEFAULT_VOICE.strip()
        assert STARTER_MARKER not in voice
        assert isinstance(warning, str)
        assert warning.strip()


class TestRunJournal:
    @pytest.mark.parametrize(
        "created",
        [CREATED, dt.datetime(2027, 11, 30, 23, 5, 59, tzinfo=dt.timezone(dt.timedelta(hours=2)))],
        ids=["utc", "plus-two"],
    )
    @pytest.mark.parametrize("filled", [False, True], ids=["empty", "full"])
    def test_text_is_a_valid_tx_run_note(self, created: dt.datetime, filled: bool) -> None:
        journal = _journal(created, **(FULL if filled else {}))
        text = journal.text()

        note = parse_note(text, journal.path)

        assert validate_note(note) == []
        assert note.kind is NoteKind.RUN
        meta = note.data.metadata
        assert str(meta["id"]) == journal.note_id
        assert as_datetime(meta["date"]) == created
        assert created.isoformat() in text
        assert meta["type"] == TX_RUN_TYPE == "tx-run"
        assert meta["tags"] == []
        assert meta["publish"] is False
        assert meta["processed"] is False

    @pytest.mark.parametrize(
        ("created", "title"),
        [
            (CREATED, "Ingest run 2027-05-01 10:30"),
            (dt.datetime(2028, 1, 9, 7, 4, 0, tzinfo=UTC), "Ingest run 2028-01-09 07:04"),
        ],
    )
    def test_title_and_h1_name_the_run_minute(self, created: dt.datetime, title: str) -> None:
        journal = _journal(created)

        note = parse_note(journal.text(), journal.path)

        assert note.data.metadata["title"] == title
        assert h1_titles(note.body) == [title]

    @pytest.mark.parametrize(
        "filled",
        [
            {},
            {
                "committed": ["mirror:git/a.md", "mirror:git/b.md"],
                "failed": ["mirror:scans/c.md"],
                "notes_created": [f"{FOLDER_REL}/20270501103016.md", f"{FOLDER_REL}/20270501103017.md"],
                "mocs": ["§ Epistemology"],
            },
            FULL,
        ],
        ids=["empty", "some", "full"],
    )
    def test_body_marks_the_run_and_files_each_list_under_its_own_section(self, filled: dict[str, list[str]]) -> None:
        journal = _journal(CREATED, **filled)

        body = parse_note(journal.text(), journal.path).body

        assert "run: ingest" in [line.strip() for line in body.splitlines()]
        sections = _sections(body)
        assert [heading for heading, _ in sections] == [name.replace("_", " ").capitalize() for name in LISTS]
        for name, (_, lines) in zip(LISTS, sections, strict=True):
            items = filled.get(name, [])
            assert [line for line in lines if line.startswith("- ")] == [f"- {item}" for item in items], name
            assert ("_none_" in lines) == (not items), name

    @pytest.mark.parametrize("name", WORK_LISTS)
    def test_has_work_when_a_source_was_handled(self, name: str) -> None:
        assert _journal(**{name: ["mirror:git/a.md"]}).has_work() is True

    @pytest.mark.parametrize("name", [None, "all", *(name for name in LISTS if name not in WORK_LISTS)])
    def test_has_no_work_when_empty_or_only_report_lists_hold_entries(self, name: str | None) -> None:
        every_report_list = [list_name for list_name in LISTS if list_name not in WORK_LISTS]
        report = every_report_list if name == "all" else [name] if name else []
        lists = {list_name: ["mirror:git/a.md", "mirror:git/b.md", "mirror:git/c.md"] for list_name in report}

        assert _journal(**lists).has_work() is False
