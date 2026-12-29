# Plan for the gems backlog lane, `bugfix/backlog-small-fixes`

Scope: the small backlog PRDs that the `autoclaude` batch 202612270031 ran on this branch, the defects that the batch left on it, and the closeout to `master`. Work on other PRDs leaves this lane.

State measured on 2026-12-27 at 16:45: the loop and its QA run are over, and the branch was never pushed. The batch report gives the last full suite: 12091 passed, 0 failed, 17 skipped (at d35db0a3).

Merge order of the gems lanes: PR 366 is merged, this lane is next, `feature/merge-klyreon-to-bim` is last. PR 382 (`bugfix/dot-quoting-followups`) is open and can merge before or after this lane.

1. Drain the gems backlog with autoclaude DONE 2026-12-27.
   Result: 19 PRDs done, 00251 and 00269 stalled. The QA run ended with 45 findings: 2 critical, 9 high, 20 medium, 14 low. Its leftover test processes are stopped.
   Do not run 00252 to 00255 here: they are done on `feature/merge-klyreon-to-bim`.
2. Undo the code of PRDs 00269 and 00271 DONE 2026-12-27.
   Why 00271: PR 378 fixed its main problem on `master`, `master` dropped the PRD (af8bebd7), and PRD 00285 on `master` changes the same import function. The code here is a second solution of the same problem.
   Do 00271: `git revert` these commits, newest first: d37a95e5 4e9e85d3 7525f4d6. Expect a conflict in `CHANGELOG.md` only. Delete `prds/done/00271-*`. If the undo loses a case that 00285 does not name, add that case to the details of step 6.
   Check 00271: `git log --oneline -3 -- src/tools/bim/commands/import_note/import_note.py` shows the revert, and no `CHANGELOG.md` line describes 00271.
   Why 00269: `bim archive` can lose a note. When the removal of the source and the check after it both fail with a disk error, the rollback deletes the archived copy too (critical, reproduced with injected EIO; PRD 00283, `_source_claim.py:78`, introduced by 6f450a67). Two rework designs ended with open blockers.
   Do: `git revert` these commits, newest first: 356a5795 c213289f efe2c998 6f450a67 a4442b18 8620ec0d 2336fb68 562c1089 be6f14b7 068b7592 5eba2aca. Remove the 00269 line from `CHANGELOG.md` when the revert leaves it.
   Do: copy the findings of 00283 and 00284 and the open blockers (`deferred/202612270031-deferred.json`) into PRD 00269 as constraints for a new design. Then delete the stubs 00283 and 00284. 00269 stays in `prds/hold/`.
   A simulated undo of 00269 applied cleanly to the code. Only metrics files and `meta/assumptions.md` conflicted: keep their current lines.
   Check: `src/tools/bim/commands/archive_note/_source_claim.py` is gone, the note guard of 8fe66bc8 is still in `archive_note.py`, and `uv run pytest -m bim` passes.
   Decided: undo, not a third fix. Why: the design is not solved, and the old behavior fails only when a note changes during its archive or the disk has no hard links. Undo: revert the reverts.
   Result 2026-12-27: both PRDs are undone (1e8408ce to 9e880eb5). `pytest -m bim`: 3098 passed, 0 failed.
   Correction: the old code has a third failure. When the source unlink takes effect and then raises, `_rollback_copy` deletes the only copy. The undo does not cause it: `master` has it since PR 374. Step 4 handles it.
3. Run the missing Fable reviews of seven PRDs DONE 2026-12-28.
   Why: the Fable limit was used up in the night, so the doubt lens of Eve did not run on 00163, 00164, 00167, 00168, 00212, 00213 and 00216 (`reviews/<PRD>-review-1.md`). The user's rules require each lens.
   Do: dispatch `autopilot:eve` once per PRD on its commits. Fix what survives verification, with a test.
   Check: each of the seven review files has a result from Eve.
   Result 2026-12-28: Eve ran on claude-fable-5-2 for all seven PRDs. Each review file has an `## Eve` section with a disposition per finding.
   Result: 1 high and 1 medium finding, both fixed with a test. High (00167): six tests ran the real updater against the dev venv (cf339a51). Medium (00163): `fren slug` crashed in the middle of a batch on Python 3.11 to 3.13 (5cda3a61, 4c1a8f95).
   Result: the low findings to fix are in 5cda3a61, 52d59f76, cf339a51 and 23f1235b.
   For step 4: QA finding 18 also covers `ConsoleAdapter.validate_path` (`console.py:371`, used by `muc` and `vuc`) and `readerctl/cli.py:104`. The report does not name them.
   For step 4: the delete prompt that names the file is `note_write_cli.py:552`, not 547. QA finding 12 is the traceback after the answer `n`, at line 556.
   For step 8: ten setups in `tests/tools/dot/test_pull_divergence_two_hosts.py` fail when 1Password does not sign their commits. Run the suite with `GIT_CONFIG_GLOBAL` set to a scratch file that has `[commit] gpgsign = false`.
