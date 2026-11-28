---
default_model: opus
model_tier_rationale: Byte-identical consumer contract and cross-cutting CLI adapter replacement.
eligibility: "sha=$(git log -1 --first-parent --format=%H origin/master -- docs/dev/project-management/prds/done/00196-engram-port-settings-v1.md) && [ ${#sha} -eq 40 ] && gh run list --repo buvis/gems --workflow test.yml --commit $sha --json conclusion --jq '.[0].conclusion' | grep -qx success"
---

# Engram port Phase 3: Click CLI and consumer contracts

Source: [Engram port plan](../../discovery/00161-engram-port-plan.md#phases-dependency-order) (Phase 3) and [Phase 2](../wip/00196-engram-port-settings-v1.md).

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
- **Behavior**: Capture baseline output from e413696. Substitute only the test-defined temporary root where necessary, plus the parity exceptions listed below. Preserve TSV, JSON, streams, spacing, line order and exit codes. Exercise ENGRAM_NUDGE, ENGRAM_PACK_FILE and MCP initialize/tools/list/tools/call.
- **Provenance**: A committed capture script (`tests/tools/engram/fixtures/capture_cli_contract.py`, run by hand, never by pytest) runs the standalone tree at e413696, not the Gems port. Use `git -C ~/git/src/github.com/buvis/engram archive e413696` with that tree's `uv.lock` (`uv sync --locked`), or the installed standalone tool after checking that its `site-packages/engram` matches `src/engram` at e413696. Run under a temporary HOME. Point every embedding entry at a fake loopback server, and put no `llama-server` on PATH so a misconfigured fixture fails instead of downloading a model. The fixture header records the source SHA, the dependency versions (sqlite-vec, tree-sitter, tree-sitter-language-pack) and the capture command. The test asserts that the header SHA is e413696.
- **Required calls** (one fixture case each; the 00028 retirement checklist depends on them):
  - `query --scope repo "<q>" -k 5` and `query --scope portfolio --corpus findings "<q>"`: TSV.
  - Bare `index` in a registered repo, then again with unchanged content (embeds nothing). `index --reembed-code` (`re-embedded N code chunks`). `index --backfill-code`. `index --rebuild` on a temp store, and `index --rebuild` while the write lock is held (busy error, exit 1).
  - `lookup --name` and `lookup --file`, a hit and a miss (exit 1).
  - `status --scope repo` inside a registered repo and outside one (catchup's exact call, agent-plugins plugins/autopilot/scripts/catchup.py line 41; stderr `not inside a registered repo`), and a stale/dead store (exit 1).
  - `harvest` of a review file and of a malformed file (per-file `path<TAB>outcome<TAB>count` lines and exit codes).
  - Autopilot 0.10.0's exact call `pack --cycle ID --prd ABS --capsule <relative capsule path>` (installed autopilot 0.10.0, skills/run-autopilot/cli/review_stage.py line 336): four stdout lines, absolute pack path first, `docs/dev/tmp/engram-pack-ID.md` with `## Findings precedent`. Also `pack --diff`, which writes `review-diff-{id}.diff`.
  - `mcp`: initialize, tools/list (`engram_query`), tools/call with a hit, no hits, and invalid arguments.
  - `nudge` for claude, codex, copilot and plain; `ENGRAM_NUDGE=off`; `ENGRAM_PACK_FILE` filtering; an unreadable payload (exit 0).
  - `memory check` with and without violations. `memory migrate` dry run, `--apply`, and the refusal and rollback cases.
- **Parity exceptions** (asserted separately, never normalized away silently):
  - MCP `initialize` `serverInfo.version`: the standalone reports its distribution version (`0.1.0` in the installed tool), and the port reports `unknown` (`mcp_server._server_version` looks up a distribution named `engram`). Decide the Gems value and assert it on its own.
  - Error text that names the config file path or TOML section names changes with Phase 2 settings. Assert the new text on its own and keep the exit code and stream.
  - Any other difference stops the task, and the task report records it.

### Capability: Click adapter

#### Feature: Command coverage

- **Description**: Expose every command and mode in the retirement checklist.
- **Inputs**: query, four index modes, lookup, status, harvest, pack, mcp, nudge and both memory commands.
- **Outputs**: Click invocations equivalent to the existing consumer calls.
- **Behavior**: Use buvis_options, lazy imports and CommandResult boundaries. Keep shared logic in one implementation. Preserve repo-scope diagnostics and byte-exact machine output. Built-in help and Gems global options are additive. Redirect migrated tests to Click where appropriate and preserve their assertions.
- **Auto-update is not additive**: `buvis_options` runs `updater.check_and_update` on every call. That can mean a network check, `uv cache clean`, `uv tool upgrade` and an `execvp` restart. A failed upgrade writes no back-off (`executor._run_update_locked`), so in the agent sandbox, where the uv tools directory is read-only, every call tries again. `nudge` runs on every agent tool call under a 12-second hook timeout. `mcp` speaks JSON-RPC on stdout. So `engram` never runs the auto-updater for `nudge` or `mcp`. It also skips it for `query`, `status`, `pack`, `harvest`, `index` and `lookup`, which agents call in scripts. The explicit `--update` flag still works. A contract test runs `nudge` and `mcp` with `auto_update: true` and a fake updater, and asserts that the updater is never called.

### Capability: QA release checkpoint

#### Feature: Phase 3 readiness

- **Description**: Review held QA PRDs 00185 and 00187–00195 against landed code.
- **Inputs**: Held PRDs, builds, compatibility records and prerequisite results.
- **Outputs**: Commit/evidence references, promoted IDs and exact blockers.
- **Behavior**: Re-check premises before changing lifecycle or links. Move only ready PRDs to backlog, update their status and repair affected links. Keep 00186 on hold through the Phase 4 database checks. Keep 00195 on hold until the Phase 4 tool docs exist. Any newly resolved prerequisite also triggers a downstream checkpoint.
- **Ordering after promotion**: Autopilot picks the lowest backlog number first. Without a gate, every promoted QA PRD (00185, 00187–00194) runs before 00198, so the cutover would prove a changed build rather than e413696 parity. Give each promoted PRD this `eligibility:` line, which opens only after the attended production cutover: `git show origin/master:docs/dev/project-management/meta/engram-cutover-verification.md | grep -qx 'production_cutover: passed'`. Record the reason in the handoff. A PRD may skip the gate only when the handoff explains why it cannot change the cutover checks (status DB bytes, pack, MCP, nudge, executable).

## Structural Decomposition

### Repository Structure

```text
tests/tools/engram/fixtures/cli_contract.json  # Consumer baseline
tests/tools/engram/fixtures/capture_cli_contract.py  # Consumer baseline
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
- New symbols: `cli_contract.json`, `capture_cli_contract.py`, `test_cli_contract.py`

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

- [ ] Capture and replay the consumer fixture matrix (no deps) - Acceptance: run the capture script twice against e413696 and get byte-identical JSON. `pytest tests/tools/engram/test_cli_contract.py -k standalone` asserts that the header SHA is e413696 and that every case in "Required calls" is present.

**Exit Criteria**: The captured corpus contains every case in "Required calls" and comes from e413696 by recorded provenance.

### Phase 1: Core

**Goal**: Replace argparse with Click and preserve consumer behavior.

**Tasks**:

- [ ] Wire all command paths and the module launcher. Premise: Phase 2 settings and Phase 1 command inventory are still present. Re-check before changing adapters and report drift (depends on: Phase 0) - Acceptance: `pytest tests/tools/engram/test_cli_contract.py` compares the Click adapter against the golden fixtures, with only the listed parity exceptions asserted separately. The auto-update contract test passes. `python -m engram --help` lists command groups and nested help covers both memory commands.
- [ ] Migrate internal adapter test callers without weakening assertions (depends on: Click adapter) - Acceptance: the affected tests exercise Click and preserve outcome coverage. The wiring check accepts the missing installed script.

**Exit Criteria**: Consumer tests pass. Packaging still defers the executable.

### Phase 2: Integration

**Goal**: Complete the Phase 3 QA checkpoint.

**Tasks**:

- [ ] Check the held QA prerequisites and update the tracked handoff (depends on: Phase 1) - Acceptance: each applicable held ID is either promoted with evidence or recorded with its exact blocker. 00186 and 00195 stay held. Each promoted PRD carries the post-cutover `eligibility:` line or a recorded exemption. `git diff --check` passes and moved PRD paths resolve.

**Exit Criteria**: Run the Engram pytest suite with a temporary home and store, Ruff lint and format on the changed Python paths, mypy on src/lib and src/tools, and the affected development checks once. Require the Gems Ubuntu/macOS Engram matrix (Python 3.11–3.15).

## Test Strategy

### Critical Scenarios

- **Happy path**: A tool uses `status --scope repo` outside a registered repo → Expected: the standalone stderr and exit code.
- **Edge case**: An agent requests a review pack → Expected: the same absolute path, four stdout lines and Findings precedent heading.
- **Error case**: MCP and nudge use stdio under automation → Expected: the same protocol bytes with no Rich markers.

## Risks

- Golden over-normalization: limit normalization to fixture-defined temporary roots and the listed parity exceptions.
- Circular goldens: fixtures generated from the Gems port would prove nothing. The provenance header and capture script prevent that.
- QA drift: document compatibility exceptions before moving an affected held PRD.
- Review record: [Engram port backlog review 2026-11-29](../../reviews/engram-port-backlog-review-2026-11-29.md) (H4, M1, M2, M3, M5, M9).
