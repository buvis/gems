from __future__ import annotations

import os
import pwd
import string
from pathlib import Path
from typing import ClassVar
from uuid import uuid4

import pytest
from buvis.pybase.configuration import ConfigResolver, ConfigurationError
from buvis.pybase.configuration.config_writer import ConfigWriter
from pydantic import ValidationError
from waypoint import settings as settings_module
from waypoint.settings import WaypointSettings, default_state_dir

RELATIVE_PATHS = [
    pytest.param("decisions.sqlite", id="bare name"),
    pytest.param("nested/decisions.sqlite", id="nested"),
    pytest.param("../decisions.sqlite", id="parent folder"),
    pytest.param("nested/~/decisions.sqlite", id="tilde not at the start"),
    pytest.param("~no-such-user-waypoint/decisions.sqlite", id="unknown user"),
    pytest.param("", id="empty"),
]

ACCEPTED_HOSTS = [
    pytest.param("waypoint.example", id="domain name"),
    pytest.param("My-Host_2", id="each kind of name character"),
    pytest.param("192.0.2.7", id="IPv4 address"),
    pytest.param("[::1]", id="IPv6 address"),
    pytest.param("[2001:DB8::ab]", id="IPv6 address in mixed case"),
    pytest.param("[::ffff:192.0.2.7]", id="IPv6 address with an IPv4 tail"),
]

REFUSED_HOSTS = [
    pytest.param("", id="empty"),
    pytest.param("*", id="lone wildcard"),
    pytest.param("*.waypoint.example", id="wildcard before a name"),
    pytest.param("waypoint.example:8642", id="name with a port"),
    pytest.param("[::1]:8642", id="IPv6 address with a port"),
    pytest.param("https://waypoint.example", id="scheme"),
    pytest.param("waypoint.example/", id="trailing slash"),
    pytest.param(" waypoint.example", id="leading space"),
    pytest.param("waypoint example", id="inner space"),
    pytest.param("wäypoint.example", id="letter outside ASCII"),
    pytest.param("::1", id="IPv6 address without brackets"),
    pytest.param("[::1", id="no closing bracket"),
    pytest.param("[]", id="empty brackets"),
    pytest.param("[waypoint.example]", id="name in brackets"),
    pytest.param("user@waypoint.example", id="user before a name"),
    pytest.param("a.example,b.example", id="two names in one entry"),
    pytest.param("waypoint.example?x", id="query"),
    pytest.param("waypöint.example", id="other letter outside ASCII"),
    pytest.param("[*:*]", id="wildcards in brackets"),
    pytest.param("[waypoint.example:8642]", id="name with a port in brackets"),
]

# The contract names the permitted characters, so each other character is a refused case.
SOME_NON_ASCII = {"é", "я", "\u0661", "\uff11", "\u2028"}
OUTSIDE_A_NAME = sorted({*string.printable, *SOME_NON_ASCII} - {*string.ascii_letters, *string.digits, *"._-"})
OUTSIDE_BRACKETS = sorted({*string.printable, *SOME_NON_ASCII} - {*string.hexdigits, *":."})

# Each text is valid as a YAML value and as the value of an environment variable.
SERVE_VALUES = [
    pytest.param("serve_host", "localhost", "localhost", id="host name"),
    pytest.param("serve_host", "192.0.2.7", "192.0.2.7", id="host address"),
    pytest.param("serve_host", "::1", "::1", id="IPv6 loopback"),
    pytest.param("serve_host", "127.0.0.2", "127.0.0.2", id="other loopback address"),
    pytest.param("serve_host", "0.0.0.0", "0.0.0.0", id="each interface"),
    pytest.param("serve_port", "1", 1, id="lowest port"),
    pytest.param("serve_port", "80", 80, id="low port"),
    pytest.param("serve_port", "8643", 8643, id="port next to the default"),
    pytest.param("serve_port", "54321", 54321, id="high port"),
    pytest.param("serve_port", "65535", 65535, id="highest port"),
    pytest.param("allowed_hosts", "[]", [], id="no hosts"),
    pytest.param("allowed_hosts", '["one.example"]', ["one.example"], id="one host"),
    pytest.param("allowed_hosts", '["b.example", "[::1]", "a"]', ["b.example", "[::1]", "a"], id="more hosts"),
    pytest.param("sandbox_launcher", "/opt/one/launch", Path("/opt/one/launch"), id="launcher"),
    pytest.param("sandbox_launcher", "/opt/My Tools/run", Path("/opt/My Tools/run"), id="launcher with a space"),
]

