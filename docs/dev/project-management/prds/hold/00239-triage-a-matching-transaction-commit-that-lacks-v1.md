---
catchup: skip
design: skip
ledger: deferred/202611291200-deferred.json
ledger_key: 113d13d78bd2
source_prd: 00153-bim-tiromex-ingest-v1.md
severity: high
---

# Triage: A matching transaction commit that lacks a planned target is treated as absen...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202611291200`, ledger `deferred/202611291200-deferred.json`, type `cap-overflow`, cycle `2`, consensus `1/4`, op_id `ab839fb97754-dd2`, raised against `00153-bim-tiromex-ingest-v1.md`.

Issue: A matching transaction commit that lacks a planned target is treated as absent. Recovery then restores pre-transaction bytes even for files already in that commit and deletes the manifest. The new test explicitly accepts a HEAD with `a.md` committed and a worktree with its old bytes.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `113d13d78bd2`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `113d13d78bd2` from `00153-bim-tiromex-ingest-v1.md` until a human triages it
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