4. Decide the QA findings and the deferred items of the batch DONE 2026-12-28.
   Do: read `audit-results/agoge-2026-12-27.md` (git ignores it, only this worktree has it) and `deferred/202612270031-deferred.json`. Fix, write a PRD or drop each item.
   Before each fix or PRD, search `origin/master` and the open gems branches for the same work.
   Findings 1 and 2 (critical, note loss) are also in the released 0.21.0, so this batch did not cause them. Write one PRD for each, with high priority, outside this lane.
   Finding 1: a filtered `bim query`, `archive -q` or `delete -q` on one folder can act on notes of another folder (`load_cached` in `src/rust/src/scanner.rs`).
   Finding 2: a save drops the text above the first heading, and replaces a first heading that is not an H1. The branch of PRD 00263 (`fast-track/00263-*`) changes the same parser: build finding 2 after that branch is merged.
   Finding 3: the batch import is quadratic. `master` has it for `--force`, and this branch makes `--tags` about three times slower. Measure again after step 2, because the undo of 00271 changes this function. Fix here what this branch still adds.
   Finding of step 2 (critical, note loss, on `master` since PR 374, not in 0.21.0): `bim archive` deletes the only copy when the source unlink takes effect and then raises `EIO`. Reproduced with an injected error, for archive and undo. Write one PRD with high priority, outside this lane, for the next release: `_rollback_copy` in `archive_note.py` rolls back only when `lstat` confirms the source, else it keeps the archived copy and names both paths. PRD 00269 holds the same rule as constraint 2, but it is on hold.
   Use PRD numbers from 00294: the uncommitted intake in the worktree `intake-00286` holds 00286 to 00293.
   Decided: do not run the restore commands of the QA report. Why: they move `master` and the dot branches back, and other sessions made those commits. Undo: the commands stay in the report.
   Deferred 00167: `dot setup` prints a remote URL with its token on stderr under `--debug`. This branch made the debug records visible, so fix it before the merge: mask the user part of the URL in `ShellAdapter._log_command`, with a test.
   Deferred 00164: `console.confirm` still passes escape bytes of a file name to the terminal, also in the delete prompt (`note_write_cli.py:547`).
   Check: each item has a disposition in `reviews/agoge-2026-12-27-triage.md`.
   Result 2026-12-28: the triage has a disposition for all 45 findings, the 8 deferred rows and 5 other items. 11 findings are fixed here (bd07b46b, 61b34315, 948826f3, 30b153ad, 8c75a30c), 24 are in PRDs, 10 are dropped.
   Result: PRDs 00297 to 00305 are on `master` (ee0ad21a). Before the next release: 00297, 00298, 00299 and 00305. They leave this lane.
   For step 6: the merge brings 00297 to 00305 into `prds/backlog/`. The first free number is 00306.
   For step 6: also add to PRD 00285 the linear identity lookup for a batch import (QA finding 3) and the permission error that stops a multi-note `bim format` (QA finding 16).
   For step 8: also run the suite on Python 3.11 to 3.13, or read that part of CI in step 9. The commits of this step ran on 3.15 only after the last change.
5. Return the held PRDs: revert b1064e5d DONE 2026-12-28.
   Why: that commit moved 13 PRDs to `prds/hold/` for this lane only. A merge without the revert hides them on `master`.
   Do: also delete PRD 00251. Its premise is false: pydantic-settings does not put the prefix before an alias, and no shipped settings class has an alias (see its Blocked section).
   Check: `prds/backlog/` holds 00160, 00197 to 00199, 00214, 00215, 00217 to 00221, 00259 and 00263. The merge of step 6 then moves 00160 to `prds/done/` (PR 366).
   Do not build 00263 here: it is done on its own `fast-track/00263-*` branch.
