from __future__ import annotations

from pathlib import Path
from unittest.mock import ANY, MagicMock, call

import pytest
import requests
from bim.commands.sync_note.sync_note import CommandSyncNote, _extract_issue_key
from bim.dependencies import get_formatter
from bim.params.sync_note import SyncNoteParams
from buvis.pybase.adapters.jira import JiraNotFoundError
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel.domain.entities import ProjectZettel
from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
    MarkdownZettelRepository,
)
from buvis.pybase.zettel.naive_timezone import get_naive_timezone, set_naive_timezone
from jira.exceptions import JIRAError
from pydantic import BaseModel, ValidationError

from tests.tools.bim.date_range_cases import DATE_RANGE_THREE_ZONES, with_date
from tests.tools.bim.unreadable_note_helpers import fail_on_b

_SYNC_MODULE = "bim.commands.sync_note.sync_note"
_OUT_OF_RANGE = "9999-12-31T23:59:59+00:00"
_NEAR_MISS = "9999-12-31T22:59:59+00:00"
_PRAGUE_ERROR = "date 9999-12-31T23:59:59+00:00 is outside the calendar range of time zone Europe/Prague"


@pytest.fixture
def zettel_file(tmp_path: Path, minimal_zettel: str) -> Path:
    p = tmp_path / "202401151030 Test project.md"
    p.write_text(minimal_zettel, encoding="utf-8")
    return p


class TestExtractIssueKey:
    def test_extracts_key_from_markdown_link(self) -> None:
        assert _extract_issue_key("[PROJ-123](https://jira.example.com/browse/PROJ-123)") == "PROJ-123"

    def test_returns_none_for_plain_text(self) -> None:
        assert _extract_issue_key("do-not-track") is None

    def test_returns_none_for_empty_brackets(self) -> None:
        assert _extract_issue_key("[]()") is None

    def test_returns_none_for_empty_string(self) -> None:
        assert _extract_issue_key("") is None


