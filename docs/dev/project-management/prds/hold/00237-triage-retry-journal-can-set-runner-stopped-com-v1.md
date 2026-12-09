---
catchup: skip
design: skip
ledger: deferred/202611291200-deferred.json
ledger_key: 075400f8f766
source_prd: 00153-bim-tiromex-ingest-v1.md
severity: high
---

# Triage: `retry_journal` can set `runner.stopped` (`commit_journal` catches RecoveryRe...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202611291200`, ledger `deferred/202611291200-deferred.json`, type `cap-overflow`, cycle `2`, consensus `2/4`, op_id `ab839fb97754-dd0`, raised against `00153-bim-tiromex-ingest-v1.md`.

Issue: `retry_journal` can set `runner.stopped` (`commit_journal` catches RecoveryRequiredError and sets `stopped`), but `_commit_source` and `_move` ignore it and still call `transact`. A further transaction then runs while a manifest awaits recovery. The PRD says RecoveryRequiredError stops the run with no further transaction. Fix: `if runner.stopped: return` right after `retry_journal()` in both callers. Add a test where the retried journal commit raises RecoveryRequiredError and the next source must not commit.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `075400f8f766`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `075400f8f766` from `00153-bim-tiromex-ingest-v1.md` until a human triages it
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
