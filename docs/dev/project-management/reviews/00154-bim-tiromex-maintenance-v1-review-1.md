---
prd: docs/dev/project-management/prds/wip/00154-bim-tiromex-maintenance-v1.md
review: 1
date: 2026-12-20
head_sha: 91b5ca59884b3bd94ad55c1ba7a3b426fcaef043
codex_thread_id: 01a29515-b9a9-7cc0-b006-92e0de8aad13
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: ac9f0983
  carl: 72523a82
---

# Review: 00154-bim-tiromex-maintenance-v1

Diff range: `bef011bc986fdeb86bf3e9062e408a58550155a3..91b5ca59884b3bd94ad55c1ba7a3b426fcaef043`

codex_rung_guard: not fired

## Review Summary

Reviewed: 5 completed tasks (verification-only fresh run over the whole PRD range; the two review files of the earlier run are archived as `-prev-run-review-1/2.md`)
PRDs checked: 00154-bim-tiromex-maintenance-v1

### Agent Status

- Alice: ✅ Available (Claude subagent, consensus lens, engine `legacy`)
- Blake: ✅ Available (Claude subagent, blind lens, PRD-only)
- Bob: ✅ Available (codex, doubt lens + de-slop, inlined prompt 883382 bytes, fresh thread)
- Carl: ⚠️ Unavailable: gemini-run backend=copilot model=gemini-3.8-flash rejected the model ("Model \"gemini-3.8-flash\" is not available"), exit 1. Same rejection as the last two cycles of the earlier run, so the retry was skipped. Runtime failure, not exit 4, so Carl is not latched for the batch.
- Eve: ⏸️ Disabled: resolved doubt reviewer is `codex` and no task was codex-implemented.

