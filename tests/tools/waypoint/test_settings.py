from __future__ import annotations

import os
import pwd
from pathlib import Path
from typing import ClassVar
from uuid import uuid4

import pytest
from buvis.pybase.configuration import ConfigResolver, ConfigurationError
from buvis.pybase.configuration.config_writer import ConfigWriter
from pydantic import ValidationError
from waypoint.settings import WaypointSettings, default_state_dir

RELATIVE_PATHS = [
    pytest.param("decisions.sqlite", id="bare name"),
    pytest.param("nested/decisions.sqlite", id="nested"),
    pytest.param("../decisions.sqlite", id="parent folder"),
    pytest.param("nested/~/decisions.sqlite", id="tilde not at the start"),
    pytest.param("~no-such-user-waypoint/decisions.sqlite", id="unknown user"),
    pytest.param("", id="empty"),
]


def refusal(field, value):
    return f"{field} must be an absolute path, got {str(Path(value))!r}"


def write_config(folder, text):
    config = folder / "waypoint.yaml"
    config.write_text(text)
    return config


class TestIsolation:
    @pytest.fixture(
        scope="class", autouse=True, params=["buvis_waypoint_decision_store", "Buvis_Waypoint_Decision_Store"]
    )
    @classmethod
    def inherited_store(cls, request, tmp_path_factory):
        # Class scope: the variable is there before the isolation fixture of each test runs.
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv(request.param, str(tmp_path_factory.mktemp("inherited") / "real.sqlite"))
            yield

    def test_ignores_an_inherited_store_in_any_letter_case(self):
        assert WaypointSettings().decision_store is None


class TestDefaults:
    @pytest.mark.parametrize("folder", ["state-a", "state-b"])
    def test_state_dir_is_below_xdg_state_home(self, tmp_path, monkeypatch, folder):
        monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / folder))

        assert default_state_dir() == tmp_path / folder / "waypoint"
        assert WaypointSettings().state_dir == tmp_path / folder / "waypoint"

    @pytest.mark.parametrize("home", ["home-a", "home-b"])
    @pytest.mark.parametrize("state_home", [None, ""], ids=["unset", "empty"])
    def test_state_dir_is_below_home_without_xdg_state_home(self, tmp_path, monkeypatch, home, state_home):
        monkeypatch.setenv("HOME", str(tmp_path / home))
        if state_home is None:
            monkeypatch.delenv("XDG_STATE_HOME")
        else:
            monkeypatch.setenv("XDG_STATE_HOME", state_home)

        expected = tmp_path / home / ".local" / "state" / "waypoint"
        assert default_state_dir() == expected
        assert WaypointSettings().state_dir == expected

    def test_refuses_a_relative_xdg_state_home(self, monkeypatch):
        monkeypatch.setenv("XDG_STATE_HOME", "relative/state")

        with pytest.raises(ValidationError) as caught:
            WaypointSettings()
        with pytest.raises(ConfigurationError) as caught_by_resolver:
            ConfigResolver().resolve(WaypointSettings)

        errors = caught.value.errors()
        assert [error["loc"] for error in errors] == [("state_dir",)]
        assert refusal("state_dir", "relative/state/waypoint") in errors[0]["msg"]
        assert refusal("state_dir", "relative/state/waypoint") in str(caught_by_resolver.value)

    def test_unset_store_stays_none_and_its_path_is_in_the_state_dir(self, tmp_path):
        settings = WaypointSettings()

        assert settings.decision_store is None
        assert settings.decision_store_path == tmp_path / "state" / "waypoint" / "decisions.sqlite"


class TestLoadingHasNoSideEffects:
    def test_creates_no_folder_and_no_store(self, tmp_path):
        before = sorted(tmp_path.rglob("*"))

        default = ConfigResolver().resolve(WaypointSettings)
        given = WaypointSettings(state_dir=tmp_path / "given", decision_store=tmp_path / "stores" / "mine.sqlite")

        assert default.decision_store_path == tmp_path / "state" / "waypoint" / "decisions.sqlite"
        assert given.decision_store_path == tmp_path / "stores" / "mine.sqlite"
        assert sorted(tmp_path.rglob("*")) == before

    def test_keeps_the_content_of_an_existing_store(self, tmp_path):
        store = tmp_path / "state" / "waypoint" / "decisions.sqlite"
        store.parent.mkdir()
        store.write_bytes(b"existing decisions")

        settings = ConfigResolver().resolve(WaypointSettings)

        assert settings.decision_store_path == store
        assert store.read_bytes() == b"existing decisions"