HOSTS_REFUSAL = "allowed_hosts takes host names without a port, scheme or wildcard, got "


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
    @pytest.mark.parametrize(
        ("field", "changed"),
        [
            ("state_dir", Path("/data/changed")),
            ("decision_store", Path("/data/changed")),
            ("serve_host", "changed.example"),
            ("serve_port", 9001),
            ("allowed_hosts", ["changed.example"]),
            ("sandbox_launcher", Path("/opt/changed")),
        ],
    )
    def test_refuses_a_change_after_creation(self, field, changed):
        settings = WaypointSettings(state_dir="/data/state", decision_store="/data/mine.sqlite")
        before = getattr(settings, field)

        with pytest.raises(ValidationError, match="frozen"):
            setattr(settings, field, changed)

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


class TestServeDefaults:
    def test_serve_host_defaults_to_loopback(self):
        assert WaypointSettings().serve_host == "127.0.0.1"

    def test_serve_port_defaults_to_8642(self):
        assert WaypointSettings().serve_port == 8642

    def test_allowed_hosts_defaults_to_empty(self):
        assert WaypointSettings().allowed_hosts == []

    @pytest.mark.parametrize("home", ["home-a", "home-b"])
    def test_sandbox_launcher_defaults_to_run_agent_below_home(self, tmp_path, monkeypatch, home):
        monkeypatch.setenv("HOME", str(tmp_path / home))

        expected = tmp_path / home / "bin" / "run-agent"
        assert settings_module.default_sandbox_launcher() == expected
        assert WaypointSettings().sandbox_launcher == expected


