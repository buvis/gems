---
design: run
default_model: opus
model_tier_rationale: deletion safety predicates and crash recovery, wrong code can delete notes without a failing test
---

# bim tx: safe pruning, recovery and result reporting

Scope: worktree feature/merge-klyreon-to-bim
Source: docs/dev/project-management/reviews/00154-bim-tiromex-maintenance-v1-review-4.md (rows R1 to R41)
Owns ledger rows (deferred/202612202042-deferred.json): ba2fb962b136, 72651203aabf, 3f18d3542d27,
359c1627af49, 561ea368e312, 5a253fc424ba, 51c464ebe042, 8d39ba4c2e14, 1c8ea0f10ccd, c4837e3c0802, 0074201c3b0b

## Overview

### Problem Statement
PRD 00154 closed at its rework cap with 11 HIGH, 22 MEDIUM and 8 LOW review rows open. Four rounds of point fixes did not close the deletion checks of `bim tx maintain`: each rework left a new gap. One malformed note can stop every maintain run, and several failures reach the user as success.

### Target Users
The owner of a tiromex vault who runs `bim tx` by hand, from the web UI, from the TUI or from a scheduled job.

### Success Metrics
- Each HIGH row of the review has a named test that fails on the old code and passes on the new code.
- `uv run pytest tests/tools/bim/tx` passes.

Premise for every task: re-check the review row on the current code before the fix. A row that no longer reproduces is recorded and skipped, never forced. Bob's rows come from reading the code only.

## Functional Decomposition

### Capability: Prune safety
Decide deletion from one snapshot of the evidence.

#### Feature: Evidence snapshot
- **Description**: Replace the separate scans with one snapshot that the sweep and the prune step share (R6, R9, R10, R11, R17, R18, R20, R24, R34).
- **Inputs**: Working copy, git index and HEAD of the vault.
- **Outputs**: Per candidate: allowed, or refused with one reason.
- **Behavior**: Read every note once per state. Git runs without inherited `GIT_DIR`, `GIT_WORK_TREE` and `GIT_INDEX_FILE`, and without optional locks. The number of git processes does not grow with the number of notes. Verify the whole snapshot once more, after all reading and before a deletion. A symlinked directory or file that leaves the vault is never read and refuses pruning. Any wikilink in another note, prose included, protects a candidate. A new `doubts[].target.to` of any form counts. Also from review cycle 3: `prune.py` uses a public name instead of the private `_has_head` of `bim.shared.git_commit`; `_unchanged` does not run one git call per in-folder blob; `_committed_references` does not mix an unreadable-git sentinel into its list of tuples; it resolves `top`, so a symlinked top does not count in-folder notes as outside.

#### Feature: Run notes hold no evidence and no outside names
- **Description**: The maintain journal never creates a backlink (R35) and never names a note outside the tiromex folder (review cycle 1, `prune.py` late-backlink skip message).
- **Inputs**: Lint messages that quote wikilinks, prune skip messages.
- **Outputs**: Journal text without live wikilinks from lint messages and without outside file names.
- **Behavior**: Neutralise link syntax before the journal write. In the journal, replace the outside file names of a skip message with their count.

### Capability: Recovery and reporting of writes
Tell the truth about what was committed and what was kept.

#### Feature: Staging results
- **Description**: A landed commit is a success (R2, R13, R15, R41).
- **Inputs**: Commit result, recovery manifest, files another writer changed.
- **Outputs**: The landed SHA plus a warning for preserved bytes.
- **Behavior**: Accept only the recovery file name generated for that target, reject duplicate recovery paths, accept recovery fields only on delete entries. After a failed commit, put changed bytes back at an absent target. Also from review cycle 3: `_settle_moved` compares inode, size and mtime before it unlinks, or documents the limit; `_unwind` and `_undo_journal` share one restore loop; a recreated target with the same bytes removes the `.recover` file and reports a restore.

#### Feature: Schedule install failures
- **Description**: Every failure detail reaches the command result (R1, R14, R19).
- **Inputs**: Install errors, reload errors, the install environment.
- **Outputs**: One error text that holds the first failure and each recovery failure.
- **Behavior**: Start failures of `launchctl` count as reload failures. Install refuses when `BUVIS_CONFIG_DIR`, a `BUVIS_BIM_*` variable or `XDG_STATE_HOME` is set, as it refuses `--config`.

### Capability: Sweep robustness
Keep maintain running and explain what it withholds.

#### Feature: Malformed and historical evidence
- **Description**: Bad or unusual notes do not crash or silently block (R7, R12, R16, R21, R22, R23).
- **Inputs**: Notes with a non-list `doubts`, unreadable versions, type changes, non-UTF-8 names.
- **Outputs**: A finished run with one warning that names each blocking file or git read.
- **Behavior**: A non-list `doubts` withholds assent and pruning for that run. History is judged by the git path, not the resolved working path. Only concept notes contribute historical doubts. Paths decode with `surrogateescape`.

### Capability: Interfaces
Show the same outcome everywhere.

