---
catchup: skip
design: skip
ledger: deferred/202612202042-deferred.json
ledger_key: 1c8ea0f10ccd
source_prd: 00154-bim-tiromex-maintenance-v1.md
severity: high
---

# Triage: R12: `_prior_doubts` determines historical membership using the current file'...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612202042`, ledger `deferred/202612202042-deferred.json`, type `cap-overflow`, cycle `4`, consensus `1/3`, raised against `00154-bim-tiromex-maintenance-v1.md`.

Issue: R12: `_prior_doubts` determines historical membership using the current file's resolved path. Replacing the sole committed disagreeing concept with a symlink outside the folder excludes its historical objection and permits permanent assent. Determine membership from the Git-relative pathname independently of the working copy. Test a tracked file-type change.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `1c8ea0f10ccd`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `1c8ea0f10ccd` from `00154-bim-tiromex-maintenance-v1.md` until a human triages it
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
