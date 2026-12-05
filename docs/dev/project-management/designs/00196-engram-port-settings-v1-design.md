# Design: Engram port Phase 2 - Gems settings (PRD 00196)

PRD: [00196-engram-port-settings-v1](../prds/wip/00196-engram-port-settings-v1.md)

## Architecture fit

- Lands in `src/tools/engram/` (the Phase 1 library port, still wired to the internal argparse `cli.py`; Click and the console script come in Phases 3 and 4) and in `tests/tools/engram/`.
- Settings follow the gems pattern: a `GlobalSettings` subclass with `env_prefix="BUVIS_ENGRAM_"`, resolved by `buvis.pybase.configuration.ConfigResolver`. The resolver derives the tool name `engram` from the prefix, so it discovers `buvis-engram.yaml` in `~/.config/buvis`, the machine-local `~/.local/.config/buvis` and `$BUVIS_CONFIG_DIR` (lowest to highest), and rejects unknown keys in `buvis-engram.yaml` because the model sets `extra="forbid"`.
- Layering stays one-way: `settings.py` imports `client.py` (for `EmbeddingEntry`, `EngramConfig`, `PackBudget`, `FRAMING_OVERHEAD_TOKENS`); `client.py` never imports `settings.py`. `store.py`, `symbols.py`, `transcripts.py`, `cli.py` and `mcp_server.py` import from `settings.py`.
- Console rule: `cli.py` keeps its `print(...)` writes (AGENTS.md engram exception: byte-exact machine surfaces until the Phase 3 Click port).
- No new runtime dependency: `pydantic`, `pydantic-settings` and `PyYAML` already ship in core gems; `tomllib` is stdlib and stays only in the legacy-detection code.

## Module placement

New files:

- `src/tools/engram/settings.py` - `EngramSettings` and its section models, `load_settings`, `load_config`, `load_corpus_settings`, legacy detection and preview.
- `tests/tools/engram/conftest.py` - autouse home isolation + live-store tripwire.
- `tests/tools/engram/test_settings.py` - settings model tests.
- `tests/tools/engram/test_settings_migration.py` - legacy TOML preview, precedence, `nudge`/`mcp` contracts.

Edited files:

- `src/tools/engram/client.py` - delete `import tomllib`, `DEFAULT_CONFIG_PATH`, `_DEFAULT_CONFIG_TOML`, `_build_pack_budget`, `_corpus_settings`, `load_corpus_settings`, `load_config`. Keep `EngramConfig`, `PackBudget`, `EmbeddingEntry`, `FRAMING_OVERHEAD_TOKENS`, `resolve_pinned_entry` unchanged.
- `src/tools/engram/store.py` - delete `DEFAULT_DB_PATH`; `open_store` default becomes `None` (resolved through settings); import `load_corpus_settings` from `engram.settings`.
- `src/tools/engram/symbols.py` - import `load_corpus_settings` from `engram.settings`.
- `src/tools/engram/transcripts.py` - delete `import tomllib`; `_load_error_patterns` reads settings.
- `src/tools/engram/cli.py` - import `load_config` from `engram.settings`; replace every `DEFAULT_DB_PATH` use with `_db_path()`; add the legacy-only gate in `main`.
- `src/tools/engram/mcp_server.py` - import `load_config` from `engram.settings`.
- `src/tools/engram/nudge.py` - no code change: its `except Exception` prints `engram nudge: query failed: {type}: {e}` and exits 0, which stays one line because `resolve_settings` flattens every settings error to one line. Listed in the PRD only for the contract test.
- Tests that build TOML or patch removed names: `test_client.py`, `test_transcripts.py`, `test_backlog_delivery.py`, `test_cli_index_rebuild.py`, `test_findings_store.py`, `test_write_lock.py`, `test_mcp_server_search.py`, and any other file that fails after the removal (`DEFAULT_DB_PATH`, `client.load_config`, `client.load_corpus_settings`, `client.DEFAULT_CONFIG_PATH`, `transcripts.tomllib`). `EngramConfig(..., config_path=...)` constructors in `_pack_helpers.py`, `test_query.py`, `test_findings_store.py` and others stay valid because the field is kept.
- `docs/source/configuration.rst` - new subsection "Engram" under "Tool-Specific Configuration Files".
- `CHANGELOG.md` - one `[Unreleased]` / `### Added` bullet.
- `docs/dev/project-management/prds/hold/00175-triage-the-rebuild-failure-test-leaves-default-v1.md` -> `prds/done/` (git mv, evidence appended to its body).

