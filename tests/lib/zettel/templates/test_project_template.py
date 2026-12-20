from __future__ import annotations

from datetime import datetime
from unittest.mock import patch

import pytest
from buvis.pybase.zettel.domain.templates.project import ProjectTemplate
from buvis.pybase.zettel.naive_timezone import set_naive_timezone


class TestProjectTemplate:
    def test_name_and_body_section(self) -> None:
        t = ProjectTemplate()
        assert t.name == "project"
        assert t.body_section == "## Solution"

    def test_questions_ask_for_deliverable_and_optional_ticket(self) -> None:
        qs = ProjectTemplate().questions()
        assert [q.key for q in qs] == ["deliverable", "ticket"]
        assert qs[0].choices == ["fix", "enhancement", "support"]
        assert qs[0].required is True
        assert qs[0].default is None
        assert qs[1].required is False

    def test_build_data_reproduces_vault_project_shape(self) -> None:
        data = ProjectTemplate().build_data({"title": "Probe", "deliverable": "fix", "ticket": "SR-1", "tags": "a, b"})

        now = data.metadata["date"]
        assert isinstance(now, datetime)
        assert now.tzinfo is not None
        assert now.microsecond == 0
        assert data.metadata["type"] == "project"
        assert data.metadata["title"] == "Probe"
        assert data.metadata["completed"] is False
        assert data.metadata["deliverable"] == "fix"
        assert data.metadata["tags"] == ["a", "b"]
        assert "dev-type" not in data.metadata
        assert [heading for heading, _ in data.sections] == [
            "# Probe",
            "## Description",
            "## Log",
            "## Plan",
            "## Solution",
        ]
        assert data.sections[1][1] == "One paragraph summarizing the problem statement."
        assert data.sections[2][1] == (
            f"- [ ] {now:%Y-%m-%d %H:%M} - plan the next action to move this project forward"
            f" | #gtd/act/now 📅 {now:%Y-%m-%d}"
        )
        assert data.sections[3][1] == "Plan the steps to complete the project. Use templates for recurring projects."
        assert data.sections[4][1] == "Describe what was done to get project closure acceptance."
        assert data.reference == {"parent": "", "ticket": "SR-1", "us": "", "psd": ""}
        assert list(data.reference) == ["parent", "ticket", "us", "psd"]

    def test_build_data_orders_project_keys_like_the_vault_template(self) -> None:
        data = ProjectTemplate().build_data({"title": "Probe", "deliverable": "fix"})
        keys = [key for key in data.metadata if key in ("completed", "resources", "deliverable")]
        assert keys == ["completed", "resources", "deliverable"]

    def test_blank_ticket_is_left_out_of_backmatter(self) -> None:
        data = ProjectTemplate().build_data({"title": "Probe", "deliverable": "support", "ticket": "  "})
        assert list(data.reference) == ["parent", "us", "psd"]

    def test_hooks_set_parent_then_create_resources_folder(self) -> None:
        assert [hook.name for hook in ProjectTemplate().hooks()] == ["set_parent_reference", "create_project_dir"]

    @pytest.mark.usefixtures("utc_host")
    @pytest.mark.parametrize(
        ("zone", "stamp"),
        [("Europe/Prague", "2026-12-01T00:30:00+01:00"), ("America/Chicago", "2026-11-30T17:30:00-06:00")],
    )
    def test_log_line_dates_follow_the_configured_zone(
        self, frozen_clock: type[datetime], zone: str, stamp: str
    ) -> None:
        set_naive_timezone(zone)
        with patch("buvis.pybase.zettel.domain.templates.project.datetime", frozen_clock):
            data = ProjectTemplate().build_data({"title": "Probe", "deliverable": "fix"})

        assert data.metadata["date"].isoformat() == stamp
        assert data.sections[2][1] == (
            f"- [ ] {stamp[:10]} {stamp[11:16]} - plan the next action to move this project forward"
            f" | #gtd/act/now 📅 {stamp[:10]}"
        )
