---
prd: docs/dev/project-management/prds/wip/00154-bim-tiromex-maintenance-v1.md
review: 1
date: 2026-12-17
head_sha: d6d6669cd2aafe07f8fd2512a4c802d8a3eb9fdf
codex_thread_id: 01a282e3-32d5-72d2-a94f-9bb587fd6be7
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: 3eb7af71
  carl: affb36b7
---

# Review: 00154-bim-tiromex-maintenance-v1

Diff range: `bef011bc986fdeb86bf3e9062e408a58550155a3..d6d6669cd2aafe07f8fd2512a4c802d8a3eb9fdf`

codex_rung_guard: not fired

## Review Summary

Reviewed: 14 completed tasks
PRDs checked: 00154-bim-tiromex-maintenance-v1

### Agent Status

- Alice: ✅ Available (Claude subagent, consensus lens, engine `legacy`)
- Blake: ✅ Available (Claude subagent, blind lens, PRD-only)
- Bob: ✅ Available (codex, doubt lens + de-slop, inlined prompt 755511 bytes, thread 01a282e3)
- Carl: ⚠️ Unavailable: gemini-run backend=copilot model=gemini-3.8-flash rejected the model ("Model \"gemini-3.8-flash\" is not available"), exit 1 on the first dispatch and on the one retry. Runtime failure, not exit 4, so Carl is not latched for the batch.
- Eve: ⏸️ Disabled: resolved doubt reviewer is `codex` and no task was codex-implemented, so the Codex doubt-roster guard did not fire.

