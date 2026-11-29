import argparse
import json
import os
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
import tomllib
from engram import cli, client, mcp_server, settings, store, symbols, transcripts
from engram.client import Vector
from engram.store import Chunk, ChunkWithVector, Scope, open_store

HIT_TOKEN = "ZORK-7731"
NEAR_MISS_TOKEN = "ZORK-773"
HIT_REGEX = r"ZORK-\d{4}\b"
TWO_YAML_PATTERNS = ["NOPE_FIRST", HIT_REGEX]
TRACEBACK = 'Traceback (most recent call last):\n  File "x.py"\nKeyError'
SIX_PATTERNS = ["SIX_A", "SIX_B", "SIX_C", "SIX_D", "SIX_E", "SIX_F"]
PIN_YAML = """\
embedding:
  - id: probe/model-a
    endpoint: http://127.0.0.1:9131/v1
  - id: probe/model-b
    endpoint: http://127.0.0.1:9132/v1
pinned_id: probe/model-b
"""


def write_yaml(text: str) -> Path:
    path = Path.home() / ".config" / "buvis" / "buvis-engram.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def write_error_patterns(patterns: list[str]) -> Path:
    return write_yaml(f"transcripts:\n  error_patterns: {json.dumps(patterns)}\n")


def write_tool_result_transcript(path: Path, tool_output: str) -> Path:
    records = [
        {"type": "user", "message": {"role": "user", "content": "run the tests"}},
        {
            "type": "assistant",
            "message": {
                "role": "assistant",
                "content": [{"type": "tool_result", "content": tool_output}],
            },
        },
    ]
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n")
    return path


def add_chunk(db, path, *, corpus="code") -> Chunk:
    chunk = Chunk(corpus, "a", "function", str(path), "Function exact", "body", 1, 2, "old-hash", 1)
    db.upsert_chunks([ChunkWithVector(chunk, Vector([1.0, 0.0], "test", 2))])
    return chunk


# --- _load_error_patterns: defaults ---


def test_error_patterns_default_when_no_config_exists():
    assert not (Path.home() / ".config" / "buvis" / "buvis-engram.yaml").exists()

    patterns = transcripts._load_error_patterns()

    assert patterns == transcripts.DEFAULT_ERROR_PATTERNS
    assert len(transcripts.DEFAULT_ERROR_PATTERNS) > 1


def test_error_patterns_default_when_yaml_omits_error_patterns():
    write_yaml("transcripts:\n  in_flight_seconds: 300\n")
    legacy = Path.home() / ".local" / "share" / "engram" / "config.toml"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text('[transcripts]\nerror_patterns = ["LEGACY"]\n')

    patterns = transcripts._load_error_patterns()

    assert patterns == transcripts.DEFAULT_ERROR_PATTERNS
    assert "LEGACY" not in patterns


# --- _load_error_patterns: YAML values ---


def test_error_patterns_come_from_yaml_as_ordered_list():
    write_error_patterns(["CUSTOM_A", "CUSTOM_B"])

    patterns = transcripts._load_error_patterns()

    assert isinstance(patterns, list)
    assert patterns == ["CUSTOM_A", "CUSTOM_B"]


def test_error_patterns_keep_every_yaml_entry_in_order():
    write_error_patterns(SIX_PATTERNS)

    patterns = transcripts._load_error_patterns()

    assert isinstance(patterns, list)
    assert patterns == SIX_PATTERNS


def test_error_patterns_follow_a_different_yaml_value():
    reversed_six = [p.replace("SIX", "OTHER") for p in reversed(SIX_PATTERNS)]
    write_error_patterns(reversed_six)

    assert transcripts._load_error_patterns() == reversed_six


def test_empty_yaml_error_patterns_yield_empty_list_not_defaults():
    write_error_patterns([])

    assert transcripts._load_error_patterns() == []


def test_invalid_regex_raises_and_failed_call_is_not_memoized():
    write_error_patterns(["VALID_ONE", "(unclosed"])

    with pytest.raises(ValueError) as exc_info:
        transcripts._load_error_patterns()

    message = str(exc_info.value)
    assert "(unclosed" in message
    assert "error_patterns" in message

    write_error_patterns(["FIXED_A", "FIXED_B"])

    assert transcripts._load_error_patterns() == ["FIXED_A", "FIXED_B"]


