---
catchup: skip
design: skip
ledger: deferred/202612202042-deferred.json
ledger_key: 3f18d3542d27
source_prd: 00154-bim-tiromex-maintenance-v1.md
severity: high
---

# Triage: R6: Prune deletes a note that has a backlink from outside tiromex when the li...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612202042`, ledger `deferred/202612202042-deferred.json`, type `cap-overflow`, cycle `4`, consensus `1/3`, raised against `00154-bim-tiromex-maintenance-v1.md`.

Issue: R6: Prune deletes a note that has a backlink from outside tiromex when the linking file sits in a symlinked directory inside the vault: `os.walk` does not follow directory symlinks and does not mark them unreadable (symlinked files are handled, directories are silently skipped). Reproduced with pruning on: `vault/linked -> ../outside` holding `[[notes/tiromex/<id>]]`, and the note was pruned. This breaks "a note with any inbound link outside tiromex cannot be a candidate".

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `3f18d3542d27`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `3f18d3542d27` from `00154-bim-tiromex-maintenance-v1.md` until a human triages it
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
