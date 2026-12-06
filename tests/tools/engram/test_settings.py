from __future__ import annotations

import dataclasses
import os
import re
from pathlib import Path

import pytest
from engram.client import FRAMING_OVERHEAD_TOKENS, EmbeddingEntry, EngramConfig, PackBudget
from engram.settings import (
    DB_NAME,
    DEFAULT_EMBEDDINGS,
    ENGRAM_FIELDS,
    LEGACY_CONFIG_NAME,
    CodeSettings,
    EmbeddingSettings,
    EngramSettings,
    EngramSettingsError,
    LegacyConfigError,
    PackSettings,
    TranscriptSettings,
    canonical_config_path,
    load_config,
    load_corpus_settings,
    load_settings,
    resolve_settings,
)
from pydantic import ValidationError

QWEN = "Qwen/Qwen3-Embedding-0.6B-GGUF:Q8_0"
NOMIC = "nomic-ai/nomic-embed-text-v1.5-GGUF:Q8_0"
BGE = "CompendiumLabs/bge-m3-GGUF:Q8_0"

PACK_FIELDS = (
    "hard_cap_tokens",
    "similar_cap_tokens",
    "reuse_cap_tokens",
    "findings_cap_tokens",
    "prose_cap_tokens",
)


def _patch_home(monkeypatch: pytest.MonkeyPatch, home: Path) -> None:
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    _patch_home(monkeypatch, home)
    # $HOME points elsewhere so code that reads $HOME instead of Path.home() is caught.
    monkeypatch.setenv("HOME", str(tmp_path / "env-home"))
    monkeypatch.delenv("BUVIS_CONFIG_DIR", raising=False)
    for name in list(os.environ):
        if name.upper().startswith("BUVIS_ENGRAM_"):
            monkeypatch.delenv(name)
    return home


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _resolve_error(tmp_path: Path, yaml_text: str) -> str:
    config = _write(tmp_path / "buvis-engram.yaml", yaml_text)
    with pytest.raises(EngramSettingsError) as exc:
        resolve_settings(config)
    return str(exc.value)


def _entry_error(endpoint: str, entry_id: str) -> str:
    with pytest.raises(ValueError) as exc:
        EmbeddingEntry(id=entry_id, endpoint=endpoint)
    return str(exc.value)


class TestConstants:
    def test_default_embeddings_are_the_three_standalone_entries_in_order(self):
        assert DEFAULT_EMBEDDINGS == (
            (QWEN, "http://127.0.0.1:8081/v1"),
            (NOMIC, "http://127.0.0.1:8082/v1"),
            (BGE, "http://127.0.0.1:8083/v1"),
        )

    def test_names_and_engram_fields_match_the_contract(self):
        assert ENGRAM_FIELDS == ("embedding", "pinned_id", "code", "transcripts", "pack", "data_dir")
        assert LEGACY_CONFIG_NAME == "config.toml"
        assert DB_NAME == "engram.db"

    def test_canonical_config_path_follows_home_per_call(self, home, tmp_path, monkeypatch):
        assert canonical_config_path() == home / ".config" / "buvis" / "buvis-engram.yaml"
        other = tmp_path / "other-home"
        _patch_home(monkeypatch, other)
        assert canonical_config_path() == other / ".config" / "buvis" / "buvis-engram.yaml"
        assert not other.exists()


