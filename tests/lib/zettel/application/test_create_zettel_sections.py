from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from buvis.pybase.zettel.application.use_cases.create_zettel_use_case import CreateZettelUseCase
from buvis.pybase.zettel.domain.templates.project import ProjectTemplate

ANSWERS = {"title": "P", "deliverable": "fix"}
HEADINGS = ["# P", "## Description", "## Log", "## Plan", "## Solution"]
DESCRIPTION = "One paragraph summarizing the problem statement."
LOG_MARK = "plan the next action to move this project forward"
PLAN = "Plan the steps to complete the project. Use templates for recurring projects."
SOLUTION = "Describe what was done to get project closure acceptance."
NAMES = "P, Description, Log, Plan, Solution"


def _unknown(name: str) -> str:
    return re.escape(f"template 'project' has no section '{name}'; choose from {NAMES}")


def _sections(tmp_path: Path, **kwargs: object) -> list[tuple[str, str]]:
    _, zettel = CreateZettelUseCase(tmp_path, MagicMock()).prepare(ProjectTemplate(), dict(ANSWERS), **kwargs)
    return zettel.get_data().sections


class TestSectionTextOnPrepare:
    @pytest.mark.parametrize("text", ["Step one.", "Ship it\n\n- then rest"])
    def test_section_text_replaces_template_text(self, tmp_path: Path, text: str) -> None:
        sections = _sections(tmp_path, sections={"Plan": text})
        by_heading = dict(sections)

        assert [heading for heading, _ in sections] == HEADINGS
        assert by_heading["## Plan"] == text
        assert by_heading["## Description"] == DESCRIPTION
        assert by_heading["## Solution"] == SOLUTION
        assert by_heading["# P"] == ""
        assert LOG_MARK in by_heading["## Log"]

    @pytest.mark.parametrize(("text", "body"), [("Fixed.", "More."), ("Patched", "Then shipped")])
    def test_body_appends_after_section_text(self, tmp_path: Path, text: str, body: str) -> None:
        by_heading = dict(_sections(tmp_path, body=body, sections={"Solution": text}))

        assert by_heading["## Solution"] == f"{text}\n\n{body}"
        assert by_heading["## Plan"] == PLAN
        assert by_heading["## Description"] == DESCRIPTION

    def test_two_sections_filled_in_one_call(self, tmp_path: Path) -> None:
        sections = _sections(tmp_path, sections={"Solution": "Done.", "Description": "Why."})
        by_heading = dict(sections)

        assert [heading for heading, _ in sections] == HEADINGS
        assert by_heading["## Description"] == "Why."
        assert by_heading["## Solution"] == "Done."
        assert by_heading["## Plan"] == PLAN

    @pytest.mark.parametrize("sections", [None, {}])
    def test_no_sections_keep_every_template_text(self, tmp_path: Path, sections: dict[str, str] | None) -> None:
        result = _sections(tmp_path, sections=sections)
        by_heading = dict(result)

        assert [heading for heading, _ in result] == HEADINGS
        assert by_heading["# P"] == ""
        assert by_heading["## Description"] == DESCRIPTION
        assert by_heading["## Plan"] == PLAN
        assert by_heading["## Solution"] == SOLUTION
        assert LOG_MARK in by_heading["## Log"]


class TestUnknownSection:
    def test_unknown_section_fails(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match=_unknown("Notes")):
            _sections(tmp_path, sections={"Notes": "x"})

    @pytest.mark.parametrize("name", ["plan", "## Plan", "Pla", "Plans"])
    def test_near_miss_section_name_fails_like_unknown(self, tmp_path: Path, name: str) -> None:
        with pytest.raises(ValueError, match=_unknown(name)):
            _sections(tmp_path, sections={name: "x"})

    def test_unknown_name_fails_even_beside_a_known_one(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match=_unknown("Notes")):
            _sections(tmp_path, sections={"Plan": "ok", "Notes": "x"})


class TestSectionTextOnExecute:
    def test_execute_saves_section_text(self, tmp_path: Path) -> None:
        writer = MagicMock()

        CreateZettelUseCase(tmp_path, writer).execute(
            ProjectTemplate(), dict(ANSWERS), body="More.", sections={"Plan": "Step one.", "Solution": "Fixed."}
        )

        assert writer.save.call_count == 1
        by_heading = dict(writer.save.call_args.args[0].get_data().sections)
        assert by_heading["## Plan"] == "Step one."
        assert by_heading["## Solution"] == "Fixed.\n\nMore."
        assert by_heading["## Description"] == DESCRIPTION

    def test_execute_unknown_section_fails_before_any_file(self, tmp_path: Path) -> None:
        writer = MagicMock()

        with pytest.raises(ValueError, match=_unknown("Notes")):
            CreateZettelUseCase(tmp_path, writer).execute(ProjectTemplate(), dict(ANSWERS), sections={"Notes": "x"})

        assert list(tmp_path.iterdir()) == []
        assert writer.save.call_count == 0