Not touched: `pyproject.toml` (no console script, no `buvis.config_settings` entry point in this phase; see Risks), `tools/lib/check_tool_wiring.py`.

## Interfaces & contracts

### `src/tools/engram/settings.py`

```python
from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Annotated, Any, ClassVar

import yaml
from buvis.pybase.configuration import ConfigResolver, ConfigSource, ConfigurationError, GlobalSettings
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_settings import SettingsConfigDict

from engram.client import FRAMING_OVERHEAD_TOKENS, EmbeddingEntry, EngramConfig, PackBudget

ENGRAM_FIELDS: tuple[str, ...] = ("embedding", "pinned_id", "code", "transcripts", "pack", "data_dir")
LEGACY_CONFIG_NAME: str = "config.toml"
DB_NAME: str = "engram.db"

DEFAULT_EMBEDDINGS: tuple[tuple[str, str], ...] = (
    ("Qwen/Qwen3-Embedding-0.6B-GGUF:Q8_0", "http://127.0.0.1:8081/v1"),
    ("nomic-ai/nomic-embed-text-v1.5-GGUF:Q8_0", "http://127.0.0.1:8082/v1"),
    ("CompendiumLabs/bge-m3-GGUF:Q8_0", "http://127.0.0.1:8083/v1"),
)
```

`DEFAULT_EMBEDDINGS` is byte-equal to the three `[[embedding]]` entries of the deleted `_DEFAULT_CONFIG_TOML`, in the same order.

```python
PositiveInt = Annotated[int, Field(gt=0)]

class EmbeddingSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    id: str
    endpoint: str
    # model_validator(mode="after"): EmbeddingEntry(id=self.id, endpoint=self.endpoint)
    # so the loopback and explicit-port rules run at load time (ValueError text unchanged).

class CodeSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    exclude_globs: tuple[str, ...] = ()

class TranscriptSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    in_flight_seconds: PositiveInt = 600
    error_patterns: tuple[str, ...] | None = None
    # field_validator("in_flight_seconds", mode="before"):
    #   if isinstance(v, bool) or not isinstance(v, int): raise
    #   ValueError("transcripts.in_flight_seconds must be a positive integer")
    #   (rejects bool, str "10" and float 10.0, as client._corpus_settings did)
    # field_validator("error_patterns"): re.compile each entry; on re.error raise
    #   ValueError(f"invalid regex in transcripts.error_patterns: {pattern!r} ({e})")

class PackSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    hard_cap_tokens: PositiveInt = 4000
    similar_cap_tokens: PositiveInt = 1400
    reuse_cap_tokens: PositiveInt = 1000
    findings_cap_tokens: PositiveInt = 1000
    prose_cap_tokens: PositiveInt = 500
    # field_validator(all five, mode="before"):
    #   if isinstance(v, bool) or not isinstance(v, int): raise
    #   ValueError(f"pack.{name} must be a positive integer")
    #   (rejects bool, str "1000" and float 1000.0, as client._build_pack_budget did;
    #   the gt=0 bound then rejects zero and negatives)
    # model_validator(mode="after"): section_sum = similar + reuse + findings + prose
    #   + FRAMING_OVERHEAD_TOKENS; if section_sum > hard_cap_tokens raise
    #   ValueError(f"pack section caps plus framing overhead ({section_sum}) exceed hard_cap_tokens ({hard})")

    def to_budget(self) -> PackBudget: ...  # PackBudget(**self.model_dump())

class EngramSettings(GlobalSettings):
    config_include_cwd: ClassVar[bool] = False
    model_config = SettingsConfigDict(
        env_prefix="BUVIS_ENGRAM_",
        env_nested_delimiter="__",
        case_sensitive=False,
        frozen=True,
        extra="forbid",
    )

    embedding: tuple[EmbeddingSettings, ...] = Field(
        default_factory=lambda: tuple(EmbeddingSettings(id=i, endpoint=e) for i, e in DEFAULT_EMBEDDINGS),
        min_length=1,
    )
    pinned_id: str | None = None
    code: CodeSettings = CodeSettings()
    transcripts: TranscriptSettings = TranscriptSettings()
    pack: PackSettings = PackSettings()
    data_dir: Path = Field(default_factory=lambda: Path.home() / ".local" / "share" / "engram")
    # field_validator("pinned_id", mode="before"): "" -> None
    # field_validator("data_dir"): value.expanduser()
    # model_validator(mode="after"): pinned_id not None and not in {e.id for e in embedding} ->
    #   ValueError(f"pinned_id {pinned_id!r} is not in the embedding shortlist")

    @property
    def db_path(self) -> Path: ...  # self.data_dir / DB_NAME

    @property
    def legacy_config_path(self) -> Path: ...  # self.data_dir / LEGACY_CONFIG_NAME
```

