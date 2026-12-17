---
catchup: skip
design: skip
ledger: deferred/202611291200-deferred.json
ledger_key: 1ffd758fb6bc
source_prd: 00154-bim-tiromex-maintenance-v1.md
severity: high
---

# Triage: R3: Phase 2 acceptance "uv run pytest tests/tools/bim/tx/test_maintain.py tes...

## Problem

Deferred finding with no PRD owner when this stub was minted: batch `202611291200`, ledger `deferred/202611291200-deferred.json`, type `cap-overflow`, cycle `2`, consensus `1/3`, op_id `749a2fea42a6-dd3`, raised against `00154-bim-tiromex-maintenance-v1.md`.

Issue: R3: Phase 2 acceptance "uv run pytest tests/tools/bim/tx/test_maintain.py tests/tools/bim/tx/test_schedule.py -k settings" selects zero tests. I ran it: "83 deselected", exit code 5, so the literal criterion fails. No test in test_maintain.py or test_schedule.py has "settings" in its name or body. Per-setting override coverage exists, but in other files (tests/tools/bim/tx/test_maintain_command.py:279 and :291, test_settings.py). The same split applies to the interface tests: the tx serve tests are in tests/tools/bim/test_serve_tx_actions.py, not in the test_serve_actions.py or test_serve_security.py files the spec names.

## Solution

Attended triage. A human promotes this finding into a backlog PRD through normal PRD authoring and review, or closes it. Autopilot never drains `docs/dev/project-management/prds/hold/`, and this stub is never auto-promoted.

## Requirements

### Must have
- A triage decision for ledger key `1ffd758fb6bc`: a backlog PRD, or closed.

### Nice to have
- None until triage.

## Implementation

### Module: triage
- **Location**: `docs/dev/project-management/prds/hold/`
- **Responsibility**: hold ledger key `1ffd758fb6bc` from `00154-bim-tiromex-maintenance-v1.md` until a human triages it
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
