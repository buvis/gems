---
prd: docs/dev/project-management/prds/wip/00152-bim-tiromex-mirrors-v1.md
review: 1
date: 2026-11-29
head_sha: a962e2f2dca6404cbc10b1cb52cd95cca92ddee3
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: 46a9d41a
  carl: 7c433a75
---

# Review: 00152-bim-tiromex-mirrors-v1

Diff range: `ce7d701de04c9873e0aa310fc73c00d6df438dc4..a962e2f2dca6404cbc10b1cb52cd95cca92ddee3`

codex_rung_guard: not fired

Autopilot run, cycle 1 (rework cap 2), full review over the PRD work range. Interactive session (no `$_AUTOPILOT_LOOP`), so no Watcher was dispatched. Consensus engine: legacy. Pack: ok.

Bob: codex was NOT dispatched. It cannot start under this host's Seatbelt profile (recorded in the build session, design dispatches 2-3). Bob's doubt lens ran as the Claude fallback (opus) on his staged prompt, told to open the context, diff and pack with the Read tool. His dispatch row 46a9d41a is closed `error` for that reason. No `codex_thread_id`.

Carl ran on copilot, model gemini-3.8-flash. He ran `uv sync --all-groups --all-extras` and `uv pip install -e .` in this worktree during his review (side effect on `.venv`; the tree stays clean). In his environment `GIT_OPTIONAL_LOCKS` was set, and 2 tests in `tests/tools/bim/test_git_commit.py` failed; that is the basis of R5 and R6.

Alice: her first output omitted an `R5:` line. The coordinator asked for it, but the consensus rubric has no R5 (R4 jumps to R6), so the retry was a coordinator error. Her original output is the one saved; it is complete.

Mechanical checks: tautology check found 1 `[MECH]` line (R20, absorbed, finders + mech-check). Fail-first replay found 12 touched tests that pass at base: 10 in `test_create_note_cli_wiring.py` (R21, absorbed) and 2 in `test_bim_cli_handlers.py` (R22, added). Both are adapted failure-path tests (path_articles -> mirrors rename) where passing at base is expected.

Consolidation: the canonical script ran. No previous-cycle check queue (cycle 1). No doubt lens emitted a VERIFY item, so no check queue is written. Note: R8 and R12 name the same defect (plan.py duplicates the git_commit runner) at two different lines; the script did not merge them.

## Review Summary

Reviewed: 7 completed tasks
PRDs checked: 00152-bim-tiromex-mirrors-v1