Pack: ok. Consolidation: `consolidate_findings.py` (3 reviewers). Mechanical blocks (facts, tautological shapes, fail-first replay) ran and their `[MECH]` lines are absorbed below.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [3/3] | 🟡 | One failed apply aborts the whole sweep. `_step` and `prune()` catch only `ConcurrentChangeError`. A plain `ApplyError` from a commit or manifest failure escapes `run_maintain`, and so do `GitCommitError` and `OSError`. The earlier commits stay in git, but there is no journal and no `last_maintain`, and the run exits 1. The design Risks section says to catch `ApplyError` and `GitCommitError` per transition, add a warning and continue, and to stop only on `RecoveryRequiredError` and `RecordPendingError`. The MOC commit at `sweep.py:149` has no guard. A `ConcurrentChangeError` raised between the dirty check and the commit also kills the run instead of adding the index to `moc_skipped`. Fix: catch `ApplyError` that is not `RecoveryRequiredError` in `_step`, `_sync_mocs` and `_prune`, and record a warning or skip. | src/tools/bim/commands/tx/shared/sweep.py:110 | 8 | ALICE, BLAKE, BOB |
| R2 | [2/3] | 🟠 | A concept note with no `title` crashes the sweep with a raw `KeyError`. `reconciled_text` reads `metadata["title"]` for every desired member. Such a note parses as CONCEPT (I confirmed it with `parse_note`), and lint only reports the missing title. If the note names an index as `parent`, `_sync_mocs` (`src/tools/bim/commands/tx/shared/sweep.py:138`) raises `KeyError`. `prune._index_without` (`src/tools/bim/commands/tx/shared/prune.py:208`) raises it too. `CommandTxMaintain.execute` does not catch it, so an unattended daily run dies each night with a traceback. It also never reaches prune, the journal or `last_maintain`. The PRD says malformed notes and MOCs are reported and skipped. Fix: use `.get("title")`, skip the note or return `None`, and add a test. | src/tools/bim/commands/tx/shared/moc_sync.py:67 | 5 | ALICE, BLAKE |
| R3 | [2/3] | 🟠 | `create_app` ignores the server's loaded settings. `serve_cli.py:32` already holds `settings = get_settings(ctx, BimSettings)`, which includes `--config`. `create_app` ignores it and calls `ConfigResolver().resolve(BimSettings)` with defaults. Under `bim --config alt.yaml serve`, the tx actions (including the write actions `tx_ingest` and `tx_maintain`) would run on a different vault or settings than the rest of the server. The design says the field is "filled at serve startup from the server's own loaded config". The task text forbade editing `serve_cli.py`, `params/serve.py` and `serve.py`, which contradicts the design's wiring chain. Fix: pass `bim_settings=settings` through `ServeParams` and `serve.py` to `create_app` and drop the re-resolve. | src/tools/bim/commands/serve/_app.py:56 | 12 | ALICE, BOB |
| R4 | [2/3] | 🟡 | On Linux the cron line logs only `bim tx maintain`. The entry `PATH=.. bim tx ingest; PATH=.. bim tx maintain >> log 2>&1` applies the redirect to the second command only. Ingest output goes to cron mail or is lost. macOS logs both commands. The PRD says "Linux also retains output", and the docs concede "(output of `bim tx maintain`)". Fix: group the commands as `( A; B ) >> log 2>&1`, or redirect each one. This is a design-contract gap, not a builder slip. | src/tools/bim/commands/tx/shared/schedule/cron.py:42 | 9 | ALICE, BLAKE |
| R5 | [2/3] | 🟡 | `schedule install` on Linux can raise raw exceptions. `render_cron_line` raises `ValueError` for `%` in the binary, PATH or log path. `_install_cron` and `CommandTxScheduleInstall.execute` catch only `UnsupportedPlatformError`. `OSError` from `mkdir` or a missing `crontab` or `launchctl` binary also escapes. The user sees a traceback instead of a failed `CommandResult`. Only the renderer is tested for `%`, not the command. Fix: map `ValueError` and `OSError` to `CommandResult(success=False, ...)` and add a command-level test. | src/tools/bim/commands/tx/schedule.py:67 | 10 | ALICE, BLAKE |
| R6 | [2/3] | 🟡 | `apply_and_commit` is now 52 lines, over the 50-line limit (mechanical facts block). The diff added 4 lines to a 48-line function. Extract the write loop (unlink or atomic write) into a helper such as `_write_targets`. | src/tools/bim/commands/tx/shared/staging.py:276 | 1 | ALICE, BOB |
| R7 | [2/3] | 🟡 | Hedged assert in a journal test. `assert rel("epistemology") in mocs or "§ Epistemology" in mocs` passes when either form is present, so it cannot pin the journal's MOC line format (mechanical check). Assert the one exact line the journal writes. | tests/tools/bim/tx/test_sweep.py:622 | 8 | ALICE, BOB, mech-check |
| R8 | [1/3] | 🟠 | `bim serve` action `tx_maintain` returns HTTP 500 whenever the run found anything. `_report` puts `Diagnostic`, `Transition` and `PruneCandidate` dataclass objects into `CommandResult.metadata` under `lint`, `transitions` and `prune_candidates`. `CommandResult.to_dict` only converts paths, dicts and lists (`src/lib/buvis/pybase/result.py:18-24`), so `JSONResponse` raises `TypeError`. I reproduced it: `json.dumps(CommandResult(..., metadata={'transitions': [Transition(...)]}).to_dict())` fails with "Object of type Transition is not JSON serializable". The serve tests only run maintain on an empty vault (`tests/tools/bim/test_serve_tx_actions.py:266`), so it passes. Fix: put plain strings or dicts in the metadata, for example `lint_line(d)` and `dataclasses.asdict(t)`. Add a serve test with a convergeable note. | src/tools/bim/commands/tx/maintain.py:36 | 8 | ALICE |
| R9 | [1/3] | 🟠 | Backlink scanning can miss an unreadable directory, follow a Markdown symlink outside the work tree, or skip an outside alias of a concept because exclusions use resolved paths. Use a walk that reports traversal errors, excludes `.git` before descent, checks symlink containment before reading, and treats incomplete scans as protection against pruning. | src/tools/bim/commands/tx/shared/prune.py:131 | 6 | BOB |
| R10 | [1/3] | 🟠 | The prune recheck reads graph eligibility before scanning the entire work tree. A new relation or doubt in an internal concept added during that scan is absent from the write plan, and staging checks only planned files. Refresh the graph after the scan and test that a relation added during the scan cancels deletion. | src/tools/bim/commands/tx/shared/prune.py:249 | 6 | BOB |
| R11 | [1/3] | 🟠 | A malformed index with two members blocks can retain a dangling link after pruning. `_lists_target` reads only the first block when it finds both markers, so a link in the second block never reaches the rewrite check. Search the whole index for the target when the block is malformed and refuse the prune if it appears. | src/tools/bim/commands/tx/shared/prune.py:179 | 6 | BOB |
| R12 | [1/3] | 🟠 | Lifecycle and assent transitions do not check Git dirty status before committing the snapshot. An edit already present when the graph loads can be swept into the maintenance commit. Apply the same dirty-path check used for indexes and test both staged and unstaged concept edits. | src/tools/bim/commands/tx/shared/sweep.py:94 | 8 | BOB |
| R13 | [1/3] | 🟠 | An eligible fleeting concept can hold an outgoing disagreement doubt that blocks another concept’s assent. Pruning that doubter after the assent phase makes the second run commit a change, contrary to the no-op requirement. Check assent against the graph that would remain after pruning and settle newly eligible transitions in the same invocation, with a regression test for this sequence. | src/tools/bim/commands/tx/shared/sweep.py:204 | 8 | BOB |
| R14 | [1/3] | 🟠 | Reinstalling at a new time replaces the only recorded hash before publishing the replacement job. If the artifact write fails, the old job remains but subsequent install and uninstall refuse it as unowned. Retain the previous and pending hashes until publication succeeds, and test failed replacement on both platforms. | src/tools/bim/commands/tx/shared/schedule/installer.py:182 | 10 | BOB |
| R15 | [1/3] | 🟠 | macOS uninstall discards the `bootout` result, removes the plist and ownership record, and reports success even if the job is still loaded. Preserve the files and return a failure when unloading a loaded job fails. Apply the same error handling before replacing a loaded job. | src/tools/bim/commands/tx/shared/schedule/installer.py:215 | 10 | BOB |
| R16 | [1/3] | 🟠 | A hand edit that removes a cron marker makes `_split_block` report no block. Install then appends a second job while the first can still run, and uninstall can discard the ownership record. Reject unmatched, duplicate, or misordered markers before either operation writes. | src/tools/bim/commands/tx/shared/schedule/installer.py:245 | 10 | BOB |
| R17 | [1/3] | 🟡 | `MaintainJournal.text` copies `RunJournal.text` (front matter, H1 and section loop, about 20 lines). Only the `run:` value and the heading transform differ. A shared module-level renderer would keep the two journals from drifting. The design chose a separate class only to avoid `fields(self)[3:]` problems, which a helper also avoids. | src/tools/bim/commands/tx/shared/journal.py:80 | 4 | ALICE |
| R18 | [1/3] | 🟡 | `_install_cron` writes the ownership manifest (new hash) before `crontab -` runs (`src/tools/bim/commands/tx/shared/schedule/installer.py:274`). If the crontab write fails, the old managed block stays, but the manifest holds the new hash. The old block then reads as hand-edited, so later install and uninstall refuse to touch it. The launchd path has the same ordering, but there the plist overwrite is local and a failed `launchctl` leaves the written plist matching the manifest. | src/tools/bim/commands/tx/shared/schedule/installer.py:274 | Phase 1 schedule | BLAKE |
| R19 | [1/3] | 🟡 | `manifest.toml` lists `tx_validate`, `tx_status`, `tx_maintain`, the schedule commands, `tx_new` and `tx_export_claims`, but not `tx_ingest`. The PRD says to update the manifest. | src/tools/bim/manifest.toml:27 | Phase 2 | BLAKE |
| R20 | [1/3] | 🟡 | Cron values are checked for `%`, but shell quoting leaves literal line breaks intact. Cron parses physical lines before invoking the shell, so a line break can split the managed entry. Reject line breaks in all three interpolated values and test that install returns a failed result before writing. | src/tools/bim/commands/tx/shared/schedule/cron.py:38 | 9 | BOB |
| R21 | [1/3] | 🟡 | Schedule commands catch only unsupported platforms. A missing `crontab`, a denied write, or the renderer’s documented `%` rejection escapes as an exception. Cron status also discards a nonzero read error and can report an installed job as missing. Map these failures to `CommandResult` and cover them at the command boundary. | src/tools/bim/commands/tx/schedule.py:61 | 10 | BOB |
| R22 | [1/3] | 🟡 | A truthy scalar `doubts` value such as an integer can raise `TypeError` in assent planning or prune referrer discovery. Lint runs first and does not remove the malformed value. Reuse one list-shape check in both paths and test that the finding is reported while independent notes still receive maintenance. | src/tools/bim/commands/tx/shared/graph.py:75 | general | BOB |
| R23 | [1/3] | 🟡 | The member-span helper searches the full raw note. Markers in front matter can be mistaken for a members block, and front-matter markers can also make a valid body block appear malformed. Locate the block within the body while keeping offsets into the original bytes. | src/tools/bim/commands/tx/shared/moc_sync.py:25 | 5 | BOB |
| R24 | [1/3] | 🟡 | Ingest’s new upper bound of 100 also applies to the existing CLI flag, which previously accepted any positive integer. Keep the 100 cap at the HTTP boundary and preserve the CLI’s positive-integer override. | src/tools/bim/dependencies.py:80 | 11 | BOB |
| R25 | [1/3] | 🟡 | `_sync_mocs` renders a fabricated empty drift for every in-sync index and discards the text. Share the member-block check with the planner and render only real drifts. Reuse the desired-members calculation in prune instead of scanning parents again through a second implementation. | src/tools/bim/commands/tx/shared/sweep.py:132 | general | BOB |
| R26 | [1/3] | 🟡 | All four changed-target cases pass against the base because the existing snapshot check rejects them before the new deletion branch runs. Keep them as shared staging coverage and add a deletion-specific assertion at the mutation boundary. | tests/tools/bim/tx/test_prune.py:251 | 1 | BOB, mech-check |
| R27 | [1/3] | 🟡 | The required settings acceptance selection matches no test names in `test_maintain.py` or `test_schedule.py`. Put the settings cases in the named selection or update the acceptance command to select the actual cases. Exercise each threshold and both identity fields through the command seam. | tests/tools/bim/tx/test_interfaces.py:280 | general | BOB |
| R28 | [1/3] | 🟡 | Two tests induce write failures with `chmod` and expect an exception without guarding against root, which can still write. Inject the failure at the write boundary so the tests exercise rollback and retry on privileged runners too. | tests/tools/bim/tx/test_schedule_install.py:305 | general | BOB |
| R29 | [1/3] | 🟡 | The build report records four user-visible `feat` commits that omit the required same-commit changelog update. Fold the relevant entries into those commits before merge. | docs/dev/project-management/autopilot/reports/00154-bim-tiromex-maintenance-v1-build.md:17 | general | BOB |
| R30 | [1/3] | ⚪ | `status` calls `TxGraph.build(self.paths)`, which reads and parses every note a second time after `execute` already read them. Build the graph once and share it. | src/tools/bim/commands/tx/status.py:159 | 7 | ALICE |
| R31 | [1/3] | ⚪ | `_write_manifest` records `"deleted": true`, but `_load_manifest` and `_undo_journal` never read it. They infer a delete from `sha256 is None`. Either read the key or drop it so there is one delete sentinel. | src/tools/bim/commands/tx/shared/staging.py:212 | 1 | ALICE |
| R32 | [1/3] | ⚪ | The fail-first replay shows four parametrized cases of `test_delete_of_a_file_changed_since_the_plan_raises_and_deletes_nothing` (dirty, committed-same-length, already-gone, second-delete-dirty) pass against the pre-change code. `_check_plan` raises before any delete-specific code runs. They are valid regression guards, but they do not pin the new delete handling. | tests/tools/bim/tx/test_prune.py:251 | 1 | ALICE |
| R33 | [1/3] | ⚪ | `build_reference_index` walks `top.rglob("*.md")`, including `.git`, and `prune` repeats the full walk for every candidate. It is correct and fails closed, but a large work tree makes N candidates cost N full scans. | src/tools/bim/commands/tx/shared/prune.py:140 | 6 | ALICE |
| R34 | [1/3] | ⚪ | Prune makes one commit per candidate (note, referrer rewrites and index removal grouped). The spec says "one grouped scoped prune commit", which is ambiguous. The source also grouped per candidate, so I read this as compliant. Flagged only for awareness. | src/tools/bim/commands/tx/shared/prune.py:257 | Phase 1 prune | BLAKE |
| R35 | [1/3] | ⚪ | The web UI has no dedicated frontend code for tx. It is reachable only through the generic action endpoint and a bundled query spec. This is probably what the spec means by "registered in ACTION_HANDLERS and accessible", but I did not verify the web UI end to end. | src/tools/bim/commands/serve/_actions.py:304 | Phase 2 | BLAKE |
| R36 | [1/3] | ⚪ | The supplied HTTP tests prove action registration and response envelopes. Run a browser check against a vault with zero run journals and verify that the bundled `tx` view exposes all four actions, confirms mutations, and renders the command output and warnings. | tests/tools/bim/test_serve_tx_actions.py:204 | 12 | BOB |
| R37 | [1/3] | ⚪ | Linux logs only maintain output. The renderer follows the approved command exactly, and the worktree plan records the decision to change logging as a separate follow-up. | src/tools/bim/commands/tx/shared/schedule/cron.py:42 | 9 | BOB |

