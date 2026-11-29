import io
import json
import os
import shlex
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
import yaml
from engram import cli, settings, transcripts
from engram.client import EmbeddingEntry, EngramConfig, PackBudget
from engram.settings import EngramSettingsError

PRODUCTION_TOML = r"""[[embedding]]
id = "Qwen/Qwen3-Embedding-0.6B-GGUF:Q8_0"
endpoint = "http://127.0.0.1:8081/v1"

[[embedding]]
id = "nomic-ai/nomic-embed-text-v1.5-GGUF:Q8_0"
endpoint = "http://127.0.0.1:8082/v1"

[[embedding]]
id = "ggml-org/bge-m3-Q8_0-GGUF:Q8_0"
endpoint = "http://127.0.0.1:8083/v1"

[pinned]
id = "ggml-org/bge-m3-Q8_0-GGUF:Q8_0"

[transcripts]
error_patterns = [
    "Traceback \\(most recent call last\\)",
    "panic:",
    "\\bERROR\\b",
    "\\bFAIL\\b",
    "exit code [1-9]",
]
"""
PRODUCTION_EMBEDDINGS = [
    ("Qwen/Qwen3-Embedding-0.6B-GGUF:Q8_0", "http://127.0.0.1:8081/v1"),
    ("nomic-ai/nomic-embed-text-v1.5-GGUF:Q8_0", "http://127.0.0.1:8082/v1"),
    ("ggml-org/bge-m3-Q8_0-GGUF:Q8_0", "http://127.0.0.1:8083/v1"),
]
PRODUCTION_PIN = "ggml-org/bge-m3-Q8_0-GGUF:Q8_0"
PRODUCTION_PATTERNS = [
    r"Traceback \(most recent call last\)",
    "panic:",
    r"\bERROR\b",
    r"\bFAIL\b",
    "exit code [1-9]",
]
SMALL_TOML = """[[embedding]]
id = "probe/solo"
endpoint = "http://127.0.0.1:9301/v1"

[code]
exclude_globs = ["dist/**"]
"""
CODE_AND_FULL_PACK = """
[code]
exclude_globs = ["*.min.js", "vendor/**"]

[pack]
hard_cap_tokens = 6000
similar_cap_tokens = 2000
reuse_cap_tokens = 1200
findings_cap_tokens = 1100
prose_cap_tokens = 600
"""
EMPTY_CODE_AND_PARTIAL_PACK = """
[code]
exclude_globs = []

[pack]
hard_cap_tokens = 5000
prose_cap_tokens = 300
"""
FULL_PACK = {
    "hard_cap_tokens": 6000,
    "similar_cap_tokens": 2000,
    "reuse_cap_tokens": 1200,
    "findings_cap_tokens": 1100,
    "prose_cap_tokens": 600,
}
PARTIAL_PACK = {"hard_cap_tokens": 5000, "prose_cap_tokens": 300}
FIXED_KEYS = ["embedding", "pinned_id", "code", "transcripts", "pack"]
EXPECTED_NOTE = (
    "engram: {path} is the old config format and no Engram YAML applies; "
    "save the YAML above as ~/.config/buvis/buvis-engram.yaml"
)
TWO_ERROR_YAML = "transcripts:\n  in_flight_seconds: 0\npack:\n  prose_cap_tokens: -1\n"


def legacy_path(data_dir: Path | None = None) -> Path:
    return (data_dir or Path.home() / ".local" / "share" / "engram") / "config.toml"


def write_legacy(text: str, data_dir: Path | None = None) -> Path:
    path = legacy_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def write_engram_yaml(text: str) -> Path:
    path = Path.home() / ".config" / "buvis" / "buvis-engram.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def home_tree() -> dict[Path, bytes | None]:
    root = Path.home()
    return {p.relative_to(root): (p.read_bytes() if p.is_file() else None) for p in root.rglob("*")}


def dump(mapping: dict) -> str:
    return yaml.safe_dump(mapping, sort_keys=False, allow_unicode=True)


def production_mapping(code_globs: list[str], pack: dict[str, int]) -> dict:
    return {
        "embedding": [{"id": i, "endpoint": e} for i, e in PRODUCTION_EMBEDDINGS],
        "pinned_id": PRODUCTION_PIN,
        "code": {"exclude_globs": code_globs},
        "transcripts": {"error_patterns": PRODUCTION_PATTERNS},
        "pack": pack,
    }


