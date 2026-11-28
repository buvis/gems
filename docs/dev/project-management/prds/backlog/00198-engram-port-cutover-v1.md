---
default_model: opus
model_tier_rationale: The executable changes tool ownership and cutover must prove production database parity.
eligibility: "git cat-file -e origin/master:docs/dev/project-management/prds/done/00197-engram-port-click-cli-v1.md"
---

# Engram port Phase 4: release and cutover

Source: [Engram port plan](../../discovery/00161-engram-port-plan.md#phases-dependency-order) (Phase 4), [Phase 3](00197-engram-port-click-cli-v1.md) and [R7 / 00175](../hold/00175-triage-the-rebuild-failure-test-leaves-default-v1.md).

## Overview

### Problem Statement

Gems can import Engram but the standalone tool still owns the executable. Coordinate the first Gems release that owns the same command, and prove cutover preserves the existing store.

### Target Users

Engram operators and the agent plugins and skills that invoke the command.

### Success Metrics

- An installed wheel with the Engram extra has one script, backed by the Click adapter, and passes isolated command smoke tests.
- The attended install swap verifies the Gems command owner, portfolio status, a pack and MCP initialize. The status probe leaves the production database SHA-256 unchanged and no rebuild runs.
- Phase 4 QA evidence records what can leave hold, including the database prerequisite for 00186.

## Functional Decomposition

### Capability: Cutover package

#### Feature: First executable release

- **Description**: Register the Phase 3 Click adapter in the wheel and remove its wiring deferral together.
- **Inputs**: The Click adapter and the release branch.
- **Outputs**: Wheel with the executable and updated changelog.
- **Behavior**: Re-check that Gems still omits the script and that the deferral belongs to Engram. Add the script and remove the deferral and its temporary test expectation in one change. Coordinate the merge and release as one cutover window.

#### Feature: Rebuild and harvest isolation

- **Description**: Resolve R7 before any cutover tests.
- **Inputs**: The rebuild failure test and harvest tests that reach the default store or lock.
- **Outputs**: Tests using only tmp_path and a closed triage stub.
- **Behavior**: Re-check the current Phase 3 call sites, redirect the effective store/lock default for affected tests and prove that the live default cannot be touched. Keep the original failure and harvest assertions. Close 00175 only with verified evidence.

### Capability: Cutover procedure

#### Feature: Install and prove

- **Description**: Prepare a preflight and attended handoff for releasing and swapping the tool.
- **Inputs**: A release candidate, existing standalone config, package ownership and data-dir snapshots.
- **Outputs**: Canonical YAML, Gems-owned executable and evidence of cutover checks.
- **Behavior**: Rehearse using a disposable home, store and install. In the attended cutover, capture the DB SHA-256 and data-dir inventory, preserve the standalone TOML and write equivalent YAML to the canonical shared or machine-local layer. Swap the standalone install for buvis-gems[engram] through the existing release procedure. Compare the before/after DB hash around read-only status before running any pack check. Run pack against a disposable copy so its write paths never touch the live DB. Verify MCP initialize, sysup upgrade routing and rollback. Never run a production rebuild. Record the successful operational checks on master in the named verification file.

### Capability: Consumers and QA

#### Feature: Consumer handoff

- **Description**: Update the two docs named in the Consumer Cutover table and confirm existing callers still work.
- **Inputs**: The released package and the separate agent-plugins and agent-skills repositories.
- **Outputs**: The `plugins/engram/README.md` install line in agent-plugins and the `docs/plugin-skills/review-work-completion/SKILL.md` fallback in agent-skills.
- **Behavior**: Re-check both paths and text in their own repos. Prepare scoped docs changes there. The older frozen claude-autopilot repo remains untouched. Repeat the QA checkpoint with exact blockers and release 00186 only after the original database checks pass.

## Structural Decomposition

### Repository Structure

```text
pyproject.toml  # Cutover package
tools/lib/check_tool_wiring.py  # Cutover package
tests/dev/test_check_tool_wiring.py  # Cutover package
tests/tools/engram/test_cli_index_rebuild.py  # Cutover package
tests/tools/engram/test_cli.py  # Cutover package
tests/tools/engram/test_harvest.py  # Cutover package
CHANGELOG.md  # Cutover package
docs/dev/project-management/prds/hold/00175-triage-the-rebuild-failure-test-leaves-default-v1.md  # Cutover package
docs/dev/project-management/prds/done/00175-triage-the-rebuild-failure-test-leaves-default-v1.md  # Cutover package
docs/source/tools/engram.rst  # Cutover procedure
docs/source/index.rst  # Cutover procedure
docs/dev/project-management/discovery/00161-engram-port-plan.md  # Cutover procedure
docs/dev/project-management/discovery/00161-engram-qa-handoff.md  # Cutover procedure
docs/dev/project-management/meta/engram-cutover-verification.md  # Cutover procedure
docs/dev/project-management/discovery/00161-engram-qa-handoff.md  # Consumers and QA
docs/dev/project-management/prds/hold/00185-engram-verify-embedding-model-identity-v1.md  # conditional QA move
docs/dev/project-management/prds/backlog/00185-engram-verify-embedding-model-identity-v1.md  # conditional QA move destination
docs/dev/project-management/prds/hold/00186-engram-index-chunks-by-source-v1.md  # conditional QA move
docs/dev/project-management/prds/backlog/00186-engram-index-chunks-by-source-v1.md  # conditional QA move destination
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

### Module: Cutover package

- **Maps to capability**: Cutover package
- **Responsibility**: Prepare the first wheel with the CLI and isolate any tests that can touch the live Engram store.
- **Exports**: Installed `engram` entry point.

### Module: Cutover procedure

- **Maps to capability**: Cutover procedure
- **Responsibility**: Document and verify the release, rollback and no-rebuild install swap.
- **Exports**: Cutover runbook and recorded operational evidence.
- New symbols: `engram.rst`, `engram-cutover-verification.md`

### Module: Consumers and QA

- **Maps to capability**: Consumers and QA
- **Responsibility**: Keep external consumer references current and report QA readiness.
- **Exports**: Updated install references and phase closeout evidence.

## Dependency Graph

### Foundation Layer (Phase 0)

- **Cutover package**: Depends on Phase 3 on master.

### Core Layer (Phase 1)

- **Cutover procedure**: Depends on Cutover package.

### Integration Layer (Phase 2)

- **Consumers and QA**: Depends on Cutover procedure and Cutover package.

## Implementation Phases

### Phase 0: Foundation

**Goal**: Validate the package and isolate the deferred tests.

**Tasks**:

- [ ] Wire the executable and changelog on the implementation branch. Re-check that both the deferral and old wheel premise hold before editing (no deps) - Acceptance: `python tools/lib/check_tool_wiring.py` and `pytest tests/dev/test_check_tool_wiring.py` pass. A wheel installed into a disposable environment has one functional `engram` script.
- [ ] Fix R7 and close stub 00175 only after the tests prove confinement (depends on: Phase 3 test paths) - Acceptance: run the rebuild failure and affected harvest tests with a tripwire on the live default. Verify the temporary lock and rebuild paths stay under the test root.

**Exit Criteria**: The candidate wheel and isolated tests are ready for cutover.

### Phase 1: Core

**Goal**: Rehearse the install swap and prepare the attended handoff.

**Tasks**:

- [ ] Write and exercise the cutover/rollback procedure (depends on: Phase 0) - Acceptance: a disposable install proves script ownership, YAML parity, portfolio status, a pack and MCP initialize. Record the dry-run result separately from production evidence.

**Exit Criteria**: The runbook separates disposable checks from the attended release, live config and tool swap. The unattended build stops at release readiness.

### Phase 2: Integration

**Goal**: Prepare consumer docs and record the phase gates.

**Tasks**:

- [ ] Prepare the external consumer docs and check held QA prerequisites after the corresponding evidence lands (depends on: Phase 1) - Acceptance: paths and install snippets resolve and the handoff names each promoted QA PRD or exact blocker. Keep 00186 held until the production hash check is recorded.

**Exit Criteria**: Run the Engram pytest suite with a temporary home and store, Ruff lint and format on the changed Python paths, mypy on src/lib and src/tools, and the affected development checks once. Require the Gems Ubuntu/macOS Engram matrix (Python 3.11–3.15). The separate attended cutover closes Phase 4 only when the verification file is on master with the release, installed executable provenance, status, pack, MCP and before/after hash results.

## Test Strategy

### Critical Scenarios

- **Happy path**: Standalone and Gems installs are swapped in a temporary home → Expected: one executable owned by Gems.
- **Edge case**: Config has a machine-only embedding pin → Expected: the machine-local YAML keeps it and the standalone rollback file stays available.
- **Error case**: Status changes the DB hash or fails unexpectedly → Expected: the handoff stops and follows the rollback procedure. 00186 stays held.

## Risks

- Executable collision: coordinate the release and install ownership change. Re-check the actual owner before any uninstall.
- Production data: rehearse first and keep tests and the pack smoke test on disposable storage. Release and production changes follow the attended boundary.
- Parity exceptions: keep R15 and R16 as post-cutover review items from PRD 00174.
