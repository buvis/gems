# Backlog review - gems - 2026-12-10

Verdict: GO (0 Blocking open, no reshape open; all 33 backlog PRDs READY. B4 and B5 closed first; B1, B2 and B9 closed by the PR 334 merge; B3 downgraded to Non-blocking; B6 and B7 fixed; B8 closed without an edit by user decision. The 00197 split made PRD 00259; 00252 was re-gated instead of merged; 00255-00257 were reviewed and the two 00256 Blocking findings fixed. See "Decisions applied" and "Reshape decisions 2026-12-10". The Questions stay open; none blocks a drain.)

Mode: report-only. No PRD was edited, moved or renamed. Reviewed on `master` @ 9ed1ecaf (clean, in sync with origin). 46 backlog PRDs, 6069 lines, all read end to end. `prds/wip/` is empty on master.

Minimal action list to reach GO: none left. The original list (merge PR 334, fix B3-B9) is closed; see "Decisions applied".

## Map

Updated 2026-12-10 after the reshape decisions, on `master` @ e841edcd plus the uncommitted edits of this pass: 33 backlog PRDs, 4831 lines; `prds/wip/` is empty. The 16 HOLD rows of the first pass (00165, 00222-00235, 00247, 00248) left the backlog with the PR 334 merge; the old FIX verdicts closed in "Decisions applied".

| # | PRD | template | lines | subsystems | depends on | verdict |
|---|-----|----------|-------|------------|------------|---------|
| 00160 | dotfiles-root-runs-extra-commands | minimal | 104 | dot git service | - | READY |
| 00163 | missing-input-stops-whole-batch | minimal | 103 | bim doc | - | READY |
| 00164 | terminal-escape-bytes-reach-terminal | minimal | 101 | pybase console | - | READY |
| 00167 | debug-flag-shows-no-tool-records | minimal | 115 | pybase config, console | soft: 00168 | READY |
| 00168 | log-record-path-hard-wrapped | minimal | 91 | pybase console handler | - | READY |
| 00197 | engram-port-click-cli | standard | 176 | engram | done/00196 (gate) | READY |
| 00198 | engram-port-cutover | standard | 204 | engram, release | done/00197 (gate) | READY |
| 00199 | engram-port-benchmark | standard | 166 | engram | done/00198, done/00122, cutover marker (gate) | READY |
| 00208 | changelog-omits-nohup-sighup-change | minimal | 77 | CHANGELOG | - | READY |
| 00209 | bim-docs-stale-exit-rule | minimal | 93 | docs | - | READY |
| 00210 | archive-deletes-already-archived-note | minimal | 91 | bim archive | - | READY |
| 00211 | jira-sync-failure-dumps-traceback | minimal | 101 | bim sync | - | READY |
| 00212 | interactive-import-failure-exits-zero | minimal | 87 | bim import | - | READY |
| 00213 | doc-rules-validate-mangled-error | minimal | 79 | bim doc rules | soft: 00216 | READY |
| 00214 | dot-skips-damaged-gitsecret-silently | minimal | 112 | dot | - | READY |
| 00215 | unstage-reads-argument-as-pattern | minimal | 96 | dot | - | READY |
| 00216 | square-brackets-crash-failure-message | minimal | 87 | pybase console | - | READY |
| 00217 | sysup-herdr-clone-audit | standard | 189 | sysup | - | READY |
| 00218 | sysup-herdr-bridge | standard | 187 | sysup, herdr mod | - | READY |
| 00219 | sysup-herdr-snapshots | standard | 199 | sysup | done/00218 (gate) | READY |
| 00220 | sysup herdr (updates step) | standard | 211 | sysup | done/00219 (gate) | READY |
| 00221 | sysup herdr (integration) | standard | 229 | sysup | done/00217-00219 (gate) | READY |
| 00236 | test-order pollution (diagnosis only) | minimal | 80 | tests | - | READY |
| 00249 | bim-skill-source-links | minimal | 138 | bim SKILL.md, docs | - | READY |
| 00250 | bim-backmatter-flags | minimal | 213 | bim, zettel | 00249 | READY |
| 00251 | env-alias-nested-overlay | minimal | 84 | pybase config | - | READY |
| 00252 | bim-tx-ingest-git-errors | minimal | 73 | bim tx | gate: staging.py (re-gated 2026-12-10) | READY |
| 00253 | tests-isolate-host-git-config | minimal | 71 | tests | gate: GIT_CONFIG_KEY_0 | READY |
| 00254 | bim-tx-ingest-recovery-hardening | standard | 209 | bim tx | gate: staging.py | READY (inert on master; done on `feature/merge-klyreon-to-bim`) |
| 00255 | bim-tx-recovery-refs-and-citations | standard | 263 | bim tx, docs | done/00254 and done/00252 (gate) | READY |
| 00256 | bim-backmatter-operations | standard | 348 | zettel, bim, serve | done/00250 (gate) | READY |
| 00257 | bim-create-sections-and-resources | standard | 323 | zettel templates, bim create | done/00256 (gate) | READY |
| 00259 | engram-port-qa-checkpoint | standard | 131 | engram QA, PRD queue | done/00197 (gate) | READY |