class TestDefaults:
    def test_defaults_equal_the_standalone_toml_defaults(self, home):
        settings = EngramSettings()
        assert [(e.id, e.endpoint) for e in settings.embedding] == list(DEFAULT_EMBEDDINGS)
        assert settings.pinned_id is None
        assert settings.code.exclude_globs == ()
        assert settings.transcripts.in_flight_seconds == 600
        assert settings.transcripts.error_patterns is None
        assert settings.pack.to_budget() == PackBudget()
        assert {name: getattr(settings.pack, name) for name in PACK_FIELDS} == {
            name: getattr(PackBudget(), name) for name in PACK_FIELDS
        }
        assert settings.data_dir == home / ".local" / "share" / "engram"

    def test_default_data_dir_and_derived_paths_follow_patched_home(self, home, tmp_path, monkeypatch):
        first = EngramSettings()
        assert first.db_path == home / ".local" / "share" / "engram" / "engram.db"
        assert first.legacy_config_path == home / ".local" / "share" / "engram" / "config.toml"
        other = tmp_path / "other-home"
        _patch_home(monkeypatch, other)
        second = EngramSettings()
        assert second.data_dir == other / ".local" / "share" / "engram"
        assert second.db_path == other / ".local" / "share" / "engram" / "engram.db"

    @pytest.mark.parametrize(
        ("raw", "relative"),
        [("~/engram-data", "engram-data"), ("~/a/b", "a/b"), ("~", ".")],
    )
    def test_tilde_data_dir_expands_through_path_home_not_env_home(self, home, raw, relative):
        settings = EngramSettings(data_dir=raw)
        assert settings.data_dir == home / relative
        assert settings.db_path == home / relative / "engram.db"

    @pytest.mark.parametrize(("raw", "relative"), [("~/env-data", "env-data"), ("~", ".")])
    def test_tilde_data_dir_from_env_expands_through_path_home(self, home, monkeypatch, raw, relative):
        monkeypatch.setenv("BUVIS_ENGRAM_DATA_DIR", raw)
        settings, _ = resolve_settings()
        assert settings.data_dir == home / relative
        assert settings.db_path == home / relative / "engram.db"

    def test_absolute_data_dir_is_kept(self, tmp_path):
        settings = EngramSettings(data_dir=tmp_path / "abs")
        assert settings.data_dir == tmp_path / "abs"
        assert settings.legacy_config_path == tmp_path / "abs" / "config.toml"

    def test_empty_pinned_id_means_unset(self):
        assert EngramSettings(pinned_id="").pinned_id is None
        assert EngramSettings(pinned_id=NOMIC).pinned_id == NOMIC


