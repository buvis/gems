---
head_sha: 8fb213fd290c150a4720ae11b770ec081043301c
reviewers: alice, blake, eve, carl
---

## Alice

**00255-bim-tx-recovery-refs-and-citations-v1-c1** (range `eb9d4ac2..536b84c8`)
- MEDIUM: `file_for_path` was 52 lines, over the 50-line limit (`sources.py`). Fixed in `8fb213fd`: the shared `_capped_digest` helper serves `_scan_root` and `file_for_path`.
- MEDIUM: the size check was written twice. Fixed by the same helper.
- LOW: add a comment on the `_unquote` limit. Done in `8fb213fd`.
- Refuted: "existing tests were edited against the PRD stop instruction". The user asked for those edits after the stop was reported.

## Blake

**00255-bim-tx-recovery-refs-and-citations-v1-c1**
- HIGH (process): same point as above. Refuted with the same evidence. The stop was reported and the user then asked to update the six conflicting tests. Eve found five more sites of the same kind in three files (`test_run_safety.py`, `test_staging_safety.py`, `test_ingest_moves.py`); the user's request named six tests and did not list these five, so the report asks the user to confirm them.
- MEDIUM: no reftable or `git reflog show` note in `bim.rst`. Open, recorded as follow-up.
- MEDIUM: the new stop gave no `git branch <name> <sha>` path. Fixed in `8fb213fd`.
- LOW: damaged-ref repair step 3 can set the tip too low; `landed_commit` raises on a reused Tx-Id; `_unquote` does not handle a quoted list. Recorded, no change.

## Eve

**00255-bim-tx-recovery-refs-and-citations-v1-c1**
- Fixed in `8fb213fd`: the docs now say how to keep a reflog-only transaction and what the manifest delete drops; the Block B sentence about checking out `<sha>` is true again; the `landed_commit` docstring matches the new raises; `_unquote` keeps a value that has its own quote inside; a test pins that a failing all-ref search stops recovery.
- Open (LOW): a single-quoted whole list (`'mirror:a, mirror:b'`) still does not split into citations.
- Known, outside this PRD: a double-quoted first entry in a comma list makes the note unparseable (`quote_unsafe_strings`, shared library code); `commit_journal` keeps a redundant `journal_pending = False`; `_land_without_record` exists a third time in tests.
- Rubric verdicts D1-D5: pass.

## Carl

**00255-bim-tx-recovery-refs-and-citations-v1-c1**
- MEDIUM: `file_for_path` 52 lines. Fixed in `8fb213fd`. All other rubric rules pass.

Lane not reported: Bob (codex). The codex sandbox cannot start inside the Seatbelt profile (`sandbox_apply: Operation not permitted`), failed twice, and no subagent was substituted.

Verdict: converged
Tests: 12829 passed, 0 failed, 17 skipped (full repo suite at 8fb213fd, exit 0; 1 xfail; counted from the progress dots)
codex_rung_guard: not fired
