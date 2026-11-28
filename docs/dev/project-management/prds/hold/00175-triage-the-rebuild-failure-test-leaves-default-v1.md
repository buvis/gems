---
catchup: skip
design: skip
ledger: deferred/202611250726-deferred.json
ledger_key: a90471eb9901
source_prd: 00174-engram-port-core-library-v1.md
severity: 🟠
---

# Triage: The rebuild failure test leaves `DEFAULT_DB_PATH` pointed at the live user st...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202611250726`, ledger `deferred/202611250726-deferred.json`, type `deferred_decision`, cycle `1`, raised against `00174-engram-port-core-library-v1.md`.

Issue: The rebuild failure test leaves `DEFAULT_DB_PATH` pointed at the live user store. It can delete the user's `.rebuild-tmp` file before the fake index raises. Redirect the database path to `tmp_path` in this test and the harvest tests that acquire the default lock.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `a90471eb9901`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `a90471eb9901` from `00174-engram-port-core-library-v1.md` until a human triages it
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