class TestYamlOverrides:
    def test_explicit_config_path_overrides_every_section(self, tmp_path):
        config = _write(
            tmp_path / "buvis-engram.yaml",
            "embedding:\n"
            "  - id: model-a\n    endpoint: http://127.0.0.1:9101/v1\n"
            "  - id: model-b\n    endpoint: http://127.0.0.1:9102/v1\n"
            "pinned_id: model-b\n"
            "code:\n  exclude_globs: ['vendor/**', '*.lock']\n"
            "transcripts:\n  in_flight_seconds: 42\n  error_patterns: ['Traceback', 'FAILED \\d+']\n"
            "pack:\n  hard_cap_tokens: 3600\n  similar_cap_tokens: 900\n",
        )
        settings, legacy_only = resolve_settings(config)
        assert legacy_only is False
        assert [(e.id, e.endpoint) for e in settings.embedding] == [
            ("model-a", "http://127.0.0.1:9101/v1"),
            ("model-b", "http://127.0.0.1:9102/v1"),
        ]
        assert settings.pinned_id == "model-b"
        assert settings.code.exclude_globs == ("vendor/**", "*.lock")
        assert settings.transcripts.in_flight_seconds == 42
        assert settings.transcripts.error_patterns == ("Traceback", "FAILED \\d+")
        assert settings.pack.hard_cap_tokens == 3600
        assert settings.pack.similar_cap_tokens == 900
        assert settings.pack.reuse_cap_tokens == PackBudget().reuse_cap_tokens

    def test_yaml_data_dir_moves_the_database(self, tmp_path):
        data_dir = tmp_path / "x"
        config = _write(tmp_path / "buvis-engram.yaml", f"data_dir: '{data_dir}'\n")
        settings, _ = resolve_settings(config)
        assert settings.data_dir == data_dir
        assert settings.db_path == data_dir / "engram.db"
        assert settings.legacy_config_path == data_dir / "config.toml"

    def test_env_data_dir_beats_yaml_data_dir(self, tmp_path, monkeypatch):
        config = _write(tmp_path / "buvis-engram.yaml", f"data_dir: '{tmp_path / 'from-yaml'}'\n")
        monkeypatch.setenv("BUVIS_ENGRAM_DATA_DIR", str(tmp_path / "from-env"))
        settings, _ = resolve_settings(config)
        assert settings.data_dir == tmp_path / "from-env"
        assert settings.db_path == tmp_path / "from-env" / "engram.db"

    def test_env_code_section_beats_yaml_code_section(self, tmp_path, monkeypatch):
        config = _write(tmp_path / "buvis-engram.yaml", "code:\n  exclude_globs: ['from-yaml/**']\n")
        assert resolve_settings(config)[0].code.exclude_globs == ("from-yaml/**",)
        monkeypatch.setenv("BUVIS_ENGRAM_CODE", '{"exclude_globs": ["a", "b"]}')
        settings, _ = resolve_settings(config)
        assert settings.code.exclude_globs == ("a", "b")

    def test_machine_local_layer_overrides_shared_layer(self, home):
        _write(
            home / ".config" / "buvis" / "buvis-engram.yaml",
            f"pinned_id: {QWEN}\ncode:\n  exclude_globs: ['shared/**']\n",
        )
        _write(home / ".local" / ".config" / "buvis" / "buvis-engram.yaml", f"pinned_id: {BGE}\n")
        settings = load_settings()
        assert settings.pinned_id == BGE
        assert settings.code.exclude_globs == ("shared/**",)

    def test_shared_layer_applies_without_machine_local_layer(self, home):
        _write(home / ".config" / "buvis" / "buvis-engram.yaml", f"pinned_id: {NOMIC}\n")
        assert load_settings().pinned_id == NOMIC

    def test_env_pinned_id_beats_yaml(self, tmp_path, monkeypatch):
        config = _write(tmp_path / "buvis-engram.yaml", f"pinned_id: {QWEN}\n")
        settings, _ = resolve_settings(config)
        assert settings.pinned_id == QWEN
        monkeypatch.setenv("BUVIS_ENGRAM_PINNED_ID", BGE)
        settings, _ = resolve_settings(config)
        assert settings.pinned_id == BGE

    def test_env_pin_outside_the_shortlist_is_rejected(self, monkeypatch):
        monkeypatch.setenv("BUVIS_ENGRAM_PINNED_ID", "not-a-model")
        with pytest.raises(EngramSettingsError, match="not-a-model"):
            resolve_settings()

    def test_env_pin_is_checked_against_the_yaml_shortlist_not_the_defaults(self, tmp_path, monkeypatch):
        yaml_text = "embedding:\n  - id: custom\n    endpoint: http://127.0.0.1:9101/v1\n"
        config = _write(tmp_path / "buvis-engram.yaml", yaml_text)
        monkeypatch.setenv("BUVIS_ENGRAM_PINNED_ID", "custom")
        assert resolve_settings(config)[0].pinned_id == "custom"

        monkeypatch.setenv("BUVIS_ENGRAM_PINNED_ID", QWEN)
        with pytest.raises(EngramSettingsError) as excinfo:
            resolve_settings(config)
        assert str(excinfo.value) == f"pinned_id {QWEN!r} is not in the embedding shortlist"