## Findings

### Blocking

- B1 [00165-bim-naive-timezone-v1.md] H/E (frontmatter: no `eligibility:` line): the PRD is in `prds/done/` on `feature/bim-naive-timezone` but sits ungated in master's backlog. A master drain builds it a second time, creates `naive_timezone.py`, and so opens the gates of 00222-00235 and 00247 -> fails as: goal reversal. Fix: merge `feature/bim-naive-timezone` into master so the done state arrives; until then add `eligibility: test -f docs/dev/project-management/prds/done/00165-bim-naive-timezone-v1.md` or move it to hold on master (a move causes a rename conflict at merge).
- B2 [00222 to 00235, 00247, 00248] D/H ("Ship gate: branch feature/bim-naive-timezone does not ship until this PRD is done"; 00248 "already on the branch"): all are done (00248: wip) on `feature/bim-naive-timezone`. On master their symbols do not resolve (ground_prd: `to_naive_timezone`, `naive_timezone`, `localize_front_matter`, `DATE_RANGE`, `CacheFile`, and more) and their cited review and design files are missing (`reviews/00165-bim-naive-timezone-v1-review-1.md`, `designs/00165-bim-naive-timezone-v1-design.md`, `reviews/pr-334-review-2026-12-06.md`). The gates keep them inert only until B1 fires -> fails as: goal reversal (duplicate build after 00165 runs), stall (citations). Fix: same merge as B1; no edit to these files.
- B4 [00208-changelog-omits-nohup-sighup-change-v1.md] D (l.17 "under `## [Unreleased]`, `### Fixed`", l.40 "`[Unreleased]` ends with the new sentence"): the SIGHUP entry is now at `CHANGELOG.md:85` under `## [0.21.0] - 2026-11-25`. The Must-have contradicts the Risk line ("edit it where it then lives") -> fails as: rework thrash (blind reviewer reads the requirement, not the risk). Fix: replace `[Unreleased]` with `[0.21.0]` on l.17 and l.40.
- B5 [00251-env-alias-nested-overlay-v1.md] B (l.73 acceptance `rg -n "aliased settings field" CHANGELOG.md` vs l.39 mandated entry "a settings field with an alias"): the mandated CHANGELOG text does not contain the string the acceptance greps for -> fails as: rework thrash. Fix: change l.73 to `rg -n "settings field with an alias" CHANGELOG.md`.
- B6 [00198-engram-port-cutover-v1.md] B (Phase 0 task that commits the script change on `feature/engram-cutover-script`, pushed and not merged): the reviewers see only the PRD branch diff, so the task has no reviewable evidence, and the work phase must switch branches mid-batch -> fails as: rework thrash. Fix: keep the script change on the PRD branch, or split it into its own PRD that lands first.
- B7 [00236] A/B (Module "polluting tests" Location "the test files that bisection names"; acceptance uses `<polluter file>`): no concrete path and a placeholder in acceptance. plan-tasks cannot write a file slice for the task (step 4.7 needs it) -> fails as: stall. Fix: run the bisection first (spike), then name the files; or split into a diagnosis PRD whose only output is a report file with a fixed path.
- B8 [00254-bim-tx-ingest-recovery-hardening-v1.md] A (l.9 Source): cites `reviews/00153-bim-tiromex-ingest-v1-review-2.md` and `autopilot/deferred/202611291200-deferred.json`; both exist only on `feature/merge-klyreon-to-bim` -> fails as: stall on master (citation check). The gate (`staging.py`) keeps the PRD inert on master, so this resolves when that branch merges. Fix: none in the file; drain this PRD from `feature/merge-klyreon-to-bim`, or merge that branch first.
- B9 [00247-bim-date-range-errors-v1.md] D (l.37 "`src/tools/bim/commands/serve/_routes.py:33-34`"): ground_prd reports `missing`; lines 33-34 on master do not hold `_envelope_response` or the 422 status -> fails as: wrong-TDD lock-in (if built from master). Fix: moot after B1 merge (PRD is done on the branch); otherwise re-point the line range.