def one_line_message(exc: BaseException) -> str:
    message = str(exc)
    assert message
    assert "\n" not in message
    return message


# --- legacy_yaml: production equivalence ---


@pytest.mark.parametrize(
    ("extra_toml", "code_globs", "pack", "budget"),
    [
        (CODE_AND_FULL_PACK, ["*.min.js", "vendor/**"], FULL_PACK, PackBudget(**FULL_PACK)),
        (
            EMPTY_CODE_AND_PARTIAL_PACK,
            [],
            PARTIAL_PACK,
            PackBudget(
                hard_cap_tokens=5000,
                similar_cap_tokens=1400,
                reuse_cap_tokens=1000,
                findings_cap_tokens=1000,
                prose_cap_tokens=300,
            ),
        ),
    ],
)
def test_production_toml_converts_to_yaml_with_the_same_engram_config(tmp_path, extra_toml, code_globs, pack, budget):
    toml_path = write_legacy(PRODUCTION_TOML + extra_toml)

    text = settings.legacy_yaml(toml_path)

    assert text == dump(production_mapping(code_globs, pack))
    yaml_file = tmp_path / "buvis-engram.yaml"
    yaml_file.write_text(text, encoding="utf-8")
    resolved, legacy_only = settings.resolve_settings(config_path=yaml_file)
    assert legacy_only is False
    expected = EngramConfig(
        embeddings=[EmbeddingEntry(id=i, endpoint=e) for i, e in PRODUCTION_EMBEDDINGS],
        pinned_id=PRODUCTION_PIN,
        config_path=Path(),
        pack_budget=budget,
        exclude_globs=tuple(code_globs),
    )
    assert replace(settings.load_config(resolved), config_path=Path()) == expected


def test_production_error_patterns_survive_conversion_into_canonical_yaml():
    toml_path = write_legacy(PRODUCTION_TOML)
    write_engram_yaml(settings.legacy_yaml(toml_path))
    transcripts._load_error_patterns.cache_clear()

    assert transcripts._load_error_patterns() == PRODUCTION_PATTERNS


def test_dollar_brace_patterns_round_trip_without_env_substitution(monkeypatch):
    monkeypatch.setenv("HOME", "/substituted-home")
    monkeypatch.setenv("PWD", "/substituted-pwd")
    patterns = ["cd ${HOME}/build", "fail in ${PWD}", r"exit \$1"]
    toml_path = write_legacy("[transcripts]\nerror_patterns = " + json.dumps(patterns) + "\n")

    text = settings.legacy_yaml(toml_path)

    assert "$${HOME}" in text
    assert "$${PWD}" in text
    assert text.count("${") == 2
    assert "/substituted-" not in text
    write_engram_yaml(text)
    transcripts._load_error_patterns.cache_clear()
    assert transcripts._load_error_patterns() == patterns


# --- legacy_yaml: key order and the unknown-keys comment ---

ALL_KEYS_TOML = """alpha = 1

[pack]
hard_cap_tokens = 7000

[transcripts]
in_flight_seconds = 450
error_patterns = ["chyba: přerušeno", "E2"]

[code]
exclude_globs = []

[pinned]
id = "m/b"

[[embedding]]
id = "m/a"
endpoint = "http://127.0.0.1:9201/v1"

[[embedding]]
id = "m/b"
endpoint = "http://127.0.0.1:9202/v1"

[embeddings]
id = "m/c"

[zeta]
on = true
"""


def test_output_uses_fixed_key_order_and_names_unknown_keys_in_one_comment():
    toml_path = write_legacy(ALL_KEYS_TOML)
    before = home_tree()

    text = settings.legacy_yaml(toml_path)

    head, _, body = text.partition("\n")
    assert head == "# not carried over (unknown to engram): alpha, embeddings, zeta"
    assert body == dump(
        {
            "embedding": [
                {"id": "m/a", "endpoint": "http://127.0.0.1:9201/v1"},
                {"id": "m/b", "endpoint": "http://127.0.0.1:9202/v1"},
            ],
            "pinned_id": "m/b",
            "code": {"exclude_globs": []},
            "transcripts": {"in_flight_seconds": 450, "error_patterns": ["chyba: přerušeno", "E2"]},
            "pack": {"hard_cap_tokens": 7000},
        }
    )
    assert "přerušeno" in body
    assert list(yaml.safe_load(text)) == FIXED_KEYS
    assert home_tree() == before


