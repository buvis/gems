---
prd: docs/dev/project-management/prds/wip/00290-waypoint-web-inbox-v1.md
review: 2
date: 2026-12-29
head_sha: 4bcfccbfcf055d5865c7c91435c1e3216b623a42
codex_thread_id: 01a2c151-0a5a-7781-9375-6710d0209a05
reviewers: alice,blake,bob,ui
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
  eve: disabled
  ui: available
dispatch_rows:
  bob: 195a3cca
  carl: 7c64d316
---

# Review: 00290-waypoint-web-inbox-v1

Diff range: `6f17cbd1eed3116696c0c35b79347a62b61870ab..4bcfccbfcf055d5865c7c91435c1e3216b623a42`

codex_rung_guard: not fired

## Review Summary

Reviewed: the rework of cycle 1 (tasks 10 and 11), incremental review (cycle 2).

- Alice: native Claude subagent, sonnet, high effort. Consensus lens.
- Blake: native Claude subagent, sonnet, high effort. Blind lens, saw the PRD only and judged the whole feature.
- Bob: codex CLI, doubt and de-slop lens, in the thread of cycle 1. His prompt held the context, the product diff and the present text of the files as text, because his sandbox cannot read files.
- Carl: unavailable. The copilot runner exited with code 1: `Model "gemini-3.8-flash" is not available.` The helper allows another model only when the user names one.
- UI: a native Claude subagent, opus, high effort, with Carl's exact prompt, so that the frontend lens did not drop. It is no Gemini review. It drove the built app in WebKit.
- Eve: not on the roster (doubt reviewer is codex, and no task was implemented by codex).

The script `consolidate_findings.py` made the table. The fail-first replay did not run (the staging got no replay command, because the changed tests are vitest files). No mechanical test finding.

Checks run by the coordinator on this HEAD: app unit tests 677 passed; build ok; WebKit layout tests 44 passed; trial of the built app against a real `waypoint serve` with a scratch store passed (10 checks). Not run: the workflow on GitHub, svelte-check, a real iPhone.

The two high findings of cycle 1:

- Refused-storage warning: fixed. Alice and UI confirm it; UI saw it in WebKit at three phone sizes, light and dark, with both buttons reachable.
- Answer that is no decision: fixed for each answer that is not the asked decision with a known state. Bob wants more fields checked (R1 below).

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Found By |
|-----|-----------|----------|-------|------|----------|
| R1 | [1/4] | 🟠 | Prior R2 remains partly unresolved. `{ "id": "a1", "state": "answered" }` passes validation, deletes the draft and then fails when rendering the missing project. Validate all required decision fields before returning the record. Test that this partial response preserves the draft. | src/tools/waypoint/adapters/web/frontend/src/lib/api.ts:143 | BOB |
| R2 | [1/4] | 🟡 | A fresh visit of the inbox can show a stale list. The decision page calls refresh() on load (deep link or reload), which fills the shared view with a list the person never saw. The first showing of the inbox then applies the still-list rule to it, so decisions that arrived since then hide behind "N new". The spec says a fresh visit shows the newer list. | src/tools/waypoint/adapters/web/frontend/src/lib/inbox.ts:90 | BLAKE |
| R3 | [1/4] | 🟡 | A failed inbox read is never retried and does not count as a lost connection. read() only shows the reason and never calls reconnect(). Server keep-alives are SSE comments, which the client cannot see, so a silently dead stream is not detected on a visible page. The result is a stale list with no "No connection. Trying again." note and no retry control until another event, a visibility change or a failed action. | src/tools/waypoint/adapters/web/frontend/src/routes/+page.svelte:29 | BLAKE |
| R4 | [1/4] | 🟡 | The inbox validation accepts `{ "count": 1, "groups": [] }` and `{ "count": 0, "groups": [null] }`. These produce an inconsistent inbox or an internal error. Validate group and item shapes and require the count to match the items. Add regression cases for both responses. | src/tools/waypoint/adapters/web/frontend/src/lib/api.ts:136 | BOB |
| R5 | [1/4] | 🟡 | The storage warning now works for failed writes, but `\|\| text === ''` hides failed draft removal. The new test saves “Two metres” and then simulates a refused removal, leaving that text available on the next visit. Show a removal warning and test reopening the decision. | src/tools/waypoint/adapters/web/frontend/src/routes/decision/[id]/+page.svelte:148 | BOB |
| R6 | [1/4] | ⚪ | The pages hold rules of their own (hold the question while the person writes, which messages are new, the 10-minute fresh visit), although the spec says a page calls the lib functions and holds no rule of its own. | src/tools/waypoint/adapters/web/frontend/src/routes/decision/[id]/+page.svelte:104 | BLAKE |
| R7 | [1/4] | ⚪ | Both new response checks hardcode `unreadable(200)`. An empty HTTP 204 response therefore produces an incorrect error status. Preserve the actual response status through validation and test that case. | src/tools/waypoint/adapters/web/frontend/src/lib/api.ts:136 | BOB |
| R8 | [1/4] | ⚪ | With the keyboard open on a small phone, the new warning (48 px plus an 8 px gap) can use the last room for the question. WebKit, simulated keyboard, reply text at its full 8rem height, with the warning, the notice, the error and the connection note together. At 375 by 667 (407 px visible) the form top is at y 3, or 59 without the warning, so no line of the question can be read, also at the end of the page. At 320 by 568 (315 px visible) the form top is at -89 and the field starts at -49, or 7 without the warning, so the label and the first lines of the reply cannot be scrolled into view. At 393 by 852, 112 px of the question stay free. With a short text, warning plus notice leave 137 px at 375 by 667 and 246 px at 393 by 852. With the keyboard closed, all together leave 263 px at 375 and 448 px at 393. Dismiss and Reply were 44 px high, uncovered and above the keyboard or the note in each state, light and dark, with no sideways scroll. Fix: lower the `max-height` of the field while the keyboard is open, for example `min(8rem, (100dvh - var(--keyboard)) * 0.2)` | src/tools/waypoint/adapters/web/frontend/src/lib/components/DecisionForm.svelte:88 | UI |
| R9 | [1/4] | ⚪ | When the device refuses a save after an earlier save worked, the older text stays stored, and the successful send does not remove it, because `clearDraft(id, sent)` compares the sent text with the stored one. Confirmed in WebKit against a real server: "Gr" saved, "Green" refused (the warning shows), "Green" sent. The storage still held "Gr", and opening that decision again showed "Answered. Green" and then the false line "Your text was not sent: Gr". The person did what the warning says and is told that a text was lost. Fix: after a success with `kept` false in a visit that is not over, call `clearDraft(mine.id)` without `sent`, and add this case to the test of the warning | src/tools/waypoint/adapters/web/frontend/src/routes/decision/[id]/+page.svelte:181 | UI |
| R10 | [1/4] | ⚪ | The warning is not tied to the field: `aria-describedby` names only the error and was null in WebKit while the warning showed. The `role="status"` element is also inserted together with its text, which screen readers do not announce reliably, so a VoiceOver user can miss the only sign that the text is not kept (not tested with a screen reader). Fix: give the paragraph an id and add it to `aria-describedby` while `kept` is false | src/tools/waypoint/adapters/web/frontend/src/lib/components/DecisionForm.svelte:45 | UI |