### Non-blocking

- [00160, 00163, 00164, 00167, 00168, 00208 to 00216] A (was B3, downgraded by the decision walk of 2026-12-10): the `Source:` line 7 or 8 cites `audit-results/agoge-2026-11-23.md`. That report was never committed and is gone; only `agoge-2026-10-26.md` exists. Each Source line already quotes its finding (number, severity, lane), and six done PRDs with the same citation drained fine. Each Source line now carries a note and the waiver token that `check_links.py` honours.
- [00252] E/order: the gate waits for `done/00153`, and 00254 says 00153 moves to done only after 00254. So 00254 runs first and rewrites `landed_commit`; the 00252 text "replace `if not out or not paths: return out[0] if out else None`" is then stale and has no premise check. Fix: drop the `landed_commit` item from 00252 or add "skip if already two plain checks". Applied 2026-12-10: skip-if-done premise and new gate.
- [00252, 00253] D: both are gated closed on master (`done/00153` absent; `GIT_CONFIG_KEY_0` not in `tests/tools/dot/conftest.py`; `src/tools/bim/commands/tx/` absent). Correct behavior: skipped on master, eligible on `feature/merge-klyreon-to-bim`.
- [00163] hygiene: number shared with `discovery/00163-engram-port-plan.md`. Other shared numbers outside backlog: 00156, 00157, 00161, 00175, 00176 (intake or discovery vs done), and 00236-00240 across branches (hold stubs on `feature/merge-klyreon-to-bim` vs master 00236 and done/00237). The capsule already says "select by full filename".
- [00165] A: two `(guess)` markers remain (l.32, l.66). Moot while HOLD.
- [agoge batch, 00251] A: extra `## Test Strategy` section (and `## Open questions` in 00251) not in the minimal template. Harmless.
- [00160] Gate rule: task 3 acceptance runs `uv run pytest -m dot` (whole marker in a task). [00251] task 5 runs `-m lib` and `-m "not bim"` as a task; it is the last task.
- [00197, 00198] A: `../wip/00196-engram-port-settings-v1.md` link is stale; 00196 is in `done/`.
- [00197] B: exit criterion needs the GitHub CI matrix; the eligibility line uses `gh run list` with a pipe. Not verifiable in the repo. 00196 passed with the same shape.
- [00197] B: Phase 2 moves hold PRDs 00185, 00187-00194 into backlog mid-batch (queue changes under the drain); a post-cutover eligibility line guards them.
- [00198, 00199] Unattended rule: Success Metrics name attended outcomes (production cutover, repo archive). The tasks themselves stop at the runbook.
- [00218] A: Dependency Graph lists one module in two layers.
- [00226] style: first-person line "I did not merge them".
- [00249] B: Phase 0 task 1 acceptance "passes once the Phase 1 tests exist" is not checkable when the task ends; the `rg` half is.
- [00250] risk: the new "undeclared `-a` key fails" rule can break existing callers or tests that pass extra answers; the PRD names no premise check for that.
- Sizing: over 200 lines: 00197 (216), 00198 (204), 00220 (211), 00221 (229), 00248 (257), 00250 (213), 00254 (209). All single-subsystem and code-complete; no split needed except 00197 (see Reshapes).

### Questions

- Which checkout drains this backlog? 22 of 46 PRDs belong to two unmerged branches.
- 00197: what value does MCP `serverInfo.version` take in gems ("Decide the Gems value and assert it on its own")? The implementor decides today.
- Where is the agoge report of 2026-11-23?
- 00198: is the separate `feature/engram-cutover-script` branch intended, and who merges it?

### 00255-00257 (reviewed 2026-12-10)

Lenses A-H on each PRD, read end to end; lens E against the whole backlog. Grounding checked with `ground_prd.py`, `check_links.py` and `rg` on master, on `feature/merge-klyreon-to-bim` (worktree `feature-merge-klyreon-to-bim`) and on `feature/bim-source-links` @ 0a33cc19 (in-flight 00250).

Blocking (both fixed in this pass):