class TestPaths:
    @pytest.mark.parametrize("state_dir", ["/data/one", "/data/two/deep", "/data/My Files/State One"])
    def test_store_path_follows_the_given_state_dir(self, state_dir):
        settings = WaypointSettings(state_dir=state_dir)

        assert settings.state_dir == Path(state_dir)
        assert settings.decision_store is None
        assert settings.decision_store_path == Path(state_dir) / "decisions.sqlite"

    @pytest.mark.parametrize("store", ["/data/one.sqlite", "/other/two.db", "/data/My Files/Store One.sqlite"])
    def test_given_store_wins_over_the_state_dir(self, store):
        settings = WaypointSettings(state_dir="/data/state", decision_store=store)

        assert settings.state_dir == Path("/data/state")
        assert settings.decision_store == Path(store)
        assert settings.decision_store_path == Path(store)

    @pytest.mark.parametrize("kind", [str, Path])
    @pytest.mark.parametrize("home", ["home-a", "home-b"])
    def test_expands_leading_tilde_in_both_paths(self, tmp_path, monkeypatch, home, kind):
        monkeypatch.setenv("HOME", str(tmp_path / home))

        settings = WaypointSettings(state_dir=kind("~/state"), decision_store=kind("~/stores/mine.sqlite"))

        assert settings.state_dir == tmp_path / home / "state"
        assert settings.decision_store == tmp_path / home / "stores" / "mine.sqlite"
        assert settings.decision_store_path == tmp_path / home / "stores" / "mine.sqlite"

    @pytest.mark.parametrize("kind", [str, Path])
    def test_expands_a_lone_tilde_in_both_paths(self, tmp_path, kind):
        settings = WaypointSettings(state_dir=kind("~"), decision_store=kind("~"))

        assert settings.state_dir == tmp_path / "home"
        assert settings.decision_store == tmp_path / "home"

    @pytest.mark.parametrize("kind", [str, Path])
    def test_expands_the_name_of_an_existing_user_in_both_paths(self, kind):
        user = pwd.getpwuid(os.getuid())

        settings = WaypointSettings(
            state_dir=kind(f"~{user.pw_name}/state"), decision_store=kind(f"~{user.pw_name}/mine.sqlite")
        )

        assert settings.state_dir == Path(user.pw_dir) / "state"
        assert settings.decision_store == Path(user.pw_dir) / "mine.sqlite"

    def test_keeps_tilde_inside_an_absolute_path(self):
        settings = WaypointSettings(state_dir="/data/~/state", decision_store="/data/~backup/mine.sqlite")

        assert settings.state_dir == Path("/data/~/state")
        assert settings.decision_store == Path("/data/~backup/mine.sqlite")

    @pytest.mark.parametrize("kind", [str, Path])
    @pytest.mark.parametrize("value", RELATIVE_PATHS)
    def test_refuses_relative_store_path(self, value, kind):
        with pytest.raises(ValidationError) as caught:
            WaypointSettings(state_dir="/data/state", decision_store=kind(value))

        errors = caught.value.errors()
        assert [error["loc"] for error in errors] == [("decision_store",)]
        assert refusal("decision_store", value) in errors[0]["msg"]

    @pytest.mark.parametrize("kind", [str, Path])
    @pytest.mark.parametrize("value", RELATIVE_PATHS)
    def test_refuses_relative_state_dir(self, value, kind):
        with pytest.raises(ValidationError) as caught:
            WaypointSettings(state_dir=kind(value), decision_store="/data/mine.sqlite")

        errors = caught.value.errors()
        assert [error["loc"] for error in errors] == [("state_dir",)]
        assert refusal("state_dir", value) in errors[0]["msg"]

    @pytest.mark.parametrize("kind", [str, Path])
    def test_refuses_both_paths_when_both_are_relative(self, kind):
        with pytest.raises(ValidationError) as caught:
            WaypointSettings(state_dir=kind("some/state"), decision_store=kind("other/mine.sqlite"))

        errors = caught.value.errors()
        assert [error["loc"] for error in errors] == [("state_dir",), ("decision_store",)]
        assert refusal("state_dir", "some/state") in errors[0]["msg"]
        assert refusal("decision_store", "other/mine.sqlite") in errors[1]["msg"]


class TestModel:
    @pytest.mark.parametrize("field", ["state_dir", "decision_store"])
    def test_refuses_a_change_after_creation(self, field):
        settings = WaypointSettings(state_dir="/data/state", decision_store="/data/mine.sqlite")
        before = getattr(settings, field)

        with pytest.raises(ValidationError, match="frozen"):
            setattr(settings, field, Path("/data/changed"))

        assert getattr(settings, field) == before

    @pytest.mark.parametrize("field", ["decision_stores", "state"])
    def test_refuses_an_unknown_field(self, field):
        with pytest.raises(ValidationError) as caught:
            WaypointSettings(**{field: "/data/x"})

        assert [(error["loc"], error["type"]) for error in caught.value.errors()] == [((field,), "extra_forbidden")]

    def test_refuses_an_unknown_field_with_an_arbitrary_name(self):
        field = f"field_{uuid4().hex}"

        with pytest.raises(ValidationError) as caught:
            WaypointSettings(**{field: "/data/x"})

        assert [(error["loc"], error["type"]) for error in caught.value.errors()] == [((field,), "extra_forbidden")]


