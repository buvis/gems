---
catchup: skip
design: skip
ledger: deferred/202611291200-deferred.json
ledger_key: f9959bcd60c6
source_prd: 00154-bim-tiromex-maintenance-v1.md
severity: high
---

# Triage: R2: R14 is fixed for Linux only. `_install_launchd` still writes the new hash...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202611291200`, ledger `deferred/202611291200-deferred.json`, type `cap-overflow`, cycle `2`, consensus `2/3`, op_id `749a2fea42a6-dd2`, raised against `00154-bim-tiromex-maintenance-v1.md`.

Issue: R2: R14 is fixed for Linux only. `_install_launchd` still writes the new hash (line 185) before `atomic_write_text(plist)` (line 186). If the plist write fails during a re-install at a new time, the old plist stays but its hash no longer matches `schedule.json`. Later install and uninstall then refuse it as unowned. The new test covers only the Linux crash (`tests/tools/bim/tx/test_schedule_install.py:1308`). On Linux, a crash after `crontab -` succeeds but before the second `_write_manifest` (line 305) leaves the same orphan. Fix: write the manifest after the artifact on replacement, or keep the old and new hashes until publication, and add a darwin failed-replacement test.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `f9959bcd60c6`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `f9959bcd60c6` from `00154-bim-tiromex-maintenance-v1.md` until a human triages it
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