class TestServeValidation:
    def test_refuses_an_empty_serve_host(self):
        with pytest.raises(ValidationError) as caught:
            WaypointSettings(serve_host="")

        errors = caught.value.errors()
        assert [error["loc"] for error in errors] == [("serve_host",)]
        assert "serve_host must not be empty" in errors[0]["msg"]

    @pytest.mark.parametrize("host", ["::1", "127.0.0.2", "0.0.0.0", "localhost", "waypoint.example"])
    def test_keeps_the_given_serve_host(self, host):
        assert WaypointSettings(serve_host=host).serve_host == host

    def test_keeps_an_arbitrary_serve_host_from_each_source(self, tmp_path, monkeypatch):
        given, from_yaml, from_environment = (f"host-{uuid4().hex}.example" for _ in range(3))
        config = write_config(tmp_path, f"serve_host: {from_yaml}\n")

        assert WaypointSettings(serve_host=given).serve_host == given
        assert ConfigResolver().resolve(WaypointSettings, config_path=config).serve_host == from_yaml
        monkeypatch.setenv("BUVIS_WAYPOINT_SERVE_HOST", from_environment)
        assert ConfigResolver().resolve(WaypointSettings, config_path=config).serve_host == from_environment

    @pytest.mark.parametrize("port", [2, 80, 8641, 8643, 54321, 65534])
    def test_keeps_a_serve_port_inside_the_bounds(self, port):
        assert WaypointSettings(serve_port=port).serve_port == port

    @pytest.mark.parametrize("port", [1, 65535])
    def test_accepts_a_serve_port_at_each_bound(self, port):
        assert WaypointSettings(serve_port=port).serve_port == port

    @pytest.mark.parametrize(
        ("port", "error_type"),
        [(-1, "greater_than_equal"), (0, "greater_than_equal"), (65536, "less_than_equal")],
    )
    def test_refuses_a_serve_port_outside_the_bounds(self, port, error_type):
        with pytest.raises(ValidationError) as caught:
            WaypointSettings(serve_port=port)

        assert [(error["loc"], error["type"]) for error in caught.value.errors()] == [(("serve_port",), error_type)]

    @pytest.mark.parametrize("host", ACCEPTED_HOSTS)
    def test_accepts_a_host_name_or_a_bracketed_address(self, host):
        assert WaypointSettings(allowed_hosts=[host]).allowed_hosts == [host]

    def test_keeps_each_allowed_host_in_the_given_order(self):
        hosts = ["b.example", "[::1]", "a.example"]

        assert WaypointSettings(allowed_hosts=hosts).allowed_hosts == hosts

    @pytest.mark.parametrize("position", [0, 1, 2])
    @pytest.mark.parametrize("host", REFUSED_HOSTS)
    def test_refuses_any_other_allowed_host_at_each_position(self, host, position):
        hosts = ["first.example", "last.example"]
        hosts.insert(position, host)

        with pytest.raises(ValidationError) as caught:
            WaypointSettings(allowed_hosts=hosts)

        errors = caught.value.errors()
        assert [error["loc"][0] for error in errors] == ["allowed_hosts"]
        assert f"{HOSTS_REFUSAL}'{host}'" in errors[0]["msg"]

    @pytest.mark.parametrize("good_hosts", [3, 9, 50])
    def test_refuses_a_bad_allowed_host_at_the_end_of_a_long_list(self, good_hosts):
        with pytest.raises(ValidationError) as caught:
            WaypointSettings(allowed_hosts=["a.example"] * good_hosts + ["*"])

        errors = caught.value.errors()
        assert [error["loc"][0] for error in errors] == ["allowed_hosts"]
        assert f"{HOSTS_REFUSAL}'*'" in errors[0]["msg"]

    @pytest.mark.parametrize(
        ("before", "character", "after"),
        [
            *[("waypoint", character, "example") for character in OUTSIDE_A_NAME],
            *[("waypoint.example", character, "") for character in OUTSIDE_A_NAME],
            *[("[::", character, "1]") for character in OUTSIDE_BRACKETS],
        ],
    )
    def test_refuses_each_character_outside_the_contract_in_an_allowed_host(self, before, character, after):
        with pytest.raises(ValidationError) as caught:
            WaypointSettings(allowed_hosts=[f"{before}{character}{after}"])

        errors = caught.value.errors()
        assert [error["loc"][0] for error in errors] == ["allowed_hosts"]
        assert HOSTS_REFUSAL in errors[0]["msg"]

    @pytest.mark.parametrize(
        "host", ["waypoint.example\n", "[::1]\n", "waypoint.example\t", "[::1]\t", "waypoint.example\r", "[::1]\r"]
    )
    def test_refuses_an_allowed_host_with_a_trailing_newline_tab_or_return(self, host):
        with pytest.raises(ValidationError) as caught:
            WaypointSettings(allowed_hosts=[host])

        errors = caught.value.errors()
        assert [error["loc"][0] for error in errors] == ["allowed_hosts"]
        assert HOSTS_REFUSAL in errors[0]["msg"]

    @pytest.mark.parametrize("kind", [str, Path])
    @pytest.mark.parametrize("home", ["home-a", "home-b"])
    def test_expands_leading_tilde_in_the_sandbox_launcher(self, tmp_path, monkeypatch, home, kind):
        monkeypatch.setenv("HOME", str(tmp_path / home))

        settings = WaypointSettings(sandbox_launcher=kind("~/tools/launch"))

        assert settings.sandbox_launcher == tmp_path / home / "tools" / "launch"

    @pytest.mark.parametrize("kind", [str, Path])
    def test_expands_a_lone_tilde_in_the_sandbox_launcher(self, tmp_path, kind):
        assert WaypointSettings(sandbox_launcher=kind("~")).sandbox_launcher == tmp_path / "home"

    @pytest.mark.parametrize("kind", [str, Path])
    def test_expands_the_name_of_an_existing_user_in_the_sandbox_launcher(self, kind):
        user = pwd.getpwuid(os.getuid())

        settings = WaypointSettings(sandbox_launcher=kind(f"~{user.pw_name}/tools/launch"))

        assert settings.sandbox_launcher == Path(user.pw_dir) / "tools" / "launch"

    @pytest.mark.parametrize("kind", [str, Path])
    @pytest.mark.parametrize("launcher", ["/opt/~/launch", "/opt/~backup/launch"])
    def test_keeps_tilde_inside_an_absolute_sandbox_launcher(self, launcher, kind):
        assert WaypointSettings(sandbox_launcher=kind(launcher)).sandbox_launcher == Path(launcher)

    @pytest.mark.parametrize("kind", [str, Path])
    @pytest.mark.parametrize("value", RELATIVE_PATHS)
    def test_refuses_relative_sandbox_launcher(self, value, kind):
        with pytest.raises(ValidationError) as caught:
            WaypointSettings(sandbox_launcher=kind(value))

        errors = caught.value.errors()
        assert [error["loc"] for error in errors] == [("sandbox_launcher",)]
        assert refusal("sandbox_launcher", value) in errors[0]["msg"]