### Auto-dismissed (ledger)

- [BLAKE] ⚪ Opening the app with no connection shows only the error and "Try again". The connection note is not shown and nothing retries by itself, although the spec says each page shows the note and the connection is opened again by itself. | File: src/tools/waypoint/adapters/web/frontend/src/routes/+layout.svelte:31 — single-voice; the failed session check with its button is the contract of PRD 00289
- [BLAKE] ⚪ While the field holds text, change events do not re-read the decision. A decision answered or dismissed elsewhere keeps its field and buttons until the person sends, against "A decision that is no longer pending shows its state and no field". | File: src/tools/waypoint/adapters/web/frontend/src/routes/decision/[id]/+page.svelte:105 — settled in the design (C11 Reads): the question does not change under a person who writes; the send then finds the change and the text stays
- [BLAKE] ⚪ Unspecified rule: after 10 minutes or more in the background, the inbox drops the list, scrolls to the top and reloads without a tap on the bar. If that reload fails, the visible list is replaced by an error. | File: src/tools/waypoint/adapters/web/frontend/src/routes/+page.svelte:42 — settled in the design (C3 fresh visit, C10): the 10 minutes are its recorded reading of a fresh visit
- [BLAKE] ⚪ Features beyond the spec: a "New" marker with scroll to the new message, an "added to its question" notice on load without any refused send, a "Your text was not sent" block, display of the stored reply, and a warning when the device does not keep the text. | File: src/tools/waypoint/adapters/web/frontend/src/routes/decision/[id]/+page.svelte:137 — settled in the design (C11 New messages, Shows)
- [BLAKE] ⚪ Exported signatures differ from the spec: nextInProject takes an extra projectId, saveDraft requires a revision, loadDraft returns an object instead of the text, and clearDraft takes an extra sent argument. | File: src/tools/waypoint/adapters/web/frontend/src/lib/drafts.ts:12 — settled in the design (C3, C4): the added parameters are recorded with their reasons
- [BLAKE] ⚪ A draft for a decision closed elsewhere stays on the device for good unless the person opens that decision URL again. The inbox marks the item "Done" with no link and does not remove the draft. | File: src/tools/waypoint/adapters/web/frontend/src/lib/inbox.ts:38 — settled in the design (Risks): the inbox removes no draft, because an empty answer of another store would delete texts that the person still needs

## Alice

No finding.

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

Nine findings: R2, R3, R6, and six that the ledger dismissed as settled in cycle 1. They are the reason for his failed rules B1, B3, B6 and B7.

B1: fail
B2: pass
B3: fail
B4: pass
B5: pass
B6: fail
B7: fail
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

Four lines, all in FIX: R1, R4, R5, R7. VERIFY and KNOWN are empty.

R1: fail
R2: pass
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

## UI

Three low findings: R8, R9, R10. It measured or confirmed the first two in WebKit.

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

## Dispositions

No critical finding. One high finding (R1), refuted with evidence: the server always sends the full record or an error, and a record with the asked id and a closed state is the case in which the design removes the draft. So no critical or high finding is unresolved, and the review converged in this cycle (cycle 2 of 2).

- Discard, refuted: R1.
- Discard, one voice of medium or low severity: R2 to R10. The reasons are in the ledger.
- Tail sweep: none, because no medium or low finding has two voices.

Verdict: 10 findings
Tests: 14436 passed, 0 failed, 22 skipped (reused from last-verification.json at a8512cc)
