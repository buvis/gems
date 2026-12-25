---
catchup: skip
design: skip
ledger: deferred/202612202042-deferred.json
ledger_key: 561ea368e312
source_prd: 00154-bim-tiromex-maintenance-v1.md
severity: high
---

# Triage: R8: The WebUI discards every tx command result: `doExec` ignores the envelope...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612202042`, ledger `deferred/202612202042-deferred.json`, type `cap-overflow`, cycle `4`, consensus `1/3`, raised against `00154-bim-tiromex-maintenance-v1.md`.

Issue: R8: The WebUI discards every tx command result: `doExec` ignores the envelope returned by `execAction` and shows only "<label>: done" for 3 seconds. The `tx_status` dashboard, `tx_maintain` transitions, candidates, prunes and lint warnings, ingest output, and the "nothing done, lock held" warning are never shown, and a lock-busy run reads as done. The spec requires equivalent outcomes surfaced through each interface.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `561ea368e312`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `561ea368e312` from `00154-bim-tiromex-maintenance-v1.md` until a human triages it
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