Pack: ok. Consolidation: `consolidate_findings.py` (3 reviewers), settled ledger passed with `--ledger-dismiss BLAKE`. Fail-first replay was skipped by Alice's report (no `.venv/bin/python` in the replay base). `review-stage` printed `Tests: 0 passed, 0 failed, 17 skipped` because the first gate script mis-parsed the pytest summary; the line below comes from a re-run through `autopilot verify` (13472 passed).

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [1/3] | 🟠 | A concurrent edit can be permanently lost between `_begin` and `target.unlink()`. An edit made while an earlier referrer is rewritten disappears before the post-write comparison, which accepts the absent file. Verify the original bytes at deletion time using a recoverable file move and add a regression test that edits the target during the preceding write. | src/tools/bim/commands/tx/shared/staging.py:276 | 2 | BOB |
| R2 | [1/3] | 🟠 | The final prune recheck refreshes the internal graph but never refreshes outside backlinks. A private note created after `external_inbound` returns, during the second graph build or candidate calculation, cannot stop deletion. Check backlink scan freshness immediately before applying the deletion and test a late outside link. | src/tools/bim/commands/tx/shared/prune.py:274 | 2 | BOB |
| R3 | [1/3] | 🟠 | An uncommitted edit removing an outside backlink permits pruning even though the committed outside note still links to the candidate. The scoped prune commit then leaves a dangling link in HEAD. Protect references in the committed and staged versions of changed outside Markdown files as well as their working copies. | src/tools/bim/commands/tx/shared/prune.py:131 | 2 | BOB |
| R4 | [1/3] | 🟠 | The wikilink regex consumes nested opening brackets. In a `tx-run` note, `[[unfinished` followed by a valid `[[20260411145301]]` produces one incorrect target, and the bare-ID exemption removes the fallback protection. Exclude opening brackets and line breaks from the capture and test this case. | src/tools/bim/commands/tx/shared/prune.py:46 | 2 | BOB |
| R5 | [1/3] | 🟠 | Maintenance can permanently promote or accept a clean concept using uncommitted evidence from another concept. `_converge` checks only the proposed transition targets. A dirty supporter can supply the second source and later lose that edit. Exclude uncommitted supporting evidence from durable transitions and test staged and unstaged supporters. | src/tools/bim/commands/tx/shared/sweep.py:123 | 1 | BOB |
| R6 | [1/3] | 🟠 | `_install_launchd` can unload an unowned service when the expected plist is absent but the label is already loaded. Conversely, `_uninstall_launchd` reports success and removes the manifest when the plist is missing without checking whether the job remains loaded. Check the loaded label and ownership before either operation changes state. Cover both missing-plist cases. | src/tools/bim/commands/tx/shared/schedule/installer.py:182 | 3 | BOB |
| R7 | [1/3] | 🟠 | A failed launchd replacement can report the wrong active schedule. The replacement plist lands before `bootout`, so a failed unload leaves the old job running while status reports the new time, matching hash and loaded state. Preserve the old artifact until successful unload or explicitly report the pending replacement. | src/tools/bim/commands/tx/shared/schedule/installer.py:192 | 3 | BOB |
| R8 | [1/3] | 🟠 | Cron install and uninstall replace the entire crontab from an earlier read. The new schedule lock excludes other BIM writers but cannot protect an unrelated crontab edit made during manifest publication. Re-read the crontab immediately before replacement and refuse if it changed. Test preservation of a concurrently added user entry. | src/tools/bim/commands/tx/shared/schedule/installer.py:308 | 3 | BOB |
| R9 | [1/3] | 🟠 | Both cron markers can acquire trailing spaces and disappear from `_split_block` detection while the scheduled command remains active. Reinstallation appends a duplicate job, and uninstall can discard ownership without removing the original. Detect altered managed-marker lines and refuse ambiguous blocks. | src/tools/bim/commands/tx/shared/schedule/installer.py:271 | 3 | BOB |
| R10 | [1/3] | 🟠 | Schedule installation validates the backend from the selected CLI configuration, but the scheduled commands retain only the binary and PATH. Installing with `--config alt.yaml` can therefore schedule maintenance against a different vault and pruning policy. Preserve the selected configuration in both scheduled invocations or reject an installation that cannot reproduce it. | src/tools/bim/tx_cli.py:226 | 3 | BOB |
| R11 | [1/3] | 🟡 | `_write_journal` is not guarded. If the journal commit raises ApplyError or GitCommitError after the transition commits landed, maintain returns a failed result. The vault keeps the commits, but there is no journal and `last_maintain` is not stamped. Git errors from `dirty_paths` outside apply (lines 128, 152) also abort mid-sweep the same way | src/tools/bim/commands/tx/shared/sweep.py:235 | general | BLAKE |
| R12 | [1/3] | 🟡 | TUI forwards only `dry_run`. The spec says to pass dry-run/backend limits through validated params. CLI and serve also forward backend/max_sources (serve) and timeout (CLI), but the TUI runs ingest with settings defaults and has no way to set them | src/tools/bim/tui/tx.py:60 | general | BLAKE |
| R13 | [1/3] | 🟡 | The prune reference scan skips every in-folder concept and index note, because it only counts notes outside the tiromex graph. A wikilink in the body of another concept to a fleeting candidate is neither a relation link nor a doubt target, so prune would leave it dangling. The spec only requires protecting backlinks from outside tiromex, so this is a gap in the spec more than a breach | src/tools/bim/commands/tx/shared/prune.py:134 | general | BLAKE |
| R14 | [1/3] | 🟡 | The generic-backend unattended refusal for `schedule install` is decided in the CLI layer (`get_tx_backend` in `tx_schedule_install`), and the command only receives `backend_error`. The spec says all decisions stay in commands. `schedule` is not exposed in serve or TUI, so no interface can skip the check today. A future adapter could | src/tools/bim/tx_cli.py:231 | general | BLAKE |
| R15 | [1/3] | 🟡 | A first maintenance dry run creates the state directory and a persistent lock file through `acquire_lock`. The existing no-write test calls `run_maintain` directly and bypasses this behavior. Reconcile the lock implementation with the zero-write contract and test the command against an initially empty state home. | src/tools/bim/commands/tx/shared/lock.py:36 | 1 | BOB |
| R16 | [1/3] | 🟡 | CLI ingest silently discards an explicitly supplied backend during dry run, while the shared builder and HTTP action reject an unknown backend for the same operation. Apply one validation policy across adapters without constructing a backend during preview. | src/tools/bim/tx_cli.py:166 | 4 | BOB |
| R17 | [1/3] | 🟡 | A late backlink causes `_recheck` to include private filenames in its skip message. `_write_journal` then commits those filenames into a tiromex note whenever another change landed. Record a generic backlink reason or count in the journal and test that private paths remain absent. | src/tools/bim/commands/tx/shared/prune.py:240 | 2 | BOB |
| R18 | [1/3] | 🟡 | `_prune` scans every outside Markdown file before determining whether any candidate exists. Calculate candidates first and return immediately when the list is empty. This avoids unnecessary private-note reads and an extra graph build. | src/tools/bim/commands/tx/shared/sweep.py:170 | 2 | BOB |
| R19 | [1/3] | 🟡 | `CommandTxScheduleUninstall.execute` omits `ValueError` from its error mapping. A decoding failure from the text-mode crontab subprocess can therefore escape as `UnicodeDecodeError`. Apply the same decoding-error handling as status and install. | src/tools/bim/commands/tx/schedule.py:113 | 3 | BOB |
| R20 | [1/3] | 🟡 | The Phase 0 and Phase 1 acceptance commands omit required cases. Convergence and second-run checks live in `test_sweep.py`, doubt cleanup in `test_prune_recheck.py`, candidate exclusions in `test_prune_sweep.py`, and scheduler round trips in `test_schedule_install.py`. Expand the named acceptance selections to include those suites and the backend refusal test in `test_interfaces.py`. | docs/dev/project-management/prds/wip/00154-bim-tiromex-maintenance-v1.md:104 | general | BOB |
| R21 | [1/3] | 🟡 | The TUI tests replace `build_tx_command` with `_TxRecorder`. They establish selection and rendering behavior but never drive the real shared maintenance command. Add a headless scratch-vault test that compares the displayed maintenance result with the shared command result and verifies dry-run preservation. | tests/tools/bim/tui/test_tx.py:151 | 4 | BOB |
| R22 | [1/3] | 🟡 | The second-run convergence test checks HEAD and journal paths without comparing vault bytes. An uncommitted note rewrite would escape the assertion. Snapshot the tree with the existing `tree_bytes` helper before the second run and assert equality afterward. | tests/tools/bim/tx/test_sweep.py:234 | 1 | BOB |
| R23 | [1/3] | 🟡 | The bundled query execution test accepts an empty result because it compares the reported count only with the returned row count. The fixture supplies two run notes. Assert their expected paths and descending dates to detect a broken filter or sort. | tests/tools/bim/test_serve_tx_actions.py:226 | 4 | BOB |
| R24 | [1/3] | 🟡 | The schedule concurrency test performs its overlap assertions only inside a conditional manifest-write callback. It can pass without attempting overlap if that callback condition stops matching. Record and assert that the competing operations actually ran. | tests/tools/bim/tx/test_schedule_install.py:595 | 3 | BOB |
| R25 | [1/3] | 🟡 | `FakeHost`, its launchctl dispatch and the host fixture are duplicated in `test_interfaces.py` and `test_schedule_command.py`, alongside a more complete fake in `test_schedule_install.py`. Share the existing scheduler fake through a fixture module to keep platform behavior consistent. | tests/tools/bim/tx/test_interfaces.py:138 | general | BOB |
| R26 | [1/3] | ⚪ | A skipped transition blocks the same note in the other planner for the whole run. `_skip` adds the path to the run-wide `failed` set, and `_converge` filters both the lifecycle and the assent planner on it. A concept whose `lifecycle:` line cannot be edited (for example `lifecycle: fleeting # note`) therefore never gets an assent transition, although its `assent:` line is plain and editable. This follows the design's per-run path set, so it is a design limit, not a regression. Key the set on (path, field) or add a short note to the docs. | src/tools/bim/commands/tx/shared/sweep.py:87 | 1 | ALICE |
| R27 | [1/3] | ⚪ | The prune predicate now excludes own-source evidence (`include_own=False`). The klyreon source used `include_own=True`, so a fleeting, unlinked note that cites only its own source is now a candidate. This follows the spec's explicit wording and `test_prune` covers it. It is a deliberate behaviour change from the source and should be called out in release notes | src/tools/bim/commands/tx/shared/prune.py:74 | general | BLAKE |
| R28 | [1/3] | ⚪ | `query` is 88 lines according to the supplied mechanical facts. It was already 87 lines before this change. The added settings argument is required for TUI integration, and restructuring the existing query handler is outside this PRD. | src/tools/bim/note_read_cli.py:140 | 4 | BOB |

