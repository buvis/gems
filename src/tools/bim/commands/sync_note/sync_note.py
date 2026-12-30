from __future__ import annotations

import os
from datetime import datetime
from typing import TYPE_CHECKING, Any

import tzlocal
from buvis.pybase.adapters.jira import JiraNotFoundError
from buvis.pybase.filesystem import atomic_write_text
from buvis.pybase.result import CommandResult
from buvis.pybase.zettel import ReadZettelUseCase
from buvis.pybase.zettel.application.use_cases.print_zettel_use_case import PrintZettelUseCase
from buvis.pybase.zettel.domain.entities import ProjectZettel
from jira.exceptions import JIRAError
from pydantic import ValidationError
from requests.exceptions import RequestException

from bim.integrations.jira_adapter import ZettelJiraAdapter
from bim.params.sync_note import SyncNoteParams
from bim.shared.note_files import note_file_problem

if TYPE_CHECKING:
    from pathlib import Path

    from buvis.pybase.zettel.domain.entities import Zettel
    from buvis.pybase.zettel.domain.interfaces.zettel_formatter import ZettelFormatter
    from buvis.pybase.zettel.domain.interfaces.zettel_repository import ZettelRepository

DEFAULT_JIRA_IGNORE_US_LABEL = "do-not-track"
_MAX_SERVER_TEXT = 500  # keeps a Jira error for several fields whole, cuts an HTML error page


def _extract_issue_key(md_link: str) -> str | None:
    """Extract issue key from markdown link like [PROJ-123](url)."""
    if md_link.startswith("["):
        end = md_link.find("]")
        if end > 1:
            return md_link[1:end]
    return None


class CommandSyncNote:
    def __init__(
        self,
        params: SyncNoteParams,
        jira_adapter_config: dict[str, Any],
        repo: ZettelRepository,
        formatter: ZettelFormatter,
    ) -> None:
        self.params = params
        self.jira_adapter_config = jira_adapter_config
        self.repo = repo
        self.formatter = formatter

    def execute(self) -> CommandResult:
        messages: list[str] = []
        warnings: list[str] = []
        synced_count = 0
        server = self.jira_adapter_config.get("server") or "unknown server"

        # Never put str(exc) into these messages: it can carry the Jira token.
        try:
            match self.params.target_system:
                case "jira":
                    target = ZettelJiraAdapter(self.jira_adapter_config)
                case _:
                    return CommandResult(
                        success=False,
                        error=f"Target system '{self.params.target_system}' not supported",
                    )

            for path in self.params.paths:
                msgs, warns, count = self._sync_path(path, target)
                messages.extend(msgs)
                warnings.extend(warns)
                synced_count += count
        except ValidationError as exc:
            fields = ", ".join(".".join(str(part) for part in error["loc"]) for error in exc.errors())
            return CommandResult(success=False, error=f"Jira adapter config is invalid: {fields}", warnings=warnings)
        except RequestException as exc:
            error = f"Jira sync failed for {server}: connection failed ({type(exc).__name__})"
            return CommandResult(success=False, error=error, warnings=warnings)
        except JIRAError as exc:
            text = self._mask_token(" ".join((exc.text or "").split()))  # before the cut, which can split a token
            if len(text) > _MAX_SERVER_TEXT:
                text = f"{text[:_MAX_SERVER_TEXT]}..."
            error = f"Jira sync failed for {server}: HTTP {exc.status_code}" + (f": {text}" if text else "")
            return CommandResult(success=False, error=error, warnings=warnings)
        except JiraNotFoundError as exc:
            error = f"Jira sync failed for {server}: HTTP 404: Issue not found: {exc.issue_key}"
            return CommandResult(success=False, error=error, warnings=warnings)

        return CommandResult(
            success=True,
            output="\n".join(messages),
            warnings=warnings,
            metadata={"synced_count": synced_count},
        )

    def _mask_token(self, text: str) -> str:
        """Hide the Jira token in text from the server, which can echo a request header."""
        token = self.jira_adapter_config.get("token") or next(  # JiraSettings ignores the case of the name
            (value for name, value in os.environ.items() if name.upper() == "BUVIS_JIRA_TOKEN"), None
        )
        return text.replace(str(token), "***") if token else text

    def _sync_path(
        self,
        path: Path,
        target: ZettelJiraAdapter,
    ) -> tuple[list[str], list[str], int]:
        """Return (messages, warnings, synced_count) for the given path."""
        if (problem := note_file_problem(path)) is not None:
            return [], [problem], 0

        try:
            note = ReadZettelUseCase(self.repo).execute(str(path))
        except (OSError, ValueError) as exc:  # unreadable file or front matter, e.g. not UTF-8
            return [], [f"{path.name}: {exc}"], 0
        return self._sync_note(path, note, target)

    def _sync_note(
        self,
        path: Path,
        note: Zettel,
        target: ZettelJiraAdapter,
    ) -> tuple[list[str], list[str], int]:
        """Return (messages, warnings, synced_count) for one loaded note."""
        if isinstance(note, ProjectZettel):
            project: ProjectZettel = note
        else:
            return [], [f"{path} is not a project"], 0

        ignore_flag = self.jira_adapter_config.get("ignore", DEFAULT_JIRA_IGNORE_US_LABEL)
        current_us = getattr(project, "us", None)

        if current_us == ignore_flag:
            return [], ["Project is set to ignore Jira"], 0

        try:
            PrintZettelUseCase(self.formatter).execute(project.get_data())  # pre-flight; result discarded
        except ValueError as exc:  # a date the configured zone cannot show: stop before Jira
            return [], [f"{path.name}: {exc}"], 0

        if current_us:
            warning, message, count = self._update_existing_issue(current_us, project, target)
            messages = [message] if message else []
            warnings = [warning] if warning else []
            return messages, warnings, count

        return [self._create_issue(path, project, target)], [], 1

    def _create_issue(self, path: Path, project: ProjectZettel, target: ZettelJiraAdapter) -> str:
        new_issue = target.create_from_project(project)
        md_style_link = f"[{new_issue.id}]({new_issue.link})"
        project.us = md_style_link
        timestamp = datetime.now(tzlocal.get_localzone()).strftime("%Y-%m-%d %H:%M")
        project.add_log_entry(
            f"- [i] {timestamp} - Jira Issue created: {md_style_link}",
        )
        formatted_content = PrintZettelUseCase(self.formatter).execute(project.get_data())
        atomic_write_text(path, formatted_content)
        return f"Jira Issue {new_issue.id} created from {path}"

    def _update_existing_issue(
        self,
        current_us: str,
        project: ProjectZettel,
        target: ZettelJiraAdapter,
    ) -> tuple[str | None, str | None, int]:
        """Return (warning, message, count) for the caller to append/accumulate."""
        issue_key = _extract_issue_key(current_us)
        if not issue_key:
            return f"Can't parse issue key from: {current_us}", None, 0
        updated = target.update_description_from_project(issue_key, project)
        if updated:
            return None, f"Description updated for {issue_key}", 1
        return None, f"Already in sync with {issue_key}", 0
