---
catchup: skip
design: skip
ledger: deferred/202612270031-deferred.json
ledger_key: 87d56e22acff
source_prd: 00269-bim-archive-no-hardlink-and-source-edit-safe-v1.md
severity: critical
---

# Triage: Rework regression that loses the note. If `claim.unlink()` removes the file a...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202612270031`, ledger `deferred/202612270031-deferred.json`, type `design-rework`, cycle `2`, consensus `2/3`, raised against `00269-bim-archive-no-hardlink-and-source-edit-safe-v1.md`.

Issue: Rework regression that loses the note. If `claim.unlink()` removes the file and raises, and `claim.lstat()` keeps failing with a non-FileNotFoundError, `is_gone` returns False both times in `restore_source`. It raises OSError and `_move_note` rolls back the archived copy, leaving both source and archive folders empty while the warning says "Source version retained at .bim-claim-*.tmp". Reproduced in a temp dir with injected EIO; with the previous `lexists` check the archived copy survived. Roll back only when the claim is confirmed present; when its presence is unknown, keep `dest` and name both paths, and add a regression test for the persistent stat failure.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `87d56e22acff`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `87d56e22acff` from `00269-bim-archive-no-hardlink-and-source-edit-safe-v1.md` until a human triages it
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