`data_dir`'s default calls `Path.home()` at validation time, never at import time, and never `expanduser()` (which reads `$HOME`, not `Path.home()`), so a test that patches `Path.home` moves the default data dir with it.

Errors:

```python
class EngramSettingsError(ValueError):
    """Settings could not be resolved (YAML syntax, unknown key, failed validation)."""

class LegacyConfigError(EngramSettingsError):
    """Only the standalone config.toml applies; message is exactly one line."""
```

`LegacyConfigError` message, exactly:
`f"legacy config {path} found and no Engram YAML applies; run an engram operator command to print the YAML equivalent"`.

Functions:

```python
def resolve_settings(config_path: Path | None = None) -> tuple[EngramSettings, bool]:
    """Resolve settings; the bool is True when the old TOML is the only config.

    ConfigResolver().resolve(EngramSettings, config_path=config_path); any
    ConfigurationError is re-raised as a ONE-LINE EngramSettingsError:
        EngramSettingsError("; ".join(s.strip() for s in str(err).splitlines() if s.strip())) from err
    (_format_validation_errors returns several lines; nudge's stderr contract is one line).
    legacy_only = settings.legacy_config_path.is_file() and not any(
        resolver.sources.get(name) is ConfigSource.YAML for name in ENGRAM_FIELDS)
    """

def load_settings(config_path: Path | None = None) -> EngramSettings:
    """resolve_settings(); raise LegacyConfigError(path) when legacy_only."""

def load_config(settings: EngramSettings | None = None) -> EngramConfig:
    """settings = settings or load_settings(); returns
    EngramConfig(
        embeddings=[EmbeddingEntry(id=e.id, endpoint=e.endpoint) for e in settings.embedding],
        pinned_id=settings.pinned_id,
        config_path=canonical_config_path(),
        pack_budget=settings.pack.to_budget(),
        exclude_globs=settings.code.exclude_globs,
    )
    Writes no file."""

def load_corpus_settings(settings: EngramSettings | None = None) -> tuple[tuple[str, ...], int]:
    """settings = settings or load_settings();
    return settings.code.exclude_globs, settings.transcripts.in_flight_seconds"""

def legacy_yaml(path: Path) -> str:
    """Parse the standalone TOML at path and return the equivalent buvis-engram.yaml text.

    Raises EngramSettingsError(f"{path}: invalid legacy config: {err}") on
    tomllib.TOMLDecodeError or OSError. Mapping (output key order fixed):
      [[embedding]] id/endpoint    -> embedding: [{id, endpoint}, ...]  (order kept)
      [pinned] id                  -> pinned_id (omitted when absent or "")
      [code] exclude_globs         -> code: {exclude_globs}
      [transcripts] in_flight_seconds, error_patterns -> transcripts: {...}
      [pack] <five caps>           -> pack: {...}
    Only keys present in the TOML are emitted; values are copied unchanged.
    Any other top-level table or key is not emitted and is named in one
    leading comment line: "# not carried over (unknown to engram): a, b".
    Text = that optional comment + yaml.safe_dump(data, sort_keys=False, allow_unicode=True).
    Never writes a file."""

def legacy_preview(config_path: Path | None = None) -> tuple[Path, str] | None:
    """resolve_settings(config_path); legacy_only ->
    (settings.legacy_config_path, legacy_yaml(settings.legacy_config_path)), else None."""

def canonical_config_path() -> Path:
    """Path.home() / ".config" / "buvis" / "buvis-engram.yaml" (computed per call, never at import)."""
```

`EngramConfig.config_path` keeps its type and position (no dataclass change); `load_config` sets it to `canonical_config_path()`. Nothing in the library reads `config_path`; equivalence checks compare `EngramConfig` with `dataclasses.replace(cfg, config_path=Path())` on both sides.

### `src/tools/engram/client.py`