- [00256] D (l.21 `markdown/helpers.py:100-108`, l.23 `markdown_zettel_formatter/helpers.py:111-128`): ground_prd `missing`. PR 334 moved the code; the parser `existing` block is now at `helpers.py:160-168` (in `_merge_reference_items`, l.144-170) and `format_reference` at formatter `helpers.py:165-182`. `feature/bim-source-links` does not change either file -> fails as: wrong-TDD lock-in. Fixed: both citations re-pointed.
- [00256] C/E (Module: tests, Phase 1 Exit Criteria, Phase 2 acceptance): 00256 replaces 00250's two-kind message and its SKILL sentence "... Run them as separate calls.", but the in-flight 00250 tests pin both: `COMBINE_ERROR` at `tests/tools/bim/test_edit_note_backmatter.py:14` (used by `test_edit_backmatter_with_set_fails` and `test_edit_backmatter_with_other_change_fails`) and `test_skill_teaches_backmatter_option` at `tests/tools/bim/test_cli.py:52-55`. "Every 00250 test still passes" then contradicts the new text -> fails as: rework thrash. Fixed: Module: tests now says to change exactly those assertions to the new text, guarded by an `rg` premise; the Phase 1 task, its Exit Criteria and the Phase 2 task say so, and their `rg ... exits 1` acceptance now covers the test files too.

Non-blocking:

- [00255] D: on master 55 ground rows are unresolved and `check_links.py` gives 6 rows (l.2 gate, l.10 deferred JSON and 00254 design, l.12 and l.14 00254 reviews). All of them exist only on `feature/merge-klyreon-to-bim`: against that worktree ground_prd gives 0 blocking rows, and the Block A/B anchors of `docs/source/tools/bim.rst` (l.1586-1636) are there. The gate keeps it inert on master. Same class as B8.
- [00255] A (l.12): the reason "waits for PRD 00252, which rewrites the `if not out or not paths` line" is stale: 00254 task 2 already made that change (33d06195). The gate order is still correct: 00252 still changes `commit_paths` and the tx git error paths in the files that 00255 edits.
- [00256] C: the 00250 branch shape differs from the 00256 text: helpers `_split_create_pairs` (`note_write_cli.py:169-185`) and `_parse_edit_changes` (l.396-412), the `links` variable (l.368), and `data.reference = {**data.reference, **backmatter}` in the create use case. The Phase 1 premise and the opus floor cover it; see Frontmatter tuning.
- [00257] D: the citations `create_zettel_use_case.py:124-138` and `create_note.py:240-251` resolve on master but move when 00250 and 00256 land (`_metadata` is at l.250 on the 00250 branch, l.282 on `feature/merge-klyreon-to-bim`). Each line also names its symbol, so the work phase can find it.
- [00257] C: `_parse_create_options` (l.187-199) should replace 00250's `_split_create_pairs`, not sit beside it. A blind reviewer can flag the duplicate.
- [00257] A: the Dependency Graph names a "recipe test" module (l.275) that Structural Decomposition does not define.
- Sizing: 00255 (263), 00256 (348) and 00257 (323) pass 200 lines. Each is one subsystem and one feature; the length is verbatim doc blocks and test lists. No split.
- Lens E (whole backlog): 00250 -> 00256 -> 00257 run in series through their gates. 00254 -> 00252 -> 00255 run in series on `feature/merge-klyreon-to-bim`. 00259 sorts after 00198, so it can run after the unattended 00198 build; both stay before the attended cutover and every promoted PRD carries the post-cutover gate, so the order does not change the result. 00209 and 00212 edit other sections of `bim.rst` and `note_write_cli.py`; no overlap with 00256. No collision found.

## Reshapes

- 00197: the QA-checkpoint work (promotion of held PRDs 00185-00194) is a second concern in a 216-line PRD. Optional split into its own small PRD after cutover. Applied 2026-12-10: the checkpoint is PRD 00259 (see "Reshape decisions 2026-12-10").
- 00236: split into diagnosis (report with fixed path) and fix (named files). See B7. Diagnosis half applied 2026-12-10; the fix PRD is a Gaps item.
- 00252 + 00254: same files (`git_commit.py`, `pipeline.py`), same branch, effective order reversed by the gate. Merging 00252 into 00254 removes the stale-text risk. Closed 2026-12-10 by the fallback: 00252 was re-gated, not merged (see "Reshape decisions 2026-12-10").