### Auto-dismissed (ledger)

- [BLAKE] 🟡 Maintain runs one extra assent round after prune (order lint, lifecycle, assent, MOC sync, prune, assent). | File: src/tools/bim/commands/tx/shared/sweep.py:232 — single-voice
- [BLAKE] ⚪ `manifest.toml` has no `tx_ingest` row. | File: src/tools/bim/manifest.toml:27 — verified real (no tx_ingest row at lines 27-34) but single-voice, deferred to batch end instead of discarded so the one-line gap is not lost
- [BLAKE] ⚪ Prune delivers one scoped commit per candidate. | File: src/tools/bim/commands/tx/shared/prune.py:273 — single-voice; the reviewer reads it as compliant and the source behaved the same way

## Alice

- R26 above (⚪). Verification: `tests/tools/bim/tx`, serve tx action tests and TUI tx tests 2084 passed, 1 skipped (root-only guard); remaining `tests/tools/bim` 2920 passed. Rubric verdicts:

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

- R11 to R14, R27 above plus the three auto-dismissed lines. Blind rubric: B1 to B19 all pass.

## Bob

- R1 to R10 (🟠), R15 to R25 (🟡), R28 (⚪, KNOWN). VERIFY: none.

R1: fail
R2: fail
R3: pass
R4: fail
R6: pass
R7: fail
R8: pass
R9: fail
R10: fail
R11: pass
R12: fail
R13: pass
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 28 findings
Tests: 13472 passed, 0 failed, 17 skipped (suite run this cycle)
