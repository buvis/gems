from __future__ import annotations

import os
from pathlib import Path

import pytest
from buvis.pybase.configuration.exceptions import MissingEnvVarError
from buvis.pybase.configuration.loader import (
    _ENV_PATTERN,
    ConfigurationLoader,
    _substitute,
)


class TestFindConfigFiles:
    """Tests for find_config_files method."""

    @pytest.mark.parametrize("name", ["config.local.yaml", "buvis.local.yaml", "buvis-sysup.local.yaml"])
    @pytest.mark.parametrize("layer", [".config/buvis", ".local/.config/buvis", "override"])
    def test_retired_twin_warns_once_without_loading(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
        name: str,
        layer: str,
    ) -> None:
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(tmp_path / "override"))
        cwd = tmp_path / "cwd"
        cwd.mkdir()
        monkeypatch.chdir(cwd)
        directory = tmp_path / layer
        directory.mkdir(parents=True, exist_ok=True)
        twin = directory / name
        twin.write_text("enabled: false\n")
        (directory / "buvis-sysup.yaml").write_text("enabled: true\n")

        # Settings and commands can discover the same files during one run.
        ConfigurationLoader.find_config_files("sysup")
        paths = ConfigurationLoader.find_config_files_ranked("sysup")
        ConfigurationLoader.find_config_files_ranked("sysup")
        merged = ConfigurationLoader.merge_configs(*(ConfigurationLoader.load_yaml(path) for path in paths))

        assert merged == {"enabled": True}
        warnings = [record.getMessage() for record in caplog.records if str(twin) in record.getMessage()]
        assert len(warnings) == 1
        # Shared twins migrate to the shared file; following the advice must not break a tool.
        destination = name.replace(".local.yaml", ".yaml")
        assert f"move its values to {tmp_path / '.local/.config/buvis' / destination}" in warnings[0]
        assert "ignored" in warnings[0]

    def test_no_files_returns_empty(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Empty directory returns empty list."""
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(tmp_path))
        monkeypatch.setenv("HOME", str(tmp_path / "fakehome"))
        monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)

        result = ConfigurationLoader.find_config_files()

        assert result == []

    def test_single_buvis_yaml_found(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Single buvis.yaml is returned."""
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(tmp_path))
        monkeypatch.setenv("HOME", str(tmp_path / "fakehome"))
        config = tmp_path / "buvis.yaml"
        config.write_text("key: value\n")

        result = ConfigurationLoader.find_config_files()

        assert len(result) == 1
        assert result[0] == config.resolve()

    def test_tool_specific_file_found(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Tool-specific config file is found."""
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(tmp_path))
        monkeypatch.setenv("HOME", str(tmp_path / "fakehome"))
        tool_config = tmp_path / "buvis-cli.yaml"
        tool_config.write_text("tool: true\n")

        result = ConfigurationLoader.find_config_files(tool_name="cli")

        assert any("buvis-cli.yaml" in str(p) for p in result)

    def test_both_buvis_and_tool_config_found(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Both buvis.yaml and tool-specific are found."""
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(tmp_path))
        monkeypatch.setenv("HOME", str(tmp_path / "fakehome"))
        (tmp_path / "buvis.yaml").write_text("base: true\n")
        (tmp_path / "buvis-mytool.yaml").write_text("tool: true\n")

        result = ConfigurationLoader.find_config_files(tool_name="mytool")

        assert len(result) == 2

    @pytest.mark.skipif(os.name != "posix" or os.geteuid() == 0, reason="Needs Unix permissions, non-root")
    def test_unreadable_config_dir_keeps_candidates_so_load_reports_them(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A layer the user cannot read must fail loud at load, not vanish."""
        locked = tmp_path / "locked"
        locked.mkdir()
        (locked / "buvis.yaml").write_text("key: value\n")
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(locked))
        monkeypatch.setenv("HOME", str(tmp_path / "fakehome"))
        locked.chmod(0o000)
        try:
            result = ConfigurationLoader.find_config_files()
        finally:
            locked.chmod(0o755)

        assert locked / "buvis.yaml" in result

    def test_dangling_config_link_is_kept_so_load_reports_it(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(tmp_path))
        monkeypatch.setenv("HOME", str(tmp_path / "fakehome"))
        (tmp_path / "buvis.yaml").symlink_to("nowhere.yaml")

        assert ConfigurationLoader.find_config_files() == [tmp_path / "buvis.yaml"]


class TestFindConfigFilesRanked:
    """Tests for find_config_files_ranked — low-to-high priority ordering (PRD 00081)."""

    def test_within_dir_stem_priority_low_to_high(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Within one dir: config.yaml < buvis.yaml < buvis-{tool}.yaml (lowest first)."""
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(tmp_path))
        monkeypatch.setenv("HOME", str(tmp_path / "fakehome"))
        (tmp_path / "config.yaml").write_text("k: config\n")
        (tmp_path / "buvis.yaml").write_text("k: buvis\n")
        (tmp_path / "buvis-sysup.yaml").write_text("k: tool\n")

        ranked = ConfigurationLoader.find_config_files_ranked(tool_name="sysup")

        names = [p.name for p in ranked]
        assert names == ["config.yaml", "buvis.yaml", "buvis-sysup.yaml"]

    def test_merge_winner_is_tool_specific(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """The empirical 00081 bug case: tool-specific must WIN over generic.

        Feeding find_config_files_ranked (low-to-high) to merge_configs (later
        wins) yields the tool-specific value. A regression to
        reversed(find_config_files(...)) would yield 'config' here.
        """
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(tmp_path))
        monkeypatch.setenv("HOME", str(tmp_path / "fakehome"))
        (tmp_path / "config.yaml").write_text("k: config\n")
        (tmp_path / "buvis-sysup.yaml").write_text("k: tool\n")

        ranked = ConfigurationLoader.find_config_files_ranked(tool_name="sysup")
        merged = ConfigurationLoader.merge_configs(*[ConfigurationLoader.load_yaml(p) for p in ranked])

        assert merged["k"] == "tool"

    def test_cross_dir_buvis_config_dir_wins(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """$BUVIS_CONFIG_DIR overrides ~/.config/buvis for the same key/stem."""
        hi = tmp_path / "hi"
        home = tmp_path / "home"
        default_dir = home / ".config" / "buvis"
        hi.mkdir()
        default_dir.mkdir(parents=True)
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(hi))
        monkeypatch.setenv("HOME", str(home))
        (default_dir / "buvis.yaml").write_text("k: default_dir\n")
        (hi / "buvis.yaml").write_text("k: config_dir\n")

        ranked = ConfigurationLoader.find_config_files_ranked()
        merged = ConfigurationLoader.merge_configs(*[ConfigurationLoader.load_yaml(p) for p in ranked])

        assert merged["k"] == "config_dir"

    def test_single_file_per_key_unchanged(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Regression guard: a single file resolves identically (no inversion to trip)."""
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(tmp_path))
        monkeypatch.setenv("HOME", str(tmp_path / "fakehome"))
        (tmp_path / "buvis-sysup.yaml").write_text("k: only\n")

        ranked = ConfigurationLoader.find_config_files_ranked(tool_name="sysup")
        merged = ConfigurationLoader.merge_configs(*[ConfigurationLoader.load_yaml(p) for p in ranked])

        assert merged["k"] == "only"

    def test_machine_local_dir_overrides_shared_tool_key(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """A buvis-<tool>.yaml under ~/.local/.config/buvis overrides the same key in
        ~/.config/buvis/buvis-<tool>.yaml and adds a machine-only key."""
        monkeypatch.delenv("BUVIS_CONFIG_DIR", raising=False)
        monkeypatch.setenv("HOME", str(tmp_path))
        shared_dir = tmp_path / ".config" / "buvis"
        local_dir = tmp_path / ".local" / ".config" / "buvis"
        shared_dir.mkdir(parents=True)
        local_dir.mkdir(parents=True)
        (shared_dir / "buvis-sysup.yaml").write_text("shared: base\noverridden: from_shared\n")
        (local_dir / "buvis-sysup.yaml").write_text("overridden: from_local\nmachine_only: present\n")

        ranked = ConfigurationLoader.find_config_files_ranked(tool_name="sysup")
        merged = ConfigurationLoader.merge_configs(*[ConfigurationLoader.load_yaml(p) for p in ranked])

        assert merged["shared"] == "base"  # untouched by local
        assert merged["overridden"] == "from_local"  # local wins
        assert merged["machine_only"] == "present"  # local adds

    def test_machine_local_dir_ranks_between_shared_and_buvis_config_dir(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Precedence low-to-high: ~/.config/buvis < ~/.local/.config/buvis < $BUVIS_CONFIG_DIR."""
        env_dir = tmp_path / "env"
        env_dir.mkdir()
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(env_dir))
        monkeypatch.setenv("HOME", str(tmp_path))
        shared_dir = tmp_path / ".config" / "buvis"
        local_dir = tmp_path / ".local" / ".config" / "buvis"
        shared_dir.mkdir(parents=True)
        local_dir.mkdir(parents=True)
        (shared_dir / "buvis.yaml").write_text("k: shared\n")
        (local_dir / "buvis.yaml").write_text("k: local\n")
        (env_dir / "buvis.yaml").write_text("k: env\n")

        ranked = ConfigurationLoader.find_config_files_ranked()
        merged = ConfigurationLoader.merge_configs(*[ConfigurationLoader.load_yaml(p) for p in ranked])

        assert ranked == [
            (shared_dir / "buvis.yaml").resolve(),
            (local_dir / "buvis.yaml").resolve(),
            (env_dir / "buvis.yaml").resolve(),
        ]
        assert merged["k"] == "env"

    def test_sibling_local_twin_is_ignored(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """A buvis-<tool>.local.yaml sibling to its shared file is no longer a config source."""
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(tmp_path))
        monkeypatch.setenv("HOME", str(tmp_path / "fakehome"))
        (tmp_path / "buvis-sysup.yaml").write_text("k: shared\n")
        (tmp_path / "buvis-sysup.local.yaml").write_text("k: local\n")

        ranked = ConfigurationLoader.find_config_files_ranked(tool_name="sysup")

        assert [p.name for p in ranked] == ["buvis-sysup.yaml"]