class TestCommandSyncNote:
    def test_unsupported_target_returns_failure(self, zettel_file: Path) -> None:
        params = SyncNoteParams(paths=[zettel_file], target_system="unsupported")
        cmd = CommandSyncNote(
            params=params,
            jira_adapter_config={},
            repo=MagicMock(),
            formatter=MagicMock(),
        )
        result = cmd.execute()

        assert isinstance(result, CommandResult)
        assert result.success is False
        assert "not supported" in result.error

    def test_missing_path_returns_warning(self, tmp_path: Path, mocker) -> None:
        missing = tmp_path / "nonexistent.md"
        params = SyncNoteParams(paths=[missing], target_system="jira")
        mocker.patch(
            "bim.commands.sync_note.sync_note.ZettelJiraAdapter",
            return_value=MagicMock(),
        )
        cmd = CommandSyncNote(
            params=params,
            jira_adapter_config={},
            repo=MagicMock(),
            formatter=MagicMock(),
        )
        result = cmd.execute()

        assert isinstance(result, CommandResult)
        assert result.success is True
        assert len(result.warnings) == 1
        assert "doesn't exist" in result.warnings[0]

    def test_linked_project_updates_description(self, zettel_file: Path, mocker) -> None:
        project = MagicMock(spec=ProjectZettel)
        project.us = "[PROJ-42](https://jira.example.com/browse/PROJ-42)"

        mock_adapter = MagicMock()
        mock_adapter.update_description_from_project.return_value = True
        mocker.patch(
            "bim.commands.sync_note.sync_note.ZettelJiraAdapter",
            return_value=mock_adapter,
        )
        mock_reader = MagicMock()
        mock_reader.execute.return_value = project
        mocker.patch(
            "bim.commands.sync_note.sync_note.ReadZettelUseCase",
            return_value=mock_reader,
        )

        params = SyncNoteParams(paths=[zettel_file], target_system="jira")
        cmd = CommandSyncNote(
            params=params,
            jira_adapter_config={},
            repo=MagicMock(),
            formatter=MagicMock(),
        )
        result = cmd.execute()

        assert result.success is True
        assert "Description updated for PROJ-42" in result.output
        assert result.metadata["synced_count"] == 1
        mock_adapter.update_description_from_project.assert_called_once_with("PROJ-42", project)

    def test_linked_project_already_in_sync(self, zettel_file: Path, mocker) -> None:
        project = MagicMock(spec=ProjectZettel)
        project.us = "[PROJ-42](https://jira.example.com/browse/PROJ-42)"

        mock_adapter = MagicMock()
        mock_adapter.update_description_from_project.return_value = False
        mocker.patch(
            "bim.commands.sync_note.sync_note.ZettelJiraAdapter",
            return_value=mock_adapter,
        )
        mock_reader = MagicMock()
        mock_reader.execute.return_value = project
        mocker.patch(
            "bim.commands.sync_note.sync_note.ReadZettelUseCase",
            return_value=mock_reader,
        )

        params = SyncNoteParams(paths=[zettel_file], target_system="jira")
        cmd = CommandSyncNote(
            params=params,
            jira_adapter_config={},
            repo=MagicMock(),
            formatter=MagicMock(),
        )
        result = cmd.execute()

        assert result.success is True
        assert "Already in sync with PROJ-42" in result.output
        assert result.metadata["synced_count"] == 0

    def test_non_project_zettel_warns(self, zettel_file: Path, mocker) -> None:
        """A zettel that is not a ProjectZettel produces a warning."""
        note = MagicMock()  # not spec=ProjectZettel
        note.__class__ = type("NoteZettel", (), {})

        mock_reader = MagicMock()
        mock_reader.execute.return_value = note
        mocker.patch(
            "bim.commands.sync_note.sync_note.ReadZettelUseCase",
            return_value=mock_reader,
        )
        mocker.patch(
            "bim.commands.sync_note.sync_note.ZettelJiraAdapter",
            return_value=MagicMock(),
        )

        params = SyncNoteParams(paths=[zettel_file], target_system="jira")
        cmd = CommandSyncNote(
            params=params,
            jira_adapter_config={},
            repo=MagicMock(),
            formatter=MagicMock(),
        )
        result = cmd.execute()

        assert result.success is True
        assert any("not a project" in w for w in result.warnings)

    def test_ignore_flag_default(self, zettel_file: Path, mocker) -> None:
        """Project with us == default ignore label is skipped."""
        project = MagicMock(spec=ProjectZettel)
        project.us = "do-not-track"

        mock_reader = MagicMock()
        mock_reader.execute.return_value = project
        mocker.patch(
            "bim.commands.sync_note.sync_note.ReadZettelUseCase",
            return_value=mock_reader,
        )
        mocker.patch(
            "bim.commands.sync_note.sync_note.ZettelJiraAdapter",
            return_value=MagicMock(),
        )

        params = SyncNoteParams(paths=[zettel_file], target_system="jira")
        cmd = CommandSyncNote(
            params=params,
            jira_adapter_config={},
            repo=MagicMock(),
            formatter=MagicMock(),
        )
        result = cmd.execute()

        assert result.success is True
        assert any("ignore Jira" in w for w in result.warnings)

    def test_ignore_flag_custom(self, zettel_file: Path, mocker) -> None:
        """Custom ignore label from config is respected."""
        project = MagicMock(spec=ProjectZettel)
        project.us = "skip-jira"

        mock_reader = MagicMock()
        mock_reader.execute.return_value = project
        mocker.patch(
            "bim.commands.sync_note.sync_note.ReadZettelUseCase",
            return_value=mock_reader,
        )
        mocker.patch(
            "bim.commands.sync_note.sync_note.ZettelJiraAdapter",
            return_value=MagicMock(),
        )

        params = SyncNoteParams(paths=[zettel_file], target_system="jira")
        cmd = CommandSyncNote(
            params=params,
            jira_adapter_config={"ignore": "skip-jira"},
            repo=MagicMock(),
            formatter=MagicMock(),
        )
        result = cmd.execute()

        assert result.success is True
        assert any("ignore Jira" in w for w in result.warnings)

    def test_unparseable_issue_key_warns(self, zettel_file: Path, mocker) -> None:
        """us field that has content but can't be parsed as [KEY](url) warns."""
        project = MagicMock(spec=ProjectZettel)
        project.us = "not-a-link"

        mock_reader = MagicMock()
        mock_reader.execute.return_value = project
        mocker.patch(
            "bim.commands.sync_note.sync_note.ReadZettelUseCase",
            return_value=mock_reader,
        )
        mocker.patch(
            "bim.commands.sync_note.sync_note.ZettelJiraAdapter",
            return_value=MagicMock(),
        )

        params = SyncNoteParams(paths=[zettel_file], target_system="jira")
        cmd = CommandSyncNote(
            params=params,
            jira_adapter_config={},
            repo=MagicMock(),
            formatter=MagicMock(),
        )
        result = cmd.execute()

        assert result.success is True
        assert any("Can't parse issue key" in w for w in result.warnings)

    def test_create_new_jira_issue(self, zettel_file: Path, mocker) -> None:
        """Project without us field creates a new Jira issue."""
        project = MagicMock(spec=ProjectZettel)
        project.us = None

        mock_reader = MagicMock()
        mock_reader.execute.return_value = project
        mocker.patch(
            "bim.commands.sync_note.sync_note.ReadZettelUseCase",
            return_value=mock_reader,
        )

        new_issue = MagicMock()
        new_issue.id = "PROJ-99"
        new_issue.link = "https://jira.example.com/browse/PROJ-99"

        mock_adapter = MagicMock()
        mock_adapter.create_from_project.return_value = new_issue
        mocker.patch(
            "bim.commands.sync_note.sync_note.ZettelJiraAdapter",
            return_value=mock_adapter,
        )

        mock_printer = MagicMock()
        mock_printer.execute.return_value = "formatted note"
        mocker.patch(
            "bim.commands.sync_note.sync_note.PrintZettelUseCase",
            return_value=mock_printer,
        )

        params = SyncNoteParams(paths=[zettel_file], target_system="jira")
        cmd = CommandSyncNote(
            params=params,
            jira_adapter_config={},
            repo=MagicMock(),
            formatter=MagicMock(),
        )
        result = cmd.execute()

        assert result.success is True
        assert "PROJ-99" in result.output
        assert result.metadata["synced_count"] == 1
        project.add_log_entry.assert_called_once()
        assert project.us == "[PROJ-99](https://jira.example.com/browse/PROJ-99)"
        assert zettel_file.read_text(encoding="utf-8") == "formatted note"

    def test_create_new_issue_empty_us(self, zettel_file: Path, mocker) -> None:
        """Project with empty string us also creates a new issue (falsy)."""
        project = MagicMock(spec=ProjectZettel)
        project.us = ""

        mock_reader = MagicMock()
        mock_reader.execute.return_value = project
        mocker.patch(
            "bim.commands.sync_note.sync_note.ReadZettelUseCase",
            return_value=mock_reader,
        )

        new_issue = MagicMock()
        new_issue.id = "PROJ-100"
        new_issue.link = "https://jira.example.com/browse/PROJ-100"

        mock_adapter = MagicMock()
        mock_adapter.create_from_project.return_value = new_issue
        mocker.patch(
            "bim.commands.sync_note.sync_note.ZettelJiraAdapter",
            return_value=mock_adapter,
        )

        mock_printer = MagicMock()
        mock_printer.execute.return_value = "formatted"
        mocker.patch(
            "bim.commands.sync_note.sync_note.PrintZettelUseCase",
            return_value=mock_printer,
        )

        params = SyncNoteParams(paths=[zettel_file], target_system="jira")
        cmd = CommandSyncNote(
            params=params,
            jira_adapter_config={},
            repo=MagicMock(),
            formatter=MagicMock(),
        )
        result = cmd.execute()

        assert result.success is True
        assert "PROJ-100" in result.output
        assert result.metadata["synced_count"] == 1

    def test_multiple_paths_mixed(self, tmp_path: Path, mocker) -> None:
        """Multiple paths: one missing, one non-project, one synced."""
        missing = tmp_path / "missing.md"
        existing = tmp_path / "project.md"
        existing.write_text("---\ntitle: P\n---\n", encoding="utf-8")

        non_project = MagicMock()
        non_project.__class__ = type("NoteZettel", (), {})

        mock_reader = MagicMock()
        mock_reader.execute.return_value = non_project
        mocker.patch(
            "bim.commands.sync_note.sync_note.ReadZettelUseCase",
            return_value=mock_reader,
        )
        mocker.patch(
            "bim.commands.sync_note.sync_note.ZettelJiraAdapter",
            return_value=MagicMock(),
        )

        params = SyncNoteParams(paths=[missing, existing], target_system="jira")
        cmd = CommandSyncNote(
            params=params,
            jira_adapter_config={},
            repo=MagicMock(),
            formatter=MagicMock(),
        )
        result = cmd.execute()

        assert result.success is True
        assert len(result.warnings) == 2
        assert result.metadata["synced_count"] == 0

    def test_replace_failure_leaves_original_note_untouched(self, zettel_file: Path, mocker) -> None:
        """os.replace failure during the atomic write propagates and leaves the original note byte-for-byte intact."""
        original_content = zettel_file.read_text(encoding="utf-8")

        project = MagicMock(spec=ProjectZettel)
        project.us = None

        mock_reader = MagicMock()
        mock_reader.execute.return_value = project
        mocker.patch(
            "bim.commands.sync_note.sync_note.ReadZettelUseCase",
            return_value=mock_reader,
        )

        new_issue = MagicMock()
        new_issue.id = "PROJ-101"
        new_issue.link = "https://jira.example.com/browse/PROJ-101"

        mock_adapter = MagicMock()
        mock_adapter.create_from_project.return_value = new_issue
        mocker.patch(
            "bim.commands.sync_note.sync_note.ZettelJiraAdapter",
            return_value=mock_adapter,
        )

        mock_printer = MagicMock()
        mock_printer.execute.return_value = "formatted note"
        mocker.patch(
            "bim.commands.sync_note.sync_note.PrintZettelUseCase",
            return_value=mock_printer,
        )

        mocker.patch(
            "buvis.pybase.filesystem.atomic_write.os.replace",
            side_effect=OSError("disk full"),
        )

        params = SyncNoteParams(paths=[zettel_file], target_system="jira")
        cmd = CommandSyncNote(
            params=params,
            jira_adapter_config={},
            repo=MagicMock(),
            formatter=MagicMock(),
        )

        with pytest.raises(OSError):
            cmd.execute()

        assert zettel_file.read_text(encoding="utf-8") == original_content

    @pytest.mark.parametrize(
        ("config", "error", "named"),
        [
            ({"server": "http://127.0.0.1:9"}, requests.ConnectionError("a\nb"), "http://127.0.0.1:9"),
            ({"server": "https://other.example"}, requests.Timeout("slow"), "https://other.example"),
            ({}, requests.ConnectionError(), "unknown server"),
            ({"server": ""}, requests.ConnectionError(), "unknown server"),
        ],
    )
    def test_unreachable_jira_is_a_failed_result_naming_the_server(
        self, zettel_file: Path, jira: MagicMock, config: dict, error: Exception, named: str
    ) -> None:
        jira.side_effect = error

        result = _sync([zettel_file], config)

        assert result.success is False
        assert result.error == f"Jira sync failed for {named}: connection failed ({type(error).__name__})"
        assert result.warnings == []

    @pytest.mark.parametrize(
        ("config", "fields"),
        [({}, "server, token"), ({"token": "t"}, "server"), ({"server": "https://jira.example.com"}, "token")],
    )
    def test_invalid_jira_config_is_a_failed_result_naming_the_fields(
        self, zettel_file: Path, monkeypatch: pytest.MonkeyPatch, config: dict, fields: str
    ) -> None:
        monkeypatch.delenv("BUVIS_JIRA_SERVER", raising=False)
        monkeypatch.delenv("BUVIS_JIRA_TOKEN", raising=False)

        result = _sync([zettel_file], config)

        assert result.success is False
        assert result.error == f"Jira adapter config is invalid: {fields}"

    def test_invalid_jira_config_joins_nested_field_locations(self, zettel_file: Path, jira: MagicMock) -> None:
        with pytest.raises(ValidationError) as invalid:
            _NestedConfig.model_validate({"outer": [{}]})
        jira.side_effect = invalid.value

        result = _sync([zettel_file])

        assert result.error == "Jira adapter config is invalid: outer.0.inner, last"

    @pytest.mark.parametrize(
        ("server", "status", "text", "suffix"),
        [
            ("https://jira.example.com", 401, "Unauthorized", "HTTP 401: Unauthorized"),
            ("https://other.example", 503, " Service\r\n\t down\n\nnow ", "HTTP 503: Service down now"),
            ("https://jira.example.com", 400, "", "HTTP 400"),
            ("https://jira.example.com", 500, None, "HTTP 500"),
        ],
    )
    def test_jira_http_error_is_a_failed_result_with_status_and_text(
        self, tmp_path: Path, minimal_zettel: str, jira: MagicMock, server: str, status: int, text, suffix: str
    ) -> None:
        missing = tmp_path / "missing.md"
        first = _project_note(tmp_path, minimal_zettel, "a.md", _NEAR_MISS, _LINK_1)
        second = _project_note(tmp_path, minimal_zettel, "b.md", _NEAR_MISS, _LINK_2)
        jira.return_value.update_description_from_project.side_effect = JIRAError(status_code=status, text=text)

        result = _sync([missing, first, second], {"server": server})

        assert result.success is False
        assert result.error == f"Jira sync failed for {server}: {suffix}"
        assert result.warnings == [f"{missing} doesn't exist"]
        assert jira.return_value.method_calls == [call.update_description_from_project("PROJ-1", ANY)]

    def test_missing_linked_issue_is_a_failed_result_naming_the_issue(
        self, tmp_path: Path, minimal_zettel: str, jira: MagicMock
    ) -> None:
        note = _project_note(tmp_path, minimal_zettel, "a.md", _NEAR_MISS, _LINK_1)
        jira.return_value.update_description_from_project.side_effect = JiraNotFoundError("PROJ-1")

        result = _sync([note], {"server": "https://jira.example.com"})

        assert result.success is False
        assert result.error == "Jira sync failed for https://jira.example.com: HTTP 404: Issue not found: PROJ-1"

    def test_jira_error_message_never_contains_the_token(
        self, tmp_path: Path, minimal_zettel: str, jira: MagicMock
    ) -> None:
        note = _project_note(tmp_path, minimal_zettel, "a.md", _NEAR_MISS)
        config = {"server": "https://jira.example.com", "token": "TOKEN-MARKER"}
        request = MagicMock(headers={"Authorization": "Bearer TOKEN-MARKER"})
        http_error = JIRAError(status_code=403, text="Forbidden", request=request)
        assert "TOKEN-MARKER" in str(http_error)
        jira.return_value.create_from_project.side_effect = http_error

        errors = [_sync([note], config).error]
        jira.side_effect = requests.ConnectionError("Bearer TOKEN-MARKER")
        errors.append(_sync([note], config).error)
        with pytest.raises(ValidationError) as invalid:
            _NestedConfig.model_validate({"outer": "TOKEN-MARKER", "last": 1})
        jira.side_effect = invalid.value
        errors.append(_sync([note], config).error)

        assert errors == [
            "Jira sync failed for https://jira.example.com: HTTP 403: Forbidden",
            "Jira sync failed for https://jira.example.com: connection failed (ConnectionError)",
            "Jira adapter config is invalid: outer",
        ]

    @pytest.mark.parametrize(
        ("length", "shown"),
        [(500, "x" * 500), (501, "x" * 500 + "..."), (5000, "x" * 500 + "...")],
    )
    def test_long_server_text_is_cut_in_the_error(
        self, tmp_path: Path, minimal_zettel: str, jira: MagicMock, length: int, shown: str
    ) -> None:
        note = _project_note(tmp_path, minimal_zettel, "a.md", _NEAR_MISS)
        jira.return_value.create_from_project.side_effect = JIRAError(status_code=502, text="x" * length)

        result = _sync([note], {"server": "https://jira.example.com"})

        assert result.error == f"Jira sync failed for https://jira.example.com: HTTP 502: {shown}"

    def test_token_across_the_cut_of_a_long_server_text_does_not_show_in_part(
        self, tmp_path: Path, minimal_zettel: str, jira: MagicMock
    ) -> None:
        note = _project_note(tmp_path, minimal_zettel, "a.md", _NEAR_MISS)
        text = "x" * 495 + "TOKEN-MARKER" + "y" * 100
        jira.return_value.create_from_project.side_effect = JIRAError(status_code=401, text=text)

        result = _sync([note], {"server": "https://jira.example.com", "token": "TOKEN-MARKER"})

        assert result.error == f"Jira sync failed for https://jira.example.com: HTTP 401: {'x' * 495}***yy..."

    @pytest.mark.parametrize("source", ["config", "BUVIS_JIRA_TOKEN", "buvis_jira_token"])
    def test_token_echoed_by_the_server_is_masked(
        self, tmp_path: Path, minimal_zettel: str, jira: MagicMock, monkeypatch: pytest.MonkeyPatch, source: str
    ) -> None:
        note = _project_note(tmp_path, minimal_zettel, "a.md", _NEAR_MISS)
        config = {"server": "https://jira.example.com"}
        monkeypatch.delenv("BUVIS_JIRA_TOKEN", raising=False)
        if source == "config":
            config["token"] = "TOKEN-MARKER"
        else:
            monkeypatch.setenv(source, "TOKEN-MARKER")
        text = "Bad header: Bearer TOKEN-MARKER (TOKEN-MARKER)"
        jira.return_value.create_from_project.side_effect = JIRAError(status_code=401, text=text)

        result = _sync([note], config)

        assert result.error == "Jira sync failed for https://jira.example.com: HTTP 401: Bad header: Bearer *** (***)"