### Agent Status
- Alice: ✅ Available
- Blake: ✅ Available
- Bob: ✅ Available (Claude fallback; codex cannot start under Seatbelt)
- Carl: ✅ Available (copilot, gemini-3.8-flash)

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/4] | 🟠 | Blank `path_articles` or `path_archive` reaches the serve migrate action as the server's cwd: `serve_cli` turns "" into "." (`str(Path("").expanduser())`) and into the resolved cwd, so the `handle_migrate_articles` "path_articles is not configured" guard and the "empty path_archive is unreadable, never ." rule never fire; a `dry_run=false` request would walk cwd and copy every regular file into the mirror. The CLI handler checks the raw string and is safe. Pass None for a blank value in `serve_cli` (or check blank in the handler) and add a test. | src/tools/bim/serve_cli.py:47 | 6 | ALICE, BOB |
| R2 | [2/4] | 🟡 | Either-or hedge assertion `reasons[str(s.note("untracked.md"))] in {"note is not tracked", "note has uncommitted changes"}`: `_note_skip` returns "note is not tracked" deterministically for an untracked note, so the hedge lets a wrong reason pass. Pin the single reason. | tests/tools/bim/test_migrate_articles.py:256 | 5 | ALICE, BOB |
| R3 | [2/4] | ⚪ | A dot-directory under the legacy root (e.g. `.Trash`) makes `_entry_skip` skip every contained file individually, adding one "hidden file; not moved" line per file to the report; prune such directories once instead. | src/tools/bim/commands/migrate_articles/plan.py:249 | 5 | ALICE, BOB |
| R4 | [2/4] | ⚪ | The `[Unreleased]` "Fixed" entries "Git reads and commits keep exact path matching..." and "article migration skips unreadable mirror destinations..." describe defects in code that is itself unreleased in the same section; fold them into the Added/Changed entries. | CHANGELOG.md:33 | 7 | ALICE, BOB |
| R5 | [1/4] | 🟠 | GIT_OPTIONAL_LOCKS not excluded in _run, leaking read-only override to git commit and repo hooks | src/tools/bim/shared/git_commit.py:62 | 3 | CARL |
| R6 | [1/4] | 🟠 | isolated_env does not unset GIT_OPTIONAL_LOCKS, causing test git status to skip refreshing index stat data | tests/tools/bim/create_note_helpers.py:84 | 3 | CARL |
| R7 | [1/4] | 🟡 | `_note_phase` rollback is unguarded: the restore loop `for path, data, _edits in written: atomic_write_bytes(path, data)` can raise `OSError` partway, leaving the remaining notes rewritten and dirty, and `execute` then reports only the bare OSError text, losing the "notes were restored ... run again" message and not naming which notes still differ. Collect restore failures and append them to the returned error, as `_commit_original` does with `cleanup failed`. | src/tools/bim/commands/migrate_articles/migrate_articles.py:255 | 5 | ALICE |
| R8 | [1/4] | 🟡 | `plan._git` and `plan._REDIRECT_VARS` re-implement the env scrubbing and `subprocess.run` of `git_commit._run`; the copy is weaker (omits `GIT_ALTERNATE_OBJECT_DIRECTORIES` and `GIT_NAMESPACE`, lets `TimeoutExpired`/`FileNotFoundError` escape raw where `_run` maps them to `GitCommitError`). Reuse or export one scrubbed-env read helper from `bim.shared.git_commit` instead of a second copy. | src/tools/bim/commands/migrate_articles/plan.py:43 | 5 | ALICE |
| R9 | [1/4] | 🟡 | `write_exclusive` publishes the file with `os.link`; on a mirror checkout on a filesystem without hard links (some network shares, exFAT) every article create and migration copy fails with a generic OSError whose message does not name the cause. Nothing is lost. | src/tools/bim/shared/article_archive.py:44 | article creation | BLAKE |
| R10 | [1/4] | 🟡 | When article creation fails (ENOSPC, note write error, or commit failure) the original and its temp file are removed, but the `articles/<YYYY>/<YYYYMM>00/` folders `archive_original` made stay behind empty in the mirror; harmless to git, but the failed attempt is not fully reversed. | src/tools/bim/commands/create_note/create_note.py:130 | article creation | BLAKE |
| R11 | [1/4] | 🟡 | The NB10 keep rule ("an unmatched link may point to it") only looks at unmatched links in clean vault notes (`scan.unmatched`); an archived note, or a vault note skipped at plan time, may link to an original through an older `path_articles` value or another host's path, and `_archive_kept`/`_plan_notes` only use exact `_linked_sources` matches, so that original is removed and the link goes stale. | src/tools/bim/commands/migrate_articles/plan.py:479 | 5 | BOB |
| R12 | [1/4] | 🟡 | plan.py has its own git runner and path key (`_git` with a separate `_REDIRECT_VARS`, and `path_key`) duplicating `git_commit._run` and `_nfc(path.resolve())`; they drift: the redirect list lacks GIT_ALTERNATE_OBJECT_DIRECTORIES and GIT_NAMESPACE and there is no `-c core.fsmonitor=false`. Give `git_commit` one read helper with accepted return codes and export one path-key function. | src/tools/bim/commands/migrate_articles/plan.py:183 | 5 | BOB |
| R13 | [1/4] | 🟡 | `bim migrate-articles` does not catch RuntimeError from `expanduser`: `--from '~nosuchuser/x'`, or a `path_archive`/`path_zettelkasten` with an unknown `~user`, gives a raw traceback, while `create` catches RuntimeError (note_write_cli.py:175) and AGENTS.md forbids raw exceptions reaching the user. | src/tools/bim/note_write_cli.py:473 | 6 | BOB |
| R14 | [1/4] | 🟡 | Redundant root prefix on absolute check-ignore paths relies on path division truncation; use Path(name) directly | src/tools/bim/commands/migrate_articles/plan.py:211 | 5 | CARL |
| R15 | [1/4] | ⚪ | `bim serve` exposes `migrate_articles` as an HTTP action that can run the real, destructive migration with `dry_run:false`; it defaults to dry run and sits behind the startup-token and TrustedHost gate, but a real migration over HTTP is a larger surface than the spec needs. | src/tools/bim/commands/serve/_actions.py:123 | integration | BLAKE |
| R16 | [1/4] | ⚪ | `BimSettings.path_articles` keeps its old non-empty default, so `migrate-articles` never hits the "not configured, pass --from" guard on a stock config and targets a path that may not exist on a fresh host (fails cleanly with "legacy article archive not found"). Follows from the compatibility requirement. | src/tools/bim/settings.py:27 | legacy config | BLAKE |
| R17 | [1/4] | ⚪ | An article dry run requires the mirror root to be present and a git work tree, so a preview on a host without the mirror fails instead of previewing; consistent with the "require git work tree" rule. | src/tools/bim/commands/create_note/create_note.py:97 | article creation | BLAKE |
| R18 | [1/4] | ⚪ | After a successful mirror commit, a phase-2 error that is not a commit error (a `dirty_paths` GitCommitError in `_checked_notes`, a UnicodeEncodeError from `rewrite_lines`) escapes; notes are restored but `execute` returns only `str(exc)`, not that mirror commit {sha} stays and every original is kept. | src/tools/bim/commands/migrate_articles/migrate_articles.py:146 | 5 | BOB |
| R19 | [1/4] | ⚪ | Link-to-source matching (`by_target` keys vs `_resolved_target`) and the NB10 suffix compare do not normalize Unicode while NB7 normalizes git path sets to NFC; an NFD file name with an NFC link (or the reverse) reads as unmatched and the original is then removed. | src/tools/bim/commands/migrate_articles/plan.py:474 | 5 | BOB |
| R20 | [1/4] | ⚪ | [MECH] test_cancel_exits has no assertion; it only proves the code does not raise (pre-existing before this diff). | tests/tools/bim/tui/test_create_note.py:74 | general | BOB, mech-check |
| R21 | [1/4] | ⚪ | [MECH] 12 touched tests pass against the pre-change code (test_bim_cli_handlers: 2, test_create_note_cli_wiring: 10). | tests/tools/bim/test_create_note_cli_wiring.py | general | BOB, mech-check |
| R22 | [1/4] | 🟡 | [MECH] 2 touched test(s) pass against the pre-change code: test_create_failure, test_create_file_not_found | tests/tools/bim/test_bim_cli_handlers.py | general | mech-check |

## Alice

Six findings (R1, R2, R3, R4, R7, R8 above). R2 fail is the hedge assertion (R2 row).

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
R12: pass
R13: pass

## Blake

Five findings (R9, R10, R15, R16, R17). No Critical or High. He read the code per requirement and relied on the staged test gate line; no live runs against any real vault.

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

Claude fallback (codex unavailable under Seatbelt). FIX bucket: R1, R11, R12 (with R8), R2, R13, R18, R19, R3, R4. VERIFY bucket: none. KNOWN bucket: R20 (pre-existing), R21 (adapted tests, passing at base expected).

R1: pass
R2: fail
R3: pass
R4: fail
R6: pass
R7: pass
R8: pass
R9: fail
R10: fail
R11: pass
R12: pass
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

copilot backend, gemini-3.8-flash. Ran the PRD test files, `tests/tools/bim`, mypy and ruff. His run had `GIT_OPTIONAL_LOCKS` in the environment: `test_git_commit.py` 2 failed (R5, R6). One `tx_cli` import test failed until he reinstalled the package editable (environment, not code).

R1: pass
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

Verdict: 22 findings
Tests: 9365 passed, 0 failed, 17 skipped (suite run this cycle)
