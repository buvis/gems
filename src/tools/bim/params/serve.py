from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ServeParams(BaseModel):
    """Parameters for the serve command."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    default_directory: str = Field(..., description="Default zettelkasten directory path")
    archive_directory: str | None = Field(None, description="Archive directory path")
    host: str = Field("127.0.0.1", description="Server host")
    port: int = Field(8000, description="Server port")
    no_browser: bool = Field(False, description="Skip opening browser")
    business_triage_root: str | None = Field(
        None, description="The <business_root>/_triage/ directory (doc triage actions), if [doc] is configured"
    )
    doc_settings: Any = Field(None, description="DocSettings for doc-action handlers, if [doc] is configured")
    path_projects: str | None = Field(None, description="Root for project resources folders")
    path_daily: str | None = Field(None, description="Daily notes folder for the create log entry")
    path_articles: str | None = Field(
        None, description="Legacy article archive, read only by the migrate_articles action"
    )
    jira_config: dict[str, Any] | None = Field(None, description="Configured Jira adapter for sync_note")
    mirrors: dict[str, str | None] | None = Field(None, description="Mirror root paths by name, for article creation")
    mirror_articles_root: str | None = Field(None, description="Mirror root that receives new article originals")
    bim_settings: Any = Field(
        None, description="The tx-action settings the CLI already loaded, passed through to create_app"
    )