_ISSUE = {"issue_type": "Bug", "feature": "F", "labels": "a,b", "priority": "High"}
_DEFAULTS = {"project": "PROJ", "region": "EU", "user": "alice", "team": "alpha", "bugs": _ISSUE}


class TestSyncNoteIncompleteDefaults:
    """The real ZettelJiraAdapter, with only its network client replaced."""

    @pytest.mark.parametrize("us", [None, "[PROJ-1](https://jira.example/browse/PROJ-1)"], ids=["create", "update"])
    @pytest.mark.parametrize(
        ("defaults", "fields"),
        [
            (None, "defaults"),
            ("text", "defaults"),
            ({}, "defaults.project, defaults.region, defaults.user, defaults.team, defaults.bugs"),
            ({**_DEFAULTS, "team": ""}, "defaults.team"),
            ({**_DEFAULTS, "bugs": None}, "defaults.bugs"),
            ({**_DEFAULTS, "bugs": {**_ISSUE, "labels": ["a", "b"]}}, "defaults.bugs.labels"),
            (
                {**_DEFAULTS, "bugs": {"labels": "a"}},
                "defaults.bugs.issue_type, defaults.bugs.feature, defaults.bugs.priority",
            ),
        ],
    )
    def test_incomplete_defaults_are_a_failed_result_naming_the_fields(
        self, tmp_path: Path, minimal_zettel: str, mocker, defaults, fields: str, us: str | None
    ) -> None:
        client = mocker.patch("buvis.pybase.adapters.jira.jira.JIRA").return_value
        note = _project_note(tmp_path, minimal_zettel, "a.md", _NEAR_MISS, us)
        before = note.read_bytes()
        config = {"server": "https://jira.example.com", "token": "t", "defaults": defaults}

        result = _sync([note], config)

        assert result.success is False
        assert result.error == f"Jira adapter config is invalid: {fields}"
        assert client.method_calls == []
        assert note.read_bytes() == before

    def test_a_section_that_the_note_does_not_use_may_be_missing(
        self, tmp_path: Path, minimal_zettel: str, mocker
    ) -> None:
        client = mocker.patch("buvis.pybase.adapters.jira.jira.JIRA").return_value
        issue = client.issue.return_value
        issue.key, issue.permalink.return_value = "PROJ-8", "https://jira.example/browse/PROJ-8"
        note = _project_note(tmp_path, minimal_zettel, "a.md", _NEAR_MISS)
        config = {"server": "https://jira.example.com", "token": "t", "defaults": _DEFAULTS}

        result = _sync([note], config)

        assert result.success is True
        assert client.create_issue.call_args.kwargs["fields"]["issuetype"] == {"name": "Bug"}


