from __future__ import annotations

import os
import re
from pathlib import Path

import bim
import pytest
import yaml
from bim.cli import cli
from bim.commands.doc.shared.llm import DocLLMTarget, resolve_doc_route
from bim.settings import BimSettings
from bim.shared.llm import ClaudeBackendSettings, CommandBackendSettings, HttpBackendSettings
from buvis.pybase.configuration.exceptions import ConfigurationError
from buvis.pybase.configuration.resolver import ConfigResolver
from click.testing import CliRunner
from pydantic import ValidationError

_LLM_CONFIG = {
    "smart": {"kind": "claude", "model": "opus"},
    "local": {"kind": "llamacpp", "endpoint": "http://localhost:8002/"},
    "cli": {"kind": "command", "argv": ["codex", "exec"], "unattended": True},
}


def _assert_target(target: DocLLMTarget, backend: str, model: str | None, key: str) -> None:
    # Field by field: DocLLMTarget.__eq__ belongs to the type under test.
    assert type(target) is DocLLMTarget
    assert (target.backend, target.model, target.key) == (backend, model, key)


@pytest.fixture
def doc_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    return {"business_root": str(tmp_path / "Business"), "vault_root": str(tmp_path / "Vault")}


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


class TestBimLLMMap:
    def test_llm_map_defaults_to_empty(self) -> None:
        assert BimSettings.model_validate({}).llm == {}

    def test_llm_map_loads_one_entry_per_kind(self) -> None:
        settings = BimSettings.model_validate({"llm": _LLM_CONFIG})

        assert settings.llm == {
            "smart": ClaudeBackendSettings(kind="claude", model="opus"),
            "local": HttpBackendSettings(kind="llamacpp", endpoint="http://localhost:8002/"),
            "cli": CommandBackendSettings(kind="command", argv=["codex", "exec"], unattended=True),
        }

    def test_named_doc_backends_load(self, doc_paths: dict[str, str]) -> None:
        doc = {"paths": doc_paths, "classifier": {"backend": "smart", "fallback": "local"}}

        settings = BimSettings.model_validate({"llm": _LLM_CONFIG, "doc": doc})

        assert settings.doc is not None
        route = resolve_doc_route(settings.doc.classifier, settings.llm)
        assert route.primary == DocLLMTarget(backend="smart", model=None, key="smart")
        assert route.fallback == DocLLMTarget(backend="local", model=None, key="local")
        _assert_target(route.primary, "smart", None, "smart")
        _assert_target(route.fallback, "local", None, "local")

    def test_bad_doc_backend_fails_load(self, doc_paths: dict[str, str]) -> None:
        doc = {"paths": doc_paths, "classifier": {"backend": "vllm"}}

        with pytest.raises(ValidationError, match="'vllm' is neither an llm entry"):
            BimSettings.model_validate({"llm": _LLM_CONFIG, "doc": doc})

    def test_bad_doc_backend_fails_load_without_an_llm_map(self, doc_paths: dict[str, str]) -> None:
        doc = {"paths": doc_paths, "classifier": {"backend": "vllm"}}

        with pytest.raises(ValidationError, match="'vllm' is neither an llm entry"):
            BimSettings.model_validate({"doc": doc})

    def test_legacy_doc_backend_with_a_fallback_fails_load(self, doc_paths: dict[str, str]) -> None:
        doc = {"paths": doc_paths, "classifier": {"backend": "ollama", "fallback": "fast"}}
        llm = {"fast": {"kind": "ollama", "endpoint": "http://gpu-box:11434"}}

        with pytest.raises(ValidationError, match="doc.classifier.fallback needs doc.classifier.backend"):
            BimSettings.model_validate({"llm": llm, "doc": doc})

    def test_doc_backend_loads_once_the_llm_map_names_it(self, doc_paths: dict[str, str]) -> None:
        doc = {"paths": doc_paths, "classifier": {"backend": "vllm"}}
        llm = {"vllm": {"kind": "openai", "endpoint": "http://localhost:8000/v1", "model": "qwen3"}}

        settings = BimSettings.model_validate({"llm": llm, "doc": doc})

        assert settings.doc is not None
        assert settings.doc.classifier.backend == "vllm"

    def test_doc_backend_without_a_model_fails_load(self, doc_paths: dict[str, str]) -> None:
        doc = {"paths": doc_paths, "classifier": {"backend": "vllm"}}
        llm = {"vllm": {"kind": "openai", "endpoint": "http://localhost:8000/v1"}}

        with pytest.raises(ValidationError, match="llm entry 'vllm' has no model; set llm.vllm.model"):
            BimSettings.model_validate({"llm": llm, "doc": doc})

    def test_unknown_doc_fallback_fails_load(self, doc_paths: dict[str, str]) -> None:
        doc = {"paths": doc_paths, "classifier": {"backend": "smart", "fallback": "remote"}}

        with pytest.raises(ValidationError, match="doc.classifier.fallback 'remote' is not an llm entry"):
            BimSettings.model_validate({"llm": _LLM_CONFIG, "doc": doc})

    def test_doc_backends_are_not_checked_without_a_doc_section(self) -> None:
        settings = BimSettings.model_validate({"llm": {}})

        assert settings.doc is None

    def test_legacy_doc_section_without_llm_keeps_its_endpoint_and_models(self, doc_paths: dict[str, str]) -> None:
        classifier = {
            "backend": "llamacpp",
            "endpoint": "http://localhost:8002/",
            "primary_model": "gemma-27b",
            "fallback_model": "gemma-4b",
        }

        settings = BimSettings.model_validate({"doc": {"paths": doc_paths, "classifier": classifier}})

        assert settings.llm == {}
        assert settings.doc is not None
        route = resolve_doc_route(settings.doc.classifier, settings.llm)
        assert route.legacy is True
        assert route.primary == DocLLMTarget(backend="llamacpp", model="gemma-27b", key="gemma-27b")
        assert route.fallback == DocLLMTarget(backend="llamacpp", model="gemma-4b", key="gemma-4b")
        _assert_target(route.primary, "llamacpp", "gemma-27b", "gemma-27b")
        _assert_target(route.fallback, "llamacpp", "gemma-4b", "gemma-4b")
        assert dict(route.backends) == {
            "llamacpp": HttpBackendSettings(kind="llamacpp", endpoint="http://localhost:8002/")
        }


