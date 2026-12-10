---
catchup: skip
design: skip
ledger: deferred/202611291200-deferred.json
ledger_key: c0be1f9a6290
source_prd: 00254-bim-tx-ingest-recovery-hardening-v1.md
severity: high
---

# Triage: bim tx recovery: three gaps left open by the design review of PRD 00254, for...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202611291200`, ledger `deferred/202611291200-deferred.json`, type `design-open-item`, cycle `1`, raised against `00254-bim-tx-ingest-recovery-hardening-v1.md`.

Issue: bim tx recovery: three gaps left open by the design review of PRD 00254, for one follow-up PRD before feature/merge-klyreon-to-bim ships. (1) Recovery does not know the branch of the transaction: after a branch switch, since..HEAD holds no transaction commit and recovery reads not landed; a transaction that began on an unborn HEAD and then lost its branch reads the same. Fix idea: store the symbolic ref of HEAD in the manifest and stop when it differs. (2) landed_commit judges landed whole by changed names, not by tree content (design doc Alternatives option 5). (3) index_blobs and the expected map of commit_paths compare blob ids only, so a stage of the file mode only is replaced (option 6).

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `c0be1f9a6290`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `c0be1f9a6290` from `00254-bim-tx-ingest-recovery-hardening-v1.md` until a human triages it
- **Exports**: none

### Dependencies
- triage: No dependencies (foundation)

## Tasks

### Phase 0: Foundation
- [ ] triage: promote to backlog or close - Acceptance: this file is no longer under docs/dev/project-management/prds/hold/

### Phase 1: Core
No implementation tasks until attended triage.

## Success Criteria

- This file is no longer under `docs/dev/project-management/prds/hold/`.
