---
prd: docs/dev/project-management/prds/wip/00154-bim-tiromex-maintenance-v1.md
review: 2
date: 2026-12-20
head_sha: f4e0be1cb9fdf99e2ca9df30486956a17dc0978e
codex_thread_id: 01a29515-b9a9-7cc0-b006-92e0de8aad13
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: ebe7b93f
---

# Review: 00154-bim-tiromex-maintenance-v1

Diff range: `91b5ca59884b3bd94ad55c1ba7a3b426fcaef043..f4e0be1cb9fdf99e2ca9df30486956a17dc0978e`

codex_rung_guard: not fired

## Review Summary

Reviewed: 9 tasks (incremental review of the cycle-1 rework, tasks 6-9)
PRDs checked: 00154-bim-tiromex-maintenance-v1

### Agent Status

- Alice: ✅ Available (Claude subagent, consensus lens, engine `legacy`, incremental)
- Blake: ✅ Available (Claude subagent, blind lens, PRD-only)
- Bob: ✅ Available (codex, doubt lens + de-slop, inlined prompt, resumed cycle-1 thread)
- Carl: ⚠️ Unavailable: not dispatched. gemini-run backend=copilot model=gemini-3.8-flash was rejected in cycle 1 and in the earlier run (runtime failure, not latched).
- Eve: ⏸️ Disabled: resolved doubt reviewer is `codex` and no task was codex-implemented.