class TestEmbeddingValidation:
    @pytest.mark.parametrize("endpoint", ["http://127.0.0.1:9000/v1", "http://localhost:9000/v1"])
    def test_loopback_endpoint_with_port_is_accepted(self, tmp_path, endpoint):
        entry = EmbeddingSettings(id="m", endpoint=endpoint)
        assert (entry.id, entry.endpoint) == ("m", endpoint)
        config = _write(tmp_path / "buvis-engram.yaml", f"embedding:\n  - id: m\n    endpoint: '{endpoint}'\n")
        settings, _ = resolve_settings(config)
        assert [(e.id, e.endpoint) for e in settings.embedding] == [("m", endpoint)]

    @pytest.mark.parametrize(
        "endpoint",
        [
            "http://10.0.0.5:8081/v1",
            "http://example.com:80/v1",
            "http://8.8.8.8:53/v1",
            "http://[::1]:9000/v1",
        ],
    )
    def test_non_loopback_endpoint_is_rejected_with_the_entry_message(self, tmp_path, endpoint):
        expected = _entry_error(endpoint, "m")
        with pytest.raises(ValidationError) as exc:
            EmbeddingSettings(id="m", endpoint=endpoint)
        assert expected in str(exc.value)
        message = _resolve_error(tmp_path, f"embedding:\n  - id: m\n    endpoint: '{endpoint}'\n")
        assert expected in message
        assert "\n" not in message

    def test_endpoint_without_port_is_rejected_with_the_entry_message(self):
        expected = _entry_error("http://127.0.0.1/v1", "m")
        with pytest.raises(ValidationError) as exc:
            EmbeddingSettings(id="m", endpoint="http://127.0.0.1/v1")
        assert expected in str(exc.value)

    def test_unknown_key_in_an_entry_is_rejected(self):
        with pytest.raises(ValidationError, match="model"):
            EmbeddingSettings(id="m", endpoint="http://127.0.0.1:9000/v1", model="x")

    def test_empty_embedding_list_is_rejected(self, tmp_path):
        message = _resolve_error(tmp_path, "embedding: []\n")
        assert "embedding must list at least one entry" in message
        with pytest.raises(ValidationError, match="embedding must list at least one entry"):
            EngramSettings(embedding=())

    def test_one_bad_entry_yields_no_false_empty_list_error(self, tmp_path):
        message = _resolve_error(
            tmp_path,
            "embedding:\n  - id: ok\n    endpoint: http://127.0.0.1:9000/v1\n"
            "  - id: bad\n    endpoint: http://192.168.1.2:9000/v1\n",
        )
        assert _entry_error("http://192.168.1.2:9000/v1", "bad") in message
        assert "at least 1 item" not in message
        assert "embedding must list at least one entry" not in message

    def test_pin_not_in_shortlist_is_rejected(self, tmp_path):
        near_miss = "Qwen/Qwen3-Embedding-0.6B-GGUF"
        message = _resolve_error(tmp_path, f"pinned_id: {near_miss}\n")
        assert f"pinned_id {near_miss!r} is not in the embedding shortlist" in message
        with pytest.raises(ValidationError, match="is not in the embedding shortlist"):
            EngramSettings(embedding=(EmbeddingSettings(id="a", endpoint="http://127.0.0.1:9000/v1"),), pinned_id=QWEN)

    def test_failed_resolve_does_not_leave_the_pin_check_off(self, tmp_path):
        _resolve_error(tmp_path, "embedding: []\n")
        with pytest.raises(ValidationError, match="is not in the embedding shortlist"):
            EngramSettings(embedding=(EmbeddingSettings(id="a", endpoint="http://127.0.0.1:9000/v1"),), pinned_id=QWEN)

    def test_pin_in_a_custom_shortlist_is_accepted(self):
        settings = EngramSettings(
            embedding=(
                EmbeddingSettings(id="a", endpoint="http://127.0.0.1:9000/v1"),
                EmbeddingSettings(id="b", endpoint="http://127.0.0.1:9001/v1"),
            ),
            pinned_id="a",
        )
        assert settings.pinned_id == "a"