class TestConfigLayering:
    @pytest.mark.parametrize("state_dir", ["/yaml/one", "/yaml/two", "/yaml/My Files/State One"])
    def test_store_follows_a_state_dir_from_yaml(self, tmp_path, state_dir):
        config = write_config(tmp_path, f"state_dir: {state_dir}\n")

        settings = ConfigResolver().resolve(WaypointSettings, config_path=config)

        assert settings.state_dir == Path(state_dir)
        assert settings.decision_store is None
        assert settings.decision_store_path == Path(state_dir) / "decisions.sqlite"

    @pytest.mark.parametrize("state_dir", ["/env/one", "/env/two"])
    def test_store_follows_a_state_dir_from_the_environment(self, tmp_path, monkeypatch, state_dir):
        config = write_config(tmp_path, "state_dir: /yaml/state\n")
        monkeypatch.setenv("BUVIS_WAYPOINT_STATE_DIR", state_dir)

        settings = ConfigResolver().resolve(WaypointSettings, config_path=config)

        assert settings.state_dir == Path(state_dir)
        assert settings.decision_store is None
        assert settings.decision_store_path == Path(state_dir) / "decisions.sqlite"

    @pytest.mark.parametrize(
        ("variable", "expected_state_dir", "expected_store"),
        [
            ("BUVIS_WAYPOINT_STATE_DIR", "/env/value", "/yaml/mine.sqlite"),
            ("BUVIS_WAYPOINT_DECISION_STORE", "/yaml/state", "/env/value"),
        ],
    )
    def test_environment_beats_yaml_for_its_own_field_only(
        self, tmp_path, monkeypatch, variable, expected_state_dir, expected_store
    ):
        config = write_config(tmp_path, "state_dir: /yaml/state\ndecision_store: /yaml/mine.sqlite\n")
        monkeypatch.setenv(variable, "/env/value")

        settings = ConfigResolver().resolve(WaypointSettings, config_path=config)

        assert settings.state_dir == Path(expected_state_dir)
        assert settings.decision_store_path == Path(expected_store)

    @pytest.mark.parametrize("field", ["state_dir", "decision_store"])
    def test_relative_path_from_yaml_is_a_configuration_error(self, tmp_path, field):
        config = write_config(tmp_path, f"{field}: some/folder\n")

        with pytest.raises(ConfigurationError) as caught:
            ConfigResolver().resolve(WaypointSettings, config_path=config)

        assert refusal(field, "some/folder") in str(caught.value)

    @pytest.mark.parametrize("field", ["state_dir", "decision_store"])
    def test_relative_path_from_the_environment_is_a_configuration_error(self, monkeypatch, field):
        monkeypatch.setenv(f"BUVIS_WAYPOINT_{field.upper()}", "some/folder")

        with pytest.raises(ConfigurationError) as caught:
            ConfigResolver().resolve(WaypointSettings)

        assert refusal(field, "some/folder") in str(caught.value)

    @pytest.mark.parametrize("field", ["state_dir", "decision_store"])
    def test_expands_leading_tilde_from_the_environment(self, tmp_path, monkeypatch, field):
        monkeypatch.setenv(f"BUVIS_WAYPOINT_{field.upper()}", "~/x")

        settings = ConfigResolver().resolve(WaypointSettings)

        assert getattr(settings, field) == tmp_path / "home" / "x"

    def test_ignores_a_config_file_in_the_current_folder(self, tmp_path, monkeypatch):
        class ReadsCurrentFolder(WaypointSettings):
            config_include_cwd: ClassVar[bool] = True

        work = tmp_path / "work"
        work.mkdir()
        (work / "buvis-waypoint.yaml").write_text("state_dir: /from/current/folder\n")
        monkeypatch.chdir(work)

        # The control proves that the file has the right name and content.
        assert ConfigResolver().resolve(ReadsCurrentFolder).state_dir == Path("/from/current/folder")
        assert ConfigResolver().resolve(WaypointSettings).state_dir == tmp_path / "state" / "waypoint"


class TestConfigTemplate:
    @pytest.mark.parametrize("folder", ["state-a", "state-b"])
    def test_written_template_loads_back_to_the_defaults(self, tmp_path, monkeypatch, folder):
        monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / folder))
        config = tmp_path / "template.yaml"

        ConfigWriter.write(WaypointSettings, config, "waypoint")
        monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "later"))
        settings = ConfigResolver().resolve(WaypointSettings, config_path=config)

        assert "decision_store: null" in config.read_text()
        assert settings.state_dir == tmp_path / folder / "waypoint"
        assert settings.decision_store is None
        assert settings.decision_store_path == tmp_path / folder / "waypoint" / "decisions.sqlite"
