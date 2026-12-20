"""Malformed front matter must fail safely in both public parsers."""

from __future__ import annotations

from pathlib import Path

import pytest
from buvis.pybase.zettel.infrastructure.persistence.file_parsers.zettel_file_parser import (
    ZettelFileParser,
)

MALFORMED_FRONT_MATTER = [
    pytest.param("values: [alpha, beta", id="unclosed-sequence"),
    pytest.param("nested: [one, [two, three]", id="unclosed-nested-sequence"),
    pytest.param("options: {first: one, second: two", id="unclosed-mapping"),
    pytest.param("options: {outer: {inner: value}", id="unclosed-nested-mapping"),
    pytest.param("title: First\n...\ntags: [broken", id="invalid-later-sequence"),
    pytest.param("title: Second\n...\noptions: {broken", id="invalid-later-mapping"),
    pytest.param("[alpha, beta]", id="sequence-root"),
    pytest.param("- first\n- second", id="block-sequence-root"),
    pytest.param('"plain scalar"', id="quoted-scalar-root"),
    pytest.param("42", id="number-root"),
    pytest.param("a: b: c", id="invalid-mapping-value"),
    pytest.param("outer:\n  first: one\n second: two", id="invalid-indentation"),
    pytest.param("outer:\n\tvalue: one", id="tab-indentation"),
    pytest.param('value: "unclosed', id="unclosed-quote"),
]

VALID_FRONT_MATTER = [
    pytest.param("values: [alpha, beta]", "values", ["alpha", "beta"], id="closed-sequence"),
    pytest.param("nested: [one, [two, three]]", "nested", ["one", ["two", "three"]], id="closed-nested-sequence"),
    pytest.param(
        "options: {first: one, second: two}", "options", {"first": "one", "second": "two"}, id="closed-mapping"
    ),
    pytest.param(
        "options: {outer: {inner: value}}", "options", {"outer": {"inner": "value"}}, id="closed-nested-mapping"
    ),
    pytest.param("", None, None, id="empty"),
    pytest.param("\n", None, None, id="blank"),
    pytest.param("# Only a comment", None, None, id="comment-only"),
    pytest.param("# First comment\n# Second comment", None, None, id="multiple-comments"),
    pytest.param('value: "["', "value", "[", id="quoted-bracket"),
    pytest.param("title: First\n...", "title", "First", id="document-end-marker"),
]

BODY = "Keep this body ž.\n\nKeep this second paragraph.\n"


@pytest.fixture(params=["python", "rust"])
def parser(request: pytest.FixtureRequest):
    if request.param == "python":
        return ZettelFileParser.from_file
    core = pytest.importorskip("buvis.pybase.zettel._core")
    return lambda path: core.parse_file(str(path))


class TestMalformedFrontMatter:
    @pytest.mark.parametrize("front", MALFORMED_FRONT_MATTER)
    def test_rejects_malformed_front_matter_without_changing_note(self, tmp_path: Path, parser, front: str):
        note = tmp_path / "malformed.md"
        original = f"---\n{front}\n---\n\n{BODY}".encode()
        note.write_bytes(original)

        try:
            with pytest.raises(ValueError, match=r"(?i)(metadata|front.?matter|yaml)"):
                parser(note)
        finally:
            assert note.read_bytes() == original

    @pytest.mark.parametrize(("front", "key", "expected"), VALID_FRONT_MATTER)
    def test_accepts_valid_front_matter_and_preserves_body(self, tmp_path: Path, parser, front, key, expected):
        note = tmp_path / "valid.md"
        body = BODY
        original = f"---\n{front}\n---\n\n{body}".encode()
        note.write_bytes(original)

        parsed = parser(note)

        metadata = parsed["metadata"] if isinstance(parsed, dict) else parsed.metadata
        sections = parsed["sections"] if isinstance(parsed, dict) else parsed.sections
        reference = parsed["reference"] if isinstance(parsed, dict) else parsed.reference
        heading = f"# {metadata['title']}" if isinstance(parsed, dict) else ""
        assert [(heading, content.strip()) for heading, content in sections] == [(heading, body.strip())]
        assert reference == {}
        if key is not None:
            assert metadata[key] == expected
        if not isinstance(parsed, dict):
            authored = {name: value for name, value in metadata.items() if name not in {"date", "title"}}
            assert authored == ({key: expected} if key not in {None, "title"} else {})
        assert note.read_bytes() == original

    @pytest.mark.parametrize("body", ["First plain body.\n\nAnother paragraph.\n", "Second plain body ů.\n", "", BODY])
    def test_accepts_notes_without_front_matter_and_preserves_body(self, tmp_path: Path, parser, body: str):
        note = tmp_path / "plain.md"
        original = body.encode()
        note.write_bytes(original)

        parsed = parser(note)

        metadata = parsed["metadata"] if isinstance(parsed, dict) else parsed.metadata
        sections = parsed["sections"] if isinstance(parsed, dict) else parsed.sections
        reference = parsed["reference"] if isinstance(parsed, dict) else parsed.reference
        heading = f"# {metadata['title']}" if isinstance(parsed, dict) else ""
        assert [(heading, content.strip()) for heading, content in sections] == [(heading, body.strip())]
        assert reference == {}
        if not isinstance(parsed, dict):
            assert set(metadata) == {"date", "title"}
        assert note.read_bytes() == original