Pack: ok. Consolidation: `consolidate_findings.py` (3 reviewers), settled ledger passed with `--ledger-dismiss BLAKE`. Dispatch row for Bob closed ok.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟠 | `_git` and `_committed_texts` fail open and swallow errors. A non-zero git exit or an `OSError` returns `None`, and `(names or b"")` then reads it as "no committed files". A failed `ls-tree`, `ls-files` or `git show` silently removes the HEAD and index protection that R3 added. A filename that is not valid UTF-8 makes `names.decode()` raise `UnicodeDecodeError` out of `prune`. Fix: on a git failure other than an unborn HEAD, return a sentinel so the candidate is protected. Decode with `errors="surrogateescape"`. | src/tools/bim/commands/tx/shared/prune.py:141 | 7 | ALICE, BOB |
| R2 | [2/3] | 🟠 | The R5 dirty-evidence fix covers only `supports`. `TxGraph.inbound` (and `plan_lifecycle`, rules.py:30) still counts relation links from uncommitted notes. A dirty note that adds a link to a clean fleeting concept with its own source promotes it to literature durably. Exclude `self.dirty` sources in `inbound`, or document why lifecycle is exempt, and add a test with a dirty linker. | src/tools/bim/commands/tx/shared/graph.py:45 | 8 | ALICE, BOB |
| R3 | [1/3] | 🟠 | Prior R1 remains open. A writer can replace the target between `_read(target)` and `unlink()`, losing the new bytes permanently. Move the target atomically to a transaction-specific recovery path, verify the moved bytes, and preserve concurrent replacements during rollback. Test an edit at the deletion boundary. | src/tools/bim/commands/tx/shared/staging.py:281 | 8 | BOB |
| R4 | [1/3] | 🟠 | Prior R2 remains partly open. The final `_outside_references` call scans working copies before rebuilding the graph and reading every Git blob. An unstaged backlink added during those operations escapes detection. Perform the final working-copy check after the expensive Git reads and test a link added during the final blob scan. | src/tools/bim/commands/tx/shared/prune.py:200 | 7 | BOB |
| R5 | [1/3] | 🟠 | The second outside scan reopens the internal reference race. A relation added during that scan appears in the graph built inside `_outside_references`, but `_plan` receives the earlier graph. Revalidate internal eligibility and referrers against the refreshed graph before applying the deletion. | src/tools/bim/commands/tx/shared/prune.py:316 | 7 | BOB |
| R6 | [1/3] | 🟠 | `_outside_references` excludes historical blobs according to the working copy's note kind. A committed plain note containing a backlink can become an uncommitted concept at the same path and escape both scans. Classify each historical version independently or conservatively retain references from changed note kinds. | src/tools/bim/commands/tx/shared/prune.py:201 | 7 | BOB |
| R7 | [1/3] | 🟠 | Candidate reporting still uses the working-copy-only reference index. A candidate protected exclusively by HEAD or the index appears in the maintenance report and dry run, although execution refuses it. Include committed and staged references in the detection index and test both reporting modes. | src/tools/bim/commands/tx/shared/sweep.py:169 | 7 | BOB |
| R8 | [1/3] | 🟠 | Prior R4 remains open for unfinished aliases. The alias expression `[^\]]*` consumes the nested opening brackets in `[[other|unfinished` followed by a valid wikilink. A run journal then loses the valid reference. Exclude opening brackets and line breaks from aliases and add a run-journal regression. | src/tools/bim/commands/tx/shared/prune.py:47 | 7 | BOB |
| R9 | [1/3] | 🟠 | An uncommitted removal of a disagreement can still grant permanent assent. The dirty-path filter applies only to `supporters()`, while `open_disagreements()` reads the edited graph. Preserve disagreement blockers from committed and staged versions of dirty concepts and test removal of the sole objection. | src/tools/bim/commands/tx/shared/graph.py:77 | 8 | BOB |
| R10 | [1/3] | 🟠 | Prior R6 remains open when an unowned plist matches the requested render and its label is loaded. `previous` becomes `None`, bypassing `_owned`, and the installer unloads the service. Require verified ownership before unloading any loaded label. Test an identical unowned plist with a loaded service. | src/tools/bim/commands/tx/shared/schedule/installer.py:186 | 6 | BOB |
| R11 | [1/3] | 🟠 | Fixing prior R7 introduced an availability regression. Successful `bootout` now precedes directory creation, manifest publication and plist writing. A subsequent filesystem failure leaves the previously working schedule unloaded. Prepare writes before unloading and restore the old job on publication failure. Assert the loaded state in the replacement failure test. | src/tools/bim/commands/tx/shared/schedule/installer.py:193 | 6 | BOB |
| R12 | [1/3] | 🟠 | The new cron concurrency refusal can leave ownership metadata for a replacement that never happened. When `previous` exists, `_install_cron` retains the pending manifest after detecting a concurrent edit. Restore the exact previous manifest on refusal and test replacement of an existing owned job during an unrelated edit. | src/tools/bim/commands/tx/shared/schedule/installer.py:325 | 6 | BOB |
| R13 | [1/3] | 🟠 | Prior R9 remains open for edits beyond surrounding whitespace. Adding a suffix to both managed marker lines makes `markers` empty while the job remains active. Reject malformed lines using the reserved marker prefix before treating the block as absent. Test two altered markers together. | src/tools/bim/commands/tx/shared/schedule/installer.py:280 | 6 | BOB |
| R14 | [1/3] | 🟡 | `_install_cron` can drop a live ownership manifest. When the managed block already equals the freshly rendered one (an idempotent re-install), `previous` is `None`. The manifest is rewritten, and if the crontab then changes, the `previous is None` branch calls `_manifest_path().unlink()`. The block stays in the crontab but is now unowned, so uninstall and later installs refuse it. Fix: unlink only when no block existed before (`block is None`), or restore the earlier manifest bytes. Add a test with an identical block plus a concurrent crontab edit. | src/tools/bim/commands/tx/shared/schedule/installer.py:328 | 6 | ALICE |
| R15 | [1/3] | 🟡 | The R9 marker fix is not pinned by the tests. Reverting `line.strip()` in `_split_block` leaves every new test green. Each tamper case alters one marker, and a single altered marker was already refused before the change. Add a case with both markers padded, asserting refusal and a single `tx ingest` job. | tests/tools/bim/tx/test_schedule_robustness.py:256 | 6 | ALICE |
| R16 | [1/3] | 🟡 | The `_BARE_ID` change in `prune.py` is not needed for the R4 fix and weakens fail-closed protection. The new `(?<!\[\[)` and `(?!\]\])` guards stop a bare 14-digit id from protecting a note when it sits right after `[[` or right before `]]`. `[[<id>\n]]`, `[[x\n<id>]]`, `[[<id> [[x]]` and `[[<id>-slug]]` in a non-run note all protected the candidate before. They no longer do. Restore the old `_BARE_ID` and drop those two cases, or record the narrowing as a deliberate decision. | src/tools/bim/commands/tx/shared/prune.py:48 | 7 | ALICE |
| R17 | [1/3] | 🟡 | The three `test_finds_the_valid_link_after_an_unfinished_opening_bracket` cases pass on the old code. They call `external_inbound` on a non-run note, where the bare-id fallback already found the link, so they do not pin the `_LINK` fix. Assert on `_reference_keys` directly, or use a tx-run note in these cases. | tests/tools/bim/tx/test_prune_backlinks.py:234 | 7 | ALICE |
| R18 | [1/3] | 🟡 | `_committed_texts` spawns one `git show` per `*.md` file, once for HEAD and once for the index, for every candidate, twice per `prune`. Read all blobs with one `git cat-file --batch`, or use `git grep -l -F` on the target keys. | src/tools/bim/commands/tx/shared/prune.py:147 | 7 | ALICE |
| R19 | [1/3] | 🟡 | Simplification: `prune()` runs `_outside_references` twice with only a graph rebuild between (`_recheck` at lines 277 to 278, again at lines 316 to 318). Make `_recheck` eligibility-only, or rebuild the graph first and scan once as the last check before `_plan`. | src/tools/bim/commands/tx/shared/prune.py:311 | 7 | ALICE |
| R20 | [1/3] | 🟡 | The R1 fix narrows the delete race but does not close it. `_write_or_delete_targets` compares the bytes and then calls `unlink()`, so an edit between the read and the unlink is still lost silently. Rename the target to a temp name inside the folder, compare the moved bytes against `originals`, then unlink. If they differ, rename back and raise `ConcurrentChangeError`. | src/tools/bim/commands/tx/shared/staging.py:281 | 8 | ALICE |
| R21 | [1/3] | 🟡 | `_prune` runs after MOC sync and is followed by a third `plan_assent` convergence round (`sweep.py:234`). The PRD's stated order ends at prune detection. The extra round is defensible, but it is undocumented in the PRD, and it can write transitions after prune. | src/tools/bim/commands/tx/shared/sweep.py:234 | general | BLAKE |
| R22 | [1/3] | 🟡 | Prior R15 remains unresolved. The command's first dry run creates persistent lock state, and the rework contains no lock change. Use a non-writing dry-run locking strategy and assert an unchanged empty state home through `CommandTxMaintain.execute`. | src/tools/bim/commands/tx/shared/lock.py:36 | 1 | BOB |
| R23 | [1/3] | 🟡 | Prior R17 remains unresolved. Both backlink refusal branches include private filenames in the skip text destined for the maintenance journal. Return a generic reason or reference count and test journal contents after another transition commits. | src/tools/bim/commands/tx/shared/prune.py:278 | 7 | BOB |
| R24 | [1/3] | 🟡 | `_committed_texts` launches a separate `git show` for every Markdown file in both snapshots, twice per eligible prune, and retains every decoded document in memory. Compare changed paths against the working-copy scan and batch the required blob reads with `git cat-file --batch`. | src/tools/bim/commands/tx/shared/prune.py:141 | 7 | BOB |
| R25 | [1/3] | 🟡 | Git's NUL-delimited path listings use strict UTF-8 decoding. One non-UTF-8 repository filename raises `UnicodeDecodeError` before the Markdown filter runs. Split the raw bytes first and use `os.fsdecode` for filesystem paths. Add a POSIX filename regression. | src/tools/bim/commands/tx/shared/prune.py:146 | 7 | BOB |
| R26 | [1/3] | 🟡 | The second eligibility and backlink check duplicates `_recheck`, including the private-path message formatting. Reuse `_recheck` for both passes after refreshing the graph. | src/tools/bim/commands/tx/shared/prune.py:315 | 7 | BOB |
| R27 | [1/3] | 🟡 | `_converge` mutates `graph.dirty`, so the same graph answers supporter queries differently depending on which caller last used it. Construct the planner's graph with its dirty set explicitly, using `dataclasses.replace` to retain the original graph. | src/tools/bim/commands/tx/shared/sweep.py:125 | 8 | BOB |
| R28 | [1/3] | 🟡 | The new `config_error` parameter duplicates the existing installation refusal mechanism and requires a file-wide `PLR0913` exemption. Pass one preflight error with the existing precedence and remove the new exemption. | src/tools/bim/commands/tx/schedule.py:54 | 9 | BOB |
| R29 | [1/3] | 🟡 | The late committed-link test passes the current `head(top)` into `_assert_protected` after pruning. Its HEAD comparison therefore cannot detect an intervening commit. Capture the SHA produced by the injected commit and compare against that value. | tests/tools/bim/tx/test_prune_backlinks.py:142 | 7 | BOB |
| R30 | [1/3] | 🟡 | The duplicate-job regression alters only the opening marker. The previous implementation already rejected the remaining unmatched closing marker. Alter both markers in the same fixture and assert refusal, unchanged ownership and exactly one job. | tests/tools/bim/tx/test_schedule_robustness.py:256 | 6 | BOB |
| R31 | [1/3] | 🟡 | The rework ledger explicitly leaves untracked supporters uncovered. Add and run `uv run pytest tests/tools/bim/tx/test_sweep_dirty_support.py -k untracked` with an untracked supporter providing the decisive source. Assert that neither lifecycle nor assent changes. | tests/tools/bim/tx/test_sweep_dirty_support.py:129 | 8 | BOB |
| R32 | [1/3] | ⚪ | The R10 guard reads only `ctx.obj["config_path"]` and `["config_dir"]`. A `BUVIS_CONFIG_DIR` environment variable at install time also selects a configuration the scheduled job cannot reproduce. | src/tools/bim/tx_cli.py:236 | 9 | ALICE |
| R33 | [1/3] | ⚪ | `_converge` stores per-round dirty state on the graph (`graph.dirty = ...`), and `supporters()` reads it. Adding a sixth `__init__` argument (`config_error` beside `backend_error`) forced a new `PLR0913` ignore in pyproject.toml:225. One pre-computed `refusal: str | None` would avoid it. | src/tools/bim/commands/tx/shared/sweep.py:123 | 8 | ALICE |
| R34 | [1/3] | ⚪ | The lifecycle and assent planners treat a supporter with uncommitted changes as non-evidence (`graph.py:62-69`, with `dirty` set in `sweep.py:125`). The PRD says to port exact predicates, and the dirty-supporter rule is an unlisted addition. It is conservative, and CHANGELOG.md:44 documents it. | src/tools/bim/commands/tx/shared/graph.py:62 | general | BLAKE |
| R35 | [1/3] | ⚪ | `bim tx schedule install` refuses when `--config` or `--config-dir` is selected (`tx_cli.py:237-241`). The PRD does not mention this, but it is protective and documented. | src/tools/bim/tx_cli.py:237 | general | BLAKE |
| R36 | [1/3] | ⚪ | When another tx run holds the lock, maintain returns `success=True` with "nothing done" and a warning (`maintain.py:92-94`). A scheduled run therefore exits 0 when it was skipped. This is documented in SKILL.md:229-230. | src/tools/bim/commands/tx/maintain.py:92 | general | BLAKE |
| R37 | [1/3] | ⚪ | In the TUI, the dry-run switch is passed to `status` and `validate` as well, where it has no effect. | src/tools/bim/tui/tx.py:60 | general | BLAKE |
| R38 | [1/3] | ⚪ | The cron reread satisfies prior R8's requested check, but an independent writer can still edit the crontab between the final read and replacement. Eliminating that interval requires coordination beyond the existing BIM writer lock and crontab interface. | src/tools/bim/commands/tx/shared/schedule/installer.py:294 | 6 | BOB |

### Auto-dismissed (ledger)

- [BLAKE] 🟡 `manifest.toml` lists no `tx_ingest` row. | File: src/tools/bim/manifest.toml:27 - verified real but single-voice medium, already deferred to batch end in cycle 1
- [BLAKE] ⚪ Each prune recheck rescans the work-tree and runs `git show` for every committed `.md` blob. | File: src/tools/bim/commands/tx/shared/prune.py:197 - single-voice; covered by R18/R24

## Alice

- R1, R2, R14 to R20, R32, R33 above. Rework R2-R9 verified fixed in code with residual gaps. Verification: 62 new tests pass on the current tree; 36 of the new tests fail against the previous-cycle source.

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: fail
R11: pass
R12: pass
R13: pass

## Blake

- R21, R34 to R37 above plus the two auto-dismissed lines. Blind rubric: B1 to B19 all pass. No Critical or High.

## Bob

- R1 to R13 (🟠), R22 to R31 (🟡), R38 (⚪, KNOWN). VERIFY: untracked supporter check (queued in `00154-bim-tiromex-maintenance-v1-checks-2.json`).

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
R12: pass
R13: pass
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 38 findings
Tests: 13534 passed, 0 failed, 17 skipped (suite run this cycle)
