---
default_model: opus
model_tier_rationale: The executable changes tool ownership and cutover must prove production database parity.
eligibility: "sha=$(git log -1 --first-parent --format=%H origin/master -- docs/dev/project-management/prds/done/00197-engram-port-click-cli-v1.md) && [ ${#sha} -eq 40 ] && gh run list --repo buvis/gems --workflow test.yml --commit $sha --json conclusion --jq '.[0].conclusion' | grep -qx success"
---

# Engram port Phase 4: release and cutover

Source: [Engram port plan](../../discovery/00163-engram-port-plan.md#phases-dependency-order) (Phase 4), [Phase 3](00197-engram-port-click-cli-v1.md), R7 / hold stub 00175 (fixed and closed by [Phase 2](../wip/00196-engram-port-settings-v1.md)) and the [backlog review of 2026-11-29](../../reviews/engram-port-backlog-review-2026-11-29.md).

## Overview

### Problem Statement

Gems can import Engram but the standalone tool still owns the executable. Coordinate the first Gems release that owns the same command, and prove cutover preserves the existing store.

### Target Users

Engram operators and the agent plugins and skills that invoke the command.

### Success Metrics

- A wheel built from `feature/engram-cutover-script` with the Engram extra has one script, backed by the Click adapter, and passes isolated command smoke tests. No commit on master carries the script before the attended window.
- The attended install swap follows the runbook order and verifies the Gems command owner, portfolio status, a pack and MCP initialize. The status probe leaves the production database SHA-256 unchanged and no rebuild runs. Only then does `meta/engram-cutover-verification.md` with `production_cutover: passed` land on master.
- Rollback is rehearsed in a disposable home and restores the standalone with the e413696 dependency pins.
- Phase 4 QA evidence records what can leave hold, including the database prerequisite for 00186, after the production cutover.

## Functional Decomposition

### Capability: Cutover package

#### Feature: First executable release

- **Description**: Register the Phase 3 Click adapter in the wheel and remove its wiring deferral together.
- **Inputs**: The Click adapter and the release branch.
- **Outputs**: Wheel with the executable and updated changelog.
- **Behavior**: Re-check that Gems still omits the script and that the deferral belongs to Engram. Add the script and remove the deferral and its temporary test expectation in one change.
- **The script change must not reach master before the attended window.** Checked 2026-11-29 with uv 0.13.10 in a scratch tool dir: when tool A owns executable `clash` and tool B upgrades to a version that adds `clash`, `uv tool upgrade B` exits 0, relinks `clash` to B without a warning, and `uv tool list` shows both tools claiming it. Gems tools auto-upgrade buvis-gems on any run (`updater.check_and_update`). So any Gems release that carries the script swaps `~/.local/bin/engram` silently on the next Gems command, before the YAML exists and before the DB hash snapshot. That applies on every machine that has buvis-gems installed. The unattended build therefore commits the script change on a separate branch, `feature/engram-cutover-script`, and does not merge it. The branch holds the `[project.scripts]` entry, the removal of the `engram` entry from `DEFERRED_SCRIPTS` in `tools/lib/check_tool_wiring.py`, its test change and the release changelog entry. The rest of this PRD (docs, runbook, rehearsal record) merges normally. Merging that branch, the release and the swap are steps of the attended runbook.

#### Feature: R7 closure check

- **Description**: PRD 00196 owns the R7 fix and closes hold stub 00175.
- **Behavior**: Verify that 00175 is in `prds/done/` and that the 00196 tripwire fixture still guards every Engram test after the Phase 3 test migration. If either fails, fix it here before any cutover rehearsal.

### Capability: Cutover procedure

#### Feature: Install and prove

- **Description**: Prepare a preflight and attended handoff for releasing and swapping the tool.
- **Inputs**: A release candidate, existing standalone config, package ownership and data-dir snapshots.
- **Outputs**: Canonical YAML, Gems-owned executable and evidence of cutover checks.
- **Behavior**: Rehearse using a disposable home, store and install (uv's tool dir and tool bin dir environment variables pointed at a temp dir). Record rehearsal results only in `meta/engram-cutover-rehearsal.md`. Never create `meta/engram-cutover-verification.md` in the unattended build: its presence and its marker line gate PRD 00199, Engram 00028 and the promoted QA PRDs.
- **Attended runbook order** (write it as one numbered hand-off in `docs/source/tools/engram.rst`, in this order):
  1. Pause agent sessions that run `engram index` or `harvest` (catchup), so the DB cannot change during the window.
  2. Record `uv tool list`, the owner of `~/.local/bin/engram`, the data-dir file list and the DB SHA-256.
  3. Write `buvis-engram.yaml` from the legacy preview: endpoints, model ids and pin go to the machine-local layer `~/.local/.config/buvis/`, and shared values go to `~/.config/buvis/`. Keep `config.toml`.
  4. `uv tool uninstall engram`.
  5. Merge `feature/engram-cutover-script` and run the release.
  6. `uv tool upgrade buvis-gems` (or install with the `engram` extra), then check that `~/.local/bin/engram` resolves into the buvis-gems tool.
  7. Run read-only `engram status --scope portfolio` and compare the DB SHA-256 with step 2.
  8. Run `engram pack --cycle` against a disposable copy of the store, and check MCP initialize.
  9. Apply the agent-plugins README and agent-skills fallback patches recorded in the rehearsal file, in their own repos.
  10. Write `meta/engram-cutover-verification.md` on master, with the evidence and the exact line `production_cutover: passed`. Write that line only when steps 6 to 8 passed.
  11. Run the Phase 4 QA checkpoint (see Consumers and QA), then resume the agent sessions.
  12. Archive the `buvis/engram` GitHub repo, so one copy of the code remains. Do this only after Engram PRD 00028 is done: that PRD pushes a tag and a branch to the repo and runs its CI, and an archived repo rejects pushes. Also do it only when you no longer need the rollback. An archived repo stays readable, so the rollback can still install the e413696 tree.
- **Rollback** (rehearsed in the disposable home and documented next to the runbook):
  - Set `auto_update: false` for buvis-gems first, or the updater undoes the rollback.
  - Reinstall the standalone with `uv tool install --force` from the e413696 tree with explicit pins: `tree-sitter==0.26.1`, `tree-sitter-language-pack==1.25.2`, `sqlite-vec==0.1.9`. `uv tool install` ignores `uv.lock`, and Engram master now pins tree-sitter-language-pack 1.28.0 (buvis/engram ddae2e3), which would change chunk output under the production DB.
  - Check that `~/.local/bin/engram` points back into the standalone tool and that the installed versions match the pins.
- Never run a production rebuild.

### Capability: Consumers and QA

#### Feature: Consumer handoff

- **Description**: Update the two docs named in the Consumer Cutover table and confirm existing callers still work.
- **Inputs**: The released package and the separate agent-plugins and agent-skills repositories.
- **Outputs**: The `plugins/engram/README.md` install line in agent-plugins and the `docs/plugin-skills/review-work-completion/SKILL.md` fallback in agent-skills.
- **Behavior**: Re-check both paths and text in their own repos. The agent-plugins README has no install line yet (its Requirements section only says `engram` must be on PATH), so add one. Prepare the two edits as patches in `meta/engram-cutover-rehearsal.md` for runbook step 9: an unattended Gems build may not be allowed to write other repos (write-scope fence). The older frozen claude-autopilot repo remains untouched.
- **QA checkpoint owner**: The checkpoint that this unattended build runs happens before the production cutover, so it keeps 00186 and 00195 held. The attended runbook's step 11 repeats the checkpoint after `production_cutover: passed` is on master. It promotes 00186 only when the recorded status DB hash matched, promotes 00195 when the tool docs exist, and records the result in the QA handoff.

## Structural Decomposition

### Repository Structure

```text
pyproject.toml  # Cutover package (feature/engram-cutover-script branch only)
tools/lib/check_tool_wiring.py  # Cutover package (feature/engram-cutover-script branch only)
tests/dev/test_check_tool_wiring.py  # Cutover package (feature/engram-cutover-script branch only)
CHANGELOG.md  # Cutover package (feature/engram-cutover-script branch only)
tests/tools/engram/conftest.py  # Cutover package (R7 closure check)
docs/source/tools/engram.rst  # Cutover procedure
docs/source/index.rst  # Cutover procedure
docs/dev/project-management/discovery/00163-engram-port-plan.md  # Cutover procedure
docs/dev/project-management/discovery/00161-engram-qa-handoff.md  # Cutover procedure
docs/dev/project-management/meta/engram-cutover-rehearsal.md  # Cutover procedure (unattended build writes this one only)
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
- **Responsibility**: Prepare the first wheel with the CLI on an unmerged release branch, and confirm the R7 tripwire still holds.
- **Exports**: Installed `engram` entry point (after the attended merge).

### Module: Cutover procedure

- **Maps to capability**: Cutover procedure
- **Responsibility**: Document and verify the release, rollback and no-rebuild install swap.
- **Exports**: Cutover runbook and recorded operational evidence.
- New symbols: `engram.rst`, `engram-cutover-rehearsal.md`. The attended step creates `engram-cutover-verification.md`; this build never does.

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

- [ ] Wire the executable and changelog on `feature/engram-cutover-script`, branched from the PRD branch and pushed but not merged. Re-check that both the deferral and old wheel premise hold before editing (no deps) - Acceptance: on that branch, `python tools/lib/check_tool_wiring.py` and `pytest tests/dev/test_check_tool_wiring.py` pass, and a wheel installed into a disposable environment has one functional `engram` script. On the PRD branch, `rg -n '^engram\s*=' pyproject.toml` matches only the extra line.
- [ ] Confirm the R7 closure (no deps) - Acceptance: 00175 is in `prds/done/`, and a deliberate live-path access in a scratch test makes the 00196 tripwire fail (drop the scratch test afterwards).

**Exit Criteria**: The candidate wheel and isolated tests are ready for cutover.

### Phase 1: Core

**Goal**: Rehearse the install swap and prepare the attended handoff.

**Tasks**:

- [ ] Write and exercise the cutover/rollback procedure (depends on: Phase 0) - Acceptance: in a disposable tool dir, install a fake standalone `engram`, then run the runbook order against a locally built wheel. Prove script ownership after step 6, YAML parity, portfolio status, a pack and MCP initialize. Then run the rollback and prove that `engram` resolves back into the standalone tool with tree-sitter 0.26.1, tree-sitter-language-pack 1.25.2 and sqlite-vec 0.1.9. Also show the unsafe order (upgrade without step 4) silently relinking `engram`, so the runbook's warning stays backed by evidence. Record all of it in `meta/engram-cutover-rehearsal.md` only.

**Exit Criteria**: The runbook separates disposable checks from the attended release, live config and tool swap. The unattended build stops at release readiness: `feature/engram-cutover-script` pushed and unmerged, and no `engram-cutover-verification.md` on any branch.

### Phase 2: Integration

**Goal**: Prepare consumer docs and record the phase gates.

**Tasks**:

- [ ] Prepare the external consumer docs and check held QA prerequisites after the corresponding evidence lands (depends on: Phase 1) - Acceptance: paths and install snippets resolve, the external patches are recorded for the attended step, and the handoff names each promoted QA PRD or exact blocker. Keep 00186 and 00195 held. The runbook's step 11 names the post-cutover checkpoint.

**Exit Criteria**: Run the Engram pytest suite with a temporary home and store, Ruff lint and format on the changed Python paths, mypy on src/lib and src/tools, and the affected development checks once. Require the Gems Ubuntu/macOS Engram matrix (Python 3.11–3.15). The separate attended cutover closes Phase 4 only when the verification file is on master with the release, installed executable provenance, status, pack, MCP and before/after hash results, and the line `production_cutover: passed`.

## Test Strategy

### Critical Scenarios

- **Happy path**: Standalone and Gems installs are swapped in a temporary home → Expected: one executable owned by Gems.
- **Edge case**: Config has a machine-only embedding pin → Expected: the machine-local YAML keeps it and the standalone rollback file stays available.
- **Error case**: Status changes the DB hash or fails unexpectedly → Expected: the handoff stops and follows the rollback procedure. 00186 stays held.
- **Error case**: buvis-gems upgrades while the standalone still owns `engram` → Expected: never happens in the runbook order. The rehearsal shows that uv relinks silently when the order is wrong.

## Risks

- Executable collision: uv 0.13.10 `tool upgrade` relinks an executable another tool owns, exits 0 and gives no warning (checked 2026-11-29). The Gems auto-updater makes any release an install swap. Keep the script off master until the attended window, and uninstall the standalone before the release. Re-check the actual owner before any uninstall.
- Other machines: any machine with buvis-gems installed gets the script on its next Gems run after the release. Check each machine that has a standalone `engram` before releasing.
- Concurrent writers: catchup in other sessions runs `engram index`/`harvest`. Pause them in step 1, or the hash check fails for the wrong reason.
- Production data: rehearse first and keep tests and the pack smoke test on disposable storage. Release and production changes follow the attended boundary.
- Parity exceptions: keep R15 and R16 as post-cutover review items from PRD 00174.
- Two copies drift: until step 12, `buvis/engram` is the installed code and `src/tools/engram/` is the port. Make each change in both. Example (2026-12-09): the note on the detached embedding server in `embed()` went in as gems 5f856dbc and engram df9b0e8.