def test_error_patterns_settings_are_loaded_once_per_run(monkeypatch):
    write_error_patterns(["ONCE_A", "ONCE_B"])
    real_load_settings = transcripts.load_settings
    calls = []

    def counting_load_settings(*args, **kwargs):
        calls.append((args, kwargs))
        return real_load_settings(*args, **kwargs)

    monkeypatch.setattr("engram.transcripts.load_settings", counting_load_settings)

    results = [transcripts._load_error_patterns() for _ in range(5)]

    assert len(calls) == 1
    assert results == [["ONCE_A", "ONCE_B"]] * 5


def test_error_patterns_come_from_the_loaded_settings_object(monkeypatch):
    write_error_patterns(["YAML_ONLY_A", "YAML_ONLY_B"])
    crafted = settings.EngramSettings(transcripts=settings.TranscriptSettings(error_patterns=("CRAFTED",)))
    calls = []

    def crafted_load_settings(*args, **kwargs):
        calls.append((args, kwargs))
        return crafted

    monkeypatch.setattr("engram.transcripts.load_settings", crafted_load_settings)

    results = [transcripts._load_error_patterns() for _ in range(3)]

    assert results == [["CRAFTED"]] * 3
    assert len(calls) == 1


# --- chunk() uses YAML patterns when error_patterns is omitted ---


def _covers_tool_result_line(chunks) -> bool:
    return any(c.line_start <= 2 <= c.line_end for c in chunks)


def test_chunk_keeps_tool_result_matching_custom_yaml_pattern(tmp_path):
    tool_output = f"step {HIT_TOKEN} hit"
    assert not any(re.search(p, tool_output) for p in transcripts.DEFAULT_ERROR_PATTERNS)
    hit = write_tool_result_transcript(tmp_path / "hit.jsonl", tool_output)
    miss = write_tool_result_transcript(tmp_path / "miss.jsonl", f"step {NEAR_MISS_TOKEN} hit")
    write_error_patterns(TWO_YAML_PATTERNS)

    hit_chunks = transcripts.chunk(hit, "cellar", "hash-hit")
    miss_chunks = transcripts.chunk(miss, "cellar", "hash-miss")

    assert _covers_tool_result_line(hit_chunks)
    assert hit_chunks == transcripts.chunk(hit, "cellar", "hash-hit", error_patterns=TWO_YAML_PATTERNS)
    assert hit_chunks != transcripts.chunk(hit, "cellar", "hash-hit", error_patterns=transcripts.DEFAULT_ERROR_PATTERNS)
    assert not _covers_tool_result_line(miss_chunks)


def test_chunk_matches_yaml_patterns_case_sensitively(tmp_path):
    lower = write_tool_result_transcript(tmp_path / "lower.jsonl", f"step {HIT_TOKEN.lower()} hit")
    write_error_patterns(TWO_YAML_PATTERNS)

    assert not _covers_tool_result_line(transcripts.chunk(lower, "cellar", "hash-lower"))


def test_chunk_uses_default_patterns_when_no_yaml_exists(tmp_path):
    path = write_tool_result_transcript(tmp_path / "tb.jsonl", TRACEBACK)
    assert not (Path.home() / ".config" / "buvis" / "buvis-engram.yaml").exists()

    assert _covers_tool_result_line(transcripts.chunk(path, "cellar", "h"))


def test_chunk_leaves_default_and_yaml_patterns_unchanged(tmp_path):
    defaults_before = list(transcripts.DEFAULT_ERROR_PATTERNS)
    tb = write_tool_result_transcript(tmp_path / "tb.jsonl", TRACEBACK)
    hit = write_tool_result_transcript(tmp_path / "hit.jsonl", f"step {HIT_TOKEN} hit")
    for _ in range(2):
        transcripts.chunk(tb, "cellar", "h")
    assert list(transcripts.DEFAULT_ERROR_PATTERNS) == defaults_before
    assert transcripts._load_error_patterns() == defaults_before

    write_error_patterns(TWO_YAML_PATTERNS)
    transcripts._load_error_patterns.cache_clear()
    for _ in range(2):
        transcripts.chunk(hit, "cellar", "h")

    assert transcripts._load_error_patterns() == TWO_YAML_PATTERNS
    assert list(transcripts.DEFAULT_ERROR_PATTERNS) == defaults_before


def test_chunk_follows_a_rewritten_yaml_pattern(tmp_path):
    miss = write_tool_result_transcript(tmp_path / "miss.jsonl", f"step {NEAR_MISS_TOKEN} hit")
    write_error_patterns([HIT_TOKEN])
    assert not _covers_tool_result_line(transcripts.chunk(miss, "cellar", "hash-miss"))

    write_error_patterns(["NOPE_FIRST", NEAR_MISS_TOKEN])
    transcripts._load_error_patterns.cache_clear()

    assert _covers_tool_result_line(transcripts.chunk(miss, "cellar", "hash-miss"))


