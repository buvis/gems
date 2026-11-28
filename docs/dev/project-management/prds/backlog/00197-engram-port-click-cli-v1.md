---
default_model: opus
model_tier_rationale: Byte-identical consumer contract and cross-cutting CLI adapter replacement.
eligibility: "git cat-file -e origin/master:docs/dev/project-management/prds/done/00196-engram-port-settings-v1.md"
---

# Engram port Phase 3: Click CLI and consumer contracts

Source: [Engram port plan](../../discovery/00161-engram-port-plan.md#phases-dependency-order) (Phase 3) and [Phase 2](00196-engram-port-settings-v1.md).

## Overview

### Problem Statement

The library has an internal argparse adapter. Replace it with the Gems Click adapter while preserving scripts that parse standalone Engram output.

### Target Users

Operators, Autopilot, catchup skills, Engram plugins and MCP clients.

### Success Metrics

- The standalone consumer matrix recorded at e413696 matches the Gems adapter in stdout bytes, stderr bytes, exit codes and applicable output artifacts.
- The internal module entry point exposes every planned branch. The installed console script remains deferred.
- The Phase 3 QA checkpoint records evidence, promoted PRDs and exact held blockers.

## Functional Decomposition

### Capability: Consumer baseline

#### Feature: Standalone goldens

- **Description**: Capture consumer calls from the pinned source commit.
- **Inputs**: The Consumer Cutover table, current consumer calls and synthetic repo, config, embedding and MCP fixtures.
- **Outputs**: Exact expected stdout, stderr, return codes and generated filenames/headings.
- **Behavior**: Capture baseline output from e413696. Substitute only the test-defined temporary root where necessary. Preserve TSV, JSON, streams, spacing, line order and exit codes. Exercise ENGRAM_NUDGE, ENGRAM_PACK_FILE and MCP initialize/tools/list/tools/call.

### Capability: Click adapter

#### Feature: Command coverage

- **Description**: Expose every command and mode in the retirement checklist.
- **Inputs**: query, four index modes, lookup, status, harvest, pack, mcp, nudge and both memory commands.
- **Outputs**: Click invocations equivalent to the existing consumer calls.
- **Behavior**: Use buvis_options, lazy imports and CommandResult boundaries. Keep shared logic in one implementation. Preserve repo-scope diagnostics and byte-exact machine output. Built-in help and Gems global options are additive. Redirect migrated tests to Click where appropriate and preserve their assertions.

### Capability: QA release checkpoint

#### Feature: Phase 3 readiness

- **Description**: Review held QA PRDs 00185 and 00187–00195 against landed code.
- **Inputs**: Held PRDs, builds, compatibility records and prerequisite results.
- **Outputs**: Commit/evidence references, promoted IDs and exact blockers.
- **Behavior**: Re-check premises before changing lifecycle or links. Move only ready PRDs to backlog, update their status and repair affected links. Keep 00186 on hold through the Phase 4 database checks. Any newly resolved prerequisite also triggers a downstream checkpoint.

## Structural Decomposition

### Repository Structure

```text
tests/tools/engram/fixtures/cli_contract.json  # Consumer baseline
tests/tools/engram/test_cli_contract.py  # Consumer baseline
src/tools/engram/cli.py  # Click adapter
src/tools/engram/__main__.py  # Click adapter
tests/tools/engram/_pack_helpers.py  # Click adapter
tests/tools/engram/test_backfill.py  # Click adapter
tests/tools/engram/test_backlog_delivery.py  # Click adapter
tests/tools/engram/test_cli.py  # Click adapter
tests/tools/engram/test_cli_embedding_errors.py  # Click adapter
tests/tools/engram/test_cli_index_rebuild.py  # Click adapter
tests/tools/engram/test_cli_index_status.py  # Click adapter
tests/tools/engram/test_cli_pack.py  # Click adapter
tests/tools/engram/test_cli_pack_diff.py  # Click adapter
tests/tools/engram/test_client.py  # Click adapter
tests/tools/engram/test_client_embed.py  # Click adapter
tests/tools/engram/test_empty_sources.py  # Click adapter
tests/tools/engram/test_findings.py  # Click adapter
tests/tools/engram/test_findings_store.py  # Click adapter
tests/tools/engram/test_followup_fixes.py  # Click adapter
tests/tools/engram/test_harvest.py  # Click adapter
tests/tools/engram/test_indexer.py  # Click adapter
tests/tools/engram/test_mcp_server.py  # Click adapter
tests/tools/engram/test_mcp_server_search.py  # Click adapter
tests/tools/engram/test_memory_attribution.py  # Click adapter
tests/tools/engram/test_memory_migrate.py  # Click adapter
tests/tools/engram/test_module_context.py  # Click adapter
tests/tools/engram/test_nudge.py  # Click adapter
tests/tools/engram/test_pack.py  # Click adapter
tests/tools/engram/test_pack_correctness.py  # Click adapter
tests/tools/engram/test_query.py  # Click adapter
tests/tools/engram/test_repo_memory.py  # Click adapter
tests/tools/engram/test_smoke.py  # Click adapter
tests/tools/engram/test_store.py  # Click adapter
docs/dev/project-management/discovery/00161-engram-qa-handoff.md  # QA release checkpoint
CHANGELOG.md  # QA release checkpoint
docs/dev/project-management/prds/hold/00185-engram-verify-embedding-model-identity-v1.md  # conditional QA move
docs/dev/project-management/prds/backlog/00185-engram-verify-embedding-model-identity-v1.md  # conditional QA move destination
docs/dev/project-management/prds/hold/00187-engram-validate-repository-registry-v1.md  # conditional QA move
docs/dev/project-management/prds/backlog/00187-engram-validate-repository-registry-v1.md  # conditional QA move destination
docs/dev/project-management/prds/hold/00188-engram-bound-indexing-to-repositories-v1.md  # conditional QA move
docs/dev/project-management/prds/backlog/00188-engram-bound-indexing-to-repositories-v1.md  # conditional QA move destination
docs/dev/project-management/prds/hold/00189-engram-unify-worktree-source-identity-v1.md  # conditional QA move
docs/dev/project-management/prds/backlog/00189-engram-unify-worktree-source-identity-v1.md  # conditional QA move destination
docs/dev/project-management/prds/hold/00190-engram-exclude-worktree-self-matches-v1.md  # conditional QA move
docs/dev/project-management/prds/backlog/00190-engram-exclude-worktree-self-matches-v1.md  # conditional QA move destination
docs/dev/project-management/prds/hold/00191-engram-protect-store-write-lifecycle-v1.md  # conditional QA move
docs/dev/project-management/prds/backlog/00191-engram-protect-store-write-lifecycle-v1.md  # conditional QA move destination
docs/dev/project-management/prds/hold/00192-engram-sanitize-retrieved-context-v1.md  # conditional QA move
docs/dev/project-management/prds/backlog/00192-engram-sanitize-retrieved-context-v1.md  # conditional QA move destination
docs/dev/project-management/prds/hold/00193-engram-isolate-malformed-input-failures-v1.md  # conditional QA move
docs/dev/project-management/prds/backlog/00193-engram-isolate-malformed-input-failures-v1.md  # conditional QA move destination
docs/dev/project-management/prds/hold/00194-engram-reject-imports-in-migrated-memory-v1.md  # conditional QA move
docs/dev/project-management/prds/backlog/00194-engram-reject-imports-in-migrated-memory-v1.md  # conditional QA move destination
docs/dev/project-management/prds/hold/00195-engram-correct-operating-documentation-v1.md  # conditional QA move
docs/dev/project-management/prds/backlog/00195-engram-correct-operating-documentation-v1.md  # conditional QA move destination
```

### Module: Consumer baseline

- **Maps to capability**: Consumer baseline
- **Responsibility**: Replay the fixed standalone contract on an isolated repository and store.
- **Exports**: Golden fixtures and replay tests.
- New symbols: `cli_contract.json`, `test_cli_contract.py`

### Module: Click adapter

- **Maps to capability**: Click adapter
- **Responsibility**: Map Click input to the existing commands and preserve command outcomes.
- **Exports**: The internal Click CLI and module launcher.
- New symbols: `__main__.py`

### Module: QA release checkpoint

- **Maps to capability**: QA release checkpoint
- **Responsibility**: Audit prerequisites and move only verified-ready held PRDs.
- **Exports**: Updated QA handoff and prerequisite evidence.

## Dependency Graph

### Foundation Layer (Phase 0)

- **Consumer baseline**: Depends on the settings PRD landing. Capture standalone output before CLI edits.

### Core Layer (Phase 1)

- **Click adapter**: Depends on Consumer baseline and Phase 2 settings.

### Integration Layer (Phase 2)

- **QA release checkpoint**: Depends on Click adapter and Consumer baseline.

## Implementation Phases

### Phase 0: Foundation

**Goal**: Freeze standalone behavior from the pinned source.

**Tasks**:

- [ ] Capture and replay the consumer fixture matrix (no deps) - Acceptance: `pytest tests/tools/engram/test_cli_contract.py -k standalone` verifies the recorded calls and output with temporary paths.

**Exit Criteria**: The captured corpus contains every applicable command and machine-readable result.

### Phase 1: Core

**Goal**: Replace argparse with Click and preserve consumer behavior.

**Tasks**:

- [ ] Wire all command paths and the module launcher. Premise: Phase 2 settings and Phase 1 command inventory are still present. Re-check before changing adapters and report drift (depends on: Phase 0) - Acceptance: `pytest tests/tools/engram/test_cli_contract.py` compares both adapters against the golden fixtures. `python -m engram --help` lists command groups and nested help covers both memory commands.
- [ ] Migrate internal adapter test callers without weakening assertions (depends on: Click adapter) - Acceptance: the affected tests exercise Click and preserve outcome coverage. The wiring check accepts the missing installed script.

**Exit Criteria**: Consumer tests pass. Packaging still defers the executable.

### Phase 2: Integration

**Goal**: Complete the Phase 3 QA checkpoint.

**Tasks**:

- [ ] Check the held QA prerequisites and update the tracked handoff (depends on: Phase 1) - Acceptance: each applicable held ID is either promoted with evidence or recorded with its exact blocker. 00186 stays held. `git diff --check` passes and moved PRD paths resolve.

**Exit Criteria**: Run the Engram pytest suite with a temporary home and store, Ruff lint and format on the changed Python paths, mypy on src/lib and src/tools, and the affected development checks once. Require the Gems Ubuntu/macOS Engram matrix (Python 3.11–3.15).

## Test Strategy

### Critical Scenarios

- **Happy path**: A tool uses `status --scope repo` outside a registered repo → Expected: the standalone stderr and exit code.
- **Edge case**: An agent requests a review pack → Expected: the same absolute path, four stdout lines and Findings precedent heading.
- **Error case**: MCP and nudge use stdio under automation → Expected: the same protocol bytes with no Rich markers.

## Risks

- Golden over-normalization: limit normalization to fixture-defined temporary roots.
- QA drift: document compatibility exceptions before moving an affected held PRD.
