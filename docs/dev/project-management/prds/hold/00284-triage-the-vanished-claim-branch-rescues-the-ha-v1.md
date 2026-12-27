---
catchup: skip
design: skip
ledger: deferred/202612270031-deferred.json
ledger_key: 19b6d7f41eb4
source_prd: 00269-bim-archive-no-hardlink-and-source-edit-safe-v1.md
severity: high
---

# Triage: The vanished-claim branch rescues the handle even when `_is_unchanged` never...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612270031`, ledger `deferred/202612270031-deferred.json`, type `design-rework`, cycle `2`, consensus `1/3`, raised against `00269-bim-archive-no-hardlink-and-source-edit-safe-v1.md`.

Issue: The vanished-claim branch rescues the handle even when `_is_unchanged` never verified its identity. A replacement between opening and renaming the source can leave the handle bound to a different file. Track successful verification and restrict late-edit rescue to the verified handle.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `19b6d7f41eb4`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `19b6d7f41eb4` from `00269-bim-archive-no-hardlink-and-source-edit-safe-v1.md` until a human triages it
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
