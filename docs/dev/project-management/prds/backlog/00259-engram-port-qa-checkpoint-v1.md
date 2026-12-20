---
eligibility: test -f docs/dev/project-management/prds/done/00197-engram-port-click-cli-v1.md
design: skip
default_model: opus
model_tier_rationale: judgment - readiness of each held PRD is a check against landed code and evidence with no expression to transcribe, and a wrong promotion puts work into the unattended queue
---

# Engram port Phase 3: QA release checkpoint

Source: [Engram port plan](../../discovery/00163-engram-port-plan.md#required-qa-release-checkpoints) (Required QA release checkpoints, Phase 3 closeout) and the [QA handoff](../../discovery/00161-engram-qa-handoff.md). Split on 2026-12-10 from `00197-engram-port-click-cli-v1.md` by the backlog review (`docs/dev/project-management/audit-results/backlog-review-2026-12-10.md`, Reshapes): this PRD holds the QA release checkpoint of that PRD, and 00197 keeps the Click CLI.

## Overview

### Problem Statement

The port plan requires a QA release checkpoint at Phase 3 closeout. Held QA PRDs 00185 and 00187–00195 wait in `docs/dev/project-management/prds/hold/` until their prerequisites land. Nothing releases them unless a PRD does it, and a promoted PRD without a gate sorts before the 00198 cutover build.

### Target Users

The port agent, and the user, who reads the promoted and held summary instead of inspecting the directories.

### Success Metrics

- The Phase 3 QA checkpoint records evidence, promoted PRDs and exact held blockers in the QA handoff.
- 00186 and 00195 stay in `docs/dev/project-management/prds/hold/`.
- Each promoted PRD carries the post-cutover `eligibility:` line, or the handoff records its exemption.

## Functional Decomposition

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

### Module: QA release checkpoint

- **Maps to capability**: QA release checkpoint
- **Responsibility**: Audit prerequisites and move only verified-ready held PRDs.
- **Exports**: Updated QA handoff and prerequisite evidence.

## Dependency Graph

### Foundation Layer (Phase 0)

- **QA release checkpoint** (check and record): Depends on PRD 00197 being done (the `eligibility:` line).

### Core Layer (Phase 1)

- **QA release checkpoint** (gated promotion): Depends on the Phase 0 record.

### Integration Layer (Phase 2)

No module. The phase only confirms the final tree.

## Implementation Phases

### Phase 0: Foundation

**Goal**: Know which held QA PRDs are ready, with evidence.

**Tasks**:

- [ ] Check the held QA prerequisites and record the result in `docs/dev/project-management/discovery/00161-engram-qa-handoff.md` (no deps) - Acceptance: the handoff holds a Phase 3 checkpoint entry with the checked commit. It names each of 00185 and 00187–00195 either as ready, with its evidence paths, or as held, with its exact missing prerequisite. 00186 and 00195 are recorded as held.

**Exit Criteria**: The handoff entry covers every held QA PRD.

### Phase 1: Core

**Goal**: Promote only the ready PRDs, each behind the post-cutover gate.

**Tasks**:

- [ ] Move each PRD that the Phase 0 entry records as ready from `docs/dev/project-management/prds/hold/` to `docs/dev/project-management/prds/backlog/` with `git mv`, update its status and repair affected links (depends on: Phase 0) - Acceptance: each applicable held ID is either promoted with evidence or recorded with its exact blocker. 00186 and 00195 stay held. Each promoted PRD carries the post-cutover `eligibility:` line or a recorded exemption. `git diff --check` passes and moved PRD paths resolve. Premise: re-check each PRD's prerequisites right before its move; when one no longer holds, leave that PRD in hold and record the blocker.

**Exit Criteria**: Only PRDs that the handoff records as ready are in backlog.

### Phase 2: Integration

**Goal**: None beyond Phase 1.

**Tasks**: none.

**Exit Criteria**: `git diff --check` passes, and no link in the repository points at the old hold path of a promoted PRD.

## Test Strategy

### Critical Scenarios

- **Happy path**: A held PRD whose prerequisites landed with evidence → Expected: it moves to backlog with the post-cutover `eligibility:` line, and the handoff records the commit and the evidence.
- **Edge case**: 00186 or 00195 → Expected: it stays held, and the handoff names its Phase 4 prerequisite.
- **Error case**: A prerequisite is not done, or its evidence is missing → Expected: the PRD stays held, and the handoff records the exact missing prerequisite.

## Risks

- QA drift: document compatibility exceptions before moving an affected held PRD.
- Order: this PRD has a higher number than 00198, so it can run after the unattended 00198 build. Both checkpoints run before the attended cutover, re-check premises and keep 00186 and 00195 held, and every promoted PRD carries the post-cutover gate, so the order does not change the result.
- Review record: [Engram port backlog review 2026-11-29](../../reviews/engram-port-backlog-review-2026-11-29.md) (M9).