Removed: `tomllib` import, `DEFAULT_CONFIG_PATH`, `_DEFAULT_CONFIG_TOML`, `_build_pack_budget`, `_corpus_settings`, `load_corpus_settings`, `load_config`. Everything else byte-unchanged.

### `src/tools/engram/store.py`

```python
from engram.settings import load_corpus_settings, load_settings  # replaces the client import of load_corpus_settings

def open_store(db_path: Path | None = None) -> "Store":
    if db_path is None:
        db_path = load_settings().db_path
    ...  # body unchanged
```

`DEFAULT_DB_PATH` is deleted (no alias). `Store.status` keeps `load_corpus_settings()` with no argument.

Import cycle check: `settings` -> `client` only; `store` -> `client`, `settings`. `settings` must not import `store`, `transcripts`, `symbols`, `cli` or `mcp_server`.

### `src/tools/engram/transcripts.py`

```python
from engram.settings import load_settings

@functools.cache
def _load_error_patterns() -> list[str]:
    patterns = load_settings().transcripts.error_patterns
    return DEFAULT_ERROR_PATTERNS if patterns is None else list(patterns)
```

The regex validation moves into `TranscriptSettings` (raised at load). The cache keeps the once-per-run read; a raising call is still not memoized. `chunk()` is unchanged (`error_patterns=None` -> `_load_error_patterns()`). An explicit empty list in YAML (`error_patterns: []`) yields `[]`, as the standalone did.

### `src/tools/engram/cli.py`

```python
from engram.settings import EngramSettingsError, legacy_preview, load_config, load_settings

OPERATOR_COMMANDS: frozenset[str] = frozenset({"query", "index", "lookup", "status", "harvest", "pack", "memory"})
LEGACY_NOTE: str = (
    "engram: {path} is the old config format and no Engram YAML applies; "
    "save the YAML above as ~/.config/buvis/buvis-engram.yaml"
)

def _db_path() -> Path:
    return load_settings().db_path
```

- `_run_harvest`: `with write_lock(Path(str(_db_path()) + ".lock")):` (body otherwise unchanged; `open_store()` still called with no args).
- `_preserve_findings`: `db = _db_path()`; `if db.exists(): live_store = open_store(db)`.
- `_run_rebuild`: `db = _db_path()` once at the top; `tmp_path = Path(str(db) + ".rebuild-tmp")`, `write_lock(Path(str(db) + ".lock"))`, `os.replace(tmp_path, db)`.
- `main`: after `parser.parse_args(argv)` and before dispatch:

```python
if args.command in OPERATOR_COMMANDS:
    try:
        legacy = legacy_preview()
    except EngramSettingsError as e:
        print(f"engram: {e}", file=sys.stderr)
        return 1
    if legacy is not None:
        toml_path, yaml_text = legacy
        sys.stdout.write(yaml_text)
        print(LEGACY_NOTE.format(path=toml_path), file=sys.stderr)
        return 1
```

No store is opened and no file is written on this path. `mcp` and `nudge` never run this gate.

### `src/tools/engram/mcp_server.py`

Import `load_config` from `engram.settings` instead of `engram.client`. `search_pointers` otherwise unchanged. A legacy-only or invalid config raises `LegacyConfigError` / `EngramSettingsError` (both `ValueError`) out of `load_config()`, which `run_query_tool` already maps to `_tool_result(str(e), True)`.

### `tests/tools/engram/conftest.py`

```python
REAL_ENGRAM_DIR: str = os.path.realpath(Path.home() / ".local" / "share" / "engram")  # captured at import, before any patch
_violations: list[str] = []
_armed: bool = False

def _audit(event: str, args: tuple[object, ...]) -> None:
    # events: "open" (args[0] path), "os.remove", "os.rename" (args[0], args[1]),
    # "os.mkdir", "os.rmdir", "sqlite3.connect" (args[0]); ignore int fds and non-path args.
    # On a path whose realpath equals REAL_ENGRAM_DIR or starts with REAL_ENGRAM_DIR + os.sep,
    # append f"{event}: {path}" to _violations. Never raises.

sys.addaudithook(_audit)  # once, at conftest import; inert while _armed is False

@pytest.fixture(autouse=True)
def _isolate_engram_store(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    home = tmp_path_factory.mktemp("engram-home")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.delenv("BUVIS_CONFIG_DIR", raising=False)
    for name in list(os.environ):
        if name.upper().startswith("BUVIS_ENGRAM_"):
            monkeypatch.delenv(name)
    transcripts._load_error_patterns.cache_clear()
    _violations.clear(); arm
    yield
    disarm; transcripts._load_error_patterns.cache_clear()
    if _violations: pytest.fail("touched the real engram store: " + "; ".join(_violations))
```

