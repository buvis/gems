---
prd: docs/dev/project-management/prds/wip/00288-waypoint-serve-decisions-v1.md
review: 2
date: 2026-12-28
head_sha: f5bb22c461d249a6626cbde8420d064c78de1d4c
codex_thread_id: 01a2be01-4759-7480-a535-558c5f9f119e
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
dispatch_rows:
  bob: d75800c2
  carl: 8ef92858
---

# Review: 00288-waypoint-serve-decisions-v1

Diff range: `a11201e0e005a9e4da9aecd2d4758a4a264969d7..f5bb22c461d249a6626cbde8420d064c78de1d4c`

codex_rung_guard: not fired

## Review Summary

Reviewed: 8 completed tasks, incremental review (cycle 2) of the rework of cycle 1.

- Alice: native Claude subagent, sonnet, high effort. Consensus lens.
- Blake: native Claude subagent, sonnet, high effort. Blind lens, saw the PRD only and reviewed the whole feature.
- Bob: codex CLI, doubt and de-slop lens, in his session of cycle 1. His prompt held the context, the diff and the present source files as text, because his sandbox cannot read files. The diff he got left out the review and automation files.
- Carl: unavailable. The copilot runner exited with code 1: `Model "gemini-3.8-flash" is not available.` There was no second run with the same configuration. This PRD has no pages.
- Eve: not on the roster (doubt reviewer is codex, and no task was implemented by codex).

The two reworked findings of cycle 1 (R3, the folder left inside another checkout, and R5, the login after a slow body) were not raised again by any reviewer. The coordinator ran their new tests on the code before the rework, where they fail, and on the present code, where they pass.

The script `consolidate_findings.py` made the table. R4 was added from the mechanical replay.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Found By |
|-----|-----------|----------|-------|------|----------|
| R1 | [1/3] | ⚪ | Git gets the environment without GIT_DIR and GIT_WORK_TREE but keeps GIT_COMMON_DIR, so a process started with it names another repository (reproduced: a request from folder `odd` was listed under `other (trunk)`) | src/tools/waypoint/adapters/gitrepo.py:82 | BLAKE |
| R2 | [1/3] | ⚪ | PRD gap: the read output already has a `project` key (folder path), so the "one more key" replaces it with the object; action envelopes still carry `project` as a path string, so one key has two types in the contract that later PRDs consume | src/tools/waypoint/commands/inbox/inbox.py:74 | BLAKE |
| R3 | [1/3] | ⚪ | The PRD lists `notify(topics)` as an export of `_sse.py`, but it is the method `ChangeEvents.notify`, reached only through `app.state.changes`; PRDs 00294 and 00295 must use that form | src/tools/waypoint/adapters/web/_sse.py:51 | BLAKE |
| R4 | [1/3] | 🟡 | 6 touched test(s) pass against the pre-change code: test_first_answer_without_a_work_tree_ends_the_questions, test_git_that_is_too_slow_is_the_case_outside_git, test_git_that_is_too_slow_for_the_branch_keeps_the_repository | tests/tools/waypoint/adapters/test_gitrepo.py | mech-check |

### Auto-dismissed (ledger)

- [BLAKE] ⚪ A linked worktree of a `--separate-git-dir` checkout is named after the Git folder, not the main checkout's folder as the PRD says (reproduced: a worktree of `checkout` was listed as `meta (side)`; tests/tools/waypoint/adapters/test_gitrepo.py:499 pins this) | File: src/tools/waypoint/adapters/gitrepo.py:71. Reason: settled in the design (rule 3 of repository) and pinned by a test: for a separate Git folder, git worktree list itself names the Git folder as the main worktree, so there is no better source

## Alice

No findings.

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

Three findings in the table: R1, R2, R3. One more was dismissed by the ledger. He reproduced R1.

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

No findings. FIX, VERIFY and KNOWN are empty.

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

## Dispositions

- Discard, one voice of low severity: R1. It is real, but nothing on a path in use sets this variable. The coordinator probed the hooks pre-commit, post-commit, post-checkout and pre-push of a linked worktree: Git gives them `GIT_DIR`, which the code removes, and no `GIT_COMMON_DIR`.
- Discard, settled in the design: R2 (the object takes the place of the path) and R3 (`notify` is a method of `ChangeEvents`).
- Discard, not a defect: R4. The rework changed the answer of the stand-in Git in these tests, and the rules that they pin (a refused answer, the time limit) are the same before and after it.

No finding is high or critical. No fix task follows.

Verdict: 4 findings
Tests: 14359 passed, 0 failed, 22 skipped (reused from last-verification.json at 3b3929e)