@pytest.mark.parametrize(
    ("toml_text", "keys"),
    [
        (PRODUCTION_TOML, ["embedding", "pinned_id", "transcripts"]),
        (SMALL_TOML, ["embedding", "code"]),
        ('[pinned]\nid = ""\n\n[code]\nexclude_globs = ["a/**"]\n', ["code"]),
    ],
)
def test_known_keys_only_produce_no_comment_and_only_present_keys(toml_text, keys):
    text = settings.legacy_yaml(write_legacy(toml_text))

    assert not any(line.startswith("#") for line in text.splitlines())
    assert list(yaml.safe_load(text)) == keys


# --- legacy_yaml: errors ---


def test_malformed_toml_raises_one_line_invalid_legacy_config():
    toml_path = write_legacy("[[embedding]\nid = 'x'\n")

    with pytest.raises(EngramSettingsError) as exc_info:
        settings.legacy_yaml(toml_path)

    assert one_line_message(exc_info.value).startswith(f"{toml_path}: invalid legacy config: ")


def test_unreadable_toml_raises_one_line_invalid_legacy_config(tmp_path):
    missing = tmp_path / "gone" / "config.toml"

    with pytest.raises(EngramSettingsError) as exc_info:
        settings.legacy_yaml(missing)

    assert one_line_message(exc_info.value).startswith(f"{missing}: invalid legacy config: ")
    assert not missing.exists()


WRONG_SHAPES = [
    'embedding = "x"\n',
    '[[embedding]]\nid = "m/a"\n',
    'pinned = "x"\n',
    '[[embedding]]\nid = "m/a"\nendpoint = "http://127.0.0.1:9201/v1"\nweight = 2\n',
    '[transcripts]\nerror_patterns = "Traceback"\n',
    '[pinned]\nid = "nope/model"\n',
    "[pack]\nhard_cap_tokens = 10\n",
    '[[embedding]]\nid = "m/a"\nendpoint = "http://example.com:80/v1"\n',
]


@pytest.mark.parametrize("toml_text", WRONG_SHAPES)
def test_wrong_shaped_toml_raises_one_line_invalid_legacy_config(toml_text):
    toml_path = write_legacy(toml_text)

    with pytest.raises(EngramSettingsError) as exc_info:
        settings.legacy_yaml(toml_path)

    assert one_line_message(exc_info.value).startswith(f"{toml_path}: invalid legacy config: ")


EMPTY_MAPPINGS = [
    "",
    "# only a comment\n",
    'color = "blue"\n\n[extra]\nk = 1\n',
    '[pinned]\nid = ""\n',
]


@pytest.mark.parametrize("toml_text", EMPTY_MAPPINGS)
def test_toml_with_nothing_to_carry_over_raises_naming_the_yaml_path(toml_text):
    toml_path = write_legacy(toml_text)

    with pytest.raises(EngramSettingsError) as exc_info:
        settings.legacy_yaml(toml_path)

    assert "~/.config/buvis/buvis-engram.yaml" in one_line_message(exc_info.value)


# --- legacy_preview ---


def test_legacy_preview_returns_path_and_yaml_only_when_toml_is_the_only_config(tmp_path):
    assert settings.legacy_preview() is None

    toml_path = write_legacy(PRODUCTION_TOML)
    assert settings.legacy_preview() == (toml_path, settings.legacy_yaml(toml_path))

    yaml_file = tmp_path / "buvis-engram.yaml"
    yaml_file.write_text("transcripts:\n  in_flight_seconds: 300\n", encoding="utf-8")
    assert settings.legacy_preview(config_path=yaml_file) is None
    assert settings.legacy_preview() == (toml_path, settings.legacy_yaml(toml_path))


def test_legacy_preview_reads_the_toml_from_the_configured_data_dir(tmp_path, monkeypatch):
    write_legacy(PRODUCTION_TOML)
    alt = write_legacy(SMALL_TOML, tmp_path / "alt")
    monkeypatch.setenv("BUVIS_ENGRAM_DATA_DIR", str(alt.parent))

    preview = settings.legacy_preview()

    assert preview == (alt, settings.legacy_yaml(alt))
    assert "probe/solo" in preview[1]
    assert PRODUCTION_PIN not in preview[1]


def test_legacy_preview_is_none_when_engram_yaml_sets_a_field():
    write_legacy(PRODUCTION_TOML)
    write_engram_yaml("transcripts:\n  in_flight_seconds: 300\n")

    assert settings.legacy_preview() is None


