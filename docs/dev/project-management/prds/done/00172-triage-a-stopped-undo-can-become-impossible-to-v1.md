---
catchup: skip
design: skip
ledger: deferred/202611242230-deferred.json
ledger_key: 63c73154405a
source_prd: 00162-bim-migrate-ids-to-utc-v1.md
severity: 🟠
---

# Triage: A stopped undo can become impossible to resume in the byte-identical chain th...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202611242230`, ledger `deferred/202611242230-deferred.json`, type `deferred_decision`, cycle `2`, raised against `00162-bim-migrate-ids-to-utc-v1.md`.

Issue: A stopped undo can become impossible to resume in the byte-identical chain this rework targets. If undo restores B first and stops before restoring A, B’s restored bytes can match A’s after hash while A’s verified undo temp still exists. `_classify` chooses the live path first, so the retry tries to stage it into the occupied temp. Resolve source ownership using the verified undo temp and test a stop after B’s restore.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `63c73154405a`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `63c73154405a` from `00162-bim-migrate-ids-to-utc-v1.md` until a human triages it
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
