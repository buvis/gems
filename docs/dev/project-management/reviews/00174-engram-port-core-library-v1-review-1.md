---
prd: docs/dev/project-management/prds/wip/00174-engram-port-core-library-v1.md
review: 1
date: 2026-11-28
head_sha: 02fa02bc4ec4099df1098eeb6ee937f7288faa77
codex_thread_id: 01a22306-22d1-7b01-b16a-fc1f11942c17
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: a38fb9ba
  carl: b9747511
---

# Review: 00174-engram-port-core-library-v1

Diff range: `f7b8fff3fdfca2a50784cea78b2ae2ffed968457..02fa02bc4ec4099df1098eeb6ee937f7288faa77`

codex_rung_guard: not fired

## Review Summary

Reviewed: 10 completed tasks
PRDs checked: 00174-engram-port-core-library-v1.md

### Agent Status
- Alice: ✅ Available (legacy consensus engine)
- Blake: ✅ Available
- Bob: ✅ Available (codex; first dispatch failed with `input_too_large`, 1231897 > 1048576 chars; the retry dropped the mechanical-facts table, the context pack, the uv.lock and autopilot telemetry hunks, and the byte-copied ported tests test_repo_memory.py and test_memory_migrate.py from the inlined prompt)
- Carl: ✅ Available (backend=copilot model=gemini-3.8-flash)