class TestServeConfigLayering:
    @pytest.mark.parametrize(("field", "text", "expected"), SERVE_VALUES)
    def test_reads_each_serve_field_from_yaml(self, tmp_path, field, text, expected):
        config = write_config(tmp_path, f"{field}: {text}\n")

        settings = ConfigResolver().resolve(WaypointSettings, config_path=config)

        assert getattr(settings, field) == expected

    @pytest.mark.parametrize(("field", "text", "expected"), SERVE_VALUES)
    def test_environment_beats_yaml_for_its_own_serve_field_only(self, tmp_path, monkeypatch, field, text, expected):
        config = write_config(
            tmp_path,
            "serve_host: yaml.example\n"
            "serve_port: 9001\n"
            "allowed_hosts: [yaml-a.example, yaml-b.example]\n"
            "sandbox_launcher: /yaml/launch\n",
        )
        from_yaml = {
            "serve_host": "yaml.example",
            "serve_port": 9001,
            "allowed_hosts": ["yaml-a.example", "yaml-b.example"],
            "sandbox_launcher": Path("/yaml/launch"),
        }
        monkeypatch.setenv(f"BUVIS_WAYPOINT_{field.upper()}", text)

        settings = ConfigResolver().resolve(WaypointSettings, config_path=config)

        assert {name: getattr(settings, name) for name in from_yaml} == {**from_yaml, field: expected}

    @pytest.mark.parametrize(
        ("line", "message"),
        [
            ('serve_host: ""', "serve_host must not be empty"),
            ("serve_port: 65536", "less than or equal to 65535"),
            ('allowed_hosts: [good.example, "*.example"]', f"{HOSTS_REFUSAL}'*.example'"),
            ("sandbox_launcher: bin/launch", refusal("sandbox_launcher", "bin/launch")),
        ],
    )
    def test_refused_serve_value_from_yaml_is_a_configuration_error(self, tmp_path, line, message):
        config = write_config(tmp_path, f"{line}\n")

        with pytest.raises(ConfigurationError) as caught:
            ConfigResolver().resolve(WaypointSettings, config_path=config)

        assert message in str(caught.value)

    @pytest.mark.parametrize(
        ("field", "text", "message"),
        [
            ("serve_port", "0", "greater than or equal to 1"),
            ("allowed_hosts", '["good.example", "good.example:8642"]', f"{HOSTS_REFUSAL}'good.example:8642'"),
            ("sandbox_launcher", "bin/launch", refusal("sandbox_launcher", "bin/launch")),
        ],
    )
    def test_refused_serve_value_from_the_environment_is_a_configuration_error(self, monkeypatch, field, text, message):
        monkeypatch.setenv(f"BUVIS_WAYPOINT_{field.upper()}", text)

        with pytest.raises(ConfigurationError) as caught:
            ConfigResolver().resolve(WaypointSettings)

        assert message in str(caught.value)
