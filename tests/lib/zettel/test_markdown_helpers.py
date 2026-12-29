from __future__ import annotations

import pytest
from buvis.pybase.zettel.infrastructure.formatting.markdown_zettel_formatter.markdown_zettel_formatter import (
    MarkdownZettelFormatter,
)
from buvis.pybase.zettel.infrastructure.persistence.file_parsers.parsers.markdown.helpers import (
    extract_metadata,
    extract_reference,
    normalize_dict_keys,
    split_content_into_sections,
)
from buvis.pybase.zettel.infrastructure.persistence.file_parsers.parsers.markdown.markdown import (
    MarkdownZettelFileParser,
)


class TestExtractMetadata:
    def test_valid_front_matter(self):
        content = "---\ntitle: Test\ntype: note\n---\n\nBody."
        metadata, remaining = extract_metadata(content)
        assert metadata is not None
        assert metadata["title"] == "Test"
        assert "Body." in remaining
        assert "---" not in remaining

    def test_no_front_matter(self):
        content = "Just body text."
        metadata, remaining = extract_metadata(content)
        assert metadata is None
        assert remaining == content

    def test_empty_front_matter(self):
        content = "---\n\n---\n\nBody."
        metadata, remaining = extract_metadata(content)
        assert metadata == {}
        assert "Body." in remaining

    def test_malformed_yaml_raises(self):
        content = "---\ntitle: [unclosed\n---\n\nBody."
        with pytest.raises(ValueError, match="Failed to parse metadata"):
            extract_metadata(content)

    def test_tags_normalized(self):
        content = "---\ntags: #foo, #bar\n---\n\nBody."
        metadata, _ = extract_metadata(content)
        assert metadata is not None
        assert metadata["tags"] == ["foo", "bar"]


class TestExtractReference:
    def test_no_reference_section(self):
        content = "## Heading\n\nBody text."
        ref, remaining = extract_reference(content)
        assert ref is None
        assert remaining == content

    def test_single_reference(self):
        content = "## Content\n\nBody.\n\n---\n- source: https://example.com"
        ref, remaining = extract_reference(content)
        assert ref is not None
        assert ref["source"] == "https://example.com"
        assert "---" not in remaining

    def test_duplicate_keys_become_list(self):
        content = "## Content\n\nBody.\n\n---\n- source: https://a.com\n- source: https://b.com"
        ref, remaining = extract_reference(content)
        assert ref is not None
        assert ref["source"] == ["https://a.com", "https://b.com"]

    def test_triple_duplicate_keys_appends(self):
        content = (
            "## Content\n\nBody.\n\n---\n- source: https://a.com\n- source: https://b.com\n- source: https://c.com"
        )
        ref, _ = extract_reference(content)
        assert ref is not None
        assert ref["source"] == ["https://a.com", "https://b.com", "https://c.com"]

    def test_dataview_key_colon_stripped(self):
        content = "## Content\n\nBody.\n\n---\n- source:: https://example.com"
        ref, _ = extract_reference(content)
        assert ref is not None
        assert "source" in ref

    def test_malformed_reference_yaml_raises(self):
        content = "## Content\n\nBody.\n\n---\n[invalid: yaml: ["
        with pytest.raises(ValueError, match="Failed to parse reference"):
            extract_reference(content)

    def test_remaining_content_stripped(self):
        content = "## Content\n\nBody.\n\n---\n- link: https://example.com"
        _, remaining = extract_reference(content)
        assert remaining.rstrip() == remaining
        assert "link" not in remaining

    def test_non_list_reference_raises(self):
        content = "## Content\n\nBody.\n\n---\nsource: https://example.com"
        with pytest.raises(ValueError, match="Failed to parse reference: expected a list, got dict"):
            extract_reference(content)

    def test_non_mapping_item_raises(self):
        content = "## Content\n\nBody.\n\n---\n- plain text item"
        with pytest.raises(ValueError, match="Failed to parse reference: expected a mapping, got str"):
            extract_reference(content)

    def test_non_string_key_raises(self):
        content = "## Content\n\nBody.\n\n---\n- 1: x"
        with pytest.raises(ValueError, match="Failed to parse reference: expected a string key, got int"):
            extract_reference(content)


