---
catchup: skip
design: skip
ledger: deferred/202611291200-deferred.json
ledger_key: fa84685a9919
source_prd: 00154-bim-tiromex-maintenance-v1.md
severity: high
---

# Triage: R4: Prior R9 remains open for symlinks. The walk now reports unreadable direc...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202611291200`, ledger `deferred/202611291200-deferred.json`, type `cap-overflow`, cycle `2`, consensus `1/3`, op_id `749a2fea42a6-dd4`, raised against `00154-bim-tiromex-maintenance-v1.md`.

Issue: R4: Prior R9 remains open for symlinks. The walk now reports unreadable directories, but `is_file()` and `read_text()` can follow a Markdown symlink outside the work tree. The resolved-path exclusion also hides outside aliases of Tiromex concepts. Check containment before reading, use worktree paths for exclusions, and test both cases.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `fa84685a9919`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `fa84685a9919` from `00154-bim-tiromex-maintenance-v1.md` until a human triages it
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