# --- cli operator gate ---


def test_operator_gate_constants_match_the_contract():
    assert frozenset({"query", "index", "lookup", "status", "harvest", "pack", "memory"}) == cli.OPERATOR_COMMANDS
    assert cli.LEGACY_NOTE == EXPECTED_NOTE


@pytest.mark.parametrize(
    ("argv", "toml_text"),
    [
        (["status"], PRODUCTION_TOML),
        (["query", "--scope", "portfolio", "x"], SMALL_TOML),
        (["memory", "check", "."], PRODUCTION_TOML),
        (["lookup", "--name", "exact", "--scope", "portfolio"], SMALL_TOML),
        (["pack", "--cycle", "cyc1"], PRODUCTION_TOML),
        (["harvest", "a.md"], SMALL_TOML),
        (["index", "--scope", "portfolio"], PRODUCTION_TOML),
    ],
)
def test_operator_command_prints_preview_and_exits_1_without_touching_files(capsys, argv, toml_text):
    toml_path = write_legacy(toml_text)
    original = toml_path.read_bytes()
    expected_yaml = settings.legacy_yaml(toml_path)
    before = home_tree()

    code = cli.main(argv)

    captured = capsys.readouterr()
    assert code == 1
    assert captured.out == expected_yaml
    assert yaml.safe_load(captured.out) == yaml.safe_load(expected_yaml)
    assert captured.err == EXPECTED_NOTE.format(path=toml_path) + "\n"
    assert toml_path.read_bytes() == original
    assert not (toml_path.parent / "engram.db").exists()
    assert home_tree() == before


def test_gate_runs_before_command_argument_checks(capsys):
    toml_path = write_legacy(PRODUCTION_TOML)

    code = cli.main(["index", "--rebuild", "--scope", "portfolio"])

    captured = capsys.readouterr()
    assert code == 1
    assert captured.out == settings.legacy_yaml(toml_path)
    assert captured.err == EXPECTED_NOTE.format(path=toml_path) + "\n"


class _StoreReached(Exception):
    pass


def test_engram_yaml_takes_precedence_over_the_preview(monkeypatch, capsys):
    write_legacy(PRODUCTION_TOML)
    write_engram_yaml("transcripts:\n  in_flight_seconds: 300\n")
    opened = []

    def refuse_store(*args, **kwargs):
        opened.append(args)
        raise _StoreReached

    monkeypatch.setattr("engram.cli.open_store", refuse_store)

    with pytest.raises(_StoreReached):
        cli.main(["status", "--scope", "portfolio"])

    captured = capsys.readouterr()
    assert opened
    assert "pinned_id" not in captured.out
    assert "old config format" not in captured.err


@pytest.mark.parametrize(
    "toml_text",
    [
        "[[embedding]\nid = 'x'\n",
        'embedding = "x"\n',
        '[[embedding]]\nid = "m/a"\n',
        '[transcripts]\nerror_patterns = "Traceback"\n',
    ],
)
def test_invalid_legacy_toml_fails_operator_command_with_one_line(capsys, toml_text):
    toml_path = write_legacy(toml_text)

    code = cli.main(["status"])

    captured = capsys.readouterr()
    assert code == 1
    assert captured.out == ""
    lines = captured.err.splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("engram: ")
    assert "invalid legacy config" in lines[0]
    assert str(toml_path) in lines[0]


@pytest.mark.parametrize("toml_text", ["# only a comment\n", '[pinned]\nid = ""\n'])
def test_empty_legacy_toml_fails_operator_command_naming_the_yaml_path(capsys, toml_text):
    write_legacy(toml_text)

    code = cli.main(["query", "--scope", "portfolio", "x"])

    captured = capsys.readouterr()
    assert code == 1
    assert captured.out == ""
    lines = captured.err.splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("engram: ")
    assert "~/.config/buvis/buvis-engram.yaml" in lines[0]


@pytest.mark.parametrize("with_legacy", [True, False])
def test_invalid_engram_yaml_fails_operator_command_with_one_line(capsys, with_legacy):
    if with_legacy:
        write_legacy(PRODUCTION_TOML)
    write_engram_yaml(TWO_ERROR_YAML)

    code = cli.main(["status"])

    captured = capsys.readouterr()
    assert code == 1
    assert captured.out == ""
    lines = captured.err.splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("engram: ")
    assert "in_flight_seconds" in lines[0]
    assert "prose_cap_tokens" in lines[0]


