---
catchup: skip
design: skip
ledger: deferred/202612202042-deferred.json
ledger_key: ba2fb962b136
source_prd: 00154-bim-tiromex-maintenance-v1.md
severity: high
---

# Triage: R1: Cycle-3 R12 is still open at the user boundary. `_reload_old_job` records...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612202042`, ledger `deferred/202612202042-deferred.json`, type `cap-overflow`, cycle `4`, consensus `2/3`, raised against `00154-bim-tiromex-maintenance-v1.md`.

Issue: R1: Cycle-3 R12 is still open at the user boundary. `_reload_old_job` records the failed `launchctl bootstrap` with `exc.add_note`, but `CommandTxScheduleInstall.execute` returns `error=str(exc)`, which drops notes. Probe: a failed plist write plus a failed reload gives `error='write failed: plist'` with the old job left unloaded. The CHANGELOG claim that install reports both failures is false. The new tests hide this by joining `__notes__` themselves. Fix: put the notes into the command error and add a command-level test

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `ba2fb962b136`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `ba2fb962b136` from `00154-bim-tiromex-maintenance-v1.md` until a human triages it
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