With `Path.home` patched, `ConfigResolver` discovery (`get_config_dirs` uses `Path.home()`) and the `data_dir` default both resolve under the temp home, so neither the real `~/.config/buvis/buvis-engram.yaml` nor the real store is read. Tests that patch `Path.home` themselves still win (later patch). `$HOME` is not changed, so git subprocesses in tests keep the real identity.

## Data flow

1. A command calls `load_config()` / `open_store()` / `load_corpus_settings()` / `transcripts._load_error_patterns()`.
2. Each calls `load_settings()` -> `resolve_settings()` -> `ConfigResolver().resolve(EngramSettings)`: discovers `config.yaml`, `buvis.yaml`, `buvis-engram.yaml` in `~/.config/buvis` < `~/.local/.config/buvis` < `$BUVIS_CONFIG_DIR`, deep-merges them (list directives `key+`/`key-` apply), applies `BUVIS_ENGRAM_*` env over YAML per field, validates.
3. `legacy_only` = `<data_dir>/config.toml` is a file and no `ENGRAM_FIELDS` member came from YAML. `load_settings` raises `LegacyConfigError`; `legacy_preview` returns the TOML-to-YAML text instead.
4. `load_config` maps settings -> `EngramConfig` (same `EmbeddingEntry` list, `pinned_id`, `PackBudget`, `exclude_globs`); `open_store()` uses `settings.data_dir / "engram.db"`; the CLI derives `<db>.lock` and `<db>.rebuild-tmp` from the same `_db_path()`.
5. Operator commands: `main` runs the legacy gate first (stdout YAML + stderr note + exit 1). `nudge`: the error surfaces inside `search_pointers` -> caught -> one stderr line, exit 0, empty stdout. `mcp`: caught in `run_query_tool` -> `isError` result, JSON-RPC stream intact.
6. With no config at all: defaults (three embeddings, no pin, no exclusions, 600 s, default error patterns, default pack caps, `~/.local/share/engram`), and nothing is written.

## Reuse inventory

- `src/lib/buvis/pybase/configuration/resolver.py:ConfigResolver.resolve(settings_class, config_path=...)` - layer discovery, machine-local layer, env precedence, `extra="forbid"` unknown-key rejection, exclusive `config_path` for tests and the Phase 3 `--config`. `ConfigResolver.sources` (`dict[str, ConfigSource]`) tells whether a field came from YAML - used for `legacy_only`.
- `src/lib/buvis/pybase/configuration/settings.py:GlobalSettings` - base class; `src/tools/braid/settings.py:BraidSettings` is the template (`config_include_cwd: ClassVar[bool] = False`, same `SettingsConfigDict`).
- `src/lib/buvis/pybase/configuration/exceptions.py:ConfigurationError` - wrapped into `EngramSettingsError(ValueError)` so existing `except ValueError` paths in `pack` and `mcp_server.run_query_tool` keep catching config failures.
- `src/tools/engram/client.py:EmbeddingEntry.__post_init__` - loopback/port validation reused by `EmbeddingSettings` (no copy).
- `src/tools/engram/client.py:PackBudget`, `FRAMING_OVERHEAD_TOKENS` - defaults and the section-sum rule; `PackSettings` field defaults must equal `PackBudget()` (asserted in tests).
- `src/tools/engram/transcripts.py:DEFAULT_ERROR_PATTERNS` - fallback stays in transcripts.
- `yaml.safe_dump` (PyYAML, already a gems dependency) for the preview; `tomllib` (stdlib) for the legacy read.
- Greps tried for an existing TOML->YAML converter: `rg -n "safe_dump|toml" src/lib src/tools --glob '!engram/**'` - only unrelated YAML writers (`config_writer.py`); nothing to reuse for the TOML mapping.
- Greps tried for an existing "fail test on real-home access" fixture: `rg -n "addaudithook|tripwire|real home" tests` - nothing found; `tests/conftest.py` only sets `BUVIS_DEV_MODE`.

## Alternatives considered

