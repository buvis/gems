from __future__ import annotations

import functools
import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from bim.commands.create_note.create_note import CommandCreateNote
from bim.note_write_cli import create_note
from bim.params.create_note import CreateNoteParams
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.domain.templates.project import ProjectTemplate
from buvis.pybase.zettel.infrastructure.persistence.template_loader import run_template_hooks
from click.testing import CliRunner

from tests.tools.bim.create_note_helpers import NoteTemplate, ScratchVault, write_contact

ADA = "[[notes/contact/ada-lovelace|Ada Lovelace]]"
ALAN = "[[notes/contact/alan-turing|Alan Turing]]"
SECTION_NAMES = "Probe, Description, Log, Plan, Solution"


def project_command(
    scratch_vault: ScratchVault, hook_runner: Any = None, title: str = "Probe", **params: Any
) -> CommandCreateNote:
    notes, repo, formatter = scratch_vault
    return CommandCreateNote(
        params=CreateNoteParams(
            zettel_type="project", title=title, extra_answers={"deliverable": "fix"}, daily_log=False, **params
        ),
        path_zettelkasten=notes,
        repo=repo,
        templates={"project": ProjectTemplate()},
        hook_runner=hook_runner,
        formatter=formatter,
    )


def note_command(scratch_vault: ScratchVault, hook_runner: Any = None, **params: Any) -> CommandCreateNote:
    notes, repo, formatter = scratch_vault
    return CommandCreateNote(
        params=CreateNoteParams(zettel_type="note", title="Probe", daily_log=False, **params),
        path_zettelkasten=notes,
        repo=repo,
        templates={"note": NoteTemplate()},
        hook_runner=hook_runner,
        formatter=formatter,
    )


def saved_text(result: CommandResult) -> str:
    assert result.success is True, result.error
    return Path(result.metadata["path"]).read_text()


class TestSectionPlacement:
    def test_section_replaces_template_text(self, scratch_vault: ScratchVault) -> None:
        result = project_command(
            scratch_vault, sections={"Description": "\n\nWhy it exists.\n", "Plan": "- [ ] Step"}
        ).execute()

        content = saved_text(result)
        assert "## Description\n\nWhy it exists.\n\n## Log" in content
        assert "## Plan\n\n- [ ] Step\n\n## Solution" in content
        assert "One paragraph summarizing" not in content
        assert "Plan the steps to complete the project" not in content
        assert "Describe what was done to get project closure acceptance." in content

    def test_section_text_is_cleaned_of_crlf_and_trailing_whitespace(self, scratch_vault: ScratchVault) -> None:
        result = project_command(
            scratch_vault, sections={"Plan": "\r\n\r\nFirst.\r\n\r\nSecond.\r\nThird.  \r\n\r\n"}
        ).execute()

        assert "## Plan\n\nFirst.\n\nSecond.\nThird.\n\n## Solution" in saved_text(result)

    def test_section_text_keeps_inner_blank_lines_and_indentation(self, scratch_vault: ScratchVault) -> None:
        kept = "Para one.\n\n    indented\n- a\n  - b"
        raw = "\r\n\r\n" + kept.replace("\n", "\r\n") + "  \r\n\r\n"

        result = note_command(scratch_vault, sections={"Details": raw}).execute()

        content = saved_text(result)
        assert f"# Details\n\n{kept}\n" in content
        assert "- b  " not in content
        assert "\r" not in content

    def test_unknown_section_fails_and_writes_nothing(self, scratch_vault: ScratchVault) -> None:
        notes = scratch_vault[0]

        result = project_command(scratch_vault, sections={"Notes": "x"}).execute()

        assert result.success is False
        assert result.error == f"template 'project' has no section 'Notes'; choose from {SECTION_NAMES}"
        assert list(notes.rglob("*.md")) == []

    @pytest.mark.parametrize("name", ["## Plan", "plan", "Pla", "Plan "])
    def test_section_name_must_match_heading_exactly(self, scratch_vault: ScratchVault, name: str) -> None:
        result = project_command(scratch_vault, sections={"Description": "Kept out.", name: "x"}).execute()

        assert result.success is False
        assert result.error == f"template 'project' has no section '{name}'; choose from {SECTION_NAMES}"
        assert list(scratch_vault[0].rglob("*.md")) == []

    def test_body_is_appended_after_section_text_of_body_section(self, scratch_vault: ScratchVault) -> None:
        result = project_command(scratch_vault, sections={"Solution": "Fixed it."}, body="Extra detail.").execute()

        content = saved_text(result)
        solution = content.index("## Solution\n\nFixed it.")
        assert content.index("Extra detail.") > solution
        assert "Describe what was done" not in content

    def test_project_section_keeps_indentation_through_save_and_reload(self, scratch_vault: ScratchVault) -> None:
        plan = "- [ ] Step one\n  - [ ] Nested step\n\n```python\ndef f():\n    return 1\n```"
        block = f"## Plan\n\n{plan}\n\n## Solution"

        result = project_command(scratch_vault, sections={"Plan": plan}).execute()

        assert block in saved_text(result)
        repo = scratch_vault[1]
        repo.save(repo.find_by_location(result.metadata["path"]))
        assert block in Path(result.metadata["path"]).read_text()

    def test_dry_run_shows_section_text_without_resources(self, scratch_vault: ScratchVault, tmp_path: Path) -> None:
        projects = tmp_path / "projects"
        projects.mkdir()
        hooks = functools.partial(run_template_hooks, path_projects=projects)

        result = project_command(scratch_vault, hooks, dry_run=True, sections={"Plan": "Step one."}).execute()

        assert result.success is True, result.error
        assert "## Plan\n\nStep one." in result.metadata["content"]
        assert "resources" not in result.metadata
        assert list(projects.iterdir()) == []
        assert list(scratch_vault[0].rglob("*.md")) == []