def _root_name_message(name: str) -> str:
    return re.escape(
        f"mirror root name {name!r} must start with a letter or digit, "
        "hold only letters, digits, '-' or '_', and not end with '-'"
    )


class TestBimMirrorSettings:
    def test_defaults_have_no_roots_the_git_articles_root_and_the_old_articles_path(self) -> None:
        settings = BimSettings.model_validate({})

        assert settings.mirrors == {}
        assert settings.mirror_articles_root == "git"
        assert settings.path_articles == "~/Documents/reference/40-archives/articles/"

    def test_loads_declared_and_located_roots(self) -> None:
        mirrors = {"git": None, "scans": "~/Scans", "photos": "/srv/photos"}

        settings = BimSettings.model_validate({"mirrors": mirrors, "mirror_articles_root": "scans"})

        assert settings.mirrors == {"git": None, "scans": "~/Scans", "photos": "/srv/photos"}
        assert settings.mirror_articles_root == "scans"

    def test_articles_root_is_not_checked_against_the_mirror_map(self) -> None:
        settings = BimSettings.model_validate({"mirror_articles_root": "elsewhere", "mirrors": {"git": "/srv/git"}})

        assert settings.mirror_articles_root == "elsewhere"

    @pytest.mark.parametrize("name", ["git-", "-git", "gi t", "git.old", ""])
    def test_rejects_a_bad_mirror_root_name(self, name: str) -> None:
        with pytest.raises(ValidationError, match=_root_name_message(name)):
            BimSettings.model_validate({"mirrors": {"git": "/srv/git", name: "/srv/other"}})

    @pytest.mark.parametrize(
        "name", ["", "git-", "-git", "_git", "gi t", "git/a", "git/articles", "git.old", "git\n", "gït"]
    )
    def test_rejects_a_bad_articles_root_name(self, name: str) -> None:
        with pytest.raises(ValidationError, match=_root_name_message(name)):
            BimSettings.model_validate({"mirror_articles_root": name})

    @pytest.mark.parametrize(
        ("value", "message"),
        [
            ("Scans", "mirrors.scans must be an absolute path or start with ~: 'Scans'"),
            ("./Scans", "mirrors.scans must be an absolute path or start with ~: './Scans'"),
            ("", "mirrors.scans must be a path or null"),
        ],
    )
    def test_rejects_a_bad_mirror_path_beside_a_good_one(self, value: str, message: str) -> None:
        with pytest.raises(ValidationError, match=re.escape(message)):
            BimSettings.model_validate({"mirrors": {"git": "/srv/git", "scans": value}})

    def test_old_config_that_sets_path_articles_still_loads(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        home = tmp_path / "home"
        work = tmp_path / "work"
        work.mkdir()
        for name in [name for name in os.environ if name.upper().startswith("BUVIS_")]:
            monkeypatch.delenv(name)
        monkeypatch.setenv("HOME", str(home))
        monkeypatch.chdir(work)
        shared = home / ".config" / "buvis" / "buvis-bim.yaml"
        shared.parent.mkdir(parents=True)
        shared.write_text("path_articles: ~/old/articles/\n", encoding="utf-8")

        settings = ConfigResolver().resolve(BimSettings)

        assert settings.path_articles == "~/old/articles/"
        assert (settings.mirrors, settings.mirror_articles_root) == ({}, "git")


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


def _isolate_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path / "home"
    config_dir = tmp_path / "config"
    home.mkdir()
    config_dir.mkdir()
    for name in [name for name in os.environ if name.upper().startswith("BUVIS_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("BUVIS_CONFIG_DIR", str(config_dir))
    monkeypatch.setenv("BUVIS_DEV_MODE", "1")


class TestBimRejectsEmptyPath:
    @pytest.mark.parametrize("value", ["", "  "])
    @pytest.mark.parametrize(
        "field",
        ["path_zettelkasten", "path_archive", "path_projects", "path_daily", "path_articles"],
    )
    def test_rejects_an_empty_path_variable(
        self, field: str, value: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _isolate_env(tmp_path, monkeypatch)
        variable = f"BUVIS_BIM_{field.upper()}"
        monkeypatch.setenv(variable, value)

        with pytest.raises(ConfigurationError) as excinfo:
            ConfigResolver().resolve(BimSettings)

        message = str(excinfo.value)
        assert field in message
        assert "must not be empty" in message
        assert variable in message

    @pytest.mark.parametrize("value", ["", "  "])
    @pytest.mark.parametrize(
        "field",
        ["path_zettelkasten", "path_archive", "path_projects", "path_daily", "path_articles"],
    )
    def test_rejects_an_empty_path_in_direct_construction(
        self, field: str, value: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _isolate_env(tmp_path, monkeypatch)

        with pytest.raises(ValidationError) as excinfo:
            BimSettings(**{field: value})

        message = str(excinfo.value)
        assert field in message
        assert "must not be empty" in message
        assert f"BUVIS_BIM_{field.upper()}" in message

    def test_accepts_a_path_variable_that_is_not_empty(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        _isolate_env(tmp_path, monkeypatch)
        monkeypatch.setenv("BUVIS_BIM_PATH_ARCHIVE", "/srv/archive")
        monkeypatch.setenv("BUVIS_BIM_PATH_DAILY", " /srv/daily ")

        settings = ConfigResolver().resolve(BimSettings)

        assert settings.path_archive == "/srv/archive"
        assert settings.path_daily == " /srv/daily "
        assert settings.path_zettelkasten == "~/bim/notes/"

    def test_rejects_an_empty_path_in_yaml(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        _isolate_env(tmp_path, monkeypatch)
        config_file = tmp_path / "bim-empty.yaml"
        config_file.write_text('path_daily: ""\n', encoding="utf-8")

        with pytest.raises(ConfigurationError) as excinfo:
            ConfigResolver().resolve(BimSettings, config_path=config_file)

        message = str(excinfo.value)
        assert "path_daily" in message
        assert str(config_file) in message
        assert "must not be empty" in message

    def test_empty_path_variable_stops_bim_before_the_command_runs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _isolate_env(tmp_path, monkeypatch)
        vault = tmp_path / "vault"
        elsewhere = tmp_path / "elsewhere"
        vault.mkdir()
        elsewhere.mkdir()
        note = vault / "20260101120000.md"
        note.write_text("---\nid: 20260101120000\ntitle: Keep me\n---\nbody\n", encoding="utf-8")
        monkeypatch.setenv("BUVIS_BIM_PATH_ZETTELKASTEN", str(vault))
        monkeypatch.setenv("BUVIS_BIM_PATH_ARCHIVE", "")
        monkeypatch.chdir(elsewhere)

        result = CliRunner().invoke(cli, ["archive", str(note)])

        assert result.exit_code == 1
        assert "Configuration validation failed:" in result.output
        assert (
            "  path_archive: Value error, must not be empty; give a directory, or unset BUVIS_BIM_PATH_ARCHIVE"
        ) in result.output
        assert "path_archive" in result.output
        assert "BUVIS_BIM_PATH_ARCHIVE" in result.output
        assert "Traceback" not in result.output
        assert note.exists()
        assert list(elsewhere.iterdir()) == []

    def test_empty_path_in_yaml_stops_bim_before_the_command_runs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _isolate_env(tmp_path, monkeypatch)
        vault = tmp_path / "vault"
        elsewhere = tmp_path / "elsewhere"
        vault.mkdir()
        elsewhere.mkdir()
        note = vault / "20260101120000.md"
        note.write_text("---\nid: 20260101120000\ntitle: Keep me\n---\nbody\n", encoding="utf-8")
        config_file = tmp_path / "buvis-bim.yaml"
        config_file.write_text(f'path_zettelkasten: "{vault}"\npath_daily: ""\n', encoding="utf-8")
        monkeypatch.chdir(elsewhere)

        result = CliRunner().invoke(cli, ["--config", str(config_file), "archive", str(note)])

        assert result.exit_code == 1
        assert "Configuration validation failed:" in result.output
        assert "path_daily" in result.output
        assert str(config_file) in result.output
        assert "must not be empty; give a directory, or unset BUVIS_BIM_PATH_DAILY" in result.output
        assert "Traceback" not in result.output
        assert note.exists()
        assert list(elsewhere.iterdir()) == []
