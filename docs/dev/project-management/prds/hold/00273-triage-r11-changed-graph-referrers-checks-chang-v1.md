---
catchup: skip
design: skip
ledger: deferred/202612202042-deferred.json
ledger_key: 8d39ba4c2e14
source_prd: 00154-bim-tiromex-maintenance-v1.md
severity: high
---

# Triage: R11: `_changed_graph_referrers` checks changed concepts using `_reference_key...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612202042`, ledger `deferred/202612202042-deferred.json`, type `cap-overflow`, cycle `4`, consensus `1/3`, raised against `00154-bim-tiromex-maintenance-v1.md`.

Issue: R11: `_changed_graph_referrers` checks changed concepts using `_reference_keys`, which misses a newly added `doubts[].target.to` naming a nonnumeric path such as `notes/tiromex/alpha.md`. The stale graph then omits the required doubt cleanup. Parse changed graph notes and check their structured targets before allowing deletion.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `8d39ba4c2e14`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `8d39ba4c2e14` from `00154-bim-tiromex-maintenance-v1.md` until a human triages it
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
