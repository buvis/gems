---
prd: docs/dev/project-management/prds/wip/00169-tool-tests-reach-real-updater-v1.md
review: 1
date: 2026-11-28
head_sha: dd52c874af43af9823a3b2aeac9462333ae7b3ba
codex_thread_id: 01a2244b-5c3b-7c40-a1e9-fd84f731bb47
reviewers: alice, blake, bob, carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
---

# Review: 00169-tool-tests-reach-real-updater-v1

Diff range: `992d60e1..dd52c874`

codex_rung_guard: not fired

Standalone run (no autopilot `state.json`): consensus engine `legacy`, doubt reviewer `codex`, Eve not active. Tasks staged by hand from the PRD task list (2 tasks, one commit). Context pack: ok. Dispatch rows: none opened (standalone).

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/4] | 🟡 | The fail-first replay passed against the base revision. Replay with only the changed test module so the new fixture cannot affect the result. Seed `BUVIS_CONFIG_DIR` to exercise its removal. | tests/tools/backup/test_backup_cli.py:28 | 1 | BOB, mech-check |

## Dispositions

- R1: discarded (refuted). The mechanical replay overlays HEAD's whole test tree on the base worktree, so the new `tests/tools/backup/conftest.py` came along and the test passed. Evidence this session: (1) a detached worktree at `dd52c874` with only the conftest removed, `pytest tests/tools/backup/test_backup_cli.py -k TestHomeIsolation` failed with `Path.home() == /Users/bob`; Alice reproduced the same failure independently at base `992d60e1`. (2) With `BUVIS_CONFIG_DIR` pointing at a directory holding a malformed `buvis-backup.yaml`, `uv run --no-sync pytest tests/tools/backup` gave 1053 passed. The `BUVIS_CONFIG_DIR` assertion can only fail without the fixture when the variable is inherited; the test cannot seed it before an autouse fixture runs, so the PRD's Test Strategy keeps that case as the manual run in (2). Recorded in the ledger.
- Bob's VERIFY item (same subject) was run by hand as above; no checks queue on a standalone run.

## Alice

- ✅ No issues found. Reproduced the fail-first at base with only the test module overlaid.

## Blake

- ✅ No issues found. Fixture matches the spec text; ran the backup suite with an outside `BUVIS_CONFIG_DIR` (1053 passed). B1-B19 pass.

## Bob

- 🟡 R1 above (replay passed at base). R2: fail, all other R rules pass.
- D1: pass
- D2: pass
- D3: pass
- D4: pass
- D5: pass

## Carl

- ✅ No issues found. Backend copilot, model gemini-3.8-flash. Carl's mypy run on the test file reported 27 `no-untyped-def` errors on pre-existing test functions; CI type-checks `src/` only, and the new test is annotated, so this is not a finding for this diff.

Verdict: 1 findings
Tests: 7841 passed, 0 failed, 17 skipped (suite run this cycle)