class TestSectionContactLinks:
    def test_section_text_links_each_contact_once(self, scratch_vault: ScratchVault) -> None:
        notes = scratch_vault[0]
        write_contact(notes, "ada-lovelace", "Ada Lovelace")

        result = project_command(
            scratch_vault, sections={"Description": "Ask Ada Lovelace."}, body="Ada Lovelace agreed."
        ).execute()

        content = saved_text(result)
        assert "Ask [[notes/contact/ada-lovelace|Ada Lovelace]]." in content
        assert "Ada Lovelace agreed." in content
        assert f"{ADA} agreed." not in content
        assert content.count(ADA) == 1
        assert result.metadata["linked_contacts"] == ["[[notes/contact/ada-lovelace|Ada Lovelace]]"]

    def test_first_given_section_gets_the_link_not_the_first_in_the_file(self, scratch_vault: ScratchVault) -> None:
        notes = scratch_vault[0]
        write_contact(notes, "ada-lovelace", "Ada Lovelace")
        write_contact(notes, "alan-turing", "Alan Turing")

        result = project_command(
            scratch_vault,
            sections={"Plan": "Call Ada Lovelace.", "Description": "Ada Lovelace and Alan Turing asked."},
            body="Alan Turing replied.",
        ).execute()

        content = saved_text(result)
        assert f"## Plan\n\nCall {ADA}." in content
        assert f"## Description\n\nAda Lovelace and {ALAN} asked." in content
        assert "Alan Turing replied." in content
        assert (content.count(ADA), content.count(ALAN)) == (1, 1)
        assert sorted(result.metadata["linked_contacts"]) == [ADA, ALAN]

    def test_contact_named_only_in_body_is_linked_in_body(self, scratch_vault: ScratchVault) -> None:
        notes = scratch_vault[0]
        write_contact(notes, "ada-lovelace", "Ada Lovelace")
        write_contact(notes, "alan-turing", "Alan Turing")

        result = project_command(
            scratch_vault, sections={"Description": "Ask Alan Turing."}, body="Ada Lovelace and Alan Turing agreed."
        ).execute()

        content = saved_text(result)
        assert f"## Description\n\nAsk {ALAN}." in content
        assert f"{ADA} and Alan Turing agreed." in content
        assert (content.count(ADA), content.count(ALAN)) == (1, 1)
        assert sorted(result.metadata["linked_contacts"]) == [ADA, ALAN]

    def test_link_contacts_off_leaves_section_text_verbatim(self, scratch_vault: ScratchVault) -> None:
        write_contact(scratch_vault[0], "ada-lovelace", "Ada Lovelace")

        result = project_command(
            scratch_vault, sections={"Description": "Ask Ada Lovelace."}, link_contacts=False
        ).execute()

        content = saved_text(result)
        assert "## Description\n\nAsk Ada Lovelace." in content
        assert ADA not in content
        assert "linked_contacts" not in result.metadata