class TestPackValidation:
    @pytest.mark.parametrize("name", PACK_FIELDS)
    @pytest.mark.parametrize("value", ["true", "0", "-5", "'1000'", "1000.0"])
    def test_rejects_non_positive_integer_cap_naming_the_field(self, tmp_path, name, value):
        message = _resolve_error(tmp_path, f"pack:\n  {name}: {value}\n")
        assert f"pack.{name} must be a positive integer" in message
        assert "hidden" not in message
        assert "\n" not in message

    @pytest.mark.parametrize("value", [True, 0, -1, "1000", 1000.0])
    def test_direct_construction_rejects_non_positive_integer_cap(self, value):
        with pytest.raises(ValidationError, match="pack.reuse_cap_tokens must be a positive integer"):
            PackSettings(reuse_cap_tokens=value)

    def test_section_sum_above_hard_cap_is_rejected_at_the_exact_boundary(self):
        with pytest.raises(ValidationError) as exc:
            PackSettings(hard_cap_tokens=3000)
        found = re.search(
            r"pack section caps plus framing overhead \((\d+)\) exceed hard_cap_tokens \(3000\)", str(exc.value)
        )
        assert found is not None
        section_sum = int(found.group(1))
        assert section_sum == 1400 + 1000 + 1000 + 500 + FRAMING_OVERHEAD_TOKENS
        assert PackSettings(hard_cap_tokens=section_sum).hard_cap_tokens == section_sum
        with pytest.raises(ValidationError, match=rf"exceed hard_cap_tokens \({section_sum - 1}\)"):
            PackSettings(hard_cap_tokens=section_sum - 1)

    @pytest.mark.parametrize("name", ["reuse_cap_tokens", "findings_cap_tokens"])
    def test_one_oversized_section_alone_breaks_the_hard_cap(self, name):
        caps = {"similar_cap_tokens": 400, "reuse_cap_tokens": 300, "findings_cap_tokens": 200, "prose_cap_tokens": 100}
        caps[name] += 1000
        section_sum = sum(caps.values()) + FRAMING_OVERHEAD_TOKENS
        with pytest.raises(ValidationError) as exc:
            PackSettings(hard_cap_tokens=2000, **caps)
        assert f"pack section caps plus framing overhead ({section_sum}) exceed hard_cap_tokens (2000)" in str(
            exc.value
        )
        assert PackSettings(hard_cap_tokens=section_sum, **caps).to_budget() == PackBudget(
            hard_cap_tokens=section_sum, **caps
        )

    def test_smaller_sections_fit_a_smaller_hard_cap(self):
        pack = PackSettings(
            hard_cap_tokens=2000,
            similar_cap_tokens=400,
            reuse_cap_tokens=300,
            findings_cap_tokens=200,
            prose_cap_tokens=100,
        )
        assert pack.to_budget() == PackBudget(
            hard_cap_tokens=2000,
            similar_cap_tokens=400,
            reuse_cap_tokens=300,
            findings_cap_tokens=200,
            prose_cap_tokens=100,
        )

    def test_unknown_pack_key_is_rejected(self, tmp_path):
        message = _resolve_error(tmp_path, "pack:\n  hard_cap_token: 4000\n")
        assert "hard_cap_token" in message


class TestTranscriptValidation:
    @pytest.mark.parametrize("value", [True, "10", 10.0])
    def test_rejects_non_integer_in_flight_seconds(self, value):
        with pytest.raises(ValidationError, match="transcripts.in_flight_seconds must be a positive integer"):
            TranscriptSettings(in_flight_seconds=value)

    def test_rejects_non_integer_in_flight_seconds_from_yaml(self, tmp_path):
        message = _resolve_error(tmp_path, "transcripts:\n  in_flight_seconds: '10'\n")
        assert "transcripts.in_flight_seconds must be a positive integer" in message

    @pytest.mark.parametrize("value", [0, -3])
    def test_rejects_non_positive_in_flight_seconds(self, value):
        with pytest.raises(ValidationError, match="in_flight_seconds"):
            TranscriptSettings(in_flight_seconds=value)

    def test_accepts_positive_in_flight_seconds(self):
        assert TranscriptSettings(in_flight_seconds=1).in_flight_seconds == 1
        assert TranscriptSettings(in_flight_seconds=900).in_flight_seconds == 900

    def test_valid_error_patterns_are_kept_in_order(self):
        settings = TranscriptSettings(error_patterns=["Traceback", r"exit code [1-9]"])
        assert settings.error_patterns == ("Traceback", r"exit code [1-9]")
        assert TranscriptSettings(error_patterns=[]).error_patterns == ()

    def test_unset_error_patterns_stay_none(self):
        assert TranscriptSettings().error_patterns is None
        assert EngramSettings().transcripts.error_patterns is None

    @pytest.mark.parametrize(
        ("patterns", "bad"),
        [(["Traceback", "[unclosed", "ok"], "[unclosed"), (["bad(", "ok"], "bad("), (["bad("], "bad(")],
    )
    def test_invalid_regex_at_any_position_is_named_in_the_error(self, patterns, bad):
        with pytest.raises(ValidationError) as exc:
            TranscriptSettings(error_patterns=patterns)
        assert f"invalid regex in transcripts.error_patterns: {bad!r}" in str(exc.value)

    def test_invalid_regex_is_named_in_the_error(self, tmp_path):
        message = _resolve_error(tmp_path, "transcripts:\n  error_patterns: ['fine', 'bad(']\n")
        assert "invalid regex in transcripts.error_patterns: 'bad('" in message
        assert "'fine'" not in message


