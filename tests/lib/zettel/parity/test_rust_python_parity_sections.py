"""Parity tests for section splitting: parse notes with both Python and Rust."""

from __future__ import annotations

from pathlib import Path

import pytest
from buvis.pybase.zettel.domain.entities.project.project import ProjectZettel
from buvis.pybase.zettel.domain.entities.zettel.zettel import Zettel
from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData
from buvis.pybase.zettel.infrastructure.formatting.markdown_zettel_formatter.markdown_zettel_formatter import (
    MarkdownZettelFormatter,
)
from buvis.pybase.zettel.infrastructure.persistence.file_parsers.zettel_file_parser import (
    ZettelFileParser,
)

try:
    from buvis.pybase.zettel._core import parse_file

    HAS_RUST = True
except ImportError:
    HAS_RUST = False

pytestmark = pytest.mark.skipif(not HAS_RUST, reason="Rust _core not available")


def _sections_from_both(note: Path, content: str) -> tuple[list, list]:
    note.write_text(content, encoding="utf-8")
    py_zettel = Zettel(ZettelFileParser.from_file(note))
    py_zettel.ensure_consistency()
    py_zettel.migrate()
    py_zettel.ensure_consistency()
    rust_sections = parse_file(str(note))["sections"]
    return py_zettel.get_data().sections, rust_sections


def test_last_heading_without_newline_parses_alike_in_python_and_rust(tmp_path: Path):
    title_only = "---\ntitle: P\n---\n# P\n---\n- us:: A\n"
    empty_last = "---\ntitle: P\n---\n\n# P\n\nBody.\n\n## Solution\n\n---\n\n- us:: A\n"

    py_title_only, rust_title_only = _sections_from_both(tmp_path / "title-only.md", title_only)
    py_empty_last, rust_empty_last = _sections_from_both(tmp_path / "empty-last.md", empty_last)

    assert py_title_only == rust_title_only == [("# P", "")]
    assert py_empty_last == rust_empty_last
    assert [heading for heading, _ in rust_empty_last] == ["# P", "## Solution"]
    assert rust_empty_last[0][1].strip() == "Body."
    assert rust_empty_last[1][1] == ""


def test_text_before_last_line_heading_and_mid_line_hash_parse_alike(tmp_path: Path):
    intro = "---\ntitle: P\n---\n\nIntro text.\n\n## Solution\n\n---\n\n- us:: A\n"
    mid_line = "---\ntitle: P\n---\n\n# P\n\nWritten in C# and Go.\n\n---\n\n- us:: A\n"

    py_intro, rust_intro = _sections_from_both(tmp_path / "intro.md", intro)
    py_mid_line, rust_mid_line = _sections_from_both(tmp_path / "mid-line.md", mid_line)

    assert py_intro == rust_intro
    # The consistency step gives the headingless first section the note's title.
    assert [heading for heading, _ in rust_intro] == ["# P", "## Solution"]
    assert rust_intro[0][1].strip() == "Intro text."
    assert py_mid_line == rust_mid_line
    assert [heading for heading, _ in rust_mid_line] == ["# P"]
    assert rust_mid_line[0][1].strip() == "Written in C# and Go."


@pytest.mark.parametrize("marks", ["##", "###", "######"])
@pytest.mark.parametrize("tail", ["", "\n\n---\n\n- us:: A\n"], ids=["no-final-newline", "backmatter"])
def test_lone_last_line_subheading_survives_a_save(tmp_path: Path, marks: str, tail: str):
    line = f"{marks} Call Bob about the invoice"
    note = f"---\ntitle: P\n---\n\n{line}{tail}"

    py_sections, rust_sections = _sections_from_both(tmp_path / "note.md", note)

    assert [heading for heading, _ in py_sections] == ["# P", line]
    assert rust_sections == py_sections
    for sections in (py_sections, rust_sections):
        saved = MarkdownZettelFormatter.format(ZettelData(metadata={"title": "P"}, sections=sections))
        assert f"\n# P\n\n{line}" in saved


@pytest.mark.parametrize("heading", ["## Description", "## Log", "## Actions buffer"])
def test_empty_repeated_last_heading_keeps_the_first_text_in_a_project(tmp_path: Path, heading: str):
    note = tmp_path / "note.md"
    note.write_text(
        f"---\ntitle: P\ntype: project\n---\n\n# P\n\n{heading}\n\nKeep me.\n\n{heading}\n\n---\n\n- us:: A\n",
        encoding="utf-8",
    )
    py_zettel = ProjectZettel(ZettelFileParser.from_file(note))
    py_zettel.ensure_consistency()

    for sections in (py_zettel.get_data().sections, parse_file(str(note))["sections"]):
        assert [(h, c.strip()) for h, c in sections] == [("# P", ""), (heading, "Keep me.")]
