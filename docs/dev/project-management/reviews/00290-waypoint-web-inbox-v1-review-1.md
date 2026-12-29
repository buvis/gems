---
prd: docs/dev/project-management/prds/wip/00290-waypoint-web-inbox-v1.md
review: 1
date: 2026-12-29
head_sha: 6f17cbd1eed3116696c0c35b79347a62b61870ab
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
  bob: afafacd8
  carl: 8a1147e2
---

# Review: 00290-waypoint-web-inbox-v1

Diff range: `645349d0725a4e8220fade6109ccc98e7f7a6998..6f17cbd1eed3116696c0c35b79347a62b61870ab`

codex_rung_guard: not fired

## Review Summary

Reviewed: 9 completed tasks, full review (cycle 1).

- Alice: native Claude subagent, sonnet, high effort. Consensus lens.
- Blake: native Claude subagent, sonnet, high effort. Blind lens, saw the PRD only.
- Bob: codex CLI, doubt and de-slop lens. His prompt held the context, the product diff and the files that the app relies on as text, because his sandbox cannot read files. The diff he got left out `docs/dev/project-management` and `package-lock.json`.
- Carl: unavailable. The copilot runner exited with code 1: `Model "gemini-3.8-flash" is not available.` The helper allows another model only when the user names one.
- UI: a native Claude subagent, opus, high effort, with Carl's exact prompt, so that the frontend lens did not drop. It is no Gemini review. It drove the built app in WebKit.
- Eve: not on the roster (doubt reviewer is codex, and no task was implemented by codex).

The script `consolidate_findings.py` made the table. R2 holds two findings of Bob: the decision reader (`api.ts:137`) and the inbox reader (`api.ts:133`, medium: missing groups cause an internal error, and an invalid count can show an empty inbox).

Checks run by the coordinator on this HEAD: app unit tests 668 passed; build ok; WebKit layout tests 44 passed; trial of the built app against a real `waypoint serve` with a scratch store passed (10 checks).

Checks of the two high findings:

- R1: confirmed. `+page.svelte:146` drops the result of `saveDraft`, and the sentence of the design (C4) is nowhere in `src`. The per-task review missed it too.
- R2: confirmed in the code, not reachable with the present server: `_routes.py` sends a full record or an error. `show()` calls `clearDraft` for each state that is not `pending`, also for a missing one. The harm is a lost text, and the check is small, so it is fixed.