class TestResolveErrors:
    def test_unknown_top_level_key_is_rejected(self, tmp_path):
        message = _resolve_error(tmp_path, f"pinned_ids: {QWEN}\n")
        assert "pinned_ids" in message

    def test_multi_error_yaml_yields_one_line(self, tmp_path):
        message = _resolve_error(
            tmp_path,
            "transcripts:\n  in_flight_seconds: '10'\npack:\n  prose_cap_tokens: 0\n",
        )
        assert "\n" not in message
        assert "transcripts.in_flight_seconds must be a positive integer" in message
        assert "pack.prose_cap_tokens must be a positive integer" in message

    def test_yaml_syntax_error_is_one_line_settings_error(self, tmp_path):
        message = _resolve_error(tmp_path, "pack: [unclosed\n")
        assert "\n" not in message
        assert "buvis-engram.yaml" in message

    def test_error_classes_are_value_errors(self):
        assert issubclass(EngramSettingsError, ValueError)
        assert issubclass(LegacyConfigError, EngramSettingsError)


class TestLegacyDetection:
    def _legacy_toml(self, home: Path) -> Path:
        return _write(home / ".local" / "share" / "engram" / "config.toml", "[pinned]\nid = 'x'\n")

    def test_legacy_toml_alone_raises_one_line_legacy_error(self, home):
        legacy = self._legacy_toml(home)
        settings, legacy_only = resolve_settings()
        assert legacy_only is True
        assert settings.legacy_config_path == legacy
        with pytest.raises(LegacyConfigError) as exc:
            load_settings()
        assert str(exc.value) == (
            f"legacy config {legacy} found and no Engram YAML applies; "
            "run an engram operator command to print the YAML equivalent"
        )

    def test_yaml_setting_an_engram_field_suppresses_legacy_error(self, home):
        self._legacy_toml(home)
        _write(home / ".config" / "buvis" / "buvis-engram.yaml", f"pinned_id: {NOMIC}\n")
        settings, legacy_only = resolve_settings()
        assert legacy_only is False
        assert load_settings().pinned_id == NOMIC
        assert settings.pinned_id == NOMIC

    @pytest.mark.parametrize("field", ENGRAM_FIELDS)
    def test_yaml_setting_any_single_engram_field_suppresses_legacy_error(self, home, field):
        legacy = self._legacy_toml(home)
        yaml_by_field = {
            "embedding": "embedding:\n  - id: m\n    endpoint: 'http://127.0.0.1:9000/v1'\n",
            "pinned_id": f"pinned_id: {NOMIC}\n",
            "code": "code:\n  exclude_globs: ['x/**']\n",
            "transcripts": "transcripts:\n  in_flight_seconds: 30\n",
            "pack": "pack:\n  hard_cap_tokens: 4500\n",
            # Same directory as the legacy TOML, so only the YAML source can clear legacy_only.
            "data_dir": f"data_dir: '{legacy.parent}'\n",
        }
        assert set(yaml_by_field) == set(ENGRAM_FIELDS)
        _write(home / ".config" / "buvis" / "buvis-engram.yaml", yaml_by_field[field])
        settings, legacy_only = resolve_settings()
        assert settings.legacy_config_path == legacy
        assert legacy_only is False
        assert load_settings() == settings

    def test_yaml_with_only_global_keys_still_counts_as_legacy_only(self, home, tmp_path):
        self._legacy_toml(home)
        config = _write(tmp_path / "buvis-engram.yaml", "debug: true\n")
        settings, legacy_only = resolve_settings(config)
        assert settings.debug is True
        assert legacy_only is True
        with pytest.raises(LegacyConfigError):
            load_settings(config)

    def test_env_alone_does_not_suppress_legacy_detection(self, home, monkeypatch):
        self._legacy_toml(home)
        monkeypatch.setenv("BUVIS_ENGRAM_PINNED_ID", QWEN)
        _, legacy_only = resolve_settings()
        assert legacy_only is True

    def test_no_legacy_toml_and_no_yaml_is_not_legacy_only(self, home):
        settings, legacy_only = resolve_settings()
        assert legacy_only is False
        assert load_settings() == settings

    def test_legacy_toml_under_env_data_dir_is_detected(self, tmp_path, monkeypatch):
        data_dir = tmp_path / "custom-data"
        legacy = _write(data_dir / "config.toml", "")
        monkeypatch.setenv("BUVIS_ENGRAM_DATA_DIR", str(data_dir))
        with pytest.raises(LegacyConfigError, match=re.escape(str(legacy))):
            load_settings()