# --- machine surfaces: nudge and mcp never print the preview ---


@pytest.fixture
def broad_search_payload(tmp_path, monkeypatch) -> str:
    repo, other = tmp_path / "repo", tmp_path / "other"
    for root in (repo, other):
        (root / ".git").mkdir(parents=True)
    monkeypatch.delenv("ENGRAM_NUDGE", raising=False)
    monkeypatch.delenv("ENGRAM_PACK_FILE", raising=False)
    return json.dumps({"toolArgs": {"command": f"rg foo {shlex.quote(str(other))}"}, "cwd": str(repo)})


def run_nudge_cli(monkeypatch, host: str, payload: str) -> tuple[int, str, str]:
    stdout, stderr = io.StringIO(), io.StringIO()
    monkeypatch.setattr("sys.stdin", io.StringIO(payload))
    monkeypatch.setattr("sys.stdout", stdout)
    monkeypatch.setattr("sys.stderr", stderr)
    return cli.main(["nudge", host]), stdout.getvalue(), stderr.getvalue()


@pytest.mark.parametrize("host", ["copilot", "plain"])
def test_nudge_stays_quiet_with_legacy_only_config(monkeypatch, broad_search_payload, host):
    toml_path = write_legacy(PRODUCTION_TOML)
    original = toml_path.read_bytes()

    code, out, err = run_nudge_cli(monkeypatch, host, broad_search_payload)

    assert code == 0
    assert out == ""
    lines = err.splitlines()
    assert len(lines) <= 1
    assert all(line.startswith("engram nudge:") for line in lines)
    assert toml_path.read_bytes() == original


@pytest.mark.parametrize("host", ["copilot", "plain"])
def test_nudge_reports_invalid_engram_yaml_in_one_line(monkeypatch, broad_search_payload, host):
    write_engram_yaml(TWO_ERROR_YAML)

    code, out, err = run_nudge_cli(monkeypatch, host, broad_search_payload)

    assert code == 0
    assert out == ""
    lines = err.splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("engram nudge:")


def test_nudge_subprocess_keeps_config_logging_off_stderr(tmp_path, broad_search_payload):
    home = tmp_path / "subprocess-home"
    (home / ".config" / "buvis").mkdir(parents=True)
    (home / ".config" / "buvis" / "config.yaml").write_text("unknown_probe_key: 1\n", encoding="utf-8")
    toml_path = write_legacy(PRODUCTION_TOML, home / ".local" / "share" / "engram")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("BUVIS_", "ENGRAM_", "XDG_"))}
    env["HOME"] = str(home)

    result = subprocess.run(
        [sys.executable, "-c", "import sys; from engram.cli import main; sys.exit(main(['nudge', 'plain']))"],
        input=broad_search_payload,
        capture_output=True,
        text=True,
        env=env,
        cwd=tmp_path,
        timeout=120,
        check=False,
    )

    assert result.returncode == 0
    assert result.stdout == ""
    lines = result.stderr.splitlines()
    assert len(lines) <= 1, result.stderr
    assert all(line.startswith("engram nudge:") for line in lines)
    assert toml_path.read_bytes() == PRODUCTION_TOML.encode("utf-8")
    assert not (toml_path.parent / "engram.db").exists()


def _rpc(method: str, params: dict, request_id: int) -> str:
    return json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})


@pytest.mark.parametrize("toml_text", [PRODUCTION_TOML, SMALL_TOML])
def test_mcp_answers_query_with_is_error_and_json_lines_only(monkeypatch, toml_text):
    toml_path = write_legacy(toml_text)
    lines = [
        _rpc("initialize", {"protocolVersion": "2025-06-18"}, 1),
        _rpc("tools/call", {"name": "engram_query", "arguments": {"query": "where", "scope": "portfolio"}}, 2),
    ]
    stdout = io.StringIO()
    monkeypatch.setattr("sys.stdin", io.StringIO("".join(f"{line}\n" for line in lines)))
    monkeypatch.setattr("sys.stdout", stdout)

    cli.main(["mcp"])

    output = stdout.getvalue()
    replies = [json.loads(line) for line in output.splitlines()]
    assert [reply["id"] for reply in replies] == [1, 2]
    assert "result" in replies[0]
    assert replies[1]["result"]["isError"] is True
    assert "pinned_id:" not in output
    assert "embedding:" not in output
    assert not (toml_path.parent / "engram.db").exists()
