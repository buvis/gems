from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from buvis.pybase.zettel.application.use_cases.create_zettel_use_case import CreateZettelUseCase
from buvis.pybase.zettel.domain.templates.note import NoteTemplate
from buvis.pybase.zettel.domain.templates.project import ProjectTemplate

ANSWERS = {"title": "P", "deliverable": "fix"}
HEADINGS = ["# P", "## Description", "## Log", "## Plan", "## Solution"]
DESCRIPTION = "One paragraph summarizing the problem statement."
LOG_MARK = "plan the next action to move this project forward"
PLAN = "Plan the steps to complete the project. Use templates for recurring projects."
SOLUTION = "Describe what was done to get project closure acceptance."
NAMES = "P, Description, Log, Plan, Solution"
HEADING_OF = {name: heading for name, heading in zip(NAMES.split(", "), HEADINGS, strict=True)}


def _unknown(name: str, template: str = "project", names: str = NAMES) -> str:
    return re.escape(f"template '{template}' has no section '{name}'; choose from {names}")


def _sections(tmp_path: Path, **kwargs: object) -> list[tuple[str, str]]:
    _, zettel = CreateZettelUseCase(tmp_path, MagicMock()).prepare(ProjectTemplate(), dict(ANSWERS), **kwargs)
    return zettel.get_data().sections


def _template_text_kept(by_heading: dict[str, str], heading: str) -> bool:
    expected = {"# P": "", "## Description": DESCRIPTION, "## Plan": PLAN, "## Solution": SOLUTION}
    if heading == "## Log":
        return LOG_MARK in by_heading[heading]
    return by_heading[heading] == expected[heading]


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

    @pytest.mark.parametrize("name", ["P", "Description", "Log", "Plan", "Solution"])
    def test_each_section_name_sets_only_its_own_text(self, tmp_path: Path, name: str) -> None:
        sections = _sections(tmp_path, sections={name: "Given."})
        by_heading = dict(sections)

        assert [heading for heading, _ in sections] == HEADINGS
        assert by_heading[HEADING_OF[name]] == "Given."
        for heading in HEADINGS:
            if heading != HEADING_OF[name]:
                assert _template_text_kept(by_heading, heading), heading

    @pytest.mark.parametrize(("text", "body"), [("Fixed.", "More."), ("Patched", "Then shipped")])
    def test_body_appends_after_section_text(self, tmp_path: Path, text: str, body: str) -> None:
        by_heading = dict(_sections(tmp_path, body=body, sections={"Solution": text}))

        assert by_heading["## Solution"] == f"{text}\n\n{body}"
        assert by_heading["## Plan"] == PLAN
        assert by_heading["## Description"] == DESCRIPTION

    def test_body_appends_after_template_text_when_its_section_is_not_given(self, tmp_path: Path) -> None:
        by_heading = dict(_sections(tmp_path, body="More.", sections={"Plan": "x"}))

        assert by_heading["## Plan"] == "x"
        assert by_heading["## Solution"] == f"{SOLUTION}\n\nMore."
        assert by_heading["## Description"] == DESCRIPTION

    def test_every_section_filled_in_one_call(self, tmp_path: Path) -> None:
        given = {"Solution": "Done.", "Log": "Logged.", "Description": "Why.", "P": "Intro", "Plan": "Steps."}
        sections = _sections(tmp_path, sections=given)
        by_heading = dict(sections)

        assert [heading for heading, _ in sections] == HEADINGS
        assert by_heading == {
            "# P": "Intro",
            "## Description": "Why.",
            "## Log": "Logged.",
            "## Plan": "Steps.",
            "## Solution": "Done.",
        }
        assert given == {"Solution": "Done.", "Log": "Logged.", "Description": "Why.", "P": "Intro", "Plan": "Steps."}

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

    @pytest.mark.parametrize("name", ["Notes", "P", "Plan"])
    def test_unknown_section_error_names_the_template_and_its_sections(self, tmp_path: Path, name: str) -> None:
        use_case = CreateZettelUseCase(tmp_path, MagicMock())

        with pytest.raises(ValueError, match=_unknown(name, template="note", names="Alpha")):
            use_case.prepare(NoteTemplate(), {"title": "Alpha"}, sections={name: "x"})

    @pytest.mark.parametrize("given", [{"Plan": "ok", "Notes": "x"}, {"Notes": "x", "Plan": "ok"}])
    def test_unknown_name_fails_even_beside_a_known_one(self, tmp_path: Path, given: dict[str, str]) -> None:
        with pytest.raises(ValueError, match=_unknown("Notes")):
            _sections(tmp_path, sections=given)


class TestSectionTextOnExecute:
    def test_execute_saves_section_text(self, tmp_path: Path) -> None:
        writer = MagicMock()
        given = {"Plan": "Step one.", "Solution": "Fixed."}

        CreateZettelUseCase(tmp_path, writer).execute(ProjectTemplate(), dict(ANSWERS), body="More.", sections=given)

        assert writer.save.call_count == 1
        by_heading = dict(writer.save.call_args.args[0].get_data().sections)
        assert by_heading["## Plan"] == "Step one."
        assert by_heading["## Solution"] == "Fixed.\n\nMore."
        assert by_heading["## Description"] == DESCRIPTION
        assert given == {"Plan": "Step one.", "Solution": "Fixed."}

    def test_execute_saves_section_text_without_a_body(self, tmp_path: Path) -> None:
        writer = MagicMock()

        CreateZettelUseCase(tmp_path, writer).execute(ProjectTemplate(), dict(ANSWERS), sections={"Log": "Started."})

        assert writer.save.call_count == 1
        by_heading = dict(writer.save.call_args.args[0].get_data().sections)
        assert by_heading["## Log"] == "Started."
        assert by_heading["## Solution"] == SOLUTION
        assert by_heading["## Plan"] == PLAN

    def test_execute_unknown_section_fails_before_any_file(self, tmp_path: Path) -> None:
        vault = tmp_path / "vault"
        writer = MagicMock()
        hook_runner = MagicMock()

        with pytest.raises(ValueError, match=_unknown("Notes")):
            CreateZettelUseCase(vault, writer, hook_runner).execute(
                ProjectTemplate(), dict(ANSWERS), sections={"Notes": "x"}
            )

        assert not vault.exists()
        assert writer.save.call_count == 0
        assert hook_runner.call_count == 0

        CreateZettelUseCase(vault, MagicMock(), MagicMock()).execute(
            ProjectTemplate(), dict(ANSWERS), sections={"Plan": "x"}
        )
        assert len(list(vault.iterdir())) == 1
