# Decision Audit Log: 00174-engram-port-core-library-v1

PRD: `00174-engram-port-core-library-v1.md`
Started: 2026-11-28T17:02:03Z
Completed: 2026-11-28T17:02:03Z
Autonomous: 5  |  Deferred: 3  |  Doubts: 0

### [autonomous] 2026-11-28T17:02:03Z

**Decision**: design: how to port engram under gems ruff/mypy strict without behavior change

**Choice**: byte copy + annotation/cast-only typing edits (rules 1-6, stop rule); per-file ruff ignores keyed to files whose fix would change behavior (sha1 blob hash, SQL, signatures); Windows write_lock unlocks before close; MCP serverInfo.version 'unknown' accepted as Phase 1 deviation

**Rationale**: PRD forbids behavior change and suppression comments; repo precedent uses per-file ignores with reasons. codex dispatch 2 failed (sandbox_apply EPERM under Seatbelt), Claude fallback used. Open non-blockers carried to planning: env prefix on every uv run/commit, only docs commit is feat, F841 fixed not ignored, Any only where a concrete type needs a forbidden edit.

### [autonomous] 2026-11-28T17:02:03Z

**Decision**: tasks 3-5 port library modules with no new behavior; acceptance is ruff+mypy clean

**Choice**: skip Tess/Devon/red-check for the library port tasks; ported source tests (tasks 7-9, 1356 tests) are the parity check, plus an AST parity check per module in Verify

**Rationale**: PRD forbids new or changed assertions for ported behavior; Tess-written tests for unchanged code would duplicate the source suite and could not be red.

### [autonomous] 2026-11-28T17:02:03Z

**Decision**: two source tests import a sibling test module by bare name (test_backfill_empty_transition: from test_backfill; test_repo_memory: from test_cli_index_status), which gems --import-mode=importlib cannot resolve; the contract named only the four _x helpers

**Choice**: rewrite those two imports the same way as the helper imports (from tests.tools.engram.<module> import ...)

**Rationale**: same class of edit as the PRD-sanctioned helper rewrite; no assertion or behavior change; assert counts unchanged

### [autonomous] 2026-11-28T17:02:03Z

**Decision**: PRD acceptance rg -n 'engram' AGENTS.md must show the console exception, but the PRD's verbatim bullet starts with capital 'Engram'

**Choice**: prefixed the bullet with the backticked tool name and kept the PRD sentence verbatim after it

**Rationale**: satisfies both the verbatim text and the case-sensitive acceptance command; the other sanctioned exceptions also lead with the tool/command name

### [autonomous] 2026-11-28T17:02:03Z

**Decision**: cycle 1 decision gate: 28 findings, 1 High (R7), no Critical

**Choice**: converged: R7 deferred with High refuted; R1-R5,R8,R12-R22 discarded as parity waivers; R9,R11 discarded as false positives (Devon mutating-pop guards); R6 settled by cycle-0 deferral; R10,R23-R28 single-voice discards; tail sweep skipped (zero sweepable rows)

**Rationale**: verified R7 at src/tools/engram/cli.py:255-320 (write lock blocks deletion during a real rebuild); PRD 00174 forbids edits to ported code and tests; ledger 00174-engram-port-core-library-v1-ledger.json records each reason

### [deferred] 2026-11-28T17:02:03Z

**Decision**: tests/tools/engram/test_write_lock_windows.py imports fcntl at module level; on a real win32 host collection fails before the class skipif applies

**Choice**: guard the import with sys.platform or import lazily in _probe_is_locked when a Windows CI cell is added (port Phase 4 or later)

**Rationale**: no Windows CI cell runs gems tests today; Pat task-6 LOW

### [deferred] 2026-11-28T17:02:03Z

**Decision**: pre-existing: lib tests that invoke @buvis_options commands (e.g. tests/lib/pybase/configuration/test_click_integration.py) run the real auto-updater; when the checkout's version is behind PyPI (this branch 0.20.0 vs 0.21.0) it upgrades the worktree .venv from PyPI and execvp-replaces the pytest process, silently ending the run with exit 0/1 and no summary

**Choice**: gate ran with BUVIS_DEV_MODE=1 (the updater's documented guard); fix belongs in tests/conftest.py (autouse BUVIS_DEV_MODE=1 or auto_update=False) in its own PRD; merging origin/master (0.21.0) before the PR also hides it

**Rationale**: outside PRD 00174 scope (library test isolation); not caused by the engram port

### [deferred] 2026-11-28T17:02:03Z

**Decision**: The rebuild failure test leaves `DEFAULT_DB_PATH` pointed at the live user store. It can delete the user's `.rebuild-tmp` file before the fake index raises. Redirect the database path to `tmp_path` in this test and the harvest tests that acquire the default lock.

**Choice**: deferred

**Rationale**: High refuted: the write lock blocks deletion during a real rebuild; only a stale .rebuild-tmp and the .lock under ~/.local/share/engram are touched, never the live DB. Real test-isolation gap in byte-copied source tests that PRD 00174 forbids editing: redirect DEFAULT_DB_PATH to tmp_path in test_index_rebuild_failure_leaves_live_db_untouched and the harvest tests during the cutover PRD.
