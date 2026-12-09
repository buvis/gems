---
catchup: skip
design: skip
ledger: deferred/202611291200-deferred.json
ledger_key: 5cf1cd36bcdd
source_prd: 00153-bim-tiromex-ingest-v1.md
severity: high
---

# Triage: `landed_commit` treats every `GitCommitError` from the HEAD probe as unborn H...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202611291200`, ledger `deferred/202611291200-deferred.json`, type `cap-overflow`, cycle `2`, consensus `1/4`, op_id `ab839fb97754-dd3`, raised against `00153-bim-tiromex-ingest-v1.md`.

Issue: `landed_commit` treats every `GitCommitError` from the HEAD probe as unborn HEAD. A timeout after a commit landed can send recovery down the rollback path. The new HEAD test creates an unborn branch with a dirty index, so it can pass at the preflight check without exercising a failed HEAD probe.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `5cf1cd36bcdd`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `5cf1cd36bcdd` from `00153-bim-tiromex-ingest-v1.md` until a human triages it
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
