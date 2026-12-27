---
head_sha: 067fff650a317bc2e12eef821f74c3f5e3d38501
reviewers: fanout, blake, eve, bob
---

## Fanout

**00211-jira-sync-failure-dumps-traceback-v1-c1**
[FANOUT] 🟠 HTTP 404 on a linked issue raised JiraNotFoundError uncaught (fixed in 067fff65) | File: src/tools/bim/commands/sync_note/sync_note.py | Task: 1
[FANOUT] ⚪ Warnings-so-far not tested for the connection-failure path | File: tests/tools/bim/test_sync_note.py | Task: 1

## Blake

**00211-jira-sync-failure-dumps-traceback-v1-c1**
[BLAKE] 🟠 HTTP 404 on the update path escaped as JiraNotFoundError (fixed in 067fff65) | File: src/tools/bim/commands/sync_note/sync_note.py | Task: 1
[BLAKE] 🟡 Partial create reported without the issue key; next sync duplicates the issue (predates this change) | File: src/tools/bim/commands/sync_note/sync_note.py | Task: general
[BLAKE] ⚪ Failed batch drops messages and synced_count (matches spec) | File: src/tools/bim/commands/sync_note/sync_note.py | Task: general
[BLAKE] ⚪ Server from BUVIS_JIRA_SERVER reported as unknown server (matches spec) | File: src/tools/bim/commands/sync_note/sync_note.py | Task: general

## Eve

**00211-jira-sync-failure-dumps-traceback-v1-c1**
Ran on opus, not fable (fable and copilot quotas exhausted).
[EVE] 🟠 HTTP 404 on a linked issue raised JiraNotFoundError uncaught (fixed in 067fff65, delta confirmed) | File: src/tools/bim/commands/sync_note/sync_note.py | Task: 1
[EVE] ⚪ Fake pydantic models in the nested-field test | File: tests/tools/bim/test_sync_note.py | Task: 1
[EVE] ⚪ Delta: 404 test does not assert warnings or stop-at-first | File: tests/tools/bim/test_sync_note.py | Task: 1

## Bob

**00211-jira-sync-failure-dumps-traceback-v1-c1**
[BOB] 🟠 Echoed token in Jira response text (refuted by victor) | File: src/tools/bim/commands/sync_note/sync_note.py | Task: 1
[BOB] 🟡 Server name interpolated verbatim | File: src/tools/bim/commands/sync_note/sync_note.py | Task: 1
[BOB] 🟡 Two-case match adds nesting | File: src/tools/bim/commands/sync_note/sync_note.py | Task: 1
D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 1 findings
Tests: 11871 passed, 0 failed, 16 skipped (fast-track batch suite)
codex_rung_guard: not fired
