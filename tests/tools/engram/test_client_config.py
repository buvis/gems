from pathlib import Path

import pytest
from engram import settings
from engram.client import (
    EmbeddingEntry,
    EngramConfig,
    PackBudget,
    resolve_pinned_entry,
)

# --- load_config ---


MODEL_A_YAML = "embedding:\n  - id: model-a\n    endpoint: http://127.0.0.1:8081/v1\n"


def _load_yaml_config(tmp_path: Path, text: str) -> EngramConfig:
    path = tmp_path / "buvis-engram.yaml"
    path.write_text(text)
    return settings.load_config(settings.load_settings(config_path=path))


def test_load_config_loads_default_shortlist_and_writes_no_file_when_absent():
    assert [p for p in Path.home().rglob("*") if p.is_file()] == []

    config = settings.load_config(settings.load_settings())

    assert len(config.embeddings) == 3
    for entry in config.embeddings:
        assert entry.id
    assert {e.endpoint for e in config.embeddings} == {
        "http://127.0.0.1:8081/v1",
        "http://127.0.0.1:8082/v1",
        "http://127.0.0.1:8083/v1",
    }
    assert config.pinned_id is None
    assert [p for p in Path.home().rglob("*") if p.is_file()] == []


def test_load_config_rejects_non_loopback_endpoint(tmp_path):
    with pytest.raises(ValueError) as excinfo:
        _load_yaml_config(tmp_path, "embedding:\n  - id: remote-model\n    endpoint: http://93.184.216.34:8081/v1\n")

    assert "remote-model" in str(excinfo.value)


def test_embedding_entry_rejects_non_loopback_endpoint():
    with pytest.raises(ValueError) as excinfo:
        EmbeddingEntry(id="remote-model", endpoint="http://93.184.216.34:8081/v1")

    assert "remote-model" in str(excinfo.value)


# --- regression: load_config() rejects an empty embedding shortlist and unknown pinned id ---


def test_load_config_rejects_empty_embedding_list(tmp_path):
    with pytest.raises(ValueError, match="embedding"):
        _load_yaml_config(tmp_path, "embedding: []\n")


def test_load_config_rejects_pinned_id_absent_from_shortlist(tmp_path):
    with pytest.raises(ValueError) as excinfo:
        _load_yaml_config(tmp_path, MODEL_A_YAML + "pinned_id: model-b\n")

    assert "model-b" in str(excinfo.value)


# --- resolve_pinned_entry ---


def test_resolve_pinned_entry_returns_first_when_unpinned(tmp_path):
    e0 = EmbeddingEntry(id="m0", endpoint="http://127.0.0.1:8081/v1")
    e1 = EmbeddingEntry(id="m1", endpoint="http://127.0.0.1:8082/v1")
    config = EngramConfig(
        embeddings=[e0, e1],
        pinned_id=None,
        config_path=tmp_path / "config.toml",
    )

    entry = resolve_pinned_entry(config)

    assert entry == e0


def test_resolve_pinned_entry_returns_pinned_match(tmp_path):
    e0 = EmbeddingEntry(id="m0", endpoint="http://127.0.0.1:8081/v1")
    e1 = EmbeddingEntry(id="m1", endpoint="http://127.0.0.1:8082/v1")
    config = EngramConfig(
        embeddings=[e0, e1],
        pinned_id=e1.id,
        config_path=tmp_path / "config.toml",
    )

    entry = resolve_pinned_entry(config)

    assert entry == e1
    assert entry != e0


def test_resolve_pinned_entry_raises_on_empty_embeddings(tmp_path):
    config = EngramConfig(
        embeddings=[],
        pinned_id=None,
        config_path=tmp_path / "config.toml",
    )

    with pytest.raises(ValueError):
        resolve_pinned_entry(config)


def test_resolve_pinned_entry_raises_on_unknown_pinned_id(tmp_path):
    e0 = EmbeddingEntry(id="m0", endpoint="http://127.0.0.1:8081/v1")
    config = EngramConfig(
        embeddings=[e0],
        pinned_id="ghost",
        config_path=tmp_path / "config.toml",
    )

    with pytest.raises(ValueError) as excinfo:
        resolve_pinned_entry(config)

    assert "ghost" in str(excinfo.value)


# --- PackBudget / [pack] config ---


def test_packbudget_defaults_are_the_five_documented_values():
    budget = PackBudget()

    assert budget.hard_cap_tokens == 4000
    assert budget.similar_cap_tokens == 1400
    assert budget.reuse_cap_tokens == 1000
    assert budget.findings_cap_tokens == 1000
    assert budget.prose_cap_tokens == 500


