---
design: skip
default_model: sonnet
model_tier_rationale: One small conftest fixture with exact text and one test; the only risk is a vacuous regression test, pinned by a fail-first task.
---
# Backup tests read the real config

Source: found 2026-11-24 while implementing PRD 00166 on branch `feature/config-local-layer-braid`. Cut down on 2026-11-28: PR #297 (`bugfix/tests-real-updater`) added an autouse `BUVIS_DEV_MODE=1` fixture to the root `tests/conftest.py`, pinned by `tests/test_suite_guards.py`. That fixture covers every test, so the update-check part of this PRD is done there. This PRD depends on PR #297 being merged.

## Problem

`tests/tools/backup/` has no conftest. Its tests resolve settings from the developer's real `HOME`, so a local `buvis-backup.yaml` or machine-local layer can change their result or let them read real state. The config loader also searches an inherited `BUVIS_CONFIG_DIR` before the home-based directories. Other tool test directories (for example `tests/tools/sysup/conftest.py`) point `HOME` and the XDG directories at `tmp_path`.

## Solution

1. Add `tests/tools/backup/conftest.py` with one autouse fixture that points `HOME`, `XDG_CONFIG_HOME` and `XDG_STATE_HOME` at `tmp_path` and clears inherited `BUVIS_CONFIG_DIR`.
2. Add one regression test in `tests/tools/backup/test_backup_cli.py` that checks these environment defaults.

Exact fixture for the new `tests/tools/backup/conftest.py`:

```python
from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture(autouse=True)
def isolate_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep every backup test away from the developer's real config and state."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.delenv("BUVIS_CONFIG_DIR", raising=False)
```

No CHANGELOG entry: test-only change.

## Requirements

### Must have
- Every test under `tests/tools/backup/` starts with `HOME`, `XDG_CONFIG_HOME` and `XDG_STATE_HOME` under its `tmp_path`. Tests can override these defaults to exercise config discovery.
- The fixture clears any inherited `BUVIS_CONFIG_DIR` before each backup test. Tests can set their own config directory explicitly.
- `test_backup_tests_run_under_a_scratch_home` fails when the `isolate_home` fixture is removed and passes with it.

### Nice to have
- None.

## Implementation

### Module: backup test isolation
- **Location**: `tests/tools/backup/conftest.py`, `tests/tools/backup/test_backup_cli.py`
- **Responsibility**: Keep backup tests away from the real config and state.
- **Exports**: none
- New symbols: `isolate_home`, `TestHomeIsolation`, `test_backup_tests_run_under_a_scratch_home`
- **Risk**: A backup test that relies on the real `HOME` would change behavior; it would be a test bug, since the suite must not depend on the developer's machine.

### Dependencies
- PR #297 is merged. There are no remaining dependencies.

## Test Strategy

Add class `TestHomeIsolation` to `tests/tools/backup/test_backup_cli.py` with `test_backup_tests_run_under_a_scratch_home`. Assert `Path.home()` and both XDG paths point to their scratch directories, and `BUVIS_CONFIG_DIR` is absent. Run the backup suite with `BUVIS_CONFIG_DIR` set to a disposable directory outside the test scratch tree.

## Tasks

### Phase 0: Fix
- [x] Add `TestHomeIsolation` to `tests/tools/backup/test_backup_cli.py`; watch it fail - Acceptance: `uv run pytest tests/tools/backup/test_backup_cli.py -k TestHomeIsolation` fails before the conftest exists.
- [x] Add `tests/tools/backup/conftest.py` with the `isolate_home` fixture text from the Solution (depends on: previous task) - Acceptance: `uv run pytest tests/tools/backup -q` passes.

## Success Criteria

- `uv run pytest tests/tools/backup` passes.
- The project's full test gate (`uv run pytest`) passes.