class TestResourcesKey:
    @pytest.mark.parametrize(
        ("root", "title", "slug"), [("projects", "Probe", "probe"), ("work", "Other Thing", "other-thing")]
    )
    def test_json_reports_resources_folder(
        self, scratch_vault: ScratchVault, tmp_path: Path, root: str, title: str, slug: str
    ) -> None:
        projects = tmp_path / root
        projects.mkdir()
        hooks = functools.partial(run_template_hooks, path_projects=projects)

        result = project_command(scratch_vault, hooks, title, sections={"Plan": "Step one."}).execute()

        assert result.success is True, result.error
        metadata = result.metadata
        folder = projects.absolute() / f"{metadata['id']}-{slug}"
        assert metadata["resources"] == str(folder)
        assert folder.is_dir()

    def test_resources_reported_without_sections(self, scratch_vault: ScratchVault, tmp_path: Path) -> None:
        projects = tmp_path / "projects"
        projects.mkdir()
        hooks = functools.partial(run_template_hooks, path_projects=projects)

        result = project_command(scratch_vault, hooks, "Other Thing").execute()

        assert result.success is True, result.error
        folder = projects.absolute() / f"{result.metadata['id']}-other-thing"
        assert result.metadata["resources"] == str(folder)
        assert folder.is_dir()

    def test_note_without_resources_link_has_no_resources(self, scratch_vault: ScratchVault, tmp_path: Path) -> None:
        projects = tmp_path / "projects"
        projects.mkdir()
        hooks = functools.partial(run_template_hooks, path_projects=projects)

        result = note_command(scratch_vault, hooks, sections={"Details": "Some text."}).execute()

        assert "# Details\n\nSome text." in saved_text(result)
        assert "resources" not in result.metadata
        assert list(projects.iterdir()) == []

    def test_resources_reported_when_projects_root_is_missing(
        self, scratch_vault: ScratchVault, tmp_path: Path
    ) -> None:
        missing = tmp_path / "absent"
        hooks = functools.partial(run_template_hooks, path_projects=missing)

        result = project_command(scratch_vault, hooks, "Other Thing", sections={"Plan": "Step one."}).execute()

        assert result.success is True, result.error
        folder = missing.absolute() / f"{result.metadata['id']}-other-thing"
        assert result.metadata["resources"] == str(folder)
        assert not folder.exists()
        assert any("not created" in warning and str(folder) in warning for warning in result.warnings)

    def test_real_create_without_hook_runner_has_no_resources(self, scratch_vault: ScratchVault) -> None:
        result = project_command(scratch_vault, sections={"Plan": "Step one."}).execute()

        assert "## Plan\n\nStep one." in saved_text(result)
        assert "resources" not in result.metadata


@contextmanager
def patched_create(tmp_path: Path) -> Iterator[tuple[MagicMock, MagicMock]]:
    with (
        patch("bim.note_write_cli.get_settings") as mock_settings,
        patch("bim.commands.create_note.create_note.CommandCreateNote") as mock_cmd,
        patch("bim.dependencies.get_repo"),
        patch("bim.dependencies.get_templates"),
        patch("bim.dependencies.get_hook_runner"),
        patch("bim.dependencies.get_formatter"),
        patch("bim.tui.create_note.CreateNoteApp") as mock_app,
    ):
        mock_settings.return_value = MagicMock(
            path_zettelkasten=str(tmp_path / "zk"),
            path_projects=str(tmp_path / "projects"),
            path_daily=str(tmp_path / "daily"),
            path_articles=str(tmp_path / "articles"),
        )
        mock_cmd.return_value.execute.return_value = CommandResult(success=True, output="Created note.md")
        yield mock_cmd, mock_app


