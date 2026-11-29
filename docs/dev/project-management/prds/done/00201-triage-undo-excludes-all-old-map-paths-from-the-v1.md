---
catchup: skip
design: skip
ledger: deferred/202611242230-deferred.json
ledger_key: 632a2c0611d1
source_prd: 00162-bim-migrate-ids-to-utc-v1.md
severity: high
---

# Triage: Undo excludes all old map paths from the new dependency scan; a new note at a...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202611242230`, ledger `deferred/202611242230-deferred.json`, type `owner-deferred`, cycle `2`, consensus `1/4`, raised against `00162-bim-migrate-ids-to-utc-v1.md`.

Issue: Undo excludes all old map paths from the new dependency scan; a new note at a vacated old path linking a migrated stem can lose its target

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `632a2c0611d1`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `632a2c0611d1` from `00162-bim-migrate-ids-to-utc-v1.md` until a human triages it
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