def test_chunk_with_empty_yaml_patterns_drops_default_error_match(tmp_path):
    path = write_tool_result_transcript(tmp_path / "tb.jsonl", TRACEBACK)
    assert _covers_tool_result_line(
        transcripts.chunk(path, "cellar", "h", error_patterns=transcripts.DEFAULT_ERROR_PATTERNS)
    )
    write_error_patterns([])

    assert not _covers_tool_result_line(transcripts.chunk(path, "cellar", "h"))


# --- Store.status reads transcripts.in_flight_seconds from YAML ---


@pytest.mark.parametrize("seconds,in_flight", [(120, False), (300, True)])
def test_status_in_flight_window_comes_from_yaml(tmp_path, monkeypatch, seconds, in_flight):
    write_yaml(f"transcripts:\n  in_flight_seconds: {seconds}\n")
    db = open_store(tmp_path / "db")
    path = tmp_path / "transcript"
    path.write_text("changed")
    os.utime(path, (9800, 9800))
    add_chunk(db, path, corpus="transcripts")
    monkeypatch.setattr("engram.store.time.time", lambda: 10000)

    report = db.status(Scope("portfolio", None)).per_corpus["transcripts"]

    assert report.in_flight_files == ([str(path)] if in_flight else [])
    assert report.stale_files == ([] if in_flight else [str(path)])


@pytest.mark.parametrize("value", ["0", "-1", "true", '"10"'])
def test_status_surfaces_invalid_yaml_in_flight_window(tmp_path, value):
    write_yaml(f"transcripts:\n  in_flight_seconds: {value}\n")
    db = open_store(tmp_path / "db")

    with pytest.raises(ValueError, match="in_flight_seconds"):
        db.status(Scope("portfolio", None))


# --- TOML readers are gone; consumers point at engram.settings ---


@pytest.mark.parametrize(
    "name",
    [
        "load_config",
        "load_corpus_settings",
        "DEFAULT_CONFIG_PATH",
        "tomllib",
        "_DEFAULT_CONFIG_TOML",
        "_build_pack_budget",
        "_corpus_settings",
    ],
)
def test_client_no_longer_exposes_toml_reader(name):
    assert not hasattr(client, name)


def test_client_holds_no_toml_module_under_any_name():
    assert not any(value is tomllib for value in vars(client).values())


@pytest.mark.parametrize("name", ["EngramConfig", "PackBudget", "EmbeddingEntry", "resolve_pinned_entry"])
def test_client_keeps_config_types(name):
    assert hasattr(client, name)


def test_transcripts_no_longer_imports_tomllib():
    assert not hasattr(transcripts, "tomllib")


def test_cli_and_mcp_server_load_config_from_settings():
    assert cli.load_config is settings.load_config
    assert mcp_server.load_config is settings.load_config


def _record_query(monkeypatch, module) -> list:
    received = []

    def recording_query(store, config, text, scope, **kwargs):
        received.append(config)
        return []

    monkeypatch.setattr(module, "query", recording_query)
    monkeypatch.setattr(module, "open_store", lambda *a, **k: SimpleNamespace(conn=SimpleNamespace(close=lambda: None)))
    return received


def _assert_yaml_pinned_config(received) -> None:
    assert len(received) == 1
    config = received[0]
    assert config.pinned_id == "probe/model-b"
    assert [e.id for e in config.embeddings] == ["probe/model-a", "probe/model-b"]
    assert list(Path.home().rglob("config.toml")) == []


def test_cli_query_uses_yaml_shortlist_and_writes_no_toml(monkeypatch):
    write_yaml(PIN_YAML)
    received = _record_query(monkeypatch, cli)

    rc = cli._run_query(argparse.Namespace(scope="portfolio", text="x", k=5, corpus=None))

    assert rc == 0
    _assert_yaml_pinned_config(received)


def test_mcp_search_uses_yaml_shortlist_and_writes_no_toml(monkeypatch):
    write_yaml(PIN_YAML)
    received = _record_query(monkeypatch, mcp_server)

    assert mcp_server.search_pointers("x", "portfolio", 5) == []

    _assert_yaml_pinned_config(received)


def test_store_and_symbols_load_corpus_settings_from_settings():
    assert store.load_corpus_settings is settings.load_corpus_settings
    assert symbols.load_corpus_settings is settings.load_corpus_settings