class _NestedItem(BaseModel):
    inner: str


class _NestedConfig(BaseModel):
    outer: list[_NestedItem]
    last: int


_LINK_1 = "[PROJ-1](https://jira.example/browse/PROJ-1)"
_LINK_2 = "[PROJ-2](https://jira.example/browse/PROJ-2)"


def _project_note(tmp_path: Path, minimal_zettel: str, name: str, date: str, us: str | None = None) -> Path:
    text = minimal_zettel.replace("type: note\n", "type: project\n", 1)
    if us is not None:
        # ProjectZettel.us reads the reference back matter, not a front-matter key.
        text += f"\n---\n- us:: {us}\n"
    path = tmp_path / name
    path.write_text(with_date(text, date), encoding="utf-8")
    return path


def _sync(paths: list[Path], config: dict | None = None) -> CommandResult:
    cmd = CommandSyncNote(
        params=SyncNoteParams(paths=paths, target_system="jira"),
        jira_adapter_config={} if config is None else config,
        repo=MarkdownZettelRepository(),
        formatter=get_formatter(),
    )
    return cmd.execute()


def _assert_no_jira_call(jira: MagicMock) -> None:
    # Any adapter method (add_comment, update, ...) counts; the constructor call does not.
    assert jira.return_value.method_calls == []


