---
catchup: skip
design: skip
ledger: deferred/202611242230-deferred.json
ledger_key: 9c8e84ba8ee4
source_prd: 00162-bim-migrate-ids-to-utc-v1.md
severity: 🟠
---

# Triage: Undo still checks path uniqueness on raw JSON strings. `notes/a.md` and `note...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202611242230`, ledger `deferred/202611242230-deferred.json`, type `deferred_decision`, cycle `2`, raised against `00162-bim-migrate-ids-to-utc-v1.md`.

Issue: Undo still checks path uniqueness on raw JSON strings. `notes/a.md` and `notes/./a.md` pass that check but become the same `Path`, so two map records can act on one file. Reject duplicate normalized paths before classification.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `9c8e84ba8ee4`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `9c8e84ba8ee4` from `00162-bim-migrate-ids-to-utc-v1.md` until a human triages it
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
