from __future__ import annotations

import os
from pathlib import Path

import bim
import pytest
import yaml
from bim.settings import BimSettings
from buvis.pybase.configuration.resolver import ConfigResolver
from pydantic import ValidationError


def _isolate_settings_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path / "home"
    home.mkdir()
    for name in [name for name in os.environ if name.upper().startswith("BUVIS_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(home)


class TestBimDefaultVaultFolder:
    def test_default_note_directory_is_notes_folder(self) -> None:
        assert BimSettings.model_fields["path_zettelkasten"].default == "~/bim/notes/"

    def test_default_archive_directory_is_local_reference_archive(self) -> None:
        assert BimSettings.model_fields["path_archive"].default == "~/Documents/reference/40-archives/"

    def test_settings_path_projects_default(self) -> None:
        assert BimSettings.model_fields["path_projects"].default == "~/Documents/reference/10-projects/"

    def test_settings_path_daily_and_articles_defaults(self) -> None:
        assert BimSettings.model_fields["path_daily"].default == "~/bim/notes/calendar/daily/"
        assert BimSettings.model_fields["path_articles"].default == "~/Documents/reference/40-archives/articles/"

    def test_ignores_a_config_file_in_the_working_directory(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A cloned repository must not point bim at another host (agoge 2026-11-23, finding 3)."""
        home = tmp_path / "home"
        work = tmp_path / "work"
        home.mkdir()
        work.mkdir()
        for name in [name for name in os.environ if name.upper().startswith("BUVIS_")]:
            monkeypatch.delenv(name)
        monkeypatch.setenv("HOME", str(home))
        monkeypatch.chdir(work)
        (work / "buvis-bim.yaml").write_text("ollama_url: http://127.0.0.1:9/${HOME}\ndebug: true\n", encoding="utf-8")

        settings = ConfigResolver().resolve(BimSettings)

        assert settings.ollama_url == "http://localhost:11434"
        assert settings.debug is False

    def test_contacts_query_reads_notes_folder(self) -> None:
        contacts = Path(bim.__file__).parent / "commands" / "query" / "contacts.yaml"
        source = yaml.safe_load(contacts.read_text(encoding="utf-8"))["source"]
        assert source["directory"] == "~/bim/notes/contact"


class TestBimIdNaiveTimezone:
    def test_id_naive_timezone_defaults_to_prague(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        _isolate_settings_env(tmp_path, monkeypatch)

        assert BimSettings().id_naive_timezone == "Europe/Prague"

    def test_id_naive_timezone_follows_env_override(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        _isolate_settings_env(tmp_path, monkeypatch)

        monkeypatch.setenv("BUVIS_BIM_ID_NAIVE_TIMEZONE", "America/Chicago")
        assert BimSettings().id_naive_timezone == "America/Chicago"
        monkeypatch.setenv("BUVIS_BIM_ID_NAIVE_TIMEZONE", "Australia/Sydney")
        assert BimSettings().id_naive_timezone == "Australia/Sydney"

    def test_explicit_id_naive_timezone_beats_env_override(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _isolate_settings_env(tmp_path, monkeypatch)

        monkeypatch.setenv("BUVIS_BIM_ID_NAIVE_TIMEZONE", "America/Chicago")
        assert BimSettings(id_naive_timezone="Asia/Tokyo").id_naive_timezone == "Asia/Tokyo"

    def test_unknown_zone_name_is_refused(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        _isolate_settings_env(tmp_path, monkeypatch)

        for good in ("Asia/Tokyo", "Europe/London", "UTC", "Pacific/Chatham"):
            assert BimSettings(id_naive_timezone=good).id_naive_timezone == good
        for bad in ("Mars/Base", "", "Europe", "Europe/Pragu"):
            with pytest.raises(ValidationError) as exc_info:
                BimSettings(id_naive_timezone=bad)
            assert f"unknown timezone: {bad}" in str(exc_info.value)


class TestIdNaiveTimezoneDocs:
    def test_docs_describe_id_naive_timezone(self) -> None:
        root = Path(__file__).parents[3]
        rst = (root / "docs" / "source" / "tools" / "bim.rst").read_text(encoding="utf-8")
        for needle in ("id_naive_timezone", "Europe/Prague", "BUVIS_BIM_ID_NAIVE_TIMEZONE", "UTC digits", "midnight"):
            assert needle in rst, needle

        changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
        unreleased = changelog.split("## [Unreleased]", 1)[1].split("\n## [", 1)[0]
        for needle in ("configurable zone", "Europe/Prague", "generated ids", "saved dates", "query output"):
            assert needle in unreleased, needle