1. **Smallest diff: keep `client.load_config(path)` and only read YAML at the old call sites.** Keep `DEFAULT_DB_PATH` as a module constant computed from settings at import. Rejected: an import-time constant is exactly the R7 bug class (tests patch `Path.home` after import and the constant still points at the real store), and the PRD forbids leaving `DEFAULT_DB_PATH` as a patched-but-unread name.
2. **Chosen: settings module owns resolution; library entry points take an optional settings object; `DEFAULT_DB_PATH` deleted.** Every path is resolved at call time, so the autouse `Path.home` patch isolates everything, and any stale `monkeypatch.setattr("engram.cli.DEFAULT_DB_PATH", ...)` fails loudly with `AttributeError`. Cost over option 1: one new module, moving three functions out of `client.py`, and rewriting the TOML-based tests (already required by the PRD).
3. **Resolve settings once in `cli.main` and thread `EngramSettings` through every call.** Cleaner for Phase 3, but touches every library signature (`index`, `query`, `harvest`, `build`, `Store.status`, `symbols.enumerate`, `transcripts.chunk`) and every test that patches them. Deferred: Phase 3's Click port is the natural place, and the optional `settings` parameters chosen here allow it without another signature change.

## Risks & edge cases

- **Repeated resolution cost.** `load_settings()` runs per call (`load_config`, `open_store`, corpus settings, `_db_path`), a few YAML reads per command. `nudge` runs on every shell tool call: two resolves. Acceptable; upgrade path is option 3 in Phase 3.
- **Logging on stderr.** `ConfigResolver` logs warnings (unknown shared-config keys) through `logging`; with no handler configured, Python's last-resort handler prints them to stderr. For `nudge` that could add a stderr line beyond its one-line note when a shared `config.yaml` holds unknown keys. Not introduced by a code path we control; recorded, revisit with the Phase 3 Click wiring (`buvis_options` configures console logging).
- **Legacy test of "no Engram YAML applies".** A `buvis-engram.yaml` that only sets `debug` does not count as Engram YAML; only `ENGRAM_FIELDS` sourced from YAML do. Env-only settings (`BUVIS_ENGRAM_DATA_DIR`) move the TOML lookup with `data_dir` but do not suppress the legacy gate.
- **Stricter than the standalone.** Unknown keys in `buvis-engram.yaml` now fail (forbid); a non-list `error_patterns` fails instead of silently falling back. Int fields keep the standalone's strictness (bool, string and float rejected), so a nested env override such as `BUVIS_ENGRAM_PACK__HARD_CAP_TOKENS=4000` (a string) is rejected; the PRD needs no nested env overrides. The preview carries every known TOML key, so a converted production config validates.
- **Audit-hook coverage.** `os.stat`/`Path.exists` raise no audit event, so a pure existence check under the real dir is not caught; every open, lock (`os.open` -> `open`), create, delete, rename and SQLite connect is. `fcntl.flock` acts on an fd already opened (caught at `open`).
- **`EngramConfig.config_path` is now informational** (canonical YAML path). Kept to avoid churning ~15 test constructors.
- **Likely next changes:** Phase 3 Click CLI (`buvis_options` + `--config` -> `load_settings(config_path=...)`; the optional `settings` params let it thread one resolved object); Phase 4 writes `buvis-engram.yaml` from `legacy_yaml` output and adds the `buvis.config_settings` entry point and console script; Phase 5 bench writes the machine-local layer. Nothing here blocks those.

## Test strategy outline