Notes:
- pack: ok
- Dispatch row 89589dec (Bob first dispatch) carries two `end` rows: the first `end` call printed a bash setpgid warning and was re-run before the row was checked. Telemetry noise only.
- The three `[MECH]` tautological-shape lines (test_client.py:630, test_memory_migrate_symlinks.py:238, test_transcripts.py:590) match rows R1, R8 and R2; `mech-check` is added to their finders. The fail-first replay was skipped (no `--replay-cmd`; the PRD is a behavior-preserving port, so ported tests pass against any parity-preserving code by design).

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/4] | 🟡 | Ported test `test_stop_served_is_noop_for_unspawned_lease` has no assertion, so it only proves `stop_served` does not raise. Add an assertion on an observable effect, or record in the review that this verbatim-ported test is accepted | tests/tools/engram/test_client.py:630 | 9 | ALICE, CARL, mech-check |
| R2 | [2/4] | 🟡 | Ported test `test_malformed_regex_in_error_patterns_raises_error_naming_pattern_and_config_key` uses `pytest.raises(Exception)`, which accepts any exception type. The later message asserts narrow it, but the raised type is unpinned | tests/tools/engram/test_transcripts.py:590 | 9 | ALICE, CARL, mech-check |
| R3 | [2/4] | 🟡 | Ported test files exceed the 800-line limit: test_repo_memory.py 1413 lines, test_memory_migrate.py 1332, test_client.py 1262, test_indexer.py 884. Many ported test functions exceed 50 lines, and so do four library functions (indexer.py `index` at 106 lines, client.py `ensure_served` at 68, chunker.py `_heading_delimited_chunks` at 54, transcripts.py `chunk` at 56). The byte-for-byte parity contract mandates this, so a literal reading of R12 and R13 fails. This is a documented port waiver, not a rework item | tests/tools/engram/test_repo_memory.py | general | ALICE, CARL |
| R4 | [2/4] | 🟡 | `index()` exceeds the 50-line function limit. Splitting the copied function falls outside the permitted parity edits. | src/tools/engram/indexer.py:22 | 4 | BOB, CARL |
| R5 | [2/4] | 🟡 | The copied client test file is 1,262 lines, above the 800-line limit. Splitting it falls outside the test-port edit contract. | tests/tools/engram/test_client.py:1 | 7 | BOB, CARL |
| R6 | [2/4] | ⚪ | `test_write_lock_windows.py` does a top-level `import fcntl` and uses `/dev/fd`. The class-level `skipif(sys.platform == "win32")` is unreachable on Windows, because collection fails first at the import. Harmless today (no Windows CI cell), but the skipif suggests Windows-safe intent that the module does not have | tests/tools/engram/test_write_lock_windows.py:2 | 6 | ALICE, BLAKE |
| R7 | [1/4] | 🟠 | The rebuild failure test leaves `DEFAULT_DB_PATH` pointed at the live user store. It can delete the user's `.rebuild-tmp` file before the fake index raises. Redirect the database path to `tmp_path` in this test and the harvest tests that acquire the default lock. | tests/tools/engram/test_cli_index_rebuild.py:278 | 7 | BOB |
| R8 | [1/4] | 🟡 | Ported test `test_migration_refuses_symlinked_destination_directory_and_changes_nothing` hedges with `assert "symlink" in message or "resolves" in message`. Either outcome passes, so the message wording is not pinned. Accept the hedge as source parity, or pin the message | tests/tools/engram/test_memory_migrate_symlinks.py:238 | 8 | ALICE, mech-check |
| R9 | [1/4] | 🟡 | Simplification: `test_deferred_tool_needs_no_script` repeats `assert check(wired_repo) == []` twice in a row. The trailing `assert deferred == {...}` only checks that a local dict was not mutated and guards nothing. Drop the duplicate line and the dict assert | tests/dev/test_check_tool_wiring.py:99 | 1 | ALICE |
| R10 | [1/4] | 🟡 | The Windows tests set `sys.platform` after importing `store`, so they pass on POSIX even if `fcntl` becomes an unconditional import. Add an isolated import test that selects `win32` before importing `engram.store` and rejects any `fcntl` import. | tests/tools/engram/test_write_lock_windows.py:8 | 6 | BOB |
| R11 | [1/4] | 🟡 | The deferred-script test calls `check()` twice with identical inputs, then checks the fixture dictionary again. Keep one result assertion. Check that the shipped map contains `engram` so a future deferral can coexist with it. | tests/dev/test_check_tool_wiring.py:93 | 1 | BOB |
| R12 | [1/4] | 🟡 | `test_stop_served_is_noop_for_unspawned_lease` checks only that the call returns. It does not observe whether a process was signalled. The test-port contract preserves source assertions. | tests/tools/engram/test_client.py:630 | general | BOB |
| R13 | [1/4] | 🟡 | The symlink refusal test accepts either of two message fragments, leaving the diagnostic weakly pinned. The test-port contract preserves source assertions. | tests/tools/engram/test_memory_migrate_symlinks.py:238 | general | BOB |
| R14 | [1/4] | 🟡 | The malformed-regex test accepts any exception type if the message contains the expected fragments. It does not pin `ValueError`. The test-port contract preserves source assertions. | tests/tools/engram/test_transcripts.py:590 | general | BOB |
| R15 | [1/4] | 🟡 | The public diff mapper passes `source_ref` to `git show` without rejecting option-like values. Direct library callers bypass the CLI check. Tightening this input boundary changes standalone behavior and falls outside the parity port. | src/tools/engram/diffmap.py:224 | general | BOB |
| R16 | [1/4] | 🟡 | A rebuild publishes the replacement database even when the index report lists failed sources, then returns success. This can discard previously indexed rows. The parity port preserves the standalone rebuild behavior. | src/tools/engram/cli.py:304 | general | BOB |
| R17 | [1/4] | 🟡 | test_migration_refuses_symlinked_destination_directory_and_changes_nothing hedges with or: either outcome satisfies it | tests/tools/engram/test_memory_migrate_symlinks.py:238 | general | CARL |
| R18 | [1/4] | 🟡 | Function ensure_served exceeds 50-line limit (68 lines) | src/tools/engram/client.py:426 | 3 | CARL |
| R19 | [1/4] | 🟡 | Function chunk exceeds 50-line limit (56 lines) | src/tools/engram/transcripts.py:83 | 4 | CARL |
| R20 | [1/4] | 🟡 | Function _heading_delimited_chunks exceeds 50-line limit (54 lines) | src/tools/engram/chunker.py:36 | 4 | CARL |
| R21 | [1/4] | 🟡 | File size exceeds 800-line limit (1332 lines) | tests/tools/engram/test_memory_migrate.py:1 | 8 | CARL |
| R22 | [1/4] | 🟡 | File size exceeds 800-line limit (884 lines) | tests/tools/engram/test_indexer.py:1 | 8 | CARL |
| R23 | [1/4] | ⚪ | AGENTS.md now says "Three sanctioned exceptions" but the sentence still lists only two (dot filter, `bim create --json`). The third is named only in the next bullet. This matches the design's exact-text contract, but the wording is slightly awkward | AGENTS.md:170 | 10 | ALICE |
| R24 | [1/4] | ⚪ | `_lock_nonblocking_windows` takes `(fd, lock_path)`. The PRD names the signature `_lock_nonblocking_windows(fd)`. The extra argument is needed for the unchanged busy message, and the tests are written against the two-argument form, so this is a harmless spec drift | src/tools/engram/store.py:86 | 2 | BLAKE |
| R25 | [1/4] | ⚪ | The Windows branch of `write_lock` also calls `msvcrt.locking(fd, LK_UNLCK, 1)` in a `finally` after the body. The PRD only specifies the `LK_NBLCK` call. The unlock is safe, and the tests pin it | src/tools/engram/store.py:97 | 2 | BLAKE |
| R26 | [1/4] | ⚪ | The PRD says "Do not add lint-suppression comments". The port instead adds about 18 `[tool.ruff.lint.per-file-ignores]` entries for the ported modules and tests (S310, S324, S608, PLR09xx, ARG001, RUF005, E501, RUF001). They are config, not comments, and they follow the precedent of existing entries, with a rationale comment. They still silence ruff rules, including the security rules S310, S324 and S608, so they are worth a human look | pyproject.toml:194 | 1 | BLAKE |
| R27 | [1/4] | ⚪ | `test_backfill_empty_transition.py` and `test_repo_memory.py` also had their sibling-test imports rewritten, from `from test_backfill import` to `from tests.tools.engram.test_backfill import` and the same for `test_cli_index_status`. The PRD names only the four helper imports. importlib import mode requires this change, and no assertion changed | tests/tools/engram/test_backfill_empty_transition.py:5 | 3 | BLAKE |
| R28 | [1/4] | ⚪ | The console exception adds a prefix to the verbatim bullet specified by Task 10. Use the specified sentence as the full bullet. | AGENTS.md:171 | 10 | BOB |