class TestIsSafePath:
    """Tests for _is_safe_path security validation."""

    def test_regular_file_is_safe(self, tmp_path: Path) -> None:
        """Normal file under allowed base is safe."""
        file = tmp_path / "config.yaml"
        file.touch()

        assert ConfigurationLoader._is_safe_path(file, [tmp_path]) is True

    def test_symlink_within_allowed_is_safe(self, tmp_path: Path) -> None:
        """Symlink pointing within allowed base is safe."""
        target = tmp_path / "target.yaml"
        target.touch()
        link = tmp_path / "link.yaml"
        link.symlink_to(target)

        assert ConfigurationLoader._is_safe_path(link, [tmp_path]) is True

    def test_symlink_outside_is_unsafe(self, tmp_path: Path) -> None:
        """Symlink pointing outside allowed base is unsafe."""
        allowed = tmp_path / "allowed"
        allowed.mkdir()
        outside = tmp_path / "outside"
        outside.mkdir()
        target = outside / "target.yaml"
        target.touch()
        link = allowed / "escape.yaml"
        link.symlink_to(target)

        assert ConfigurationLoader._is_safe_path(link, [allowed]) is False

    def test_broken_symlink_within_base_is_safe(self, tmp_path: Path) -> None:
        """Broken symlink within allowed base is path-safe (existence checked elsewhere)."""
        link = tmp_path / "broken.yaml"
        link.symlink_to(tmp_path / "nonexistent")

        # Path-safe because resolved target is under allowed base
        # (find_config_files filters non-existent files via is_file())
        assert ConfigurationLoader._is_safe_path(link, [tmp_path]) is True

    def test_multiple_allowed_bases(self, tmp_path: Path) -> None:
        """File is safe if under any allowed base."""
        dir1 = tmp_path / "dir1"
        dir2 = tmp_path / "dir2"
        dir1.mkdir()
        dir2.mkdir()
        file = dir2 / "config.yaml"
        file.touch()

        assert ConfigurationLoader._is_safe_path(file, [dir1, dir2]) is True