- **Red first (R7):** add `conftest.py` alone, run `uv run pytest tests/tools/engram/test_cli_index_rebuild.py tests/tools/engram/test_cli.py -k "rebuild_failure or harvest"` against the unfixed code, record the tripwire failures (expected: `os.remove`/`open` under `~/.local/share/engram`). Then the fix; the same run passes with original assertions. Listing with mtimes of `~/.local/share/engram` before and after the full engram suite is identical. Evidence goes into 00175's body before the `git mv` to `done/`.
- **`test_settings.py`:** defaults equal the deleted TOML defaults (three entries, order, `pinned_id is None`, `PackSettings()` fields equal `PackBudget()`, 600 s, `error_patterns is None`, `data_dir == Path.home()/".local/share/engram"`); overrides from a `buvis-engram.yaml` passed as `config_path`; machine-local layer overrides `~/.config/buvis` (write both under the patched home); env `BUVIS_ENGRAM_PINNED_ID` beats YAML; validation errors: empty embedding list, non-loopback endpoint, missing port, pin not in shortlist, pack bool/zero/negative/string/float (YAML equivalents of `test_load_config_rejects_string_value_for_pack_cap_field` and `..._float_value_...`), pack section sum, `in_flight_seconds` bool/zero/string (YAML equivalent of `test_invalid_transcript_window["10"]`), a multi-error invalid YAML yields a one-line `EngramSettingsError`, invalid regex message names the pattern and `error_patterns`, unknown key rejected; `error_patterns` unset -> `_load_error_patterns() == DEFAULT_ERROR_PATTERNS`; no-file case: resolve with an empty temp home and assert the temp home and data dir contain no new file.
- **Consumers:** rewrite each TOML-based test to the YAML equivalent of the same rule (task report lists every replacement); data_dir routing: set `data_dir` via YAML, run harvest and rebuild with fakes, assert `.lock`, `.rebuild-tmp` and `engram.db` all sit under it; `rg -n "tomllib|config\.toml" src/tools/engram` hits only `settings.py`.
- **`test_settings_migration.py`:** a production-shaped TOML (three embeddings, pin, `[transcripts] error_patterns`, plus `[code]` and `[pack]`) -> `legacy_yaml` -> `yaml.safe_load` -> `EngramSettings` -> `load_config` equals `load_config` built from the same values (config_path normalized), and `_load_error_patterns()` equals the TOML list; `main(["status"])` with legacy-only state: exit 1, stdout parses as YAML, stderr is the one note line, TOML bytes unchanged, data dir has no `engram.db`; YAML precedence: same TOML plus a `buvis-engram.yaml` -> no preview, normal path; malformed TOML -> exit 1, `engram: ...invalid legacy config...` on stderr; unknown TOML key named in the leading comment; `nudge` with legacy-only state and a broad-search payload: exit 0, empty stdout, at most one stderr line starting `engram nudge:`; the same `nudge` check with an invalid `buvis-engram.yaml` (two validation errors) instead of legacy TOML: exit 0, empty stdout, exactly one stderr line; `mcp` `tools/call` with legacy-only state: one JSON-RPC response line per request, result `isError: true`, every stdout line parses as JSON.
- Gate: engram suite with real HOME (tripwire armed), ruff check + format on changed paths, mypy `src/lib src/tools`, `tools/lib/check_tool_wiring.py` (wheel still omits `engram`).

## Review log

Dispatch 1 fixed: lax int coercion (pack caps and `in_flight_seconds` now reject bool/str/float as before); multi-line `ConfigurationError` text flattened to one line so `nudge` keeps its one-line stderr contract.

Dispatch 1 non-blockers (recorded, not fixed):
- NB1 Tripwire only detects; the red run and any future regression still touch the live store. Consider raising `PermissionError` from the armed hook (the recorded list still fails tests that swallow it, e.g. `_run_rebuild`) and adding `os.listdir`, `os.scandir`, `os.utime`, `os.chmod`, `os.truncate`, `os.link`, `os.symlink`, `shutil.rmtree` events.
- NB2 Cross-field pin check runs on env-only base settings (`resolver.resolve` builds `settings_class()` before merging YAML), so an env pin to a YAML-only embedding id fails; a nested env var replaces the whole YAML section (`_merge_overrides` filters by top-level field). Consider moving the pin check after resolution; make the env-pin test use a default id or document.
- NB3 `legacy_yaml` output passes through the loader's `${VAR}` substitution; escape `${` as `$${` and make the equivalence test resolve the written YAML via `resolve_settings(config_path=...)`, not `yaml.safe_load`.
- NB4 `test_write_lock.py` `cli_db_path` parametrization (non-default db names) needs a seam: patch `engram.cli._db_path`; keep one YAML `data_dir` case.
- NB5 `legacy_only` uses top-level `sources`, which report ENV when env overrides a YAML field; a YAML whose engram fields are all env-overridden counts as legacy-only. Accept and document.
- NB6 Shared flat `config.yaml` keys (`code` used by fctracker, `data_dir`, `pack`, `transcripts`) merge into engram fields and can break validation or disable the legacy gate. Document that engram keys belong only in `buvis-engram.yaml`.
- NB7 Gate omits PRD exit criteria: a temp-HOME suite run, the Ubuntu/macOS Engram CI matrix (3.11-3.15), and an explicit default-lock-path assertion (`<data_dir>/engram.db.lock`).