class TestNormalizeDictKeys:
    def test_converts_keys(self):
        data = {"SomeValue": "value", "AnotherValue": 42}
        result = normalize_dict_keys(data)
        assert "some-value" in result
        assert "another-value" in result
        assert result["some-value"] == "value"
        assert result["another-value"] == 42

    def test_empty_dict(self):
        assert normalize_dict_keys({}) == {}

    def test_already_normalized(self):
        data = {"title": "Test", "type": "note"}
        result = normalize_dict_keys(data)
        assert result == data


class TestSplitContentIntoSections:
    def test_single_heading(self):
        content = "## Heading\n\nBody text.\n"
        sections = split_content_into_sections(content)
        assert len(sections) == 1
        assert sections[0][0] == "## Heading"
        assert "Body text." in sections[0][1]

    def test_multiple_headings(self):
        content = "## First\n\nFirst body.\n\n## Second\n\nSecond body.\n"
        sections = split_content_into_sections(content)
        assert len(sections) == 2
        assert sections[0][0] == "## First"
        assert "First body." in sections[0][1]
        assert sections[1][0] == "## Second"
        assert "Second body." in sections[1][1]

    def test_no_headings(self):
        content = "Just plain text."
        sections = split_content_into_sections(content)
        assert len(sections) == 1
        assert sections[0][0] == ""
        assert sections[0][1] == "Just plain text."

    def test_empty_content(self):
        sections = split_content_into_sections("")
        assert len(sections) == 1
        assert sections[0] == ("", "")

    def test_different_heading_levels(self):
        content = "# H1\n\nBody1.\n\n### H3\n\nBody3.\n"
        sections = split_content_into_sections(content)
        assert len(sections) == 2
        assert sections[0][0] == "# H1"
        assert sections[1][0] == "### H3"

    def test_heading_on_last_line_is_a_section(self):
        assert split_content_into_sections("# Title\nbody\n## Solution") == [
            ("# Title", "body\n"),
            ("## Solution", ""),
        ]
        assert split_content_into_sections("# Only") == [("# Only", "")]
        assert split_content_into_sections("# Title\nbody\n##Solution") == [("# Title", "body\n##Solution")]

    def test_text_before_only_last_line_heading_is_kept(self):
        assert split_content_into_sections("Intro text.\n\n## Solution") == [
            ("", "Intro text.\n\n"),
            ("## Solution", ""),
        ]

    def test_lone_last_line_subheading_leaves_the_first_section_for_the_title(self):
        # The consistency step overwrites the first heading with the title.
        assert split_content_into_sections("### Only") == [("", ""), ("### Only", "")]
        assert split_content_into_sections("\n## Solution") == [("", "\n"), ("## Solution", "")]

    def test_mid_line_hash_on_last_line_is_body_text(self):
        assert split_content_into_sections("I like C# very much") == [("", "I like C# very much")]
        assert split_content_into_sections("# P\n\nI like C# very much") == [("# P", "\nI like C# very much")]

    def test_note_with_mid_line_hash_on_last_line_round_trips(self):
        note = "---\ntitle: P\n---\n\n# P\n\nWritten in C# and Go.\n\n---\n\n- us:: A\n"

        assert MarkdownZettelFormatter.format(MarkdownZettelFileParser.parse(note)) == note


class TestLastHeadingRoundTrip:
    def test_title_only_note_with_backmatter_round_trips(self):
        title_only = "---\ntitle: P\n---\n# P\n---\n- us:: A\n"
        saved = "---\ntitle: P\n---\n\n# P\n\n---\n\n- us:: A\n"
        empty_last = "---\ntitle: P\n---\n\n# P\n\nBody.\n\n## Solution\n\n---\n\n- us:: A\n"

        title_only_data = MarkdownZettelFileParser.parse(title_only)
        empty_last_data = MarkdownZettelFileParser.parse(empty_last)

        assert title_only_data.sections == [("# P", "")]
        assert MarkdownZettelFormatter.format(title_only_data) == saved
        assert [heading for heading, _ in empty_last_data.sections] == ["# P", "## Solution"]
        assert empty_last_data.sections[1][1] == ""
        assert MarkdownZettelFormatter.format(empty_last_data) == empty_last
