---
catchup: skip
design: skip
ledger: deferred/202611291200-deferred.json
ledger_key: e071c742e7a0
source_prd: 00154-bim-tiromex-maintenance-v1.md
severity: high
---

# Triage: R6: Prior R14 is only partly fixed. Launchd still records the replacement has...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202611291200`, ledger `deferred/202611291200-deferred.json`, type `cap-overflow`, cycle `2`, consensus `1/3`, op_id `749a2fea42a6-dd6`, raised against `00154-bim-tiromex-maintenance-v1.md`.

Issue: R6: Prior R14 is only partly fixed. Launchd still records the replacement hash before writing the plist. Cron replacement now has the reverse failure window: if the new crontab lands and the manifest write fails, uninstall refuses the live job and retrying with different options also fails. Record both owned hashes before publication, then retire the previous hash after success. Test failures on both sides of publication.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `e071c742e7a0`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `e071c742e7a0` from `00154-bim-tiromex-maintenance-v1.md` until a human triages it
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