def test_load_config_defaults_pack_budget_when_pack_table_absent(tmp_path):
    config = _load_yaml_config(tmp_path, MODEL_A_YAML)

    assert config.pack_budget == PackBudget()


def test_load_config_accepts_pack_table_with_explicit_default_values(tmp_path):
    config = _load_yaml_config(
        tmp_path,
        MODEL_A_YAML + "pack:\n"
        "  hard_cap_tokens: 4000\n"
        "  similar_cap_tokens: 1400\n"
        "  reuse_cap_tokens: 1000\n"
        "  findings_cap_tokens: 1000\n"
        "  prose_cap_tokens: 500\n",
    )  # must not raise

    assert config.pack_budget == PackBudget()


def test_load_config_reads_full_pack_table_field_by_field(tmp_path):
    config = _load_yaml_config(
        tmp_path,
        MODEL_A_YAML + "pack:\n"
        "  hard_cap_tokens: 8000\n"
        "  similar_cap_tokens: 3000\n"
        "  reuse_cap_tokens: 2000\n"
        "  findings_cap_tokens: 1500\n"
        "  prose_cap_tokens: 1000\n",
    )

    assert config.pack_budget.hard_cap_tokens == 8000
    assert config.pack_budget.similar_cap_tokens == 3000
    assert config.pack_budget.reuse_cap_tokens == 2000
    assert config.pack_budget.findings_cap_tokens == 1500
    assert config.pack_budget.prose_cap_tokens == 1000


def test_load_config_fills_defaults_for_fields_absent_from_partial_pack_table(tmp_path):
    config = _load_yaml_config(
        tmp_path,
        MODEL_A_YAML + "pack:\n  hard_cap_tokens: 5000\n  similar_cap_tokens: 2000\n",
    )

    assert config.pack_budget.hard_cap_tokens == 5000
    assert config.pack_budget.similar_cap_tokens == 2000
    assert config.pack_budget.reuse_cap_tokens == PackBudget().reuse_cap_tokens
    assert config.pack_budget.findings_cap_tokens == PackBudget().findings_cap_tokens
    assert config.pack_budget.prose_cap_tokens == PackBudget().prose_cap_tokens


def test_load_config_rejects_zero_value_for_pack_cap_field(tmp_path):
    with pytest.raises(ValueError, match="reuse_cap_tokens"):
        _load_yaml_config(tmp_path, MODEL_A_YAML + "pack:\n  reuse_cap_tokens: 0\n")


def test_load_config_rejects_negative_value_for_pack_cap_field(tmp_path):
    with pytest.raises(ValueError, match="reuse_cap_tokens"):
        _load_yaml_config(tmp_path, MODEL_A_YAML + "pack:\n  reuse_cap_tokens: -5\n")


def test_load_config_rejects_string_value_for_pack_cap_field(tmp_path):
    with pytest.raises(ValueError, match="findings_cap_tokens"):
        _load_yaml_config(tmp_path, MODEL_A_YAML + 'pack:\n  findings_cap_tokens: "1000"\n')


def test_load_config_rejects_float_value_for_pack_cap_field(tmp_path):
    with pytest.raises(ValueError, match="findings_cap_tokens"):
        _load_yaml_config(tmp_path, MODEL_A_YAML + "pack:\n  findings_cap_tokens: 1000.0\n")


def test_load_config_rejects_boolean_value_for_pack_cap_field(tmp_path):
    with pytest.raises(ValueError, match="prose_cap_tokens"):
        _load_yaml_config(tmp_path, MODEL_A_YAML + "pack:\n  prose_cap_tokens: true\n")


def test_load_config_rejects_pack_table_whose_section_caps_exceed_hard_cap(tmp_path):
    with pytest.raises(ValueError, match="hard_cap_tokens") as excinfo:
        _load_yaml_config(tmp_path, MODEL_A_YAML + "pack:\n  hard_cap_tokens: 3000\n")

    assert "3000" in str(excinfo.value)


def test_load_config_accepts_pack_table_where_section_caps_sum_exactly_to_hard_cap(
    tmp_path,
):
    config = _load_yaml_config(
        tmp_path,
        MODEL_A_YAML + "pack:\n"
        "  hard_cap_tokens: 2000\n"
        "  similar_cap_tokens: 500\n"
        "  reuse_cap_tokens: 500\n"
        "  findings_cap_tokens: 500\n"
        "  prose_cap_tokens: 400\n",
    )  # must not raise: sum == hard cap exactly

    assert config.pack_budget.hard_cap_tokens == 2000
    assert config.pack_budget.similar_cap_tokens == 500
    assert config.pack_budget.reuse_cap_tokens == 500
    assert config.pack_budget.findings_cap_tokens == 500
    assert config.pack_budget.prose_cap_tokens == 400