Dispatch 1 questions (recorded):
- Q1 Should an invalid embedding section block corpus-only commands (`status`, `symbols.enumerate`) and `memory check/migrate`, which read no config today? Design validates the whole model; PRD says "keep embedding optional for corpus-only paths".
- Q2 `legacy_yaml`: unknown keys inside known tables (`[pack] foo`), and a TOML with no `[[embedding]]` (used to raise; conversion would fall back to defaults silently).
- Q3 Relative `data_dir` makes DB/lock paths cwd-dependent; require absolute after `expanduser()`?

dispatch 1 (claude): cardinal-sin 0, blocker 2, non-blocker 7, question 3

dispatch 2: codex unavailable, Claude fallback (codex-run.sh exited 0 but codex could not read the workspace: `sandbox-exec: sandbox_apply: Operation not permitted`; output in `docs/dev/tmp/design-codex-output-00196-d2.txt`)

Dispatch 2 non-blockers (recorded, not fixed):
- NB8 `validators.py:_SENSITIVE_PATTERNS` matches `token`, so every `pack.*_cap_tokens` error prints as `invalid value (hidden)`. Do the pack int checks in a `PackSettings` `model_validator(mode="before")` (error loc `pack`, not masked) and assert the message names the field and "positive integer"; optionally drop the "Configuration validation failed:" header when flattening.
- NB9 `Field(min_length=1)` on `embedding` adds a false "at least 1 item" error when one entry is invalid; enforce non-empty in the `EngramSettings` after-validator instead, keep the `embedding: []` rejection test.
- NB10 `legacy_yaml` handles only decode errors: wrong-shape TOML (`embedding = "x"`, entry without `endpoint`, `pinned = "x"`, extra keys in an entry, non-list `error_patterns`) raises a raw TypeError/KeyError or prints YAML the model rejects. Validate the built mapping inside `legacy_yaml` and convert ValidationError/TypeError/KeyError to a one-line `EngramSettingsError`; add a wrong-shape case.
- NB11 The legacy gate can loop: an empty or debug-only `buvis-engram.yaml` does not clear it, and a TOML with no known keys previews `{}`. Count any discovered `buvis-engram.yaml` layer as "Engram YAML applies", or refuse an empty preview with a one-line instruction.
- NB12 Logging on stderr is introduced by this phase for `nudge` (`resolver.py:_warn_unknown_shared_keys`, `loader.py:_warn_retired_twin` reach `logging.lastResort`; pytest's handlers hide it). Attach a `logging.NullHandler()` to the `buvis.pybase.configuration` logger in the nudge path and pin it with a real-stderr subprocess test. Supersedes the "not introduced by a code path we control" wording in Risks.
- NB13 `data_dir` validator `expanduser()` reads `$HOME`, escaping the `Path.home` patch; expand a leading `~` via `Path.home()`.
- NB14 Resolve `db = _db_path()` once per command: harvest should call `open_store(db)`, `_preserve_findings` should take `db`, so lock, DB and findings source cannot diverge (fakes take `*a, **k`).
- NB15 The live standalone engram writes `~/.local/share/engram` today, so the mtime listing is confounded; make the empty tripwire violation list the primary 00175 evidence and compare only suite-creatable names (`*.lock`, `*.rebuild-tmp`, new entries).
- NB16 (extends NB4) Name `engram.cli._db_path` as the single replacement seam for every `DEFAULT_DB_PATH` patch (`test_backfill.py:643,720`, `test_findings_store.py:556-727`, `test_cli_index_rebuild.py:264-431`, `test_write_lock.py`); replace the `transcripts.tomllib.load` parse-once test by counting `engram.transcripts.load_settings` calls; fix module-level `engram.client` imports of `load_config`/`tomllib` in `test_client.py` and `test_backlog_delivery.py` first, or whole modules fail collection.
- NB17 Removing `client.DEFAULT_CONFIG_PATH` orphans `from engram import client` in `transcripts.py`; delete it too.

Dispatch 2 questions (recorded):
- Q4 Should closing 00175 also mark its item in `autopilot/deferred/202611250726-deferred.json` resolved?
- Q5 The `main` gate runs before argparse-level and scope checks inside dispatch, so under legacy-only/invalid config `index --rebuild --scope portfolio` returns 1 instead of usage exit 2, and the `_refuse(load_config)` tests no longer prove "no config read before scope validation". Accept and document, or move the gate after cheap argument checks.

dispatch 2 (claude-fallback): cardinal-sin 0, blocker 0, non-blocker 10, question 2
