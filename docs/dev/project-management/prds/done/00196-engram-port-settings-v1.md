---
default_model: opus
model_tier_rationale: TOML-to-YAML behavior equivalence across settings, command composition and data paths.
eligibility: "git cat-file -e origin/master:docs/dev/project-management/prds/done/00174-engram-port-core-library-v1.md && gh run view 46196836735 --repo buvis/gems --json conclusion --jq .conclusion | grep -qx success"
---

# Engram port Phase 2: Gems settings

Source: [Engram port plan](../../discovery/00163-engram-port-plan.md#phases-dependency-order) (Phase 2) and [PRD 00174](../done/00174-engram-port-core-library-v1.md).

## Overview

### Problem Statement

The port still reads standalone TOML and can create a default TOML file. Use the Gems settings loader before moving the CLI to Click.

### Target Users

Engram operators and maintainers of commands, MCP, hooks and agent callers.

### Success Metrics

- Equivalent TOML and YAML fixtures produce equal Engram configuration values, equal effective transcript error patterns, and select the same data paths.
- Legacy-only TOML produces equivalent YAML on stdout and exit 1 for operator commands. The fixture file and store remain unchanged. `nudge` and `mcp` keep their contract.
- Commands that read only corpus settings continue to operate without embedding configuration. The Gems wheel still omits the `engram` script.
- No Engram test can reach the real `~/.local/share/engram`. R7 (hold stub 00175) is fixed and closed here.

## Functional Decomposition

### Capability: Settings model

#### Feature: Gems YAML settings

- **Description**: Read buvis-engram.yaml through the existing loader and layer order.
- **Inputs**: embedding entries (id and endpoint), pinned_id, code.exclude_globs, transcripts.in_flight_seconds, transcripts.error_patterns, pack caps and data_dir.
- **Outputs**: Validated settings, the existing EngramConfig values, and the effective transcript error patterns.
- **Behavior**: Inherit GlobalSettings. Preserve the existing embedding shortlist, pack defaults and framing validation, code exclusions and 600-second transcript default. Preserve `transcripts.error_patterns`: the production `config.toml` sets it, and `transcripts._load_error_patterns` reads it outside `EngramConfig`. Keep its regex validation and the fallback to `DEFAULT_ERROR_PATTERNS` when unset. `GlobalSettings` forbids unknown keys, so a YAML converted from today's TOML fails unless this key is modelled. Default data_dir stays ~/.local/share/engram. With no config file at all, use the in-code defaults and write no file (the standalone wrote a default `config.toml`). Use the shared machine-local layer and preserve per-machine overrides.

### Capability: Config consumers

#### Feature: Settings composition

- **Description**: Feed validated settings to the library and keep embedding optional for corpus-only paths.
- **Inputs**: The settings model and existing command arguments.
- **Outputs**: Equivalent EngramConfig, corpus options, DB and lock paths.
- **Behavior**: Keep store schema, chunk/cache keys and command contracts. Reuse the selected data_dir consistently for the DB, lock and rebuild staging path. Remove the import-time `DEFAULT_DB_PATH` / `DEFAULT_CONFIG_PATH` reads from command paths, or keep them as the single source the settings feed. Never leave a name that tests monkeypatch but code no longer reads: `monkeypatch.setattr("engram.cli.DEFAULT_DB_PATH", ...)` would then stop redirecting without failing. Keep CLI wiring internal until Phase 4. Re-check existing test consumers. Keep every assertion. Where a TOML-specific assertion no longer applies, replace it with a YAML-equivalent assertion on the same rule, and list each replacement in the task report.

#### Feature: Live-store isolation (R7, hold stub 00175)

- **Description**: No Engram test may read, lock, create or delete anything under the real `~/.local/share/engram`.
- **Inputs**: `test_index_rebuild_failure_leaves_live_db_untouched` in `test_cli_index_rebuild.py` (deletes the live `.rebuild-tmp` and takes the live lock), the `harvest` dispatch tests in `test_cli.py` (take the live lock), and every other test that reaches the default data_dir.
- **Outputs**: An autouse fixture in `tests/tools/engram/conftest.py` that points the effective data_dir and config at `tmp_path`, and fails the test on any filesystem access under the real `Path.home() / ".local" / "share" / "engram"`.
- **Behavior**: Autopilot's gate runs plain `uv run pytest` with the real HOME, so a temporary HOME on the final gate alone does not protect the live store. Keep the original rebuild and harvest assertions. Watch the tripwire fail once against the current code before the fix. Then move hold stub 00175 to `prds/done/` with the evidence in its body.

### Capability: Legacy migration

#### Feature: Legacy-only configuration

- **Description**: Print the YAML equivalent through the command boundary when no Engram YAML applies and the old TOML exists.
- **Inputs**: The existing config.toml format and resolved YAML layers.
- **Outputs**: Equivalent YAML and exit 1 on legacy-only input.
- **Behavior**: Map [[embedding]] entries, [pinned].id, code, transcripts (including error_patterns) and pack. Keep list order and values. Effective Engram YAML takes precedence so cutover can keep the old file for rollback. Reject malformed input through the command error path. Never write a TOML or YAML file from this detection path.
- **Scope of the detection**: The preview-and-exit-1 path applies to operator commands only (query, index, lookup, status, harvest, pack, memory). It never changes the contract of the machine surfaces that hooks and MCP clients call. `nudge` writes nothing on stdout, at most its one-line `engram nudge: ...` stderr note, and exits 0, as `run_nudge` does for every other failure. `mcp` reports a legacy-only or invalid config as an `isError` tool result, as `run_query_tool` does for any config `ValueError`, and never writes YAML into the JSON-RPC stream. A legacy-only state exists on this machine between the install swap and the YAML write in Phase 4, and on any machine that upgrades before it has YAML.

## Structural Decomposition

### Repository Structure

```text
src/tools/engram/settings.py  # Settings model
tests/tools/engram/test_settings.py  # Settings model
src/tools/engram/cli.py  # Config consumers
src/tools/engram/client.py  # Config consumers
src/tools/engram/mcp_server.py  # Config consumers
src/tools/engram/store.py  # Config consumers
src/tools/engram/symbols.py  # Config consumers
src/tools/engram/transcripts.py  # Config consumers
src/tools/engram/nudge.py  # Config consumers
tests/tools/engram/_pack_helpers.py  # Config consumers
tests/tools/engram/test_client.py  # Config consumers
tests/tools/engram/test_backlog_delivery.py  # Config consumers
tests/tools/engram/test_mcp_server_search.py  # Config consumers
tests/tools/engram/test_transcripts.py  # Config consumers (error_patterns)
tests/tools/engram/test_backfill.py  # Config consumers
tests/tools/engram/test_empty_sources.py  # Config consumers
tests/tools/engram/test_findings_store.py  # Config consumers
tests/tools/engram/test_harvest.py  # Config consumers
tests/tools/engram/test_indexer.py  # Config consumers
tests/tools/engram/test_memory_attribution.py  # Config consumers
tests/tools/engram/test_module_context.py  # Config consumers
tests/tools/engram/test_query.py  # Config consumers
tests/tools/engram/test_repo_memory.py  # Config consumers
tests/tools/engram/conftest.py  # Live-store isolation
tests/tools/engram/test_cli.py  # Live-store isolation
tests/tools/engram/test_cli_index_rebuild.py  # Live-store isolation
tests/tools/engram/test_write_lock.py  # Live-store isolation
docs/dev/project-management/prds/hold/00175-triage-the-rebuild-failure-test-leaves-default-v1.md  # Live-store isolation
docs/dev/project-management/prds/done/00175-triage-the-rebuild-failure-test-leaves-default-v1.md  # Live-store isolation
tests/tools/engram/test_settings_migration.py  # Legacy migration
docs/source/configuration.rst  # Legacy migration
CHANGELOG.md  # Legacy migration
```

### Module: Settings model

- **Maps to capability**: Settings model
- **Responsibility**: Read Engram values through the shared configuration layers and map them to existing library types.
- **Exports**: `EngramSettings`.
- New symbols: `settings.py`, `EngramSettings`, `test_settings.py`

### Module: Config consumers

- **Maps to capability**: Config consumers
- **Responsibility**: Pass settings to existing actions and resolve the same store and corpus paths. Keep tests off the live store.
- **Exports**: Existing command and library entry points.
- New symbols: `conftest.py`

### Module: Legacy migration

- **Maps to capability**: Legacy migration
- **Responsibility**: Test and document converting the previous configuration without modifying it.
- **Exports**: Migration guidance and fixtures.
- New symbols: `test_settings_migration.py`

## Dependency Graph

### Foundation Layer (Phase 0)

- **Settings model**: Depends on Phase 1 on master and its passing post-merge Test run.

### Core Layer (Phase 1)

- **Config consumers**: Depends on Settings model.

### Integration Layer (Phase 2)

- **Legacy migration**: Depends on Config consumers and Settings model.

## Implementation Phases

### Phase 0: Foundation

**Goal**: Prove equivalent settings and defaults with synthetic configs.

**Tasks**:

- [ ] Add the live-store tripwire and fix R7 (no deps) - Acceptance: the autouse fixture in `tests/tools/engram/conftest.py` fails `test_index_rebuild_failure_leaves_live_db_untouched` and the `test_cli.py` harvest dispatch tests at least once against the unfixed code (record the failing run), then `uv run pytest tests/tools/engram` passes with the real HOME and creates, deletes and locks nothing under `~/.local/share/engram` (compare a listing with mtimes before and after). 00175 moves to `prds/done/` with that evidence.
- [ ] Add EngramSettings using shared configuration layers (no deps) - Acceptance: `pytest tests/tools/engram/test_settings.py` exercises defaults, overrides, model and pack validation, `transcripts.error_patterns` (valid list, invalid regex named in the error, unset falls back to the defaults), and the no-file case writes no file.

**Exit Criteria**: YAML mappings preserve the values represented in the standalone config.

### Phase 1: Core

**Goal**: Use settings in the original call paths.

**Tasks**:

- [ ] Replace normal TOML reads at the current call sites. Premise: the Phase 1 entry points and test callers still match the inventory. Re-check the call sites before editing and report any incompatible change (depends on: Phase 0) - Acceptance: the Engram client, corpus, transcript and MCP tests exercise the same actions and a temporary data_dir routes DB, lock and rebuild staging paths together. `rg -n "tomllib|config\.toml" src/tools/engram` matches only the legacy-detection code. Every replaced TOML assertion has a YAML equivalent named in the task report.

**Exit Criteria**: Existing library actions run with YAML-derived configuration.

### Phase 2: Integration

**Goal**: Make migration explicit and verify the full change.

**Tasks**:

- [ ] Add the legacy-only preview, document canonical config paths, and add an Unreleased changelog entry (depends on: Phase 1) - Acceptance: `pytest tests/tools/engram/test_settings_migration.py` checks parseable output, exit 1, original file bytes, no store access and YAML precedence. A fixture copied from the production layout (three embeddings, a pin, and `[transcripts] error_patterns`) converts to YAML that the settings model accepts and that yields the same EngramConfig and error patterns. With legacy-only config, `nudge` exits 0 with empty stdout, and `mcp` answers `tools/call` with an `isError` result and valid JSON-RPC lines only.

**Exit Criteria**: Run the Engram pytest suite with a temporary home and store, Ruff lint and format on the changed Python paths, mypy on src/lib and src/tools, and the affected development checks once. Require the Gems Ubuntu/macOS Engram matrix (Python 3.11–3.15).

## Test Strategy

### Critical Scenarios

- **Happy path**: The same shortlist, pin, exclusions, error patterns and cap values are loaded from equivalent inputs → Expected: the same EngramConfig values and transcript error patterns.
- **Edge case**: A corpus-only action runs without embedding settings → Expected: it still uses configured exclusions and timing.
- **Error case**: Only legacy TOML exists → Expected: YAML preview and exit 1 for operator commands, no file mutation, and unchanged `nudge`/`mcp` contracts.
- **Error case**: A test reaches the real data dir → Expected: the tripwire fails it.

## Risks

- Default-path drift: assert existing data and lock locations separately from an explicit temporary data_dir.
- Live-store exposure in tests: use synthetic configurations and temporary home/store paths. The autouse tripwire guards every run, including Autopilot gate runs with the real HOME.
- Review record: [Engram port backlog review 2026-11-29](../../reviews/engram-port-backlog-review-2026-11-29.md) (H3, M4, M10).