class TestLoadConfig:
    def test_load_config_matches_the_standalone_engram_config(self, home, tmp_path):
        config = _write(
            tmp_path / "buvis-engram.yaml",
            "embedding:\n"
            "  - id: model-a\n    endpoint: http://127.0.0.1:9101/v1\n"
            "  - id: model-b\n    endpoint: http://127.0.0.1:9102/v1\n"
            "pinned_id: model-a\n"
            "code:\n  exclude_globs: ['dist/**', 'node_modules/**']\n"
            "pack:\n  hard_cap_tokens: 3850\n  prose_cap_tokens: 300\n",
        )
        cfg = load_config(load_settings(config))
        expected = EngramConfig(
            embeddings=[
                EmbeddingEntry(id="model-a", endpoint="http://127.0.0.1:9101/v1"),
                EmbeddingEntry(id="model-b", endpoint="http://127.0.0.1:9102/v1"),
            ],
            pinned_id="model-a",
            config_path=Path(),
            pack_budget=PackBudget(hard_cap_tokens=3850, prose_cap_tokens=300),
            exclude_globs=("dist/**", "node_modules/**"),
        )
        assert dataclasses.replace(cfg, config_path=Path()) == dataclasses.replace(expected, config_path=Path())
        assert cfg.config_path == home / ".config" / "buvis" / "buvis-engram.yaml"

    def test_load_config_defaults_use_the_default_shortlist(self, home):
        cfg = load_config(EngramSettings())
        assert [(e.id, e.endpoint) for e in cfg.embeddings] == list(DEFAULT_EMBEDDINGS)
        assert cfg.pinned_id is None
        assert cfg.pack_budget == PackBudget()
        assert tuple(cfg.exclude_globs) == ()

    def test_load_config_without_settings_reads_the_discovered_yaml(self, home):
        _write(home / ".config" / "buvis" / "buvis-engram.yaml", f"pinned_id: {BGE}\n")
        assert load_config().pinned_id == BGE

    def test_load_config_without_settings_surfaces_legacy_error(self, home):
        _write(home / ".local" / "share" / "engram" / "config.toml", "")
        with pytest.raises(LegacyConfigError):
            load_config()


class TestLoadCorpusSettings:
    def test_returns_exclude_globs_and_in_flight_seconds(self, tmp_path):
        config = _write(
            tmp_path / "buvis-engram.yaml",
            "code:\n  exclude_globs: ['a/**', 'b.txt']\ntranscripts:\n  in_flight_seconds: 42\n",
        )
        assert load_corpus_settings(load_settings(config)) == (("a/**", "b.txt"), 42)

    def test_defaults_are_no_globs_and_600_seconds(self):
        assert load_corpus_settings(EngramSettings()) == ((), 600)

    def test_without_settings_reads_the_discovered_yaml(self, home):
        _write(
            home / ".config" / "buvis" / "buvis-engram.yaml",
            "code:\n  exclude_globs: ['x/**']\ntranscripts:\n  in_flight_seconds: 7\n",
        )
        assert load_corpus_settings() == (("x/**",), 7)

    def test_code_settings_keep_globs_in_order(self):
        assert CodeSettings(exclude_globs=["z", "a"]).exclude_globs == ("z", "a")
        assert CodeSettings().exclude_globs == ()


class TestWritesNoFile:
    def test_resolving_with_empty_home_creates_no_file(self, home, tmp_path):
        settings, legacy_only = resolve_settings()
        assert legacy_only is False
        load_settings()
        load_config()
        load_config(settings)
        load_corpus_settings()
        canonical_config_path()
        assert list(home.rglob("*")) == []
        assert not (tmp_path / "env-home").exists()
