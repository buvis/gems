---
default_model: opus
model_tier_rationale: TOML-to-YAML behavior equivalence across settings, command composition and data paths.
eligibility: "git cat-file -e origin/master:docs/dev/project-management/prds/done/00174-engram-port-core-library-v1.md && gh run view 46196836735 --repo buvis/gems --json conclusion --jq .conclusion | grep -qx success"
---

# Engram port Phase 2: Gems settings

Source: [Engram port plan](../../discovery/00161-engram-port-plan.md#phases-dependency-order) (Phase 2) and [PRD 00174](../done/00174-engram-port-core-library-v1.md).

## Overview

### Problem Statement

The port still reads standalone TOML and can create a default TOML file. Use the Gems settings loader before moving the CLI to Click.

### Target Users

Engram operators and maintainers of commands, MCP, hooks and agent callers.

### Success Metrics

- Equivalent TOML and YAML fixtures produce equal Engram configuration values and select the same data paths.
- Legacy-only TOML produces equivalent YAML on stdout and exit 1. The fixture file and store remain unchanged.
- Commands that read only corpus settings continue to operate without embedding configuration. The Gems wheel still omits the `engram` script.

## Functional Decomposition

### Capability: Settings model

#### Feature: Gems YAML settings

- **Description**: Read buvis-engram.yaml through the existing loader and layer order.
- **Inputs**: embedding entries (id and endpoint), pinned_id, code.exclude_globs, transcripts.in_flight_seconds, pack caps and data_dir.
- **Outputs**: Validated settings and the existing EngramConfig values.
- **Behavior**: Inherit GlobalSettings. Preserve the existing embedding shortlist, pack defaults and framing validation, code exclusions and 600-second transcript default. Default data_dir stays ~/.local/share/engram. Use the shared machine-local layer and preserve per-machine overrides.

### Capability: Config consumers

#### Feature: Settings composition

- **Description**: Feed validated settings to the library and keep embedding optional for corpus-only paths.
- **Inputs**: The settings model and existing command arguments.
- **Outputs**: Equivalent EngramConfig, corpus options, DB and lock paths.
- **Behavior**: Keep store schema, chunk/cache keys and command contracts. Reuse the selected data_dir consistently for the DB, lock and rebuild staging path. Keep CLI wiring internal until Phase 4. Re-check existing test consumers and preserve every assertion that still expresses parity.

### Capability: Legacy migration

#### Feature: Legacy-only configuration

- **Description**: Print the YAML equivalent through the command boundary when no Engram YAML applies and the old TOML exists.
- **Inputs**: The existing config.toml format and resolved YAML layers.
- **Outputs**: Equivalent YAML and exit 1 on legacy-only input.
- **Behavior**: Map [[embedding]] entries, [pinned].id, code, transcripts and pack. Keep list order and values. Effective Engram YAML takes precedence so cutover can keep the old file for rollback. Reject malformed input through the command error path. Never write a TOML or YAML file from this detection path.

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
tests/tools/engram/test_client.py  # Config consumers
tests/tools/engram/test_backlog_delivery.py  # Config consumers
tests/tools/engram/test_mcp_server_search.py  # Config consumers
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
- **Responsibility**: Pass settings to existing actions and resolve the same store and corpus paths.
- **Exports**: Existing command and library entry points.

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

- [ ] Add EngramSettings using shared configuration layers (no deps) - Acceptance: `pytest tests/tools/engram/test_settings.py` exercises defaults, overrides, model and pack validation.

**Exit Criteria**: YAML mappings preserve the values represented in the standalone config.

### Phase 1: Core

**Goal**: Use settings in the original call paths.

**Tasks**:

- [ ] Replace normal TOML reads at the current call sites. Premise: the Phase 1 entry points and test callers still match the inventory. Re-check the call sites before editing and report any incompatible change (depends on: Phase 0) - Acceptance: the Engram client, corpus, and MCP tests exercise the same actions and a temporary data_dir routes DB and lock paths together.

**Exit Criteria**: Existing library actions run with YAML-derived configuration.

### Phase 2: Integration

**Goal**: Make migration explicit and verify the full change.

**Tasks**:

- [ ] Add the legacy-only preview, document canonical config paths, and add an Unreleased changelog entry (depends on: Phase 1) - Acceptance: `pytest tests/tools/engram/test_settings_migration.py` checks parseable output, exit 1, original file bytes, no store access and YAML precedence.

**Exit Criteria**: Run the Engram pytest suite with a temporary home and store, Ruff lint and format on the changed Python paths, mypy on src/lib and src/tools, and the affected development checks once. Require the Gems Ubuntu/macOS Engram matrix (Python 3.11–3.15).

## Test Strategy

### Critical Scenarios

- **Happy path**: The same shortlist, pin, exclusions and cap values are loaded from equivalent inputs → Expected: the same EngramConfig values.
- **Edge case**: A corpus-only action runs without embedding settings → Expected: it still uses configured exclusions and timing.
- **Error case**: Only legacy TOML exists → Expected: YAML preview, exit 1 and no file mutation.

## Risks

- Default-path drift: assert existing data and lock locations separately from an explicit temporary data_dir.
- Live-store exposure in tests: use synthetic configurations and temporary home/store paths.
