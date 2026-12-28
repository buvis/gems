from __future__ import annotations

from typing import Any

from buvis.pybase.adapters.jira.domain import JiraIssueDTO
from buvis.pybase.adapters.jira.jira import JiraAdapter
from buvis.pybase.adapters.jira.settings import JiraSettings
from buvis.pybase.zettel.domain.entities import ProjectZettel
from buvis.pybase.zettel.integrations.jira.assemblers.project_zettel_jira_issue import (
    ProjectZettelJiraIssueDTOAssembler,
    get_issue_section,
)
from pydantic import BaseModel, ConfigDict, Field


class _IssueDefaults(BaseModel):
    model_config = ConfigDict(coerce_numbers_to_str=True)

    issue_type: str
    feature: str | None
    labels: str
    priority: str


class _CommonDefaults(BaseModel):
    model_config = ConfigDict(coerce_numbers_to_str=True)

    project: str = Field(min_length=1)
    region: str = Field(min_length=1)
    user: str = Field(min_length=1)
    team: str = Field(min_length=1)


class _BugDefaults(_CommonDefaults):
    bugs: _IssueDefaults


class _EnhancementDefaults(_CommonDefaults):
    enhancements: _IssueDefaults


class _BugConfig(BaseModel):
    defaults: _BugDefaults


class _EnhancementConfig(BaseModel):
    defaults: _EnhancementDefaults


class ZettelJiraAdapter(JiraAdapter):
    """JiraAdapter that can create issues from ProjectZettel."""

    def __init__(self, config: dict[str, Any]) -> None:
        settings = JiraSettings(**{k: v for k, v in config.items() if k in JiraSettings.model_fields})
        super().__init__(settings)
        self._config = config

    def _to_dto(self, project: ProjectZettel) -> JiraIssueDTO:
        """Build the issue.

        Raises:
            ValidationError: The config lacks a default that this project needs.
        """
        config_model = _EnhancementConfig if get_issue_section(project) == "enhancements" else _BugConfig
        config_model.model_validate(self._config)
        return ProjectZettelJiraIssueDTOAssembler(defaults=self._config["defaults"]).to_dto(project)

    def create_from_project(self, project: ProjectZettel) -> Any:
        return self.create(self._to_dto(project))

    def update_description_from_project(self, issue_key: str, project: ProjectZettel) -> bool:
        """Push zettel description to Jira. Returns True if updated."""
        dto = self._to_dto(project)
        current = self.get(issue_key)
        if current.description != dto.description:
            self.update(issue_key, {"description": dto.description})
            return True
        return False
