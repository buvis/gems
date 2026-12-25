---
catchup: skip
design: skip
ledger: deferred/202612202042-deferred.json
ledger_key: 359c1627af49
source_prd: 00154-bim-tiromex-maintenance-v1.md
severity: high
---

# Triage: R7: One concept note with a non-list `doubts` (e.g. `doubts: 1` or `true`) cr...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612202042`, ledger `deferred/202612202042-deferred.json`, type `cap-overflow`, cycle `4`, consensus `1/3`, raised against `00154-bim-tiromex-maintenance-v1.md`.

Issue: R7: One concept note with a non-list `doubts` (e.g. `doubts: 1` or `true`) crashes `bim tx maintain` with a raw `TypeError` traceback whenever a tentative note exists. Lifecycle commits already made stay, no journal or `last_maintain` is written, and every later run, scheduled ones included, crashes the same way. Lint flags `doubts-shape` but the graph iterates the value anyway. The same unguarded iteration is in `_prior_doubts` (sweep.py:144), `_referrers` (prune.py:345) and `_relation_keys` (prune.py:113). Reproduced.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `359c1627af49`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `359c1627af49` from `00154-bim-tiromex-maintenance-v1.md` until a human triages it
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
