"""Edge cases from the PRD 00196 review: errors stay one line, the store path stays absolute."""

from __future__ import annotations

import pytest
from engram.settings import EngramSettingsError, legacy_yaml, load_settings, resolve_settings

SHORTLIST_TOML = '[[embedding]]\nid = "m/a"\nendpoint = "http://127.0.0.1:9201/v1"\n'


def _write_yaml(tmp_path, text):
    path = tmp_path / "buvis-engram.yaml"
    path.write_text(text)
    return path


def _error(config):
    with pytest.raises(EngramSettingsError) as exc_info:
        resolve_settings(config)
    message = str(exc_info.value)
    assert "\n" not in message
    return message


def test_non_utf8_legacy_toml_raises_the_one_line_migration_error(tmp_path):
    toml_path = tmp_path / "config.toml"
    toml_path.write_bytes(b'[pinned]\nid = "\xff"\n')

    with pytest.raises(EngramSettingsError) as exc_info:
        legacy_yaml(toml_path)

    message = str(exc_info.value)
    assert message.startswith(f"{toml_path}: invalid legacy config: ")
    assert "\n" not in message


def test_oversized_regex_repeat_count_is_a_settings_error_naming_the_pattern(tmp_path):
    pattern = "a{99999999999999999999}"
    message = _error(_write_yaml(tmp_path, f"transcripts:\n  error_patterns: ['{pattern}']\n"))

    assert pattern in message
    assert "error_patterns" in message


@pytest.mark.parametrize("value", ["''", "relative/store", "."], ids=["empty", "relative", "dot"])
def test_data_dir_that_is_not_absolute_is_rejected(tmp_path, value):
    message = _error(_write_yaml(tmp_path, f"data_dir: {value}\n"))

    assert "data_dir must be an absolute path" in message


def test_empty_data_dir_from_the_environment_is_rejected(monkeypatch):
    monkeypatch.setenv("BUVIS_ENGRAM_DATA_DIR", "")

    assert "data_dir must be an absolute path" in _error(None)


def test_validation_error_message_drops_the_library_header(tmp_path):
    message = _error(_write_yaml(tmp_path, "transcripts:\n  in_flight_seconds: 0\n"))

    assert "Configuration validation failed" not in message
    assert not message.startswith(";")
    assert "in_flight_seconds" in message


def test_unknown_legacy_key_with_dollar_brace_keeps_the_preview_loadable(tmp_path):
    toml_path = tmp_path / "config.toml"
    toml_path.write_text('"${ENGRAM_TEST_UNSET_VARIABLE}" = 1\n' + SHORTLIST_TOML)

    text = legacy_yaml(toml_path)

    assert text.splitlines()[0] == "# not carried over (unknown to engram): $${ENGRAM_TEST_UNSET_VARIABLE}"
    settings, _ = resolve_settings(_write_yaml(tmp_path, text))
    assert [entry.id for entry in settings.embedding] == ["m/a"]


def test_invalid_embedding_block_stops_a_corpus_only_reader(tmp_path):
    # Settings are validated as a whole: a command that reads only code and
    # transcripts still fails on an invalid embedding entry (documented).
    config = _write_yaml(
        tmp_path,
        "embedding:\n  - id: m/a\n    endpoint: http://example.com:9201/v1\ncode:\n  exclude_globs: ['vendor/**']\n",
    )

    with pytest.raises(EngramSettingsError, match="loopback"):
        load_settings(config)
