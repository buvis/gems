---
catchup: skip
design: skip
ledger: deferred/202611291200-deferred.json
ledger_key: a55032f0cd1e
source_prd: 00153-bim-tiromex-ingest-v1.md
severity: high
---

# Triage: The index check still leaves two windows for losing another writer's staged c...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202611291200`, ledger `deferred/202611291200-deferred.json`, type `cap-overflow`, cycle `2`, consensus `1/4`, op_id `ab839fb97754-dd1`, raised against `00153-bim-tiromex-ingest-v1.md`.

Issue: The index check still leaves two windows for losing another writer's staged change. `_begin` can accept a new index entry made after `_check_plan`, and `commit_paths` can overwrite an entry made after its final `index_blobs` call but before `git add`. The new race tests cover neither window.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `a55032f0cd1e`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `a55032f0cd1e` from `00153-bim-tiromex-ingest-v1.md` until a human triages it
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