#### Feature: Web UI and TUI results
- **Description**: Results, warnings and dry run are available (R8, R36, R37, R38, R39).
- **Inputs**: The command result envelope.
- **Outputs**: Success or failure, message, warnings and detail lines on screen.
- **Behavior**: The web UI shows the envelope, not a fixed "done". The TUI confirms before `ingest` and `maintain`, renders `result.info`, and opens on a vault with no rows. The bundled actions offer dry run. The manifest lists `tx_ingest`.

### Capability: Test quality
Tests fail when the rule breaks.

#### Feature: Weak assertions
- **Description**: Repair the weak tests (R3, R5, R25, R26, R27, R28, R29; R30 to R33 and R40 are replay notes).
- **Inputs**: The named tests.
- **Outputs**: One expected outcome per test.
- **Behavior**: Remove `or` alternatives, assert that injected probes fire, compare like with like.

## Structural Decomposition

### Repository Structure

```
src/tools/bim/commands/tx/shared/prune.py
src/tools/bim/commands/tx/shared/sweep.py
src/tools/bim/commands/tx/shared/graph.py
src/tools/bim/commands/tx/shared/staging.py
src/tools/bim/commands/tx/schedule.py
src/tools/bim/commands/tx/shared/schedule/installer.py
src/tools/bim/shared/git_commit.py
src/tools/bim/tx_cli.py
src/tools/bim/tui/tx.py
src/tools/bim/note_read_cli.py
src/tools/bim/commands/query/tx.yaml
src/tools/bim/manifest.toml
src/tools/bim/commands/serve/frontend/src/lib/components/ActionBar.svelte
tests/tools/bim/tx/test_prune_git_scope.py
tests/tools/bim/tx/test_sweep_dirty_evidence.py
tests/tools/bim/tx/test_staging_recovery_path.py
tests/tools/bim/tx/test_schedule_launchd_recovery.py
CHANGELOG.md
```

### Module: Prune safety
- **Maps to capability**: Prune safety
- **Responsibility**: Decide whether a tentative note may be deleted.
- **Exports**:
  - The snapshot interface, fixed by the design step.

### Module: Writes
- **Maps to capability**: Recovery and reporting of writes
- **Responsibility**: Commit, recover and report.
- **Exports**:
  - No new public interface.

### Module: Sweep
- **Maps to capability**: Sweep robustness
- **Responsibility**: Lifecycle transitions and warnings.
- **Exports**:
  - No new public interface.

### Module: Interfaces
- **Maps to capability**: Interfaces
- **Responsibility**: Present command results.
- **Exports**:
  - No new public interface.

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **Writes**: truthful commit and recovery results
- **Sweep**: tolerant reading of note metadata

### Core Layer (Phase 1)
- **Prune safety**: Depends on [Writes, Sweep]

### Integration Layer (Phase 2)
- **Interfaces**: Depends on [Writes, Sweep, Prune safety]

## Implementation Phases

### Phase 0: Foundation
**Goal**: No crash, no false report.

**Tasks**:
- [ ] Sweep robustness, R7 R12 R16 R21 R22 R23 (no deps) - Acceptance: a test with `doubts: 1` finishes maintain with a warning; one test per other row
- [ ] Staging results, R2 R13 R15 R41 and the three staging cleanups (no deps) - Acceptance: a landed prune appears in the maintain result and journal
- [ ] Schedule failures, R1 R14 R19 (no deps) - Acceptance: a command-level test sees both the write failure and the reload failure

**Exit Criteria**: The three task test sets pass.

### Phase 1: Core
**Goal**: One snapshot decides deletion.

**Tasks**:
- [ ] Evidence snapshot, R6 R9 R10 R11 R17 R18 R20 R24 R34 and the four prune cleanups (depends on: Phase 0) - Acceptance: one test per row; a test shows that the git process count does not grow with the note count
- [ ] Journal text, R35 and outside names (depends on: Phase 0) - Acceptance: a journal built from a `link-shape` warning protects no note; a journal of a late-backlink skip does not contain the outside file name
- [ ] Weak tests, R3 R5 R25 R26 R27 R28 R29 (depends on: Phase 0) - Acceptance: each named test asserts one outcome

**Exit Criteria**: The prune and sweep tests pass.

### Phase 2: Integration
**Goal**: Same outcome in each interface.

**Tasks**:
- [ ] Web UI and TUI results, R8 R36 R37 R38 R39 (depends on: Phase 1) - Acceptance: one test per row; `npm run build --prefix src/tools/bim/commands/serve/frontend` exits 0
- [ ] CHANGELOG entry names `bim tx maintain` and describes the fixes, R4 (depends on: Phase 1) - Acceptance: `rg -q "bim tx maintain" CHANGELOG.md`

**Exit Criteria**: `uv run pytest` and `uv run mypy src/lib/ src/tools/` pass.

## Test Strategy

### Critical Scenarios
- **Happy path**: an unreferenced, expired tentative note is pruned once and reported.
- **Edge case**: a link from a symlinked directory, from HEAD only, or added during the scan refuses the prune.
- **Error case**: malformed metadata or a failed git read gives a warning, no deletion and a finished run.

## Risks

- **A new design removes an existing protection**: keep every current prune test; change one only when a row names it.
- **The plan grows past the autopilot limit**: keep the eight tasks above.