## Gaps

- No PRD or task merges `feature/bim-naive-timezone` (PR 334) or `feature/merge-klyreon-to-bim` into master; the backlog state depends on both. Update 2026-12-10: PR 334 merged as 8464768c; `feature/merge-klyreon-to-bim` is still open.
- 00236 fix PRD: not created. When 00236 is done, run /create-prd on `audit-results/00236-order-dependent-failures.md` to write it. It names the polluting files from the report, fixes each leak at its source, and also owns the change that makes `_run` in `tests/tools/dot/conftest.py` report git's stderr.
- No PRD covers the `ConfigWriter.write` bare `write_text` gap that AGENTS.md records as out of scope for 00041.
- 00253 leaves 00236 untouched; if the 00236 polluter is host git config, 00253 closes it. Check after 00253.

## End state after this batch

If the Blocking items are closed and the two branches merge: 14 agoge fixes land (dot, bim, console hardening); sysup gains the Herdr clone audit, bridge, snapshots and update steps (00217-00221); engram gets its Click CLI, then cutover and benchmark (attended steps stay with the user); bim gets source-link rules and `--backmatter` (00249, 00250); the config resolver matches pydantic-settings for aliased fields (00251); tests stop reading host git config (00253); tx ingest recovery is hardened (00252, 00254). This agrees with the capsule's active work (engram port phases, bim UTC/naive dates, sysup). No PRD reverses a recorded decision. Drained from master as is, the batch would rebuild 00165 and its 16 follow-ups a second time.

## Frontmatter tuning

| PRD | suggestion | why |
|-----|------------|-----|
| 00165 | add `eligibility: test -f docs/dev/project-management/prds/done/00165-bim-naive-timezone-v1.md` (or hold) | done on another branch; ungated on master |
| 00252 | gate on `test -f src/tools/bim/commands/tx/shared/staging.py` plus a note that it runs after 00254 | current gate inverts the numeric order (applied 2026-12-10) |
| 00256, 00257 | add `catchup: force` | they build on in-flight 00250 code whose shape differs from their text |
| 00236 | add `pause_on_ambiguity: true` or reshape | open-ended diagnosis |
| 00249 | keep `lane: solo`; lane code decides escalation (it edits `src/tools/bim/SKILL.md`) | no change needed |

## Decisions applied

Applied 2026-12-10 on `master`, after the report-only pass. Scope: Blocking findings that need no user decision and whose PRD is not HOLD. `feature/bim-naive-timezone` does not change 00208 or 00251 (`git diff --stat master...feature/bim-naive-timezone` is empty for both; control 00165 shows 199 deletions).

- B4 [00208]: applied. `[Unreleased]` became `[0.21.0]` on l.17 and l.40. Verified: the entry is at `CHANGELOG.md:85`, under `## [0.21.0] - 2026-11-25` (l.38), `### Fixed` (l.68). The Risk line (l.53) still says "If the entry moves out of `[Unreleased]`"; it is now history, not a contradiction, and was left as is.
- B5 [00251]: applied. The l.73 acceptance now runs `rg -n "settings field with an alias" CHANGELOG.md`, which matches the entry that l.39 mandates. Verified: `CHANGELOG.md` holds neither phrase today, so the check cannot pass before the work.
- B1, B2, B9: not applied. The PRDs are HOLD and `feature/bim-naive-timezone` moves them; the fix is the merge.
- B3, B6, B7, B8: not applied. Each needs a user decision.
- Non-blocking findings, Questions, Reshapes, Frontmatter tuning: not applied (out of scope for this pass).
- Cross-repo [00198], user decision from the engram backlog review of 2026-12-10 (its Blocking 7): attended runbook step 12 now archives `buvis/engram` only after Engram PRD 00028 is done, because that PRD pushes a tag and a branch there and runs its CI. `feature/bim-naive-timezone` does not change 00198 (path-limited `git diff --stat master...feature/bim-naive-timezone` is empty; the unlimited control lists 209 files). Checkers: `ground_prd.py` on 00198 gives 0 blocking; `check_links.py` rows for 00198 are the same 13 before and after.

Checkers after the edits: `check_links.py` has no row for 00208 or 00251 (457 rows in total, exit 1). `ground_prd.py` on the backlog reports 187 blocking rows; six are in 00251 (`BUVIS_FOO_CONNS__JIRA__SERVER`, `BUVIS_FOO_CONNS`, `conns` on l.34-36 and l.61-62), all example names that this report already classes as harmless; none is in 00208. B4 and B5 were text contradictions, not checker rows, so no checker row closed.