@pytest.fixture
def jira(mocker) -> MagicMock:
    """The mocked ZettelJiraAdapter class; its return_value is the adapter instance."""
    adapter = MagicMock()
    adapter.update_description_from_project.return_value = True
    issue = MagicMock()
    issue.id = "PROJ-7"
    issue.link = "https://jira.example/browse/PROJ-7"
    adapter.create_from_project.return_value = issue
    return mocker.patch(f"{_SYNC_MODULE}.ZettelJiraAdapter", return_value=adapter)


class TestSyncNoteDateRangePreflight:
    @pytest.mark.parametrize("us", [None, _LINK_1], ids=["create", "update"])
    def test_date_range_out_of_range_project_warns_and_skips_jira(
        self, tmp_path: Path, minimal_zettel: str, jira: MagicMock, us: str | None
    ) -> None:
        note = _project_note(tmp_path, minimal_zettel, "202401151030 Far future.md", _OUT_OF_RANGE, us)
        before = note.read_bytes()

        result = _sync([note])

        assert result.success is True
        assert result.warnings == [f"202401151030 Far future.md: {_PRAGUE_ERROR}"]
        assert result.output == ""
        assert result.metadata == {"synced_count": 0}
        _assert_no_jira_call(jira)
        assert note.read_bytes() == before
        assert sorted(p.name for p in tmp_path.iterdir()) == [note.name]

    def test_date_range_near_miss_new_project_creates_jira_issue(
        self, tmp_path: Path, minimal_zettel: str, jira: MagicMock
    ) -> None:
        note = _project_note(tmp_path, minimal_zettel, "202401151030 Near.md", _NEAR_MISS)

        result = _sync([note])

        assert result.success is True
        assert result.warnings == []
        assert result.metadata == {"synced_count": 1}
        assert "PROJ-7" in result.output
        jira.return_value.create_from_project.assert_called_once()
        project = jira.return_value.create_from_project.call_args.args[0]
        assert isinstance(project, ProjectZettel)
        assert project.title == "Original Title"
        assert jira.return_value.method_calls == [call.create_from_project(project)]
        assert "[PROJ-7](https://jira.example/browse/PROJ-7)" in note.read_text(encoding="utf-8")
        assert sorted(p.name for p in tmp_path.iterdir()) == [note.name]

    def test_date_range_near_miss_linked_project_updates_jira(
        self, tmp_path: Path, minimal_zettel: str, jira: MagicMock
    ) -> None:
        note = _project_note(tmp_path, minimal_zettel, "202401151030 Near.md", _NEAR_MISS, _LINK_1)
        before = note.read_bytes()

        result = _sync([note])

        assert result.success is True
        assert result.warnings == []
        assert result.metadata == {"synced_count": 1}
        assert "PROJ-1" in result.output
        jira.return_value.update_description_from_project.assert_called_once()
        key, project = jira.return_value.update_description_from_project.call_args.args
        assert key == "PROJ-1"
        assert isinstance(project, ProjectZettel)
        assert jira.return_value.method_calls == [call.update_description_from_project("PROJ-1", project)]
        assert note.read_bytes() == before
        assert sorted(p.name for p in tmp_path.iterdir()) == [note.name]

    def test_date_range_multi_path_skips_only_the_failing_project(
        self, tmp_path: Path, minimal_zettel: str, jira: MagicMock
    ) -> None:
        bad = _project_note(tmp_path, minimal_zettel, "202401151030 Bad.md", _OUT_OF_RANGE, _LINK_1)
        good = _project_note(tmp_path, minimal_zettel, "202401151031 Good.md", _NEAR_MISS, _LINK_2)
        # A second out-of-range note AFTER the good one, on the create branch: every path is
        # checked, and a failed check must not loosen the zone for the next one.
        bad_too = _project_note(tmp_path, minimal_zettel, "202401151033 Bad too.md", _OUT_OF_RANGE)
        missing = tmp_path / "202401151032 Missing.md"
        baseline = _sync([good, missing])
        jira.return_value.reset_mock()
        zone = get_naive_timezone().key

        result = _sync([bad, good, bad_too, missing])

        assert result.success is True
        assert len(baseline.warnings) == 1
        assert result.warnings == [
            f"202401151030 Bad.md: {_PRAGUE_ERROR}",
            f"202401151033 Bad too.md: {_PRAGUE_ERROR}",
            baseline.warnings[0],
        ]
        assert result.output == baseline.output
        assert "PROJ-2" in result.output
        assert "PROJ-1" not in result.output
        assert result.metadata == {"synced_count": 1}
        assert jira.return_value.method_calls == [call.update_description_from_project("PROJ-2", ANY)]
        assert get_naive_timezone().key == zone
        assert sorted(p.name for p in tmp_path.iterdir()) == sorted([bad.name, good.name, bad_too.name])

    @pytest.mark.parametrize(
        ("config", "us"),
        [({}, "do-not-track"), ({"ignore": "skip-jira"}, "skip-jira")],
        ids=["default-flag", "custom-flag"],
    )
    def test_date_range_ignore_flag_wins_over_out_of_range_date(
        self, tmp_path: Path, minimal_zettel: str, jira: MagicMock, config: dict, us: str
    ) -> None:
        note = _project_note(tmp_path, minimal_zettel, "202401151030 Ignored.md", _OUT_OF_RANGE, us)

        result = _sync([note], config)

        assert result.success is True
        assert result.warnings == ["Project is set to ignore Jira"]
        assert result.metadata == {"synced_count": 0}
        _assert_no_jira_call(jira)

    @DATE_RANGE_THREE_ZONES
    def test_date_range_follows_the_configured_zone(
        self, tmp_path: Path, minimal_zettel: str, jira: MagicMock, zone, other_zone, value, near, message
    ) -> None:
        bad = _project_note(tmp_path, minimal_zettel, "202401151030 Edge.md", value.isoformat(), _LINK_1)
        good = _project_note(tmp_path, minimal_zettel, "202401151031 Near.md", near.isoformat(), _LINK_2)
        set_naive_timezone(other_zone)
        result = _sync([bad])

        assert result.warnings == []
        assert result.metadata == {"synced_count": 1}
        assert jira.return_value.method_calls == [call.update_description_from_project("PROJ-1", ANY)]

        # The same note, checked again in the zone where it no longer fits, and after a good note:
        # a pass in the earlier run must not carry over.
        jira.return_value.reset_mock()
        set_naive_timezone(zone)
        result = _sync([good, bad])

        assert result.warnings == [f"202401151030 Edge.md: {message}"]
        assert result.metadata == {"synced_count": 1}
        assert jira.return_value.method_calls == [call.update_description_from_project("PROJ-2", ANY)]
        assert get_naive_timezone().key == zone

    @pytest.mark.parametrize("us", [None, _LINK_1], ids=["create", "update"])
    def test_date_range_any_format_value_error_becomes_a_warning(
        self, tmp_path: Path, minimal_zettel: str, jira: MagicMock, mocker, us: str | None
    ) -> None:
        note = _project_note(tmp_path, minimal_zettel, "202401151030 Odd.md", _NEAR_MISS, us)
        before = note.read_bytes()
        printer = mocker.patch(f"{_SYNC_MODULE}.PrintZettelUseCase")
        printer.return_value.execute.side_effect = ValueError("bad value x")

        result = _sync([note])

        assert result.success is True
        assert result.warnings == ["202401151030 Odd.md: bad value x"]
        assert result.metadata == {"synced_count": 0}
        _assert_no_jira_call(jira)
        assert note.read_bytes() == before

    @pytest.mark.parametrize(
        ("us", "raiser"),
        [(None, "create_from_project"), (_LINK_1, "update_description_from_project"), (None, "atomic_write_text")],
        ids=["jira-create", "jira-update", "note-write"],
    )
    def test_date_range_value_error_after_the_preflight_propagates(
        self, tmp_path: Path, minimal_zettel: str, jira: MagicMock, mocker, us: str | None, raiser: str
    ) -> None:
        note = _project_note(tmp_path, minimal_zettel, "202401151030 Later.md", _NEAR_MISS, us)
        before = note.read_bytes()
        error = ValueError(raiser)
        if raiser == "atomic_write_text":
            mocker.patch(f"{_SYNC_MODULE}.atomic_write_text", side_effect=error)
        else:
            getattr(jira.return_value, raiser).side_effect = error

        with pytest.raises(ValueError) as raised:
            _sync([note])

        assert raised.value is error
        assert note.read_bytes() == before

    @pytest.mark.parametrize("us", [None, _LINK_1], ids=["create", "update"])
    @pytest.mark.parametrize(
        "error",
        [RuntimeError("x"), TypeError("x"), OSError("x"), KeyboardInterrupt()],
        ids=["runtime", "type", "os", "keyboard-interrupt"],
    )
    def test_date_range_non_value_error_from_format_propagates(
        self, tmp_path: Path, minimal_zettel: str, jira: MagicMock, mocker, us: str | None, error: BaseException
    ) -> None:
        note = _project_note(tmp_path, minimal_zettel, "202401151030 Boom.md", _NEAR_MISS, us)
        before = note.read_bytes()
        printer = mocker.patch(f"{_SYNC_MODULE}.PrintZettelUseCase")
        printer.return_value.execute.side_effect = error

        with pytest.raises(type(error)) as raised:
            _sync([note])

        assert raised.value is error
        _assert_no_jira_call(jira)
        assert note.read_bytes() == before

    @pytest.mark.parametrize("message", ["load failed", "Failed to parse metadata: bad id"])
    def test_date_range_value_error_while_loading_is_skipped_with_a_warning(
        self, tmp_path: Path, minimal_zettel: str, jira: MagicMock, mocker, message: str
    ) -> None:
        good = _project_note(tmp_path, minimal_zettel, "a.md", _NEAR_MISS, _LINK_1)
        note = _project_note(tmp_path, minimal_zettel, "b.md", _NEAR_MISS, _LINK_2)
        before = note.read_bytes()
        mocker.patch.object(MarkdownZettelRepository, "find_by_location", fail_on_b(ValueError(message)))

        alone = _sync([note])

        assert alone.success is True
        assert alone.warnings == [f"b.md: {message}"]
        assert alone.metadata == {"synced_count": 0}
        _assert_no_jira_call(jira)

        mixed = _sync([good, note])

        assert mixed.success is True
        assert mixed.warnings == [f"b.md: {message}"]
        assert jira.return_value.update_description_from_project.call_count == 1
        assert note.read_bytes() == before