Consolidator notes: row R1 merged citations matching only after suffix stripping (`sweep.py:110 ~ sweep.py:149 ~ sweep.py:94`); row R5 likewise (`schedule.py:67 ~ schedule.py:75`).

Mechanical absorption: the tautological-shape `[MECH]` line (`test_sweep.py:622`) joined R7; the fail-first replay `[MECH]` line (`test_prune.py`) joined R26 (R32 is Alice's wording of the same observation).

R36 is a VERIFY-bucket item whose text names no exact runnable command (a browser check), so it is **not queued**: not queued: command shape. No verification-check queue file was written for this cycle.

## Alice

Consensus lens, implementation-aware. Full output: `docs/dev/tmp/alice-output-00154c1.txt`. Three 🟠 findings (serve `tx_maintain` 500 on non-empty metadata, title-less concept `KeyError`, `create_app` settings re-resolve), six 🟡 and four ⚪, as rendered above. Two repros run with `uv run python -I`; suite not rerun.

R1: fail
R2: fail
R3: pass
R4: fail
R6: pass
R7: pass
R8: pass
R9: fail
R10: fail
R11: pass
R12: fail
R13: pass

## Blake

Blind lens, PRD-only prompt; he located the implementation himself and ran the four named test files narrowly (186 passed). Full output: `docs/dev/tmp/blake-output-00154c1.txt`. He confirmed the maintain order, per-step commits and convergence, the planners, single-line front matter edits, the no-op/dry-run write rules, prune defaults and exemptions, external-inbound protection, the launchd label and cron marker, manifest-hash ownership refusals, the backend refusal, action registration with token, and the TUI screen.

B1: fail
B2: pass
B3: pass
B4: pass
B5: fail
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

Doubt lens + de-slop (codex, static-only sandbox, inlined prompt). Full output: `docs/dev/tmp/bob-output-00154c1.txt`. FIX bucket: nine 🟠 (prune backlink scanning, prune recheck ordering, malformed two-block index, missing dirty check on lifecycle/assent commits, prune-vs-assent no-op violation, `create_app` settings, schedule hash replacement, macOS `bootout` ignored, cron marker tampering) and twelve 🟡. VERIFY bucket: one ⚪ (browser check of the bundled tx view). KNOWN bucket: one ⚪ (Linux logs only maintain output).

R1: fail
R2: fail
R3: pass
R4: fail
R6: pass
R7: fail
R8: fail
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

## Carl

Not run. `gemini-run.sh` resolved backend=copilot model=gemini-3.8-flash and the backend rejected that model ("Model \"gemini-3.8-flash\" is not available"), exit 1 on the first dispatch and on the single retry. The UI/design lens is therefore missing from this cycle; R35 (web UI not verified end to end) is the only frontend-adjacent finding and it came from Blake.

Verdict: 37 findings
Tests: 13442 passed, 0 failed, 17 skipped (suite run this cycle, exit 0; 1 xfailed; counts read from docs/dev/tmp/gate-d6d6669.log:188 because the gate parser emitted no counts line)