### Decision walk 2026-12-10

The user and the main session decided these; applied on `master` at 5ae85a4c (measured 2026-12-10, before the commit).

- Branch check: `feature/bim-naive-timezone` no longer exists. It merged into master as PR 334 (squash commit 8464768c, 2026-12-10 22:29) and is gone locally and on origin, so `git diff --stat master...feature/bim-naive-timezone` fails with "bad revision". The merge commit changed none of the files below; in `backlog/` it only removed 00165, 00222-00235, 00247 and 00248. No file was skipped.
- G1 [00165; B1, B2]: no edit, because the premise is gone. On master 00165 is in `prds/done/`, so a drain cannot pick it, and an `eligibility:` line would gate nothing. 00222-00235, 00247 and 00248 are in `prds/done/` too. Their gates (`test -f src/lib/buvis/pybase/zettel/naive_timezone.py`; 00248 greps that file) are open now, because the file exists. They stay inert, because `autopilot select` reads only `backlog/`. The merge closes B1 and B2.
- G2 [B3]: applied. B3 is now a Non-blocking finding. The `Source:` line of each of the 14 PRDs ends with "(link-ok: the report was not kept; it was never committed)". The six done PRDs that cite the same report (00149, 00156-00159, 00166) and the capsule were not changed.
- G3 [00198; B6]: applied. The PRD no longer names a separate branch. The unattended build commits the script change on the PRD branch and does not merge that branch into master. Runbook step 5 merges the PRD branch and runs the release, so the change stays attended. Changed: Success Metrics (l.23), First executable release (l.38), runbook step 5 (l.58), Repository Structure comments (l.87-90), Module responsibility (l.125), Phase 0 task 1 (l.163; its master check is now `git show origin/master:pyproject.toml | rg -n '^engram\s*='`), Phase 1 Exit Criteria (l.176). Step 12 from the engram decision walk (commit 225b7803, rebased to 5ae85a4c) is unchanged.
- G4 [00236; B7]: applied. 00236 is now a diagnosis-only PRD on the minimal template. Its only output is `audit-results/00236-order-dependent-failures.md`, with a `## Full-suite runs`, a `## engram` and a `## dot` section. Each target section holds the lines `Victim:`, `Polluter:`, `Bisection command:`, `Bisection output:` and `Leaked state:`, and the acceptance clauses check those lines. The "polluting tests" Module and every polluter-file placeholder are gone. git's stderr comes from `pytest --tb=long -l` (the `stderr` local of `subprocess.run`; checked with pytest 9.2.0), so the `_run` change moves to the fix PRD. The fix is out of scope; see Gaps.
- 00254 [B8]: no edit. Its gate `test -f src/tools/bim/commands/tx/shared/staging.py` fails on master (file absent, checked), so a master drain never picks it. On `feature/merge-klyreon-to-bim` the PRD is in `prds/hold/`.
- 00247 [B9]: no edit. It is in `prds/done/` on master after the PR 334 merge, so its stale line citation does not matter.
- Not applied, because not decided: the 00197 optional split and the 00252 + 00254 merge. Both stay open in Reshapes.
- Merge note: `feature/bim-source-links` holds its own copy of this report (commit 7c57c218, a twin of 777918b0). A merge of that branch gives an add/add conflict on this file; keep master's version.
- Checkers after the walk: `check_links.py` has 570 rows (585 before) and 12 scan errors (unclosed evidence fences in old autopilot reports, unchanged), exit 1. No row is left in the 14 PRDs, in 00236 or in this report. The 6 agoge rows left are in the done PRDs. 00198 keeps its 13 rows. `ground_prd.py` on the backlog reports 186 blocking rows before and after, none in 00198, 00236 or the 14 PRDs.

### Reshape decisions 2026-12-10

The main session decided these under the user's standing authorization for reversible PRD edits. Applied on `master` @ e841edcd.