6. Merge `origin/master` into this branch DONE 2026-12-28.
   Do: run `git fetch origin` first. Expect conflicts in the metrics and ledger `.jsonl` files (keep both sides) and in `meta/project-capsule.md`.
   When PR 382 is merged by then, expect one more in `tests/lib/pybase/adapters/test_shell_adapter.py`: keep the tests of both sides.
   Lost with the undo of 00271, and not named in 00285: without `--force`, a note whose destination is an unreadable input of the same run gets the warning `<path> already exists`, not `was skipped as unreadable`. No file is lost. After the merge, add this case to PRD 00285 (tests: 7525f4d6).
   Check: each PRD is in one folder only, and 00271 is in none. The PRDs that this branch finished are not in `prds/backlog/`.
   Check: no PRD number is used twice. 00280 is also `dot-git-service-apply-test-hygiene`, and 00281 is also `bim-tx-safety-followup` on the klyreon branch. Renumber the file that is not done yet.
   Result 2026-12-28: merged origin/master ee0ad21a. PR 382 was still open, so no shell adapter conflict. Conflicts in `CHANGELOG.md`, 5 metrics/ledger `.jsonl` files, `meta/assumptions.md` and `meta/project-capsule.md`: both sides kept (each `.jsonl` line parses).
   Result: PRD 00285 now names the no-force unreadable-input warning (confirmed: the 7525f4d6 no-force tests fail on the merged tree), the linear identity lookup (QA 3) and the `bim format` write error (QA 16).
   Result: no PRD is in two folders, 00271 is in none, and no PRD that this branch finished is in `prds/backlog/`. 00210 v1 (hold) and v2 (done) share a number on purpose: v2 cites the held v1 as evidence.
   Renumber, not done here: the not-done duplicates exist only on other branches. Free numbers are 00306 and 00307 on all branches.
     00280-dot-git-service-apply-test-hygiene: on local `master` only (5ef7f2a7, not pushed; `master` is 15 ahead of origin) and on `fast-track/00263-*`. Rename it to 00306 on `master` before `master` is pushed.
     00281-bim-tx-safety-followup: renamed to 00307 on `feature/merge-klyreon-to-bim` (b468d50b, pushed), with its plan step and capsule line.
     00280-dot-git-service-apply-test-hygiene: renamed to 00306 on local `master` (6fad3430, not pushed), after its open merge of 0a856227 was committed (809e793a: loop-metrics kept both sides, `plans/next-master.md` kept the detailed `master` side).
7. Run the missing Fable review of PRD 00211 DONE 2026-12-28.
   Why: Eve ran on opus there, not on Fable (`reviews/00211-jira-sync-failure-dumps-traceback-v1-review-1.md`). This is the same gap as in step 3.
   Do: dispatch `autopilot:eve` on `c886a999^..067fff65`. Fix what survives verification, with a test.
   Check: the review file has a result from Eve on Fable.
   Result 2026-12-28: Eve ran on claude-fable-5-2 (checked in the transcript of the run). The `## Eve` section of the review file has the model and a disposition per finding.
   Result: 1 medium and 1 low finding, both fixed with tests in 9761264d: a long server text is cut after 500 characters, and a token from a lower-case env name is masked. The other findings are closed already or dropped.
8. Run the full test suite on the merge commit DONE 2026-12-29.
   Do: `uv run pytest`, then `uv run ruff check` and `uv run mypy src/tools/`.
   Check: 0 failed. Report the skipped count.
   Result 2026-12-28 at efbc4b2d: `pytest` on Python 3.15: 12865 passed, 0 failed, 16 skipped, 1 xfailed. Python 3.11, 3.12 and 3.13: the same counts.
   Skips: 14 snapshot tests and 2 wheel build tests. The earlier 17 is these 16 plus the xfail, which a junit report counts as a skip.
   Result: `mypy src/tools/` clean (478 files). `ruff check src tests` and `ruff format --check src/ tests/` (the CI lint) clean.
   Result: plain `ruff check` exits 1 with 352 errors, in `hatch_build.py` and `docs/dev/project-management/`. This branch changes none of those Python files.
   Baseline 2026-12-29: the same ruff (0.17.7) gives the same 352 diagnostics on origin/master 0e9c5ef8. See `reviews/ruff-baseline-2026-12-29.md`.
   Fixed 2026-12-29 (a6459a55), on the user's word. At that commit: plain `ruff check`, the CI format check and `mypy src/tools/` are clean.
   At a6459a55: `pytest` on 3.15: 12865 passed, 0 failed, 16 skipped, 1 xfailed; the spike tests: 135 passed. 3.11 to 3.13 were not run again.
   `ruff` now allows `assert` in the spike test files, as in `tests/`. All other errors are fixed in the code.
   Run used `GIT_CONFIG_GLOBAL` with `gpgsign = false`, a scratch `CARGO_HOME` and `BUVIS_SKIP_FRONTEND=1`.
   Verified 2026-12-29 at 3bad532d: `git diff --stat a6459a55 HEAD` showed only this plan. `uv run ruff check` passed. `uv run mypy src/tools/` found no issues in 478 files.
   No code changed, so the pytest result at a6459a55 applies. Step 9 must check Python 3.11 to 3.13 in CI.
>>> 9. Open the pull request and check CI
   Do: the repository is public and this branch was never pushed. Before the first push, search `origin/master..HEAD` for secrets and private data that `master` does not have.
   Order: steps 2 to 8 change or test the branch, so they come first.
   Search 2026-12-29 of `origin/master..HEAD` (0e9c5ef8..3a87e0b4), in the patch and message of each of the 225 commits, also the undone ones: clean.
   Search: gitleaks 8.30.1 found no leak. A pattern search for keys, emails, hosts, home paths, IP addresses, phone numbers and IBANs found only test values and data that `master` has too.
10. Merge the pull request and clean up the lane
   Do: copy the QA report and its `.json` to `audit-results/` of the main checkout first. Then delete this plan, the branch and the worktree.
