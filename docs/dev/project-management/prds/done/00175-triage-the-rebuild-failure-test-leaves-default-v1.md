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
- [x] triage: promote to backlog or close - Acceptance: this file is no longer under docs/dev/project-management/prds/hold/

### Phase 1: Core
No implementation tasks until attended triage.

## Success Criteria

- This file is no longer under `docs/dev/project-management/prds/hold/`.

## Resolution (2026-11-29, PRD 00196 task 2)

Fixed and closed by [PRD 00196](../wip/00196-engram-port-settings-v1.md) (Engram port Phase 2), which the backlog review of 2026-11-29 made the owner of R7.

Fix: `engram.store.DEFAULT_DB_PATH` (an import-time constant pointing at the real `~/.local/share/engram/engram.db`) is deleted. `store.open_store()`, the harvest lock and the rebuild staging path now resolve from `EngramSettings.data_dir` at call time (`cli._db_path()`). An autouse fixture in `tests/tools/engram/conftest.py` patches `Path.home` and arms an audit-hook tripwire that blocks and fails any test touching the real store.

Evidence:

1. Red run with the tripwire against the unfixed code (commit 97dd13f6): `uv run pytest tests/tools/engram/test_cli_index_rebuild.py tests/tools/engram/test_cli.py -k "rebuild_failure or harvest"` gave `6 failed, 1 passed, 30 deselected, 6 errors`. `test_index_rebuild_failure_leaves_live_db_untouched` and the five `test_cli.py` harvest dispatch tests each failed with `PermissionError: engram test touched the real store: /Users/bob/.local/share/engram/engram.db.lock`, and each teardown reported `os.mkdir: /Users/bob/.local/share/engram; open: /Users/bob/.local/share/engram/engram.db.lock`.
2. Green run after the fix (commit 36bf7e7b): `uv run pytest tests/tools/engram` with the real HOME and the tripwire armed gave `1537 passed`, with zero tripwire violations. The same run also exposed `Store.status` and `symbols.enumerate` reading the real `config.toml`; both now read settings.
3. Store listing before and after, limited to names the suite could create: `engram.db.lock` kept its Nov 16 13:38 mtime, and no `engram.db.rebuild-tmp` exists before or after. `engram.db` itself changes mtime because the live standalone engram writes it, so it is not evidence either way.