- 00197 split -> new PRD 00259: applied. `00259-engram-port-qa-checkpoint-v1.md` (standard template, 131 lines, gated on 00197 being in `prds/done/`, `default_model: opus`) holds the Phase 3 QA release checkpoint with its own feature, tree, module, dependencies, phases, acceptance, tests and risks; review finding M9 moved with it. 00197 keeps its number and the Click CLI work (176 lines, was 216); its Phase 2 has no task and keeps the full gate. Number check: the highest used number was 00258 (a hold stub on `feature/merge-klyreon-to-bim`); a re-scan after writing found 00259 only once.
- 00252 + 00254 merge -> not merged; 00252 re-gated by the fallback. Why: 00254 alone has 209 lines, so a merge passes 200; 00254 is already done on `feature/merge-klyreon-to-bim` (1da07d95), so a merge would queue finished work again; and a `git mv` of master's 00254 would collide with that branch's backlog-to-done rename. Applied: the gate is now `test -f src/tools/bim/commands/tx/shared/staging.py` (open on that branch, closed on master); the Phase 0 task has `Acceptance:` and a skip-if-done premise for `landed_commit` (`rg -c "if not out or not paths" src/tools/bim/shared/git_commit.py` finds no line -> skip and report); the Module text says the same. Verified on that branch: 33d06195 (00254 task 2) already wrote the two plain checks (`git_commit.py:210-213`), `commit_paths` still reads `expected[path]` (l.250), so the `KeyError` fix stays; 00153 is in `prds/hold/`, so the old gate `done/00153` never opened and stalled 00252 and 00255. 00254 stays unchanged in master's backlog (inert, B8). Only lines 2, 45 and 63 of 00252 changed; `git merge-file` against the branch copy gives 0 conflicts.
- 00255-00257 review: done; see "00255-00257 (reviewed 2026-12-10)". Both Blocking findings were in 00256 and are fixed. No Question: the evidence settled every finding.
- Lens A on the touched PRDs (00197, 00252, 00256, 00259): template headings complete, repo-relative paths, no globs, every task line that has `Acceptance:` keeps it. 00252 l.66-67 never had the literal `Acceptance:` label (each names its test and its fail-first check); not changed, because the branch copy edits those lines.
- Checkers after the edits: `check_links.py --json` has 571 rows, exit 1. No row in 00197. 00259 has 12: its gate on `done/00197` and 11 forward paths that moved from 00197 (`meta/engram-cutover-verification.md` and the 10 backlog destinations of the promotions); all resolve when the work runs. 00256 and 00257 have only their gate rows; 00255 has 6 and 00254 has 2, all branch-only (see above). `ground_prd.py --json` on the backlog: 184 blocking rows (186 before; the 2 in 00256 closed): 00251 6, 00252 37, 00254 86, 00255 55; none in 00197, 00256, 00257 or 00259. Against the `feature/merge-klyreon-to-bim` worktree, 00252, 00254 and 00255 give 0 blocking rows.

## Skipped and unverified

- Steps 8-9 of the skill (apply, commit): not run by instruction.
- Lens D ran inline (ground_prd.py, check_links.py, targeted `rg`), not through subagents.
- plan-tasks budget estimate (step 4.5 formula) was not computed per task; only the tier and file-slice rules were consulted.
- Prior backlog reviews (2026-10-12 to 2026-11-24) and `reviews/engram-port-backlog-review-2026-11-29.md` were not read.
- Not verified: Herdr upstream facts (commit 034f8b85, `src/mods.rs`), uv 0.13.10 relink behavior, chrono-tz `IANA_TZDB_VERSION`, Rich 15.0.0 behavior, Git 2.56 exit codes, cargo test counts, `klyreon` paths cited by 00218/00219, and whether the `gh run list` eligibility lines work under autopilot.
- Verified this session: engram commit e413696 exists locally; `DEFERRED_SCRIPTS` exists; `herdr-mods` is order 78; `StepResult` has `unknown` and `warned`; spike dir `herdr-update-bridge` holds the four cited files; 00249 line citations in `src/tools/bim/SKILL.md` match; `_env_set_fields` and `_env_nested_paths` exist.
- Agoge premises were spot-checked by absence of fix symbols on master (`replace_control_chars`, `files_read`, `is already in the archive`, `reporter(escape(`: no hits). Each PRD was not replayed against the code.
- 186 `unresolved` ground_prd rows were classed by root cause (unmerged branches; 00251 example env names), not checked one by one.
- Reshape pass: the 00256 test-assertion fix is based on 00250 as it stands on `feature/bim-source-links` @ 0a33cc19; its `rg` premise covers a later change there. No test-merge of 00256 or 00197 was needed: neither branch changes them (`git diff --stat master...<branch>` is empty for both; control 00252 shows the klyreon edits).