class TestEnvPattern:
    def test_matches_variable(self) -> None:
        match = _ENV_PATTERN.fullmatch("${VAR}")
        assert match is not None
        assert match.group(1) == "VAR"
        assert match.group(2) is None

    def test_matches_variable_with_default(self) -> None:
        match = _ENV_PATTERN.fullmatch("${VAR:-default}")
        assert match is not None
        assert match.group(1) == "VAR"
        assert match.group(2) == "default"


class TestSubstitute:
    """Tests for _substitute env var replacement."""

    def test_var_set_substituted(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """${VAR} with VAR set -> value substituted."""
        monkeypatch.setenv("DB_HOST", "localhost")

        result, missing = _substitute("host: ${DB_HOST}")

        assert result == "host: localhost"
        assert missing == []

    def test_var_unset_tracked_in_missing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """${VAR} with VAR unset -> tracked in missing list."""
        monkeypatch.delenv("UNSET_VAR", raising=False)

        result, missing = _substitute("key: ${UNSET_VAR}")

        assert result == "key: ${UNSET_VAR}"  # Kept for error msg
        assert missing == ["UNSET_VAR"]

    def test_var_unset_uses_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """${VAR:-default} with VAR unset -> uses default."""
        monkeypatch.delenv("DB_PORT", raising=False)

        result, missing = _substitute("port: ${DB_PORT:-5432}")

        assert result == "port: 5432"
        assert missing == []

    def test_var_set_ignores_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """${VAR:-default} with VAR set -> uses VAR value."""
        monkeypatch.setenv("DB_PORT", "3306")

        result, missing = _substitute("port: ${DB_PORT:-5432}")

        assert result == "port: 3306"
        assert missing == []

    def test_nested_not_expanded(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Env value containing ${} is NOT re-processed."""
        monkeypatch.setenv("VAR", "${NESTED}")

        result, missing = _substitute("val: ${VAR}")

        assert result == "val: ${NESTED}"  # Literal, not expanded
        assert missing == []

    def test_multiple_vars(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Multiple vars in same content all substituted."""
        monkeypatch.setenv("HOST", "localhost")
        monkeypatch.setenv("PORT", "5432")

        result, missing = _substitute("url: ${HOST}:${PORT}")

        assert result == "url: localhost:5432"
        assert missing == []

    def test_multiple_missing_vars(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Multiple missing vars all tracked."""
        monkeypatch.delenv("VAR1", raising=False)
        monkeypatch.delenv("VAR2", raising=False)

        result, missing = _substitute("a: ${VAR1}, b: ${VAR2}")

        assert missing == ["VAR1", "VAR2"]


class TestLoadYaml:
    """Tests for ConfigurationLoader.load_yaml method."""

    def test_valid_yaml_loads(self, tmp_path: Path) -> None:
        """Valid YAML file is parsed correctly."""
        yaml_file = tmp_path / "config.yaml"
        yaml_file.write_text("key: value\nnested:\n  inner: data")

        result = ConfigurationLoader.load_yaml(yaml_file)

        assert result == {"key": "value", "nested": {"inner": "data"}}

    def test_empty_file_returns_empty_dict(self, tmp_path: Path) -> None:
        """Empty file returns empty dict."""
        yaml_file = tmp_path / "empty.yaml"
        yaml_file.write_text("")

        result = ConfigurationLoader.load_yaml(yaml_file)

        assert result == {}

    def test_comments_only_returns_empty_dict(self, tmp_path: Path) -> None:
        """File with only comments returns empty dict."""
        yaml_file = tmp_path / "comments.yaml"
        yaml_file.write_text("# This is a comment\n# Another comment")

        result = ConfigurationLoader.load_yaml(yaml_file)

        assert result == {}

    def test_env_var_substituted(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """${VAR} is substituted with env value."""
        monkeypatch.setenv("DB_HOST", "localhost")
        yaml_file = tmp_path / "config.yaml"
        yaml_file.write_text("host: ${DB_HOST}")

        result = ConfigurationLoader.load_yaml(yaml_file)

        assert result == {"host": "localhost"}

    def test_env_var_with_default(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """${VAR:-default} uses default when var unset."""
        monkeypatch.delenv("DB_PORT", raising=False)
        yaml_file = tmp_path / "config.yaml"
        yaml_file.write_text("port: ${DB_PORT:-5432}")

        result = ConfigurationLoader.load_yaml(yaml_file)

        assert result == {"port": 5432}  # YAML parses as int

    def test_missing_required_var_raises(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Missing required env var raises MissingEnvVarError."""
        monkeypatch.delenv("REQUIRED_VAR", raising=False)
        yaml_file = tmp_path / "config.yaml"
        yaml_file.write_text("key: ${REQUIRED_VAR}")

        with pytest.raises(MissingEnvVarError) as exc_info:
            ConfigurationLoader.load_yaml(yaml_file)

        assert "REQUIRED_VAR" in exc_info.value.var_names

    def test_escaped_dollar_preserved(self, tmp_path: Path) -> None:
        """$${VAR} becomes literal ${VAR} in output."""
        yaml_file = tmp_path / "config.yaml"
        yaml_file.write_text("literal: $${NOT_SUBSTITUTED}")

        result = ConfigurationLoader.load_yaml(yaml_file)

        assert result == {"literal": "${NOT_SUBSTITUTED}"}

    def test_missing_file_raises(self, tmp_path: Path) -> None:
        """Missing file raises FileNotFoundError."""
        missing = tmp_path / "nonexistent.yaml"

        with pytest.raises(FileNotFoundError):
            ConfigurationLoader.load_yaml(missing)

    def test_invalid_yaml_raises_yamlerror(self, tmp_path: Path) -> None:
        """Malformed YAML raises yaml.YAMLError."""
        import yaml

        invalid = tmp_path / "invalid.yaml"
        invalid.write_text("key: [unclosed\n  - list")

        with pytest.raises(yaml.YAMLError):
            ConfigurationLoader.load_yaml(invalid)

    def test_yamlerror_contains_line_number(self, tmp_path: Path) -> None:
        """yaml.YAMLError contains problem_mark with line info."""
        import yaml

        bad_yaml = tmp_path / "bad.yaml"
        bad_yaml.write_text("good: value\nbad: [unclosed")

        with pytest.raises(yaml.YAMLError) as exc_info:
            ConfigurationLoader.load_yaml(bad_yaml)

        assert exc_info.value.problem_mark is not None
        assert exc_info.value.problem_mark.line >= 0


class TestGetSearchPaths:
    def test_with_buvis_config_dir(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("BUVIS_CONFIG_DIR", "/custom/config")

        paths = ConfigurationLoader._get_search_paths()

        assert paths == [
            Path("/custom/config"),
            Path.home() / ".local" / ".config" / "buvis",
            Path.home() / ".config" / "buvis",
        ]

    def test_without_buvis_config_dir(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("BUVIS_CONFIG_DIR", raising=False)

        paths = ConfigurationLoader._get_search_paths()

        assert paths == [
            Path.home() / ".local" / ".config" / "buvis",
            Path.home() / ".config" / "buvis",
        ]

    def test_working_directory_is_not_a_search_path_by_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("BUVIS_CONFIG_DIR", "/override")

        assert Path.cwd() not in ConfigurationLoader._get_search_paths()

    def test_working_directory_is_last_when_a_caller_opts_in(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("BUVIS_CONFIG_DIR", "/override")

        paths = ConfigurationLoader._get_search_paths(include_cwd=True)

        assert paths[-1] == Path.cwd()
        assert len(paths) == 4

    def test_explicit_config_dir_argument(self) -> None:
        paths = ConfigurationLoader._get_search_paths(config_dir="/x")

        assert paths == [
            Path("/x"),
            Path.home() / ".local" / ".config" / "buvis",
            Path.home() / ".config" / "buvis",
        ]


class TestGetCandidateFiles:
    def test_empty_paths_returns_empty(self) -> None:
        result = ConfigurationLoader._get_candidate_files([], None)

        assert result == []

    def test_single_path_no_tool(self) -> None:
        result = ConfigurationLoader._get_candidate_files([Path("/cfg")], None)

        assert result == [
            Path("/cfg/config.yaml"),
            Path("/cfg/buvis.yaml"),
        ]

    def test_multiple_paths_no_tool(self) -> None:
        paths = [Path("/a"), Path("/b")]

        result = ConfigurationLoader._get_candidate_files(paths, None)

        assert result == [
            Path("/a/config.yaml"),
            Path("/a/buvis.yaml"),
            Path("/b/config.yaml"),
            Path("/b/buvis.yaml"),
        ]

    def test_single_path_with_tool(self) -> None:
        result = ConfigurationLoader._get_candidate_files([Path("/cfg")], "payroll")

        assert result == [
            Path("/cfg/config.yaml"),
            Path("/cfg/buvis.yaml"),
            Path("/cfg/buvis-payroll.yaml"),
        ]

    def test_multiple_paths_with_tool_maintains_order(self) -> None:
        paths = [Path("/a"), Path("/b")]

        result = ConfigurationLoader._get_candidate_files(paths, "myapp")

        expected = [
            Path("/a/config.yaml"),
            Path("/a/buvis.yaml"),
            Path("/a/buvis-myapp.yaml"),
            Path("/b/config.yaml"),
            Path("/b/buvis.yaml"),
            Path("/b/buvis-myapp.yaml"),
        ]
        assert result == expected

    def test_empty_string_tool_name_treated_as_no_tool(self) -> None:
        result = ConfigurationLoader._get_candidate_files([Path("/cfg")], "")

        assert result == [
            Path("/cfg/config.yaml"),
            Path("/cfg/buvis.yaml"),
        ]


class TestMergeConfigs:
    """Tests for merge_configs deep merge functionality."""

    def test_merge_preserves_integer_keys_across_yaml_files(self, tmp_path: Path) -> None:
        first = tmp_path / "first.yaml"
        second = tmp_path / "second.yaml"
        first.write_text("ports: {8080: first}\n")
        second.write_text("ports: {8081: second}\n")

        result = ConfigurationLoader.merge_configs(
            ConfigurationLoader.load_yaml(first),
            ConfigurationLoader.load_yaml(second),
        )

        assert result == {"ports": {8080: "first", 8081: "second"}}

    def test_merge_single_dict(self) -> None:
        """Single dict returns copy."""
        result = ConfigurationLoader.merge_configs({"a": 1})

        assert result == {"a": 1}

    def test_merge_two_simple_dicts(self) -> None:
        """Two dicts merge keys."""
        result = ConfigurationLoader.merge_configs({"a": 1}, {"b": 2})

        assert result == {"a": 1, "b": 2}

    def test_merge_empty_dict(self) -> None:
        """Empty dict merges with no effect."""
        result = ConfigurationLoader.merge_configs({}, {"a": 1})

        assert result == {"a": 1}

    def test_merge_no_args(self) -> None:
        """No args returns empty dict."""
        result = ConfigurationLoader.merge_configs()

        assert result == {}

    def test_nested_merge(self) -> None:
        """Nested dicts merge recursively."""
        base = {"db": {"host": "localhost", "port": 5432}}
        override = {"db": {"port": 3306}}

        result = ConfigurationLoader.merge_configs(base, override)

        assert result == {"db": {"host": "localhost", "port": 3306}}

    def test_deeply_nested_merge(self) -> None:
        """Deeply nested dicts merge correctly."""
        base = {"a": {"b": {"c": 1, "d": 2}}}
        override = {"a": {"b": {"c": 99}}}

        result = ConfigurationLoader.merge_configs(base, override)

        assert result == {"a": {"b": {"c": 99, "d": 2}}}

    def test_three_way_nested_merge(self) -> None:
        """Three configs merge in order."""
        a = {"x": {"y": 1}}
        b = {"x": {"z": 2}}
        c = {"x": {"y": 3}}

        result = ConfigurationLoader.merge_configs(a, b, c)

        assert result == {"x": {"y": 3, "z": 2}}

    def test_merge_does_not_mutate_input_layers(self) -> None:
        """A later layer must never be merged into an earlier layer's own dicts."""
        a = {"x": {"y": {"k": 1}}}
        b = {"x": {"y": {"m": 2}}}

        result = ConfigurationLoader.merge_configs(a, b)

        assert result == {"x": {"y": {"k": 1, "m": 2}}}
        assert a == {"x": {"y": {"k": 1}}}
        assert b == {"x": {"y": {"m": 2}}}

    def test_non_dict_replaces_dict(self) -> None:
        """Non-dict value replaces dict."""
        base = {"key": {"nested": "value"}}
        override = {"key": "string"}

        result = ConfigurationLoader.merge_configs(base, override)

        assert result == {"key": "string"}

    def test_dict_replaces_non_dict(self) -> None:
        """Dict replaces non-dict value."""
        base = {"key": "string"}
        override = {"key": {"nested": "value"}}

        result = ConfigurationLoader.merge_configs(base, override)

        assert result == {"key": {"nested": "value"}}

    def test_list_replaces_list(self) -> None:
        """Lists are replaced, not merged."""
        base = {"items": [1, 2]}
        override = {"items": [3, 4, 5]}

        result = ConfigurationLoader.merge_configs(base, override)

        assert result == {"items": [3, 4, 5]}

    def test_none_replaces_value(self) -> None:
        """None replaces existing value."""
        base = {"key": "value"}
        override = {"key": None}

        result = ConfigurationLoader.merge_configs(base, override)

        assert result == {"key": None}


class TestMissingEnvVarError:
    """Tests for MissingEnvVarError exception."""

    def test_stores_var_names(self) -> None:
        """Exception stores var_names attribute."""
        err = MissingEnvVarError(["FOO", "BAR"])

        assert err.var_names == ["FOO", "BAR"]

    def test_message_format_single(self) -> None:
        """Message formatted correctly for single var."""
        err = MissingEnvVarError(["DB_PASSWORD"])

        assert str(err) == "Missing required env vars: DB_PASSWORD"

    def test_message_format_multiple(self) -> None:
        """Message formatted correctly for multiple vars."""
        err = MissingEnvVarError(["FOO", "BAR", "BAZ"])

        assert str(err) == "Missing required env vars: FOO, BAR, BAZ"

    def test_catchable_by_type(self) -> None:
        """Exception can be caught by type."""
        with pytest.raises(MissingEnvVarError) as exc_info:
            raise MissingEnvVarError(["SECRET"])

        assert exc_info.value.var_names == ["SECRET"]

    def test_is_exception_subclass(self) -> None:
        """MissingEnvVarError is Exception subclass."""
        assert issubclass(MissingEnvVarError, Exception)


class TestIsWorldWritable:
    """Tests for _is_world_writable error handling."""

    def test_oserror_returns_false(self, tmp_path: Path) -> None:
        """Lines 141-142: OSError in _is_world_writable returns False."""
        from unittest.mock import MagicMock

        mock_path = MagicMock(spec=Path)
        mock_path.stat.side_effect = OSError("Permission denied")

        result = ConfigurationLoader._is_world_writable(mock_path)
        assert result is False


class TestFindConfigFilesLogging:
    """Tests for find_config_files logging behavior."""

    def test_unsafe_path_logged_and_skipped(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Unsafe symlink path is logged as warning and skipped."""
        import logging
        from unittest.mock import patch

        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(tmp_path))
        monkeypatch.setenv("HOME", str(tmp_path / "fakehome"))
        config_file = tmp_path / "buvis.yaml"
        config_file.write_text("key: value")

        with patch.object(
            ConfigurationLoader,
            "_is_safe_path",
            return_value=False,
        ):
            with caplog.at_level(logging.WARNING):
                result = ConfigurationLoader.find_config_files()

            assert result == []
            assert "unsafe" in caplog.text.lower()

    def test_machine_local_symlink_outside_search_paths_is_skipped(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """A symlink under ~/.local/.config/buvis pointing outside every search path is
        skipped and logged as unsafe, same as a symlink in the shared dir."""
        import logging

        monkeypatch.delenv("BUVIS_CONFIG_DIR", raising=False)
        monkeypatch.setenv("HOME", str(tmp_path))
        local_dir = tmp_path / ".local" / ".config" / "buvis"
        local_dir.mkdir(parents=True)
        outside = tmp_path / "outside"
        outside.mkdir()
        target = outside / "secret.yaml"
        target.write_text("key: value\n")
        link = local_dir / "buvis.yaml"
        link.symlink_to(target)

        with caplog.at_level(logging.WARNING):
            result = ConfigurationLoader.find_config_files()
            ranked = ConfigurationLoader.find_config_files_ranked()

        assert result == []
        assert ranked == []
        assert "unsafe" in caplog.text.lower()

    def test_explicit_config_path_is_exclusive(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """An explicit config_path is the SOLE layer; discovery is skipped (PRD 00084, review #181)."""
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(tmp_path))
        monkeypatch.setenv("HOME", str(tmp_path / "fakehome"))
        (tmp_path / "buvis-sysup.yaml").write_text("k: discovered\n")
        explicit = tmp_path / "elsewhere" / "override.yaml"
        explicit.parent.mkdir()
        explicit.write_text("k: explicit\n")

        ranked = ConfigurationLoader.find_config_files_ranked(tool_name="sysup", config_path=str(explicit))

        # Exclusive: exactly the explicit file, no discovered layer leaks in, so
        # settings and plan resolve from the same single source (matches resolver).
        assert ranked == [explicit.resolve()]
        merged = ConfigurationLoader.merge_configs(*[ConfigurationLoader.load_yaml(p) for p in ranked])
        assert merged["k"] == "explicit"

    def test_explicit_config_path_hides_conflicting_discovered_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A discovered tool config does NOT merge under an explicit --config FILE (the split the review flagged)."""
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(tmp_path))
        monkeypatch.setenv("HOME", str(tmp_path / "fakehome"))
        # Discovered file carries an extra key the explicit file lacks; it must
        # NOT survive, or the plan would diverge from settings under --config.
        (tmp_path / "buvis-sysup.yaml").write_text("k: discovered\nonly_in_discovered: leak\n")
        explicit = tmp_path / "elsewhere" / "override.yaml"
        explicit.parent.mkdir()
        explicit.write_text("k: explicit\n")

        ranked = ConfigurationLoader.find_config_files_ranked(tool_name="sysup", config_path=str(explicit))
        merged = ConfigurationLoader.merge_configs(*[ConfigurationLoader.load_yaml(p) for p in ranked])

        assert ranked == [explicit.resolve()]
        assert merged == {"k": "explicit"}
        assert "only_in_discovered" not in merged

    def test_none_config_path_unchanged(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """config_path=None (default) leaves discovery behaviour identical — existing callers unaffected."""
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(tmp_path))
        monkeypatch.setenv("HOME", str(tmp_path / "fakehome"))
        (tmp_path / "buvis-sysup.yaml").write_text("k: discovered\n")

        with_none = ConfigurationLoader.find_config_files_ranked(tool_name="sysup", config_path=None)
        without = ConfigurationLoader.find_config_files_ranked(tool_name="sysup")

        assert with_none == without

    def test_explicit_config_path_exclusive_even_when_also_discovered(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A file that is both discovered and passed explicitly is returned exactly once, as the sole layer."""
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(tmp_path))
        monkeypatch.setenv("HOME", str(tmp_path / "fakehome"))
        shared = tmp_path / "buvis-sysup.yaml"
        shared.write_text("k: v\n")

        ranked = ConfigurationLoader.find_config_files_ranked(tool_name="sysup", config_path=str(shared))

        assert ranked == [shared.resolve()]

    def test_explicit_missing_config_path_skipped(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """A config_path that is not an existing file is skipped, discovery unchanged."""
        monkeypatch.setenv("BUVIS_CONFIG_DIR", str(tmp_path))
        monkeypatch.setenv("HOME", str(tmp_path / "fakehome"))
        (tmp_path / "buvis-sysup.yaml").write_text("k: discovered\n")

        ranked = ConfigurationLoader.find_config_files_ranked(
            tool_name="sysup", config_path=str(tmp_path / "does-not-exist.yaml")
        )

        assert ranked == ConfigurationLoader.find_config_files_ranked(tool_name="sysup")