## Alice

Legacy consensus subagent. Findings are in the table (R1, R2, R3, R6, R8, R9, R23). Checks run: library AST parity on 17 modules (only the migrate rename and the store Windows lock differ), test AST parity on 47 files (only `f =` dropped at test_followup_fixes.py:82), ruff clean, `pytest tests/tools/engram tests/dev/test_check_tool_wiring.py` 1417 passed.

R1: pass
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: fail
R13: fail

## Blake

Blind lens (PRD only). Findings are in the table (R6, R24, R25, R26, R27). He confirmed AST parity against e413696, that the source repo is unchanged since e413696, 1356 collected tests, `uv lock --check`, no `engram` script key, DEFERRED_SCRIPTS honoured, ruff/format/mypy clean, AGENTS.md and CHANGELOG entries present. Not run by him: the Python 3.11 isolated pass and `pytest tests/dev`.

B1: pass
B2: pass
B3: pass
B4: pass
B5: pass
B6: pass
B7: pass
B8: pass
B9: pass
B10: pass
B11: pass
B12: pass
B13: pass
B14: pass
B15: pass
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

Codex, doubt lens plus de-slop. FIX bucket: R7, R10, R11, R28. VERIFY bucket: none (no verification-check queue written). KNOWN bucket: R12, R13, R14, R15, R16, R4, R5.

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: fail
R8: fail
R9: fail
R10: fail
R11: pass
R12: fail
R13: fail

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

Gemini 3.8 Flash via copilot. Findings are in the table (R1, R2, R3, R4, R5, R17, R18, R19, R20, R21, R22).

R1: pass
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: fail
R13: fail

Verdict: 28 findings
Tests: 8675 passed, 0 failed, 16 skipped (suite run this cycle)
