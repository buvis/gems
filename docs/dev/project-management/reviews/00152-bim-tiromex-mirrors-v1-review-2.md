---
prd: docs/dev/project-management/prds/wip/00152-bim-tiromex-mirrors-v1.md
review: 2
date: 2026-11-29
head_sha: e803d802b18da176bf473ead388483d5f9a13301
reviewers: alice,blake,bob,carl
agents:
  alice: available
  blake: available
  bob: available
  carl: available
dispatch_rows:
  bob: d57dcf9e
  carl: 915f0245
---

# Review: 00152-bim-tiromex-mirrors-v1

Diff range: `a962e2f2dca6404cbc10b1cb52cd95cca92ddee3..e803d802b18da176bf473ead388483d5f9a13301`

codex_rung_guard: not fired

Autopilot run, cycle 2 (rework cap 2), incremental review of the cycle-1 rework (tasks 8-11) plus e803d802. Interactive session (no `$_AUTOPILOT_LOOP`), so no Watcher was dispatched. Consensus engine: legacy. Pack: ok.

e803d802 (fix for cycle-1 R13, a discarded single-voice finding) was committed by another session in this worktree at 12:24, after the cycle-2 session started and outside any queued task. It is inside this diff range and every reviewer checked it.

Bob: codex was NOT dispatched (it cannot start under this host's Seatbelt profile). His doubt lens ran as the Claude fallback (opus) on his staged prompt, told to use the Read tool. Dispatch row d57dcf9e is closed `error` for that reason. No `codex_thread_id`.

Carl ran on copilot, model gemini-3.8-flash; exit 0. He ran the six touched test files, mypy and ruff on the touched files; no issues.

Mechanical checks: tautology check found no `[MECH]` line (116 test functions). Fail-first replay skipped: the replay command (`uv run --no-project --with pytest`) has no `click` in its environment. Alice and Bob traced by reading that each new test fails against a962e2f2 (Bob: all but `test_non_blank_roots_are_expanded_and_archive_is_resolved`, which guards the non-blank branch only).

Consolidation: the canonical script ran with the ledger. Two Blake findings were auto-dismissed (below). R2 below restates cycle-1 R16 (same file, settled-discard in the ledger) in other words; the matcher did not catch it.

Prior findings: R1-R6 of cycle 1 are resolved (Alice, Bob, Carl all confirm).

## Review Summary

Reviewed: 11 completed tasks
PRDs checked: 00152-bim-tiromex-mirrors-v1

### Agent Status
- Alice: ✅ Available
- Blake: ✅ Available
- Bob: ✅ Available (Claude fallback; codex cannot start under Seatbelt)
- Carl: ✅ Available (copilot, gemini-3.8-flash)

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/4] | ⚪ | `migrate_articles` expands the `path_archive` `~user` twice: `_expand_user` first, then `resolve_archive_root` expands the string again. Harmless, but a one-line comment, or passing the expanded Path in, would make the intent clearer | src/tools/bim/note_write_cli.py:484 | general | ALICE |
| R2 | [1/4] | ⚪ | `BimSettings.path_articles` keeps a hard-coded owner-specific default (`~/Documents/reference/40-archives/articles/`). `bim migrate-articles` with no `--from` therefore targets that path. Creation never reads the field and nothing writes to it, so there is no silent resume of writes. The spec only asked to preserve the old value for migration and diagnostics. An empty default that forced `--from` would be safer, but this is not a defect. | src/tools/bim/settings.py:27 | 6 | BLAKE |
| R3 | [1/4] | ⚪ | In `tx validate` the message for an absent root reads "source <citation> is not on this host". The spec says it should report "exactly not on this host". The phrase is present, but the rule id and the message prefix wrap it. This is a minor wording risk if a consumer matches the message exactly. | src/tools/bim/commands/tx/shared/validator.py:434 | 2 | BLAKE |
| R4 | [1/4] | ⚪ | The R3 fix reports a hidden legacy directory once, but `sorted(legacy.rglob("*"))` still walks and sorts every entry under it, then drops each one through the `relative_to(...).parts[:-1]` check. A large `.Trash`, or a `.git` when the legacy root is a work tree, is still fully listed. `_linking_notes` in the same file already prunes dot-directories with `os.walk` and `dirs[:] = ...` (plan.py:377). | src/tools/bim/commands/migrate_articles/plan.py:267 | 8 | BOB |
| R5 | [1/4] | ⚪ | The R13 fix moved `mirrors = get_mirror_roots(settings)` into the `except RuntimeError` block. That call cannot raise RuntimeError, because `build_mirror_roots` already catches it and maps an unknown `~user` to "not on this host" (src/tools/bim/shared/mirrors.py:127). The guard protects against a state that cannot occur. | src/tools/bim/note_write_cli.py:485 | general | BOB |
| R6 | [1/4] | ⚪ | `handle_archive` in serve now refuses a blank `path_archive`, but the guard lives in the serve adapter, not in `CommandArchiveNote`. `bim archive` (note_write_cli.py:402) and the `bim query` TUI archive action (note_read_cli.py:189) still turn a blank `path_archive` into the working directory. The interfaces now disagree on the same action, which goes against the "one action, one implementation" invariant. | src/tools/bim/commands/serve/_actions.py:130 | 8 | BOB |

### Auto-dismissed (ledger)

- [BLAKE] ⚪ Article creation leaves empty `articles/<YYYY>/<YYYYMM>00/` folders in the mirror when it fails after `archive_original` has called `mkdir(parents=True)`. Cleanup in `_create` and `_commit_original` unlinks only the file. | File: src/tools/bim/commands/create_note/create_note.py:129 — single-voice
- [BLAKE] ⚪ The serve `migrate_articles` action defaults `dry_run` to True, but the CLI `migrate-articles` defaults to a real run. `bool(args.get("dry_run", True))` also turns any non-empty string, including "false", into True. | File: src/tools/bim/commands/serve/_actions.py:123 — single-voice; the design contract specifies the serve action

## Alice

One finding (R1). R1-R6 of cycle 1 resolved; e803d802 correct. Ran six touched test files: 164 passed.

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

## Blake

Two findings in the table (R2, R3), two auto-dismissed by the ledger. No Critical or High. Ran the four spec test files plus `test_settings.py`: 256 passed.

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

Claude fallback (codex unavailable under Seatbelt). FIX bucket: R4, R5. VERIFY bucket: none. KNOWN bucket: R6 (pre-existing archive behavior outside the PRD's module list; follow-up: move the blank-archive refusal into `CommandArchiveNote`).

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

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

## Carl

copilot backend, gemini-3.8-flash. Ran the touched test files, mypy and ruff. `[CARL] ✅ No issues found`.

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

Verdict: 6 findings
Tests: 9376 passed, 0 failed, 17 skipped (suite run this cycle)