class TestSectionOption:
    def test_section_option_reads_file_into_params(self, runner: CliRunner, tmp_path: Path) -> None:
        why = tmp_path / "why.md"
        why.write_text("Why.")
        steps = tmp_path / "a=b" / "steps=v2.md"
        steps.parent.mkdir()
        steps.write_text("Steps.")

        with patched_create(tmp_path) as (mock_cmd, _):
            result = runner.invoke(
                create_note,
                ["-t", "project", "--title", "P", "--section", f"Description={why}", "--section", f"Plan={steps}"],
                catch_exceptions=False,
            )

        assert result.exit_code == 0, result.output
        assert mock_cmd.call_args.kwargs["params"].sections == {"Description": "Why.", "Plan": "Steps."}

    def test_section_file_path_expands_home(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        home = tmp_path / "home"
        home.mkdir()
        (home / "plan.md").write_text("From home.")
        monkeypatch.setenv("HOME", str(home))

        with patched_create(tmp_path) as (mock_cmd, _):
            result = runner.invoke(
                create_note, ["-t", "project", "--title", "P", "--section", "Plan=~/plan.md"], catch_exceptions=False
            )

        assert result.exit_code == 0, result.output
        assert mock_cmd.call_args.kwargs["params"].sections == {"Plan": "From home."}

    def test_repeated_section_name_keeps_last_file(self, runner: CliRunner, tmp_path: Path) -> None:
        first = tmp_path / "first.md"
        first.write_text("First.")
        last = tmp_path / "last.md"
        last.write_text("Last.")

        with patched_create(tmp_path) as (mock_cmd, _):
            result = runner.invoke(
                create_note,
                ["-t", "project", "--title", "P", "--section", f"Plan={first}", "--section", f"Plan={last}"],
                catch_exceptions=False,
            )

        assert result.exit_code == 0, result.output
        assert mock_cmd.call_args.kwargs["params"].sections == {"Plan": "Last."}

    def test_missing_section_file_fails_with_json_error(self, runner: CliRunner, tmp_path: Path) -> None:
        missing = tmp_path / "nowhere" / "plan.md"

        with patched_create(tmp_path) as (mock_cmd, _):
            result = runner.invoke(
                create_note,
                ["-t", "project", "--title", "P", "--section", f"Plan={missing}", "--json"],
                catch_exceptions=False,
            )

        assert result.exit_code == 1
        assert str(missing) in json.loads(result.output)["error"]
        mock_cmd.assert_not_called()
        assert not (tmp_path / "zk").exists()

    @pytest.mark.parametrize("as_json", [True, False])
    @pytest.mark.parametrize("file", ["~nosuchuserxyz/plan.md", "latin1.md"])
    def test_unreadable_section_file_fails_with_one_error_naming_the_file(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, file: str, as_json: bool
    ) -> None:
        (tmp_path / "latin1.md").write_bytes(b"caf\xe9 au lait")
        monkeypatch.chdir(tmp_path)
        message = f"cannot read --section file {file}: "
        args = ["-t", "project", "--title", "P", "--section", f"Plan={file}"]
        if as_json:
            args.append("--json")

        with patched_create(tmp_path) as (mock_cmd, _):
            result = runner.invoke(create_note, args, catch_exceptions=False)

        assert result.exit_code == 1
        if as_json:
            assert json.loads(result.output)["error"].startswith(message)
        else:
            assert message in " ".join(result.output.split())
        assert "Traceback" not in result.output
        mock_cmd.assert_not_called()

    @pytest.mark.parametrize("as_json", [True, False])
    def test_section_value_without_equals_fails_before_create(
        self, runner: CliRunner, tmp_path: Path, as_json: bool
    ) -> None:
        message = "invalid --section 'Plan': use key=value"
        args = ["-t", "project", "--title", "P", "--section", "Plan"]
        if as_json:
            args.append("--json")

        with patched_create(tmp_path) as (mock_cmd, _):
            result = runner.invoke(create_note, args, catch_exceptions=False)

        assert result.exit_code == 1
        if as_json:
            assert json.loads(result.output)["error"] == message
        else:
            assert message in " ".join(result.output.split())
        assert "Traceback" not in result.output
        mock_cmd.assert_not_called()

    def test_section_without_title_takes_scripted_path(self, runner: CliRunner, tmp_path: Path) -> None:
        plan = tmp_path / "plan.md"
        plan.write_text("Plan.")

        with patched_create(tmp_path) as (mock_cmd, mock_app):
            result = runner.invoke(create_note, ["-t", "project", "--section", f"Plan={plan}"], catch_exceptions=False)

        assert result.exit_code == 0, result.output
        mock_app.assert_not_called()
        params = mock_cmd.call_args.kwargs["params"]
        assert (params.zettel_type, params.sections) == ("project", {"Plan": "Plan."})


class TestInputFileErrors:
    @pytest.mark.parametrize("as_json", [True, False])
    @pytest.mark.parametrize("file", ["~nosuchuserxyz/in.md", "latin1.md"])
    @pytest.mark.parametrize("option", ["--body-file", "--summary-file"])
    def test_unreadable_input_file_fails_with_one_error_naming_the_file(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, option: str, file: str, as_json: bool
    ) -> None:
        (tmp_path / "latin1.md").write_bytes(b"caf\xe9 au lait")
        monkeypatch.chdir(tmp_path)
        message = f"cannot read {option} {file}: "
        args = ["-t", "article", "--title", "A", option, file]
        if as_json:
            args.append("--json")

        with patched_create(tmp_path) as (mock_cmd, _):
            result = runner.invoke(create_note, args, catch_exceptions=False)

        assert result.exit_code == 1
        if as_json:
            assert json.loads(result.output)["error"].startswith(message)
        else:
            assert message in " ".join(result.output.split())
        assert "Traceback" not in result.output
        mock_cmd.assert_not_called()
