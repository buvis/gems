---
catchup: skip
design: skip
ledger: deferred/202612202042-deferred.json
ledger_key: 72651203aabf
source_prd: 00154-bim-tiromex-maintenance-v1.md
severity: high
---

# Triage: R2: `_complete` raises `ConcurrentChangeError` after the commit has landed an...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612202042`, ledger `deferred/202612202042-deferred.json`, type `cap-overflow`, cycle `4`, consensus `2/3`, raised against `00154-bim-tiromex-maintenance-v1.md`.

Issue: R2: `_complete` raises `ConcurrentChangeError` after the commit has landed and `_finish` has removed its manifest. The caller receives no returned SHA and can report the committed deletion as skipped, omitting it from maintenance commits and the journal. Return the landed SHA with a separate warning for preserved bytes and test the complete maintenance result.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `72651203aabf`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `72651203aabf` from `00154-bim-tiromex-maintenance-v1.md` until a human triages it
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