The VERIFY line of Bob (R16) names no exact command, so it is not in the check queue.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Found By |
|-----|-----------|----------|-------|------|----------|
| R1 | [3/4] | 🟠 | The refused-storage warning of design C4 is missing. `write()` ignores the `false` that `saveDraft` returns, and `DecisionForm` has no place for "This device does not keep your text. Send it before you leave." When the browser refuses or fills `localStorage`, the person gets no sign and loses the text on leaving, although the PRD says the text is kept until a success. Keep the result in page state, show the sentence below the field, and add a page test with a storage that refuses | src/tools/waypoint/adapters/web/frontend/src/routes/decision/[id]/+page.svelte:146 | ALICE, BOB, UI |
| R2 | [1/4] | 🟠 | The decision reader accepts arbitrary JSON as a `Decision`. A successful response containing `{}` reaches `show()`, where the missing state causes `clearDraft()` before rendering fails. Validate the response shape and requested ID before applying it. Reject malformed responses with `unreadable()` and test that the draft survives. | src/tools/waypoint/adapters/web/frontend/src/lib/api.ts:137 | BOB |
| R3 | [1/4] | 🟡 | The auto-grow of the reply field (two lines up to 8rem, set by an effect on `scrollHeight`) is new behavior with no unit or WebKit test, so removing the effect fails nothing. Add a case that types several lines and asserts that the field gets taller and stops at the limit | src/tools/waypoint/adapters/web/frontend/src/lib/components/DecisionForm.svelte:22 | ALICE |
| R4 | [1/4] | 🟡 | A first visit of the inbox can show an old list. A decision page opened directly (deep link, reload, login `next`) calls refresh(), which builds the view from the live list. The later first visit of "/" only reconciles it, so decisions that arrived meanwhile hide behind "N new" and closed ones show as "Done". The PRD says a fresh visit shows the newer list. | src/tools/waypoint/adapters/web/frontend/src/routes/decision/[id]/+page.svelte:108 | BLAKE |
| R5 | [1/4] | 🟡 | A decision closed elsewhere keeps the reply field and both buttons while the field has text, including a draft loaded earlier. mustWait() skips the read or drops its answer until the person presses Reply or Dismiss. The PRD says a decision that is no longer pending shows its state and no field. The person can type a long answer to a question that is already closed. | src/tools/waypoint/adapters/web/frontend/src/routes/decision/[id]/+page.svelte:102 | BLAKE |
| R6 | [1/4] | 🟡 | Unspecified 10-minute rule: on return to the inbox the app replaces the still list and scrolls to the top without a tap on the bar. forget() also drops the list before the new read succeeds, so a failed read on resume leaves only the reason and "Try again" until a later read works. | src/tools/waypoint/adapters/web/frontend/src/routes/+page.svelte:43 | BLAKE |
| R7 | [1/4] | 🟡 | `openNext()` interpolates the next decision ID without encoding it. An ID containing `?`, `#`, or `/` produces a different address from the inbox link. Apply `encodeURIComponent()` and test automatic navigation with the existing special-character fixtures. | src/tools/waypoint/adapters/web/frontend/src/routes/decision/[id]/+page.svelte:195 | BOB |
| R8 | [1/4] | 🟡 | A queued decision read can start after its visit ends. `read()` checks `mine.over` only after calling the API. Return immediately when the visit is over and test leaving with one running read and one queued read. | src/tools/waypoint/adapters/web/frontend/src/routes/decision/[id]/+page.svelte:113 | BOB |
| R9 | [1/4] | 🟡 | A rejected `goto()` after a successful action leaves the pending form available again despite the server having accepted the action. Handle navigation failure separately, show the recorded decision state, and test a rejected navigation. | src/tools/waypoint/adapters/web/frontend/src/routes/decision/[id]/+page.svelte:195 | BOB |
| R10 | [1/4] | 🟡 | `nextInProject()` creates two slices and a combined array to find one item. Search the existing array with `find()` for a pending item after the handled index, then before it. Preserve the missing-item fallback. | src/tools/waypoint/adapters/web/frontend/src/lib/inbox.ts:60 | BOB |
| R11 | [1/4] | 🟡 | `reply()` captures the same text that `act()` captures as `sent`. Pass the action verb to `act()` and use its single captured text for the reply and conditional draft removal. | src/tools/waypoint/adapters/web/frontend/src/routes/decision/[id]/+page.svelte:150 | BOB |
| R12 | [1/4] | 🟡 | The API test suites duplicate the fetch setup, response builders, request inspection and error extraction. Move the identical helpers into one test-only module and retain the separate behavior tests. | src/tools/waypoint/adapters/web/frontend/src/lib/api-decisions.test.ts:88 | BOB |
| R13 | [1/4] | 🟡 | The timing test calls `finish()` twice on the second run when `before === 1`, decrementing the simulated open count twice. Finish the third run only when `before === 2`. | src/tools/waypoint/adapters/web/frontend/src/lib/reads.test.ts:148 | BOB |
| R14 | [1/4] | 🟡 | The changed network-failure assertions count requests that the previous API client already sent once. Bind these cases to the new deadline by checking the supplied abort signal while retaining the single-request assertions. | src/tools/waypoint/adapters/web/frontend/src/lib/api.test.ts:272 | BOB |
| R15 | [1/4] | 🟡 | `startApp()` replaces `Element.prototype.scrollIntoView` directly. `stopApp()` does not restore that assignment. Save and restore its original property descriptor so the test helper leaves the DOM unchanged. | src/tools/waypoint/adapters/web/frontend/src/lib/fake-decision.ts:180 | BOB |
| R16 | [1/4] | 🟡 | The layout tests measure simulated safe-area insets without a raised keyboard. Run WebKit at both configured widths with a reduced visual viewport, a full-height reply field and the connection note. Scroll to the end and check that the final message remains readable and both buttons remain above the keyboard. | src/tools/waypoint/adapters/web/frontend/e2e/layout.spec.ts:285 | BOB |
| R17 | [1/4] | 🟡 | The sticky form hides links that have the keyboard focus. Tabbing through a long question with links at 390 by 844 (desktop WebKit, Alt+Tab), the browser did not scroll. The focused links 14 to 16 were completely behind the form (link 14 at y 751 to 769, form top at 678), so no focus was visible on the screen. The sticky project heading of the inbox does the same in part with Shift+Tab (row top at 0, heading down to 48). Fix: a `scroll-padding-bottom` with the height of the form, and a `scroll-padding-top` or `scroll-margin-top` on the rows for the heading. | src/tools/waypoint/adapters/web/frontend/src/lib/components/DecisionForm.svelte:62 | UI |
| R18 | [1/4] | 🟡 | A failed or refused send drops the focus. `<fieldset disabled>` removes it from the button or field, and nothing gives it back. Confirmed in WebKit: `document.activeElement` was BODY during the send, after a 500 answer, and after the changed-request case. A keyboard or screen reader user must go through the whole question again to correct or resend. Fix: after a failure put the focus back on the control that had it. After a changed request, focus the "New" line that the page already scrolls to. | src/tools/waypoint/adapters/web/frontend/src/lib/components/DecisionForm.svelte:37 | UI |
| R19 | [1/4] | ⚪ | A draft of a decision closed elsewhere is removed only if its decision page is read again. The inbox sees the item gone but does not clear the draft, and the "Done" row has no link, so the draft can stay on the device for good. This misses the PRD risk mitigation "removed when its decision is seen as not pending". | src/tools/waypoint/adapters/web/frontend/src/lib/inbox.ts:89 | BLAKE |
| R20 | [1/4] | ⚪ | When the app starts with the server unreachable, the session check fails into "No connection." with a "Try again" button. It shows no "No connection. Trying again." note and does not retry by itself. | src/tools/waypoint/adapters/web/frontend/src/routes/+layout.svelte:62 | BLAKE |
| R21 | [1/4] | ⚪ | Exported signatures differ from the PRD: saveDraft requires a third argument (revision) and stores JSON with it, clearDraft takes an extra `sent`, and nextInProject takes an extra `projectId`. | src/tools/waypoint/adapters/web/frontend/src/lib/drafts.ts:12 | BLAKE |
| R22 | [1/4] | ⚪ | Behavior beyond the PRD on the decision page: a "New" divider with auto-scroll, the "The agent added to its question." notice without any send, and a "Your text was not sent:" block. | src/tools/waypoint/adapters/web/frontend/src/routes/decision/[id]/+page.svelte:135 | BLAKE |
| R23 | [1/4] | ⚪ | Zooming above 1.01 disables keyboard compensation. The design explicitly accepts this limitation and assigns the physical iPhone check to the cutover trial. | src/tools/waypoint/adapters/web/frontend/src/lib/keyboard.ts:11 | BOB |
| R24 | [1/4] | ⚪ | A slow inbox read can exceed the five-second update target. The design review explicitly accepted this limitation to preserve ordered reads and avoid repeated cancellation. | src/tools/waypoint/adapters/web/frontend/src/lib/inbox.ts:82 | BOB |
| R25 | [1/4] | ⚪ | Screen readers hear the same page name for every decision. SvelteKit's announcer reads the title at the end of the navigation, before the decision is read. Confirmed: `#svelte-announcer` held "Decision - Waypoint" after opening one from the inbox and again after a reply opened the next, while `document.title` later had the real title. The heading also changes from "Decision" to the title on the screen. The inbox store usually has the title already: use it as the fallback before "Decision". | src/tools/waypoint/adapters/web/frontend/src/routes/decision/[id]/+page.svelte:54 | UI |
| R26 | [1/4] | ⚪ | A tap on "1 new" can show no new item. The server sorts by `created` ascending (domain/inbox.py:74), so a new item lands at the end of its group. With 31 items and the page at the top, the bar went away, the scroll stayed at 0 and the new row was at y 2532 on an 844 px screen, without a mark. The focus also fell to BODY, and the bar is in no live region. The kept scroll position is a recorded assumption, so this is a design point: scroll to the first new item, or mark the new items. | src/tools/waypoint/adapters/web/frontend/src/routes/+page.svelte:85 | UI |
| R27 | [1/4] | ⚪ | Large text cuts the connection note. The note has a fixed height of 2.5rem for one line. With a root font size of 32px at 390 px width its text wraps, and the second line ("again.") was at y 865 to 903 on an 844 px screen. At 24px, and at widths of 320 and 250 px (page zoom), it fits. Fix: let the note grow, or use a smaller text or a shorter line there. | src/tools/waypoint/adapters/web/frontend/src/lib/components/ConnectionNote.svelte:13 | UI |
| R28 | [1/4] | ⚪ | While the connection is lost, Dismiss and Reply touch the dark note with a gap of 0 px (Reply bottom 468, note top 468; also in the desktop screenshot). Without the note the form keeps at least 0.5rem free. Fix: add 0.5rem to `--free` while the note shows. The layout test expects exactly 53 + 40 px there, so it needs the same change. | src/tools/waypoint/adapters/web/frontend/src/lib/components/DecisionForm.svelte:63 | UI |
| R29 | [1/4] | ⚪ | Code blocks and quotes in a question have no look of their own. In the light and dark screenshots a code block has no background or border, and a long line stops at the edge of the card with no sign that it scrolls sideways, so a cut command looks complete. A quote is only an indent of 40 px on each side, which takes 80 px of a phone's width. Fix: give `pre` a background and padding, and give `blockquote` a small left margin with a `--line` border. | src/tools/waypoint/adapters/web/frontend/src/lib/components/DecisionMessages.svelte:63 | UI |
| R30 | [1/4] | ⚪ | During a send, Dismiss and the field look active although they are off. In WebKit both matched `:disabled` with the same colour and an opacity of 1, and only the pressed button changes its text to "Working...". Fix: one `:disabled` rule in `app.css` for the field and `.plain`. | src/tools/waypoint/adapters/web/frontend/src/app.css:137 | UI |

## Alice

Two findings: R1, R3.

R1: fail
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: fail
R10: fail
R11: pass
R12: pass
R13: pass

## Blake

Seven findings: R4, R5, R6, R19, R20, R21, R22. They are the reason for his failed rules B1, B3, B6 and B7.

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

Fifteen lines in three buckets. FIX: R1, R2 (two lines), R7, R8, R9, R10, R11, R12, R13, R14, R15. VERIFY: R16. KNOWN: R23, R24.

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

## UI

Nine findings: R1, R17, R18, R25, R26, R27, R28, R29, R30. It confirmed each one in WebKit or by a measurement.

R1: pass
R2: pass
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

## Dispositions

No critical finding, two high findings: the review did not converge in this cycle (cycle 1 of 2).

- Fix in the rework: R1, R2.
- Discard, settled or accepted in the design: R5, R6, R19, R21, R22, R23, R24.
- Discard, one voice of medium or low severity: R3, R4, R7 to R18, R20, R25 to R30. The reasons are in the ledger.

Verdict: 30 findings
Tests: 14441 passed, 0 failed, 17 skipped (reused from last-verification.json at c58567c)
